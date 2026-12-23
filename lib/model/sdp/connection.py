#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
#  Copyright 2020-      Sebastian Helms             Morg @ knx-user-forum
#########################################################################
#  This file aims to become part of SmartHomeNG.
#  https://www.smarthomeNG.de
#  https://knx-user-forum.de/forum/supportforen/smarthome-py
#
#  SDPConnection and derived classes for SmartDevicePlugin class
#
#  SmartHomeNG is free software: you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  SmartHomeNG is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with SmartHomeNG. If not, see <http://www.gnu.org/licenses/>.
#
#########################################################################

from __future__ import annotations

import json
import logging
import requests
import socket
from collections.abc import Callable, Mapping
from contextlib import contextmanager
from importlib import import_module
from queue import SimpleQueue
from threading import Lock, RLock, Thread, current_thread
from time import sleep, time

# Seconds of serial silence while connected before declaring the connection stale.
# Must exceed the longest normal gap between device transmissions (cyclic read cycle).
_STALE_CONNECTION_TIMEOUT = 60

# Seconds to wait for the UDP receive thread to exit after closing its socket, before
# giving up. Closing a socket a thread is blocked on in recvfrom() reliably unblocks it
# with an OSError on Linux (shng's primary deployment target), but this isn't guaranteed
# on every platform -- bound the join so a stuck thread can't hang the calling thread.
_UDP_CLOSE_JOIN_TIMEOUT = 5

# Seconds an HTTP request waits for the server if no timeout is configured
_HTTP_TIMEOUT = 10
from typing import Any, ClassVar, Generator

from lib.network import Tcp_client
from lib.model.sdp.carriers import ConnectionHooks, DeviceConfig, SchedulerPort
from lib.model.sdp.globals import (
    resolve_class,
    SDPConnectionError,
    SDPProtocolError,
    CONN_NET_TCP_CLI,
    CONN_NET_TCP_JSONRPC,
    CONN_NET_TCP_REQ,
    CONN_NET_UDP_SRV,
    CONN_NULL,
    CONN_SER_ASYNC,
    CONN_SER_DIR,
    PLUGIN_ATTR_CONNECTION,
    PLUGIN_ATTR_NET_HOST,
    PLUGIN_ATTR_SERIAL_PORT,
    REQUEST_DICT_ARGS,
)


#############################################################################################################################################################################################################################################
#
# class SDPConnection and subclasses
#
#############################################################################################################################################################################################################################################


class SDPConnection(object):
    """SDPConnection class to provide actual connection support

    This class is the base class for further connection classes. It can - well,
    not much. Opening and closing of connections and writing and receiving data
    is something to implement in the interface-specific derived classes.
    """

    #: the transport reconnects by itself after a lost connection
    SELF_RECONNECTS: ClassVar[bool] = False

    #: defaults for the configuration fields not set by the plugin
    CONFIG_DEFAULTS: ClassVar[Mapping[str, Any]] = {}

    #: classes already warned about the pre-2.0 constructor signature
    _warned_legacy: ClassVar[set[type]] = set()

    def __init__(
        self,
        config: DeviceConfig | Callable | None,
        hooks: ConnectionHooks | str | None = None,
        scheduler: SchedulerPort | None = None,
        name: str | None = None,
        **kwargs,
    ):
        """
        Set up the connection.

        The pre-2.0 signature ``(data_received_callback, name=None, **params)``
        is converted, with a warning once per class.

        :param config: device configuration
        :param hooks: callbacks for received data and connection events
        :param scheduler: scheduler for timed jobs
        :param name: name for logging and threads
        :raises TypeError: if keyword arguments or hooks other than ConnectionHooks are given with the current signature
        """
        if not hasattr(self, 'logger'):
            self.logger = logging.getLogger(__name__)

        if SDP_standalone:  # noqa  # type: ignore
            self.logger = logging.getLogger('__main__')

        if not isinstance(config, DeviceConfig):
            config, hooks, scheduler, name = self._from_legacy_args(config, hooks, scheduler, name, kwargs)
        elif kwargs:
            raise TypeError(f'{type(self).__name__}() got unexpected keyword arguments {sorted(kwargs)}')
        elif not isinstance(hooks, (ConnectionHooks, type(None))):
            raise TypeError(f'{type(self).__name__}() expects ConnectionHooks as hooks, got {hooks!r}')

        self._config = config.with_defaults(self._config_defaults(config))
        self._hooks = hooks or ConnectionHooks()
        self._scheduler = scheduler
        self._name = name or ''

        self._is_connected = False

        # return this if sending is not overwritten by derived classes...
        self.dummy = None

        # try to assure no concurrent sending is done
        self._send_lock = RLock()
        self.use_send_lock = False

        self.logger.debug(f'connection initializing from {self.__class__.__name__} with {self._config}')
        self._setup()
        self.logger.debug(f'connection initialized from {self.__class__.__name__}')

    def _from_legacy_args(
        self, data_received_callback: Any, second: Any, scheduler: Any, name: str | None, params: dict[str, Any]
    ) -> tuple[DeviceConfig, ConnectionHooks, SchedulerPort | None, str | None]:
        """Convert the pre-2.0 constructor arguments."""
        if type(self) not in self._warned_legacy:
            self._warned_legacy.add(type(self))
            self.logger.warning(
                f'{type(self).__name__} is constructed with (data_received_callback, name, **params), '
                'which is deprecated; use (config, hooks, scheduler, name)'
            )
        params.pop('done', None)
        name = params.pop('name', name) or (second if isinstance(second, str) else None)
        config = DeviceConfig.from_params(params)
        hooks = ConnectionHooks.from_params(data_received_callback, params)
        return config, hooks, scheduler or params.get('plugin'), name

    def _config_defaults(self, config: DeviceConfig) -> Mapping[str, Any]:
        """Defaults for the configuration fields not set by the plugin; ``CONFIG_DEFAULTS`` unless overwritten."""
        return self.CONFIG_DEFAULTS

    def _setup(self):
        """Set up the transport after the configuration is resolved. Overwrite as needed."""
        pass

    def open(self) -> bool:
        """wrapper method provides stable interface and allows overwriting"""
        self.logger.debug('open method called for connection')

        try:
            if self.use_send_lock:
                self.logger.debug('trying to get send_lock for opening connection')
                self._send_lock.acquire()

            if self._open():
                self._is_connected = True
                self._send_init_on_open()
        except Exception:
            raise
        finally:
            if self.use_send_lock:
                self._send_lock.release()

        return self._is_connected

    def close(self):
        """wrapper method provides stable interface and allows overwriting"""
        self.logger.debug('close method called for connection')
        self._close()
        self._is_connected = False

    def send(self, data_dict: dict, **kwargs) -> Any:
        """
        Send data, possibly return response

        :param data_dict: dict with raw data and possible additional parameters to send
        :type data_dict: dict
        :return: raw response data if applicable, None otherwise. Errors need to raise exceptions
        """
        if not self._is_connected:
            if self._config.autoconnect:
                self._open()
                if not self._is_connected:
                    raise SDPConnectionError('cannot send: autoconnect failed to open connection')
            else:
                raise SDPConnectionError('cannot send: not connected and autoconnect disabled')

        data = data_dict.get('payload', None)
        if not data:
            raise ValueError('send provided with empty data_dict["payload"], aborting')

        response = None

        try:
            if self.use_send_lock:
                self.logger.debug(f'trying to get send_lock for sending {data_dict}')
                self._send_lock.acquire()

            if not self._send_init_on_send():
                raise SDPProtocolError('cannot send: connection protocol initialization failed')
            response = self._send(data_dict, **kwargs)
        except Exception:
            raise
        finally:
            if self.use_send_lock:
                self.logger.debug('releasing send_lock')
                self._send_lock.release()

        return response

    def connected(self) -> bool:
        """getter for self._is_connected"""
        return self._is_connected

    def self_reconnects(self) -> bool:
        """True if the transport reconnects by itself after a lost connection."""
        return self.SELF_RECONNECTS

    def on_data_received(self, by: str | None, data: Any, command: str | None = None):
        """callback for on_data_received event"""
        if data:
            self.logger.debug(f'received raw data "{data}" from "{by}"')
            if self._hooks.on_data:
                self._hooks.on_data(by, data)

    def on_connect(self, by: str | None = None):
        """callback for on_connect event"""
        self._is_connected = True
        self.logger.info(f'on_connect called by {by}')
        if self._hooks.on_connect:
            self._hooks.on_connect(by)

    def on_disconnect(self, by: str | None = None):
        """callback for on_disconnect event"""
        self.logger.debug(f'on_disconnect called by {by}')
        self._is_connected = False
        if self._hooks.on_disconnect:
            self._hooks.on_disconnect(by)

    #
    #
    # overwriting needed for at least some of the following methods...
    #
    #

    def _open(self) -> bool:
        """
        overwrite with opening of connection

        :return: True if successful
        :rtype: bool
        """
        self.logger.debug(f'simulating opening connection as {__name__} with {self._config}')
        self._is_connected = True
        return True

    def _close(self):
        """
        overwrite with closing of connection
        """
        self.logger.debug(f'simulating closing connection as {__name__} with {self._config}')

    def _send(self, data_dict: dict, **kwargs) -> Any:
        """
        overwrite with sending of data and - possibly - returning response data
        Return None if no response is received or expected.
        """
        self.logger.debug(f'simulating to send data {data_dict}...')
        return self.dummy

    def _send_init_on_open(self):
        """
        This class can be overwritten if anything special is needed to make the
        other side talk after opening the connection... ;)

        Using class properties instead of arguments makes overwriting easy.

        It is routinely called by self.open()
        """
        pass

    def _send_init_on_send(self) -> bool:
        """
        This class can be overwritten if anything special is needed to make the
        other side talk before sending commands... ;)

        Cancel sending if it returns False...

        It is routinely called by self.send()
        """
        return True

    def check_reply(self, command: str, value: Any) -> bool:
        """
        Check if the command is in _sending dict and if response is same as expected or not

        By default, this method only returns False. Overwrite if you need to use this in another way.

        :param command: name of command
        :type command: str
        :param value: value the command (item) should be set to
        :type value: str
        :return: False by default, True if received expected response
        :rtype: bool
        """
        return False

    #
    #
    # private utility methods
    #
    #

    def __str__(self) -> str:
        return self.__class__.__name__

    @staticmethod
    def _get_connection_class(
        connection_cls: type[SDPConnection] | None = None,
        connection_classname: str | None = None,
        connection_type: str | None = None,
        **params,
    ) -> type[SDPConnection]:
        """
        Return the transport class selected by the arguments or the ``conn_type`` parameter.

        An unset or empty ``conn_type`` selects by ``host`` (TCP request), then
        ``serialport`` (serial), else the null connection.

        :raises RuntimeError: if the selection names no known transport
        """
        if connection_cls:
            return connection_cls

        selection = connection_classname or connection_type or params.get(PLUGIN_ATTR_CONNECTION)
        if not selection:
            if params.get(PLUGIN_ATTR_NET_HOST):
                selection = CONN_NET_TCP_REQ
            elif params.get(PLUGIN_ATTR_SERIAL_PORT):
                selection = CONN_SER_DIR
            else:
                selection = CONN_NULL

        if selection == CONN_NET_TCP_JSONRPC:
            raise RuntimeError(
                f'{CONN_NET_TCP_JSONRPC} is not a connection type, use conn_type {CONN_NET_TCP_CLI} with protocol jsonrpc'
            )

        return resolve_class(selection, CONNECTION_CLASSES, SDPConnection, 'connection')


class SDPConnectionNetTcpRequest(SDPConnection):
    """Connection via TCP / HTTP requests

    This class implements TCP connections in the query-reply matter using
    the requests library, e.g. for HTTP communication.

    The data_dict['payload']-Data needs to be the full query URL. Additional
    parameter dicts can be added to be given to requests.request, as
    - request_method: get (default) or post
    - headers, data, cookies, files: passed thru to request()
    - data is encoded in the url for GET or sent as dict for POST

    Response data is returned as text. Errors raise HTTPException
    """

    def _open(self) -> bool:
        self.logger.debug(f'{self.__class__.__name__} opening connection as {__name__} with {self._config}')
        self._is_connected = True
        return True

    def _close(self):
        self.logger.debug(f'{self.__class__.__name__} closing connection as {__name__} with {self._config}')

    def _send(self, data_dict: dict, **kwargs) -> Any:
        url = data_dict.get('payload', None)
        if not url:
            self.logger.error(f'can not send without url parameter from data_dict {data_dict}, aborting')
            return False

        # default to get if not 'post' specified
        request_method = data_dict.get('request_method', 'get')

        # check for additional data
        par = {}
        for arg in REQUEST_DICT_ARGS:
            par[arg] = data_dict.get(arg, {})

        if request_method == 'get':
            par['params'] = par['data']
            par['data'] = {}
        else:
            par['params'] = {}

        # needed for LMS, Requests does funny things converting data dict to json...
        par['data'] = json.dumps(par['data'])

        timeout = self._config.timeout if 'timeout' in self._config.explicit else _HTTP_TIMEOUT

        # send data
        response = requests.request(
            request_method,
            url,
            params=par['params'],
            headers=par['headers'],
            data=par['data'],
            cookies=par['cookies'],
            files=par['files'],
            timeout=timeout,
        )

        self.logger.debug(
            f'{self.__class__.__name__} received response {response.text} with code {response.status_code}'
        )

        if 200 <= response.status_code < 400:
            return response.text
        else:
            try:
                response.raise_for_status()
            except requests.HTTPError as e:
                raise requests.HTTPError(f'TCP request returned code {response.status_code}, error was: {e}')
        return None


class SDPConnectionNetTcpClient(SDPConnection):
    """Connection via direct TCP connection with listener

    This class implements a TCP connection using a single persistent connection
    to send data and an anynchronous listener with callback for receiving data.

    Data received is dispatched via callback, thus the send()-method does not
    return any response data.

    Callback syntax is:
        def disconnected_callback()
        def data_received_callback(command, message)
    If callbacks are class members, they need the additional first parameter 'self'
    """

    SELF_RECONNECTS = True

    def _setup(self):
        terminator = self._config.terminator
        if isinstance(terminator, str):
            terminator = bytes(terminator, 'utf-8')

        # initialize connection
        self._tcp = Tcp_client(
            host=self._config.host,
            port=self._config.port,
            name=self._name or None,
            autoreconnect=self._config.autoreconnect,
            autoconnect=self._config.autoconnect,
            connect_retries=self._config.connect_retries,
            connect_cycle=self._config.connect_cycle,
            retry_cycle=self._config.retry_cycle,
            retry_abort=self._config.retry_suspend,
            abort_callback=self._on_abort,
            terminator=terminator,
        )
        self._tcp.set_callbacks(
            data_received=self.on_data_received, disconnected=self.on_disconnect, connected=self.on_connect
        )

    def _open(self) -> bool:
        self.logger.debug(f'{self.__class__.__name__} opening connection with {self._config}')
        if not self._tcp.connected():
            self._tcp.connect()
            # give a moment to establish connection (threaded call).
            # immediate return would always fail
            # "proper" control can be exercised by using on_connect callback
            sleep(2)
        return self._tcp.connected()

    def _close(self):
        self.logger.debug(f'{self.__class__.__name__} closing connection')
        self._tcp.close()

    def _send(self, data_dict: dict, **kwargs) -> Any:
        self._tcp.send(data_dict['payload'])

        # we receive only via callback, so we return "no reply".
        return None

    def _on_abort(self):
        if self._hooks.on_abort:
            self._hooks.on_abort(self.__class__.__name__)
        else:
            self.logger.warning('suspend callback wanted, but not set by plugin. Check plugin code...')


class UDPServer(socket.socket):
    """
    This class sets up a UDP unicast socket listener on local_port

    TODO: enable IPv6
    """

    def __init__(self, local_port: int):
        socket.socket.__init__(self, socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        self.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, 'SO_REUSEPORT'):
            self.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        self.bind(('0.0.0.0', local_port))


class SDPConnectionNetUdpRequest(SDPConnectionNetTcpRequest):
    """Connection via TCP/HTTP requests and listens for UDP messages

    This class implements UDP connections in the query-reply matter using
    the requests library, e.g. for HTTP communication.

    The data_dict['payload']-Data needs to be the full query URL. Additional
    parameter dicts can be added to be given to requests.request, as
    - method: get (default) or post
    - headers, data, cookies, files, params: passed thru to request()

    Response data is returned as text. Errors raise HTTPException
    """

    def _setup(self):
        self.alive = False
        self._sock: socket.socket | None = None
        self._srv_buffer = 1024
        self.__receive_thread: Thread | None = None
        self._connected = True

    def _open(self) -> bool:
        self.logger.debug(f'{self.__class__.__name__} opening connection with {self._config}')
        self.alive = True
        self.__receive_thread = Thread(target=self._receive_thread_worker, name='UDP_Listener')
        self.__receive_thread.daemon = True
        self.__receive_thread.start()

        self._is_connected = True
        return True

    def _close(self):
        self.logger.debug(f'{self.__class__.__name__} closing connection')
        self.alive = False
        try:
            self._sock.close()
        except Exception:
            pass

        if self.__receive_thread is not None and self.__receive_thread.is_alive():
            self.__receive_thread.join(timeout=_UDP_CLOSE_JOIN_TIMEOUT)
            if self.__receive_thread.is_alive():
                self.logger.warning(
                    f'{self.__class__.__name__} receive thread did not stop within {_UDP_CLOSE_JOIN_TIMEOUT}s'
                )
        self.__receive_thread = None
        self._connected = False

    def _receive_thread_worker(self):
        self._sock = UDPServer(self._config.port)
        if self._hooks.on_connect:
            self._hooks.on_connect(self.__str__() + ' UDP_listener')
        while self.alive:
            try:
                data, (host, _) = self._sock.recvfrom(self._srv_buffer)
            except OSError:
                if not self.alive:
                    break
                raise
            try:
                text = data.decode('utf-8')
            except UnicodeDecodeError:
                self.logger.warning(f'dropped packet from {host}, not valid UTF-8: {data!r}')
                continue
            # connected device sends updates every second for
            # about 10 minutes without further interaction
            if self._hooks.on_data:
                try:
                    self._hooks.on_data(host, text)
                except Exception as e:
                    self.logger.exception(f'error processing received data {text!r}: {e}')

        self._connected = False
        self._sock.close()
        if self._hooks.on_disconnect:
            self._hooks.on_disconnect(self.__str__() + ' UDP_listener')


class _TimeoutLock(object):
    """Lock with a context manager acquiring it with a timeout."""

    def __init__(self):
        self._lock = Lock()

    def acquire(self, blocking=True, timeout=-1) -> bool:
        return self._lock.acquire(blocking, timeout)

    @contextmanager
    def acquire_timeout(self, timeout) -> Generator[bool]:
        result = self._lock.acquire(timeout=timeout)
        try:
            yield result
        finally:
            if result:
                self._lock.release()

    def release(self):
        self._lock.release()

    def __enter__(self) -> bool:
        return self._lock.acquire()

    def __exit__(self, *exc_info):
        self._lock.release()


class SDPConnectionSerial(SDPConnection):
    """Connection for serial connectivity

    This class implements a serial connection using a single persistent connection
    to send data and receive immediate answers.

    The data_dict provided to send() need the data to send in data_dict['payload']
    and the required response read mode in data_dict['data']['response']:


    If callbacks are provided, they are utilized; data_received_callback will be
    called in addition to returning the result to send() calls.

    Callback syntax is:
        def connected_callback(by=None)
        def disconnected_callback(by=None)
        def data_received_callback(by, message)
    If callbacks are class members, they need the additional first parameter 'self'
    """

    #: send() reads the reply from the port and returns it
    REPLY_ON_SEND: ClassVar[bool] = True

    def _setup(self):
        # only import serial now we know we need it -> reduce requirements for non-serial setups
        try:
            self.serial = import_module('serial')
        except ImportError:
            self.logger.critical('SDP plugin wants to use serial connection, but pyserial module not installed.')
            return

        # a reply belongs to the request only if no other request is written before it is read
        self.use_send_lock = self.REPLY_ON_SEND

        # set class properties
        self._lock = _TimeoutLock()
        self.__lock_timeout = 2
        self._timeout_mult = 3
        self._lastbyte = b''
        self._lastbytetime = 0
        self._open_lock = RLock()
        self._read_buffer = b''
        self.__use_read_buffer = True
        self._listener_active = False

        # initialize connection
        self._connection = self.serial.Serial()
        self._connection.baudrate = self._config.baudrate
        self._connection.parity = self._config.parity
        self._connection.bytesize = self._config.bytesize
        self._connection.stopbits = self._config.stopbits
        self._connection.port = self._config.serialport
        self._connection.timeout = self._config.timeout

    def _open(self) -> bool:
        """Open the port, retrying ``connect_retries`` times; concurrent calls connect once."""
        self.logger.debug(f'{self.__class__.__name__} _open called with {self._config}')

        with self._open_lock:
            if self._is_connected:
                self.logger.debug(f'{self.__class__.__name__} _open called while connected, doing nothing')
                return True

            for _ in range(self._config.connect_retries + 1):
                with self._lock:
                    try:
                        self._connection.open()
                        self._is_connected = True
                        self.logger.info(f'connected to {self._config.serialport}')
                    except (self.serial.SerialException, ValueError) as e:
                        self.logger.error(f'error on connection to {self._config.serialport}. Error was: {e}')

                if self._is_connected:
                    self._lastbytetime = time()
                    self._setup_listener()
                    # only call on_connect callback after listener is set up
                    if self._hooks.on_connect:
                        self._hooks.on_connect(self)
                    return True

                self.logger.debug(f'sleeping {self._config.connect_cycle} seconds before next connection attempt')
                sleep(self._config.connect_cycle)

        self.logger.error(
            f'error on connection to {self._config.serialport}, max number of connection attempts reached'
        )
        return False

    def _close(self):
        self.logger.debug(f'{self.__class__.__name__} _close called')
        self._is_connected = False
        try:
            self._connection.close()
        except Exception as e:
            self.logger.debug(f'closing socket {self._config.serialport} raised error {e}')
        self.logger.info(f'connection to {self._config.serialport} closed')
        if self._hooks.on_disconnect:
            self._hooks.on_disconnect(self)

    def _send(self, data_dict: dict, **kwargs) -> Any:
        """
        send data. data_dict needs to contain the following information:

        data_dict['payload']: data to send
        data_dict['limit_response']: expected response type/length:
                                     - number of bytes to read as response
                                     - terminator to recognize end of reply
                                     - 0 to read till timeout

        On errors, exceptions are raised

        :param data_dict: data_dict to send (used value is data_dict['payload'])
        :type data_dict: dict
        :return: response as bytes() or None if no response is received or limit_response is None
        """
        self.logger.debug(f'{self.__class__.__name__} _send called with {data_dict}')

        data = data_dict['payload']
        if type(data) not in (bytes, bytearray, str):
            try:
                data = str(data)
            except Exception as e:
                raise ValueError(f'provided payload {data} could not be converted to string. Error was: {e}')
        if isinstance(data, str):
            data = data.encode('utf-8')

        if self._config.autoconnect:
            self._open()

        if not self._is_connected:
            raise self.serial.SerialException(f"trying to send {data}, but connection can't be opened.")

        try:
            sent_ok = self._send_bytes(data)
        except SDPConnectionError:
            self._is_connected = False
            raise

        if not sent_ok:
            self._is_connected = False
            raise self.serial.SerialException(f'data {data} could not be sent')

        if not self.REPLY_ON_SEND:
            return None

        rlen = data_dict.get('limit_response', None)
        if rlen is None:
            return None
        else:
            return self._received(self._read_bytes(rlen))

    def _received(self, data: bytes) -> bytes | str:
        """Received ``data`` as passed on: unchanged in binary mode, else decoded and stripped."""
        if self._config.binary:
            return data
        return str(data, 'utf-8', errors='replace').strip()

    def _send_bytes(self, packet: bytes | bytearray) -> int:
        """
        Send data to device.

        :param packet: Data to be sent
        :type packet: bytearray|bytes
        :return: Number of bytes written
        :raises SDPConnectionError: if not connected or write fails
        """
        if not self._is_connected:
            raise SDPConnectionError(f'cannot send, not connected to {self._config.serialport}')

        try:
            return self._connection.write(packet)
        except self.serial.SerialTimeoutException as e:
            raise SDPConnectionError(f'serial write timeout on {self._config.serialport}') from e
        except self.serial.SerialException as e:
            raise SDPConnectionError(f'serial write error on {self._config.serialport}: {e}') from e

    def _read_bytes(self, limit_response: int | bytes | bytearray | str, clear_buffer=False) -> bytes:
        """
        Try to read bytes from device, return read bytes
        if limit_response is int > 0, try to read at least <limit_response> bytes (len mode)
        if limit_response is bytes(), bytearray() or str, try to read till receiving <limit_response> (terminator mode)
        if limit_response is 0, read until timeout (use with care...) (use on your own risk mode ;) )

        :param limit_response: Number of bytes to read, b'<terminator> for terminated read, 0 for unrestricted read (timeout)
        :return: read bytes
        :rtype: bytes
        """
        # self.logger.debug(f'{self.__class__.__name__} _read_bytes called with limit {limit_response}')

        if not self._is_connected:
            return b''

        maxlen = 0
        term_bytes = None
        if isinstance(limit_response, int):
            maxlen = limit_response
        elif isinstance(limit_response, str):
            term_bytes = bytes(limit_response, 'utf-8')
        elif isinstance(limit_response, (bytes, bytearray)):
            term_bytes = bytes(limit_response)

        # take care of "overflow" from last read
        if clear_buffer:
            totalreadbytes = b''
        else:
            totalreadbytes = self._read_buffer
        self._read_buffer = b''

        # self.logger.debug('_read_bytes: start read')
        starttime = time()

        # prevent concurrent read attempts;
        with self._lock.acquire_timeout(self.__lock_timeout) as locked:
            if locked:
                # don't wait for input indefinitely, stop after timeout_mult * self._config.timeout seconds
                while time() <= starttime + self._timeout_mult * self._config.timeout:
                    readbyte = self._connection.read()
                    self._lastbyte = readbyte
                    # self.logger.debug(f'_read_bytes: read {readbyte}')
                    if readbyte != b'':
                        self._lastbytetime = time()
                    else:
                        # no more data right now; the stale check below runs if nothing was read
                        break
                    totalreadbytes += readbyte

                    # limit_response reached?
                    if maxlen and len(totalreadbytes) >= maxlen:
                        return totalreadbytes

                    if term_bytes and term_bytes in totalreadbytes:
                        if self.__use_read_buffer:
                            pos = totalreadbytes.find(term_bytes)
                            self._read_buffer += totalreadbytes[pos + len(term_bytes) :]
                            return totalreadbytes[: pos + len(term_bytes)]
                        else:
                            return totalreadbytes
            else:
                self.logger.error(
                    'read_bytes could not acquire serial lock within timeout — possible deadlock or hung connection'
                )
                raise SDPConnectionError(f'serial read lock timeout on {self._config.serialport}')

        # timeout reached, did we read anything?
        # Do NOT set _is_connected = False here. A read timeout means the device
        # did not respond in time — normal for P300 SYNC wait (device can take >0.5s).
        # Setting False would cause _send_bytes and subsequent _read_bytes to bail
        # immediately, preventing the protocol-level retry loop from recovering.
        # Real disconnects are detected when _send_bytes raises SerialException on write.

        # Long-period silence: sustained unresponsiveness means the device or
        # cable is truly dead. _lastbytetime is reset to now() on each open(), so
        # this triggers only after _STALE_CONNECTION_TIMEOUT seconds without any
        # byte from the device — not during a normal P300 SYNC wait.
        if not totalreadbytes and self._lastbytetime:
            elapsed = time() - self._lastbytetime
            if elapsed > _STALE_CONNECTION_TIMEOUT:
                self.logger.warning(
                    f'no data from {self._config.serialport} for {elapsed:.0f}s — closing stale connection'
                )
                self._close()

        # return what we got so far, might be b''
        return totalreadbytes

    def _read_available(self) -> bytes:
        """
        Read the bytes the device has sent, waiting at most the read timeout for the first one.

        :return: read bytes, b'' if none arrived within the timeout
        :raises SDPConnectionError: if the read lock can't be acquired
        :raises SerialException: if reading from the port fails
        """
        with self._lock.acquire_timeout(self.__lock_timeout) as locked:
            if not locked:
                raise SDPConnectionError(f'serial read lock timeout on {self._config.serialport}')
            data = self._connection.read(max(1, self._connection.in_waiting))
        if data:
            self._lastbytetime = time()
        return data

    def reset_input_buffer(self):
        if self._connection:
            self._connection.reset_input_buffer()

    def _setup_listener(self):
        """empty, for subclass use"""
        pass


class SDPConnectionSerialAsync(SDPConnectionSerial):
    """Connection for serial connectivity with async listener

    This class implements a serial connection for call-based sending and a
    threaded listener for async reading with callbacks.

    As this is derived from ``SDPConnectionSerial``, most of the documentation
    is identical.

    Received data is passed on as soon as it arrives; closing the connection
    cancels the listener's pending read instead of waiting for the timeout.

    ``send()`` never returns the reply, the reply is dispatched by the listener.
    A listener stopped by an error closes the connection.

    The ``data_received_callback`` needs to be set or you won't get data. Due
    to timing issues, read values are written into a queue and dispatched to
    SDP by a separate worker thread.

    Callback syntax is:
        def connected_callback(by=None)
        def disconnected_callback(by=None)
        def data_received_callback(by, message)
    If callbacks are class members, they need the additional first parameter 'self'
    """

    REPLY_ON_SEND: ClassVar[bool] = False

    def _setup(self):
        # set additional class members
        self.__receive_thread: Thread | None = None
        self.__queue_thread: Thread | None = None
        self._queue = SimpleQueue()

        super()._setup()

    def _setup_listener(self):
        if not self._is_connected:
            return

        self._listener_active = True
        self.__queue_thread = Thread(target=self.__queue_worker, name=self._name + '.SerialQueue')
        self.__queue_thread.daemon = True
        self.__queue_thread.start()

        self.__receive_thread = Thread(target=self.__receive_thread_worker, name=self._name + '.Serial')
        self.__receive_thread.daemon = True
        self.__receive_thread.start()

    def _close(self):
        if self.__receive_thread is not None:
            self.logger.debug(f'stopping receive thread {self.__receive_thread.name}')
        self._listener_active = False
        receiver = self.__receive_thread
        if receiver is not None and receiver is not current_thread():
            while receiver.is_alive():
                self._cancel_read()
                receiver.join(0.05)
        self.__receive_thread = None
        super()._close()

    def _cancel_read(self):
        """Make a read blocked in the listener thread return immediately."""
        try:
            self._connection.cancel_read()
        except Exception as e:
            self.logger.debug(f'cancelling read on {self._config.serialport} raised error {e}')

    def __receive_thread_worker(self):
        """thread worker to handle receiving"""
        __buffer = b''

        msg = None
        died = False
        self._is_receiving = True
        # try to find possible "hidden" errors
        try:
            while self._is_connected and self._listener_active:
                msg = self._read_available()

                if msg:
                    self.logger.debug(f'received raw data {msg}, buffer is {__buffer}')
                    # If we work in line mode (with a terminator) slice buffer into single chunks based on terminator
                    if self._config.terminator:
                        __buffer += msg
                        while self._listener_active:
                            # terminator = int means fixed size chunks
                            if isinstance(self._config.terminator, int):
                                i = self._config.terminator
                                if i > len(__buffer):
                                    break
                            # terminator is str or bytes means search for it
                            else:
                                i = __buffer.find(self._config.terminator)
                                if i == -1:
                                    break
                                i += len(self._config.terminator)
                            line = __buffer[:i]
                            __buffer = __buffer[i:]
                            self._queue.put(self._received(line))
                            # possibly deactivate in production?
                            self.logger.debug(f'put {line} in queue, queue size is {self._queue.qsize()}')

                    else:
                        # forward what we received
                        self._queue.put(self._received(msg))
                        # possibly deactivate in production?
                        self.logger.debug(f'put {msg} in queue, queue size is {self._queue.qsize()}')

                if not self._listener_active:
                    # socket shut down by self.close, no error
                    self.logger.debug('serial connection shut down by call to close method')

        except Exception as e:
            if not self._listener_active:
                self.logger.debug(f'serial receive thread {current_thread().name} shutting down')
            else:
                died = True
                self.logger.error(
                    f'serial receive thread {current_thread().name} died with unexpected error: {e}, closing connection'
                )

        finally:
            # clean up queue worker
            self._listener_active = False

            # make queue get() wait unblock by giving something to consume
            self._queue.put(None)

            # close thread
            try:
                self.__queue_thread.join()  # type: ignore (try/except)
            except Exception:
                pass

            # delete thread as reuse is not possible (just to be sure)
            self.__queue_thread = None

            if died:
                self._close()

    def __queue_worker(self):
        """thread worker to get items from queue and pass them on to sdp"""
        while self._listener_active:
            item = self._queue.get()
            # we could check for the callback outside the while loop, but the
            # remote chance of the callback being set up "in operation" should
            # not be dismissed... shame to that implementer, though!
            # check also for listener_active as this is the "shutdown flag" ->
            # don't send anything back if flag is unset
            if self._hooks.on_data and self._listener_active:
                try:
                    self._hooks.on_data(self, item)
                except Exception as e:
                    self.logger.exception(f'error processing received data {item!r}: {e}')


#: transport classes by connection type
CONNECTION_CLASSES: dict[str, type[SDPConnection]] = {
    CONN_NULL: SDPConnection,
    CONN_NET_TCP_REQ: SDPConnectionNetTcpRequest,
    CONN_NET_TCP_CLI: SDPConnectionNetTcpClient,
    CONN_NET_UDP_SRV: SDPConnectionNetUdpRequest,
    CONN_SER_DIR: SDPConnectionSerial,
    CONN_SER_ASYNC: SDPConnectionSerialAsync,
}
