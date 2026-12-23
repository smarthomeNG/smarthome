#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
#  Copyright 2020-      Martin Sinn                         m.sinn@gmx.de
#########################################################################
#  This file is part of SmartHomeNG.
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
#  along with SmartHomeNG.  If not, see <http://www.gnu.org/licenses/>.
#########################################################################


import asyncio
import ssl
import threading
import websockets

import time
from collections.abc import Iterable

import os
import socket
import logging
from typing import Any

from websockets.exceptions import ConnectionClosed
from websockets.frames import CloseCode

from lib.model.module import Module

from lib.shtime import Shtime
from lib.trustednames import NamePolicy, TrustedNames
from lib.utils import Utils


class Websocket(Module):
    version = '2.1.0'
    longname = 'Websocket module for SmartHomeNG'
    port = 0

    def __init__(self, sh, testparam=''):
        """
        Initialization Routine for the module
        """
        # TO DO: Shortname anders setzen (oder warten bis der Plugin Loader es beim Laden setzt
        self._shortname = self.__class__.__name__
        self._shortname = self._shortname.lower()

        self.logger = logging.getLogger(__name__)
        self._sh = sh
        self.etc_dir = sh._etc_dir
        # self.shtime = Shtime.get_instance()

        self.logger.debug(f"Module '{self._shortname}': Initializing")

        # get the parameters for the module (as defined in metadata module.yaml):
        self.logger.debug(f"Module '{self._shortname}': Parameters = '{dict(self._parameters)}'")
        self.ip = self.get_parameter_value('ip')
        # if self.ip == '0.0.0.0':
        #    self.ip = Utils.get_local_ipv4_address()
        self.port = self.get_parameter_value('port')
        self.tls_port = self.get_parameter_value('tls_port')
        self.use_tls = self.get_parameter_value('use_tls')
        self.tls_cert = self.get_parameter_value('tls_cert')
        self.tls_key = self.get_parameter_value('tls_key')

        self.ssl_context = None
        if self.use_tls:
            self.ssl_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            pem_file = os.path.join(self.etc_dir, self.tls_cert)
            key_file = os.path.join(self.etc_dir, self.tls_key)
            try:
                self.ssl_context.load_cert_chain(pem_file, key_file)
            except Exception as e:
                self.logger.error(
                    f'Secure websocket port not opened because the following error ocured while initilizing tls: {e}'
                )
                self.ssl_context = None
                self.use_tls = False

        if self.use_tls and self.port == self.tls_port:
            self.logger.error('Secure websocket port not opened because it cannnot be the same port as the ws:// port:')
            self.ssl_context = None
            self.use_tls = False

        if self.ip == '0.0.0.0':
            self.logger.info('Listening on IP .: all local IPs')
        else:
            self.logger.info(f'Listening on IP .: {self.ip}')
        self.logger.info(f'port / tls_port .: {self.port} / {self.tls_port}')
        self.logger.info(f'use_tls .........: {self.use_tls}')
        self.logger.info(f'certificate .....: key: ../etc/{self.tls_cert} / ../etc/{self.tls_key}')

        self.loop = None  # Var to hold the event loop for asyncio
        self._servers = []  # websockets servers started on the loop
        self._trusted_names = TrustedNames(self.logger, policy=lambda: NamePolicy.of(sh))

        self.initialize_payload_protocols()
        return

    def start(self):
        """
        If the module needs to startup threads or uses python modules that create threads,
        put thread creation code or the module startup code here.

        Otherwise don't enter code here
        """
        self.logger.dbghigh(self.translate("Methode '{method}' aufgerufen", {'method': 'start()'}))

        _name = 'modules.' + self.get_fullname() + '.websocket_server'
        try:
            self._server_thread = threading.Thread(target=self._ws_server_thread, name=_name)
            self._server_thread.start()
            self.logger.dbghigh('Starting websocket server(s)...')
        except Exception as e:
            self.conn = None
            self.logger.error(f'Websocket Server: Cannot start server - Error: {e}')
        return

    def stop(self):
        """
        If the module has started threads or uses python modules that created threads,
        put cleanup code here.

        Otherwise don't enter code here
        """
        self.logger.dbghigh(self.translate("Methode '{method}' aufgerufen", {'method': 'stop()'}))

        self.logger.info('Shutting down websocket server(s)...')
        self.loop.call_soon_threadsafe(self.loop.stop)

        try:
            # join() blocks until the server thread has closed the servers and drained the loop
            self._server_thread.join(timeout=10)
            if self._server_thread.is_alive():
                self.logger.warning(
                    f'Websocket Server(s): did not stop within 10s - tasks still alive: {self._alive_task_names()}'
                )
            else:
                self.logger.info('Websocket Server(s): Stopped')
        except Exception as err:
            self.logger.info(f'Stopping websocket error: {err}')
        return

    def initialize_payload_protocols(self):
        """
        Initialize the supported payload protocols

        :return:
        """
        self.protocols = {}

        # parameters and class instance for sync_example protocol
        from . import sync_example

        self.initialize_payload_protocol(sync_example.Protocol)

        # parameters and class instance for smartVISU protocol
        from . import smartvisu

        self.initialize_payload_protocol(smartvisu.Protocol)

        return

    def initialize_payload_protocol(self, Protocol):

        # hand the websocket module instance (self) to protocol object
        id = Protocol.protocol_id
        prot = Protocol(self, self.logger.name + '.' + id)
        self.protocols[prot.protocol_path] = {}
        self.protocols[prot.protocol_path]['id'] = id
        self.protocols[prot.protocol_path]['name'] = prot.protocol_name
        self.protocols[prot.protocol_path]['protocol'] = prot
        self.logger.info(
            f"Payload protocol '{prot.protocol_name}' initialized ({'enabled' if prot.protocol_enabled else 'disabled'})"
        )
        return

    def get_payload_protocol_by_id(self, id):

        result = None
        for path in self.protocols:
            if self.protocols[path]['id'] == id:
                result = self.protocols[path]['protocol']
                break
        return result

    def get_port(self):
        """
        Returns the port used for the ws:// protocol

        :return: port number
        """

        return self.port

    def get_tls_port(self):
        """
        Returns the port used for the secure wss:// protocol

        :return: port number
        """

        return self.tls_port

    def get_use_tls(self):
        """
        Returns True, if secure websocket protocol (wss://) is enabled

        :return: True, if secure websocket protocol is enabled
        """

        return self.use_tls

    # ===============================================================================
    # Module specific code
    #

    def _ws_server_thread(self):
        """
        Thread that runs the websocket server

        The websocket server itself is using asyncio
        """
        self.loop = asyncio.new_event_loop()
        self.loop.set_exception_handler(self._handle_loop_exception)
        self.loop.create_task(self.ws_server(self.ip, self.port), name='ws_server')
        # self.loop.ensure_future(self.ws_server(self.ip, self.port))
        if self.ssl_context is not None:
            self.loop.create_task(self.ws_server(self.ip, self.tls_port, self.ssl_context), name='wss_server')

            # self.loop.ensure_future(self.ws_server(self.ip, self.tls_port, self.ssl_context))

        # start tasks, that are global for a payload protocol
        for path in self.protocols:
            self.protocols[path]['protocol'].start_global_tasks(self.loop)

        try:
            self.loop.run_forever()
        finally:
            try:
                self.loop.run_until_complete(self._shutdown_loop())
            except Exception as e:
                self.logger.warning(f'_ws_server_thread: finally - Exception on shutting down the loop: {e}')
            try:
                self.loop.close()
            except Exception as e:
                self.logger.warning(f'_ws_server_thread: finally - Exception on loop.close(): {e}')

    def _handle_loop_exception(self, loop: asyncio.AbstractEventLoop, context: dict[str, Any]) -> None:
        """
        Exception handler of the module's event loop

        Python 3.14.0 to 3.14.8 and 3.15.0 report the exception of a future whose `asyncio.shield()` was
        cancelled as an error, even if it is handled (python/cpython#156321). The websockets
        library runs into this on every keepalive ping timeout. Those reports are logged at
        debug level, everything else is passed on to asyncio's default handler.

        :param loop: event loop that reports the exception
        :param context: details of the exception, see `asyncio.loop.call_exception_handler()`
        """
        exc = context.get('exception')
        if isinstance(exc, ConnectionClosed) and context.get('message', '').endswith('exception in shielded future'):
            self.logger.debug(f'Websocket connection closed while waiting for a pong: {exc}')
            return
        loop.default_exception_handler(context)

    SERVER_CLOSE_TIMEOUT = 5  # seconds the servers get to close their connections gracefully
    DRAIN_ROUNDS = 5

    def _alive_task_names(self):
        """
        Names of the unfinished tasks on the module's event loop (for diagnostics, callable from any thread)

        :return: list of task names
        """
        try:
            return [t.get_name() for t in asyncio.all_tasks(loop=self.loop) if not t.done()]
        except RuntimeError:
            return []

    async def _shutdown_loop(self):
        """
        Wind down the event loop once it has stopped running

        Closes the listening sockets first, so that no connection is accepted while tasks are
        being cancelled. Then cancels remaining tasks until none is left and shuts down the
        async generators.
        """
        await self._close_servers()
        await self._cancel_tasks()
        await self.loop.shutdown_asyncgens()

    async def _close_servers(self):
        """Stop listening and close all open connections of the websocket servers, bounded by SERVER_CLOSE_TIMEOUT"""
        for server in self._servers:
            server.close()
        try:
            await asyncio.wait_for(
                asyncio.gather(*(server.wait_closed() for server in self._servers)), self.SERVER_CLOSE_TIMEOUT
            )
        except asyncio.TimeoutError:
            self.logger.warning(f'Websocket Server(s): connections not closed within {self.SERVER_CLOSE_TIMEOUT}s')

    async def _cancel_tasks(self):
        """Cancel all tasks except the calling one and wait for them, repeating for tasks spawned meanwhile"""
        current = asyncio.current_task()
        for _ in range(self.DRAIN_ROUNDS):
            pending = [t for t in asyncio.all_tasks() if t is not current and not t.done()]
            if not pending:
                return
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
        self.logger.warning(f'Websocket Server(s): tasks still alive after cancelling: {self._alive_task_names()}')

    USERS = set()

    async def ws_server(self, ip, port, ssl_context=None):
        while self._sh.shng_status['code'] != 20:
            await asyncio.sleep(1)

        if ssl_context:
            self.logger.info('Secure websocket server started')
            try:
                self._servers.append(await websockets.serve(self.handle_new_connection, ip, port, ssl=ssl_context))
            except OSError as e:
                self.logger.error(f'Cannot start secure websocket server - error: {e}')
        else:
            self.logger.info('Websocket server started')
            try:
                self._servers.append(await websockets.serve(self.handle_new_connection, ip, port))
            except OSError as e:
                self.logger.error(f'Cannot start websocket server - error: {e}')

        return

    """
    ===============================================================================
    =
    =  The following method(s) implement the handling of new connections (users)
    =  and the disconnections after the websocket connection terminates
    =
    """

    async def handle_new_connection(self, websocket, path):
        """
        Wait for incoming connection and handle the request
        """
        #        if path == '/sync' and not sync_enabled:
        #            return

        if not self._admits(websocket):
            await websocket.close(CloseCode.POLICY_VIOLATION, 'unknown origin, see allowed_names in smarthome.yaml')
            return
        await self.register(websocket)
        try:
            # Determine payload protocol and start it if found and enabled
            payload = self.protocols.get(path, None)
            if payload is None:
                self.logger.warning(
                    f"Unsupported websocket path '{path}' used by {self.client_address(websocket)}. Cannot determine payload protocol - terminating connection"
                )
            else:
                if payload['protocol'].protocol_enabled:
                    self.logger.info(f"Starting '{payload['name']}' payload protocol")
                    await payload['protocol'].handle_protocol(websocket)
                else:
                    self.logger.notice(f"Payload protocol '{payload['name']}' is disabled - terminating connection")

        except Exception as e:
            # connection has been ended or not established in payload protocol
            self.logger.info(f'handle_new_connection: Connection to {e} has been terminated in payload protocol')
        finally:
            await self.unregister(websocket)
        return

    def add_trusted_names(self, names: Iterable[str]) -> None:
        """
        Accept connections from websites with these names, in addition to ``allowed_names`` in etc/smarthome.yaml

        :param names: names, optionally with port, or URLs; entries without a name are left out
        """
        self._trusted_names.add_names(names)

    def _admits(self, websocket) -> bool:
        """
        Decide whether to serve a connection, and log it if a foreign website may have opened it

        :param websocket: the new connection
        :return: False if the connection has to be closed
        """
        headers = websocket.request_headers
        host = next(iter(headers.get_all('Host')), None)
        access = f'Websocket connection from {self.client_address(websocket)}'
        return all(self._trusted_names.admits_origin(origin, host, access) for origin in headers.get_all('Origin'))

    async def register(self, websocket):
        """
        Register a new incoming connection
        """
        self.USERS.add(websocket)
        await self.log_connection_event('added', websocket)
        return

    async def unregister(self, websocket):
        """
        Unregister an incoming connection
        """
        payload = self.protocols.get(websocket.path, None)
        if payload is not None:
            await payload['protocol'].cleanup_connection(websocket)

        self.USERS.remove(websocket)
        await self.log_connection_event('removed', websocket)
        return

    async def log_connection_event(self, action, websocket):
        """
        Log info about connection/disconnection of users
        """
        if not websocket.remote_address:
            self.logger.info(
                f'USER {action}: {"with SSL connection"} - local port: {self.local_port(websocket)} - path: {websocket.path}'
            )
        else:
            self.logger.info(
                f'USER {action}: {self.client_address(websocket)} - local port: {self.local_port(websocket)} - path: {websocket.path}'
            )

        self.logger.dbghigh(f'Connected USERS: {len(self.USERS)}')
        for u in self.USERS:
            self.logger.dbghigh(
                f'- user: {self.client_address(u)}    path: {u.path}    secure: {self.is_secure(u)}    port: {self.local_port(u)}'
            )
        return

    def client_address(self, websocket):
        if websocket.remote_address is None:
            return 'unknown (wss)'
        return websocket.remote_address[0] + ':' + str(websocket.remote_address[1])

    @staticmethod
    def local_port(websocket) -> int | None:
        """Server port of a connection; None while the TCP connection isn't established."""
        address = websocket.local_address
        return None if address is None else address[1]

    @staticmethod
    def is_secure(websocket) -> bool:
        """True if the connection runs over TLS (wss://)."""
        transport = getattr(websocket, 'transport', None)
        return transport is not None and transport.get_extra_info('sslcontext') is not None

    def get_payload_users(self, protocol_path):
        # get USERS, that use this protocol
        payload_USERS = set()
        for user in self.USERS:
            if user.path == protocol_path:
                payload_USERS.add(user)
        return payload_USERS
