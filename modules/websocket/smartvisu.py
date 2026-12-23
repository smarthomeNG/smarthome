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

from functools import partial

import asyncio
import janus
import threading
import decimal

import socket
import logging
from datetime import date, datetime

import json
import collections

from lib.item import Items
from lib.logic import Logics

from lib.shtime import Shtime

"""
===============================================================================
=
=  The following method(s) implement the webmethods protocol for smartVISU
=
=  The protocol implements the version 4 of the protocol as it has been
=  implemented by the visu_websocket plugin
=
"""

ALL_LOGS = '*'  # entry in visu_logs that allows every log


class Protocol:
    version = '1.0.5'

    protocol_id = 'sv'
    protocol_name = 'smartvisu'
    protocol_path = '/'
    protocol_enabled = False
    # protocol_over_reverseproxy = False

    def __init__(self, ws_server, logger_name):

        self.logger = logging.getLogger(logger_name)

        # Get API handles
        self.shtime = Shtime.get_instance()
        self.items = Items.get_instance()
        self.logics = Logics.get_instance()

        self._sh = ws_server._sh

        self.client_address = ws_server.client_address
        self.is_secure = ws_server.is_secure
        self.visu_logs = frozenset(ws_server.get_parameter_value('visu_logs') or ())
        # self.get_users = partial(ws_server.get_payload_users, self.protocol_path)

        return

    def start_global_tasks(self, loop):

        self.loop = loop
        # self.client_address = ws_server.client_address

        self.loop.create_task(self.update_visu(), name='update_visu')
        self.loop.create_task(self.update_all_series(), name='update_all_series')

        self.logger.dbghigh('start_global_tasks: create_task(s) for update_visu() and update_all_series()')
        return

    async def handle_protocol(self, websocket):

        await self.smartVISU_protocol_v4(websocket)
        return

    async def cleanup_connection(self, websocket):

        client_addr = self.client_address(websocket)
        self.sv_cancel_all_abos(client_addr)
        return

    # --------------

    sv_acl = 'deny'
    sv_querydef = False
    sv_ser_upd_cycle = 0

    sv_monitor_items = {}
    sv_monitor_logs = {}
    visu_logs: frozenset[str] = frozenset({ALL_LOGS})  # names of the logs a client may read
    sv_clients = {}
    sv_update_series = {}
    clients = []
    proto = 4.1
    _lookups = set()  # running hostname lookups; referenced so the tasks are not garbage collected
    _series_lock = threading.Lock()

    janus_queue = None  # var that holds the queue betweed threaded and async

    SEND_WAIT: float = 0.1  # seconds to wait for a client to take a message before serving the next client
    MAX_PENDING_SENDS: int = 1000  # messages waiting for a stalled client before its connection is closed

    async def get_shng_class_instances(self):
        """
        Ensure that the instance vars for items and logics are initialized
        """
        while self.items is None:
            self.items = Items.get_instance()
            if self.items is None:
                await asyncio.sleep(1)
        while self.logics is None:
            self.logics = Logics.get_instance()
            if self.logics is None:
                await asyncio.sleep(1)
        return

    def json_serial(self, obj):
        """JSON serializer for objects not serializable by default json code"""

        if isinstance(obj, decimal.Decimal):
            return float(obj)
        if isinstance(obj, (datetime, date)):
            return obj.isoformat()

        raise TypeError('Type %s not serializable' % type(obj))

    # ---------------------------------

    def item_acl(self, item) -> str:
        """
        Access level of an item for a visu

        ``visu_acl`` takes precedence over ``acl``; items with neither follow the default acl.

        :param item: item to check
        :return: ``'rw'``, ``'ro'``, ``'deny'`` or another configured value, in lower case
        """
        return str(item.conf.get('visu_acl') or item.conf.get('acl') or self.sv_acl).lower()

    def is_readable(self, item) -> bool:
        """
        Whether a visu may receive data of an item

        :param item: item to check
        :return: False for items with access level ``deny``
        """
        return self.item_acl(item) != 'deny'

    # ---------------------------------

    def set_smartvisu_support(
        self,
        protocol_enabled=False,
        default_acl='ro',
        query_definitions=False,
        series_updatecycle=0,
        protocol_over_reverseproxy=False,
    ):
        """
        Set state of smartvisu support

        :param protocol_enabled:    enable or disable the payload protocol for smartVISU
        :param query_definitions:   enable or disable the query of item definitions over websocket protocol
        :param series_updatecycle:  update cycle for smartVISU series requests (if 0, timing from database plugin is used)
        """
        self.sv_acl = default_acl
        self.sv_querydef = query_definitions
        self.sv_ser_upd_cycle = int(series_updatecycle)
        self.protocol_enabled = protocol_enabled
        # self.protocol_over_reverseproxy = protocol_over_reverseproxy
        if self.protocol_enabled:
            self.logger.info(f"Payload protocol '{self.protocol_name}' enabled")
            self.logger.info(
                f'smartvisu support: default_acl={default_acl}, query_definitions={query_definitions}, series_updatecycle={series_updatecycle}'
            )
        # self.sv_config = {'enabled': self.sv_protocol_enabled, 'acl': self.sv_acl, 'query_def': self.sv_querydef, 'upd_cycle': self.sv_ser_upd_cycle}
        # self.logger.warning(f"sv_config {self.sv_config}")

        # self.stop()
        # self.start()
        return

    # ---------------------------------

    async def smartVISU_protocol_v4(self, websocket):

        # items = []

        self.logs = self._sh.logs.return_logs()

        # Prevent the event listener for event types "log" from being added multiple times:
        known_log_listeners = self._sh.return_event_listeners(event='log')
        if self.update_visulog not in known_log_listeners:
            self._sh.add_event_listener(['log'], self.update_visulog)
        else:
            self.logger.debug('self.update_visulog function already subscribed as event listener')

        client_addr = self.client_address(websocket)
        client_ip = websocket.remote_address[0]
        self.sv_clients[client_addr] = {}
        self.sv_clients[client_addr]['websocket'] = websocket
        lookup = asyncio.create_task(self._resolve_hostname(self.sv_clients[client_addr], client_ip))
        self._lookups.add(lookup)
        lookup.add_done_callback(self._lookups.discard)
        self.sv_clients[client_addr]['sw'] = ''
        self.logger.info(f'Client {self.build_log_info(client_addr)} started')
        self.sv_clients[client_addr]['sw'] = "'some_visu'"
        # client_addr = websocket.remote_address[0] + ':' + str(websocket.remote_address[1])
        await self.get_shng_class_instances()

        # if not self.janus_queue:
        #    self.janus_queue = janus.Queue()

        protocol = 'wss' if self.is_secure(websocket) else 'ws '
        try:
            async for message in websocket:
                data = json.loads(message)
                command = data.get('cmd', '')
                self.logger.dbgmed(f"{self.build_log_info(client_addr)} sent '{data}'")
                answer = {'error': 'unhandled command'}
                # keep in sync with the reassignment at the end of the try block below --
                # this default must always be valid, since a handler raising before reaching
                # that reassignment must not leave reply undefined (the fallback send and the
                # except block below both reference reply)
                reply = json.dumps(answer, default=self.json_serial)

                try:
                    if command == 'item':
                        path = data['id']
                        value = data['val']
                        item = self.items.return_item(path)
                        if item is not None:
                            if self.item_acl(item) == 'rw':
                                item(value, self.sv_clients[client_addr]['sw'], client_ip)
                            else:
                                self.logger.warning(
                                    f'Client {self.build_log_info(client_addr)} want to update non-writable item: {path}'
                                )
                        else:
                            self.logger.warning(
                                f'Client {self.build_log_info(client_addr)} want to update invalid item: {path}'
                            )
                        answer = {}

                    elif command == 'monitor':
                        answer = {}
                        if data['items'] != [None]:
                            answer = await self.prepare_monitor(data, client_addr)
                        else:
                            self.sv_monitor_items[client_addr] = []  # stop monitoring of items

                    elif command == 'logic':
                        answer = {}
                        await self.request_logic(data, client_addr)

                    elif command == 'series':
                        path = data['item']
                        item = self.items.return_item(path)
                        if item is not None:
                            self.logger.dbghigh(f"command == 'series': {data=} ")
                            answer = await self.prepare_series(data, client_addr)
                            if answer == {}:
                                self.logger.warning(
                                    f"command 'series' -> No reply from prepare_series() (for request {data})"
                                )
                        else:
                            self.logger.warning(
                                f'Client {self.build_log_info(client_addr)} requested a series for an unknown item: {path}'
                            )

                    elif command == 'series_cancel':
                        answer = await self.cancel_series(data, client_addr)

                    elif command == 'log':
                        answer = {}
                        name = data['name']
                        num = 10
                        if 'max' in data:
                            num = int(data['max'])
                        if not self.may_read_log(name):
                            self.logger.warning(
                                f'Client {self.build_log_info(client_addr)} requested log {name!r}, which is not in visu_logs in etc/module.yaml'
                            )
                        elif name in self.logs:
                            answer = {'cmd': 'log', 'name': name, 'log': self.logs[name].export(num), 'init': 'y'}
                            if client_addr not in self.sv_monitor_logs:
                                self.sv_monitor_logs[client_addr] = []
                            if name not in self.sv_monitor_logs[client_addr]:
                                self.sv_monitor_logs[client_addr].append(name)
                        else:
                            self.logger.warning(
                                f'Client {self.build_log_info(client_addr)} requested invalid log: {name}'
                            )

                    elif command == 'log_cancel':
                        answer = await self.cancel_log(data, client_addr)

                    elif command == 'ping':
                        answer = {'cmd': 'pong'}

                    elif command == 'proto':  # protocol version
                        proto = data['ver']
                        if int(proto) > int(self.proto):
                            self.logger.warning(
                                f'WebSocket: protocol mismatch. SmartHomeNG protocol version={self.proto}, visu protocol version={proto}'
                            )
                        elif int(proto) < int(self.proto):
                            self.logger.warning(
                                f'WebSocket: protocol mismatch. Update your client: {self.build_log_info(client_addr)}'
                            )
                        self.sv_clients[client_addr]['proto'] = data.get('ver', '')
                        answer = {
                            'cmd': 'proto',
                            'ver': self.proto,
                            'server': 'module.websocket',
                            'time': self.shtime.now().strftime('%Y-%m-%dT%H:%M:%S.%f'),
                        }

                    elif command == 'identity':  # identify client
                        self.sv_clients[client_addr]['sw'] = data.get('sw', '')
                        self.sv_clients[client_addr]['ver'] = data.get('ver', '')
                        if data.get('hostname', '') != '':
                            self.sv_clients[client_addr]['hostname'] = data.get('hostname', '')
                        self.sv_clients[client_addr]['browser'] = data.get('browser', '')
                        self.sv_clients[client_addr]['bver'] = data.get('bver', '')

                        self.sv_clients[client_addr]['os_name'] = data.get('os_name', '')
                        self.sv_clients[client_addr]['os_vers'] = data.get('os_vers', '')
                        self.sv_clients[client_addr]['os_vname'] = data.get('os_vname', '')
                        self.sv_clients[client_addr]['pl_type'] = data.get('pl_type', '')
                        self.sv_clients[client_addr]['pl_vendor'] = data.get('pl_vendor', '')
                        self.logger.info(
                            f'Client {self.build_client_info(client_addr)} identified as {self.build_sw_info(client_addr)}'
                        )
                        answer = {}

                    elif command == 'list_items':
                        answer = {}
                        if self.sv_querydef:
                            path = data.get('path', '')
                            answer = await self.request_list_items(path, client_addr)
                        self.logger.warning(
                            f"{protocol} <CMD  not yet tested: '{data}'   -   from {self.build_log_info(client_addr)}"
                        )

                    elif command == 'list_logics':
                        answer = {}
                        if self.sv_querydef:
                            enabled = data.get('enabled', 0)
                            answer = await self.request_list_logics((enabled == 1), client_addr)
                        self.logger.warning(
                            f"{protocol} <CMD  not yet tested: '{data}'   -   from {self.build_log_info(client_addr)}"
                        )

                    else:
                        self.logger.error(f"unsupported event: '{data}'")
                    reply = json.dumps(answer, default=self.json_serial)
                except Exception as e:
                    self.logger.exception(f'visu_protocol Exception {e}')

                if answer != {}:
                    # if an answer should be send, it is done here
                    try:
                        await websocket.send(reply)
                        self.logger.dbgmed(
                            f"visu >REPLY: '{answer}'   -   to {self.build_log_info(websocket.remote_address)}"
                        )
                    # except (asyncio.IncompleteReadError, asyncio.connection_closed) as e:
                    except Exception as e:
                        self.logger.warning(
                            f"Exception in 'await websocket.send(reply)': {e} - reply = {reply} to {self.build_log_info(websocket.remote_address)}"
                        )

        except Exception as e:
            logmsg = f'smartVISU_protocol_v4 error: Client {self.build_log_info(client_addr)} - {e}'
            # Benign client-side/network disconnects (peer slept or lost network, no clean close
            # frame, abnormal closure, keepalive ping timeout): not a shng front-/backend deficiency
            # and not user-actionable, so logged at debug only - enable debug logging to see them
            # when chasing connection problems. Everything else is a real error.
            if str(e).startswith(
                ('no close frame received or sent', 'received 1005', 'code = 1005', 'code = 1006')
            ) or str(e).endswith('keepalive ping timeout; no close frame received'):
                self.logger.debug(logmsg)
            else:
                self.logger.error(logmsg)

        self.sv_cancel_all_abos(client_addr)

        self.logger.info(f'Client {self.build_log_info(client_addr)} stopped')
        return  # smartVISU_protocol_v4

    async def _resolve_hostname(self, client, client_ip):
        """
        Look up the hostname of a client without blocking the event loop

        :param client: entry of the client in sv_clients
        :param client_ip: ip address of the client
        """
        try:
            host = await asyncio.get_running_loop().run_in_executor(None, socket.gethostbyaddr, client_ip)
        except OSError:
            return
        if not client.get('hostname'):
            client['hostname'] = host[0]

    def _websocket_of(self, client_addr):
        """
        Connection of a client

        :param client_addr: address of the client (visu)
        :return: websocket, or None if the client is not connected anymore
        """
        return self.sv_clients.get(client_addr, {}).get('websocket')

    async def _send(self, client_addr: str, message: str) -> None:
        """
        Send a message to a client without letting a stalled client delay the others

        Messages of one client are sent in the order of the calls. If the client does not take the message within
        SEND_WAIT, it is sent in the background, as are all further ones until the client has caught up.
        A client with MAX_PENDING_SENDS waiting messages is disconnected; it gets the current values on reconnecting.

        :param client_addr: address of a connected client (visu)
        :param message: message to send
        :raises Exception: error of the connection, if sending fails within SEND_WAIT
        """
        client = self.sv_clients[client_addr]
        pending = client.setdefault('pending_sends', set())
        if client.get('closing'):
            return
        if len(pending) >= self.MAX_PENDING_SENDS:
            client['closing'] = True
            self.logger.warning(
                f'Client {self.build_log_info(client_addr)} does not take messages, closing the connection'
            )
            self._start_send(client_addr, pending, client['websocket'].close(1013, 'too many waiting messages'))
            return

        stalled = bool(pending)
        lock = client.setdefault('send_lock', asyncio.Lock())
        task = self._start_send(client_addr, pending, self._send_in_order(lock, client['websocket'], message))
        if stalled:
            return
        await asyncio.wait({task}, timeout=self.SEND_WAIT)
        if task.done():
            task.result()

    @staticmethod
    async def _send_in_order(lock: asyncio.Lock, websocket, message: str) -> None:
        """Send a message after those already waiting for the lock"""
        async with lock:
            await websocket.send(message)

    def _start_send(self, client_addr: str, pending: set, coroutine) -> asyncio.Task:
        """
        Run a coroutine using the connection of a client as task; an error is logged at debug level

        :param client_addr: address of the client (visu)
        :param pending: set that holds the task until it is done
        :param coroutine: coroutine to run
        :return: the task
        """

        def done(task):
            pending.discard(task)
            if not task.cancelled() and task.exception():
                self.logger.debug(f'Sending to client {self.build_log_info(client_addr)} failed: {task.exception()}')

        task = asyncio.create_task(coroutine)
        pending.add(task)
        task.add_done_callback(done)
        return task

    def sv_cancel_all_abos(self, client_addr):
        """
        Remove all abos for a smartVISU client session

        :param client_addr:
        :return:
        """
        self.logger.debug(f'sv_cancel_all_abos - Client-Addr {client_addr} : ')
        self.logger.debug(f'- sv_Series-Dict : {self.sv_update_series}')
        self.logger.debug(f'- sv_clients-Dict : {self.sv_clients}')
        self.logger.debug(f'- sv_monitor_logs-Dict : {self.sv_monitor_logs}')
        self.logger.debug(f'- sv_monitor_items-Dict : {self.sv_monitor_items}')

        # Remove client from series updates
        if client_addr in self.sv_update_series:
            del self.sv_update_series[client_addr]
            self.logger.info(f'sv_cancel_all_abos: Series updates for {client_addr} were stoped')

        # Remove client from log updates
        if client_addr in self.sv_monitor_logs:
            del self.sv_monitor_logs[client_addr]
            self.logger.info(f'sv_cancel_all_abos: Log updates for {client_addr} were stoped')

        # Remove client from item monitoring dict
        if client_addr in self.sv_monitor_items:
            del self.sv_monitor_items[client_addr]
            self.logger.info(f'sv_cancel_all_abos: Item monitoring for {client_addr} was removed')

        # Remove client dict of active clients
        if client_addr in self.sv_clients:
            del self.sv_clients[client_addr]
            self.logger.info(f'sv_cancel_all_abos: Client {client_addr} was removed')

        return

    async def prepare_monitor(self, data, client_addr):
        """
        Prepare the return of item monitoring data

        :param data: data of the visu's request
        :param client_addr: address of the client (visu)

        :return: answer to the visu
        """
        answer = {}
        items = []
        newmonitor_items = []
        for path in list(data['items']):
            path_parts = [] if path is None else path.split('.property.')

            # first identify item
            item = self.items.return_item(path_parts[0])
            if item is None:
                self.logger.error(
                    f"prepare_monitor: No item '{path}' found (requested by client {self.build_log_info(client_addr)}"
                )
                continue

            if not self.is_readable(item):
                self.logger.debug(f'Client {self.build_log_info(client_addr)} is denied to monitor item {path}')
                continue

            newmonitor_items.append(path)

            if len(path_parts) == 1:
                self.logger.debug(
                    f'Client {self.build_log_info(client_addr)} requested to monitor item {path_parts[0]}'
                )
                items.append([path, item()])
                if self.update_visuitem not in item.get_method_triggers():
                    item.add_method_trigger(self.update_visuitem)
            elif len(path_parts) == 2:
                self.logger.debug(
                    f'Client {self.build_log_info(client_addr)} requested to monitor item {path_parts[0]} with property {path_parts[1]}'
                )
                try:
                    prop = self.items.return_item(path_parts[0]).property
                    prop_attr = getattr(prop, path_parts[1])
                    items.append([path, prop_attr])
                    if self.update_visuitem not in item.get_method_triggers():
                        item.add_method_trigger(self.update_visuitem)
                except KeyError:
                    self.logger.warning(
                        f'Property KeyError: Client {self.build_log_info(client_addr)} requested to monitor item {path_parts[0]} with property {path_parts[1]}'
                    )
                except AttributeError:
                    self.logger.warning(
                        f'Property AttributeError: Client {self.build_log_info(client_addr)} requested to monitor property {path_parts[1]} of item {path_parts[0]}'
                    )

            else:
                self.logger.warning(f'Client {self.build_log_info(client_addr)} requested invalid item: {path}')
        self.logger.debug(
            f'json_parse: send to {self.build_log_info(client_addr)}: { ({"cmd": "item", "items": items}) }'
        )
        answer = {'cmd': 'item', 'items': items}
        self.sv_monitor_items[client_addr] = newmonitor_items
        self.logger.info(f'Client {self.build_log_info(client_addr)} new monitored items are {newmonitor_items}')
        return answer

    def build_client_info(self, client_addr):
        """
        Build string with client host info for info/error logging
        :param client_addr:
        :return: info string
        """
        if isinstance(client_addr, tuple):
            client_addr = client_addr[0] + ':' + str(client_addr[1])

        if self.sv_clients.get(client_addr):
            if self.sv_clients[client_addr].get('hostname', '') == '':
                return f'{client_addr}'
            else:
                return f'{self.sv_clients[client_addr].get("hostname", "")} ({client_addr})'
        else:
            return f'{client_addr}'

    def build_sw_info(self, client_addr):
        """
        Build string with client host info for info/error logging
        :param client_addr:
        :return: info string
        """
        if self.sv_clients.get(client_addr):
            sw = f'{self.sv_clients[client_addr].get("sw", "")} {self.sv_clients[client_addr].get("ver", "")}'.strip()
            browser = f'{self.sv_clients[client_addr].get("browser", "")} {self.sv_clients[client_addr].get("bver", "")}'.strip()

            if browser == '':
                return sw
            else:
                return f'{sw}, {browser}'
        else:
            return ''

    def build_log_info(self, client_addr):
        """
        Build string with client info (name and software) for info/error logging

        :param client_addr:
        :return: info string
        """
        if isinstance(client_addr, tuple):
            client_addr = client_addr[0] + ':' + str(client_addr[1])

        sw = self.build_sw_info(client_addr)
        if sw != '':
            sw = ', ' + sw

        return f'{self.build_client_info(client_addr)}{sw}'

    async def prepare_series(self, data, client_addr):
        """
        Prepare the return of series data

        :param data: data of the visu's request
        :param client_addr: address of the client (visu)

        :return: answer to the visu
        """
        answer = {}
        path = data['item']
        series = data['series']
        start = data['start']
        if 'end' in data:
            end = data['end']
        else:
            end = 'now'
        if 'count' in data:
            count = data['count']
        else:
            count = 100

        item = self.items.return_item(path)
        if item is not None:
            if not self.is_readable(item):
                self.logger.debug(f'Client {self.build_log_info(client_addr)} is denied the series of {path}')
                # sid as the database plugin builds it: the visu matches the reply to its request by it
                answer = {'cmd': 'series', 'sid': f'{path}|{series}|{start}|{end}|{count}', 'series': []}
            elif hasattr(item, 'series'):
                try:
                    # reply = item.series(series, start, end, count)
                    reply = await self.loop.run_in_executor(None, item.series, series, start, end, count)
                except Exception as e:
                    self.logger.error(f'Problem fetching series for {path}: {e} - Wrong sqlite/database plugin?')
                else:
                    if 'update' in reply:
                        await self.loop.run_in_executor(None, self.set_periodic_series_updates, reply, client_addr)
                        #     with self._series_lock:
                        #           self.sv_update_series[reply['sid']] = {'update': reply['update'], 'params': reply['params']}
                        del reply['update']
                        del reply['params']
                    if reply['series'] is not None:
                        answer = reply
                    else:
                        self.logger.info(f'WebSocket: no entries for series {path} {series}')
            else:
                if path.startswith('env.'):
                    self.logger.warning(
                        f'Client {self.build_log_info(client_addr)} requested invalid series: {path}. Probably, the database plugin is not configured'
                    )
                else:
                    self.logger.warning(f'Client {self.build_log_info(client_addr)} requested invalid series: {path}.')
        return answer

    def set_periodic_series_updates(self, reply, client_addr):
        """
        -> blocking method - called via run_in_executor()
        """
        with self._series_lock:
            if self.sv_update_series.get(client_addr, None) is None:
                self.sv_update_series[client_addr] = {}
            self.sv_update_series[client_addr][reply['sid']] = {'update': reply['update'], 'params': reply['params']}
            self.logger.info(f"set_periodic_series_updates: {reply['sid']=}")
        return

    async def update_all_series(self):
        """
        Async task to periodically update the series data for all active visus

        This task ist started once, before the first client connection is started
        """
        # wait until SmartHomeNG is completly initialized
        while self._sh.shng_status['code'] != 20:
            await asyncio.sleep(1)
        self.logger.info('Task update_all_series() started')

        keep_running = True
        while keep_running:
            remove = []
            series_list = list(self.sv_update_series.keys())
            self.logger.info(f'update_all_series: {series_list=}')
            for client_addr in series_list:
                try:
                    if not await self._send_series_updates(client_addr):
                        remove.append(client_addr)
                except Exception as e:
                    self.logger.error(
                        f'update_all_series: Series updates for {self.build_log_info(client_addr)} stopped: {e}'
                    )
                    self.sv_update_series.pop(client_addr, None)

            # Remove series for clients that are not connected any more
            for client_addr in remove:
                self.sv_cancel_all_abos(client_addr)

            await self.sleep(10)

            if self.sv_ser_upd_cycle > 0:
                # wait for sv_ser_upd_cycle seconds before running update loop and update all series
                # await asyncio.sleep(self.sv_ser_upd_cycle)
                await self.sleep(self.sv_ser_upd_cycle)
            else:
                # wait for 10 seconds before running update loop again (loop gets update cycle from database plugin)
                await self.sleep(10)

            if self._sh.shng_status['code'] != 20:
                # if SmartHomeNG leaves running mode
                keep_running = False
                self.logger.info('update_all_series: Terminating loop, because SmartHomeNG left running mode')

    async def _send_series_updates(self, client_addr) -> bool:
        """
        Send the due series updates to one client

        :param client_addr: address of the client (visu)
        :return: False if the client cannot be reached anymore
        """
        if self._websocket_of(client_addr) is None:
            self.logger.info(f'update_all_series: Client {self.build_log_info(client_addr)} is not active any more')
            return False
        self.logger.dbgmed(f'update_all_series: Updating client {self.build_log_info(client_addr)}')
        replys = await self.loop.run_in_executor(None, self.update_series, client_addr)
        for reply in replys:
            if self._websocket_of(client_addr) is None:
                return False
            try:
                await self._send(client_addr, json.dumps(reply, default=self.json_serial))
                self.logger.debug(f'>SerUp {reply}: {self.build_log_info(client_addr)}')
            except Exception as e:
                self.logger.info(f"update_all_series: Exception in 'await websocket.send(reply)': {e}")
                return False
        return True

    async def sleep(self, seconds):
        """
        sleep method with abort, if smarthomeNG leaves running mode
        :param seconds:
        """
        for i in range(seconds):
            if self._sh.shng_status['code'] == 20:
                await asyncio.sleep(1)

    def update_series(self, client_addr):
        """
        -> blocking method - called via run_in_executor()
        """
        # websocket = self.sv_clients[client_addr]['websocket']
        now = self.shtime.now()
        with self._series_lock:
            remove = []
            series_replys = []

            series_entry = self.sv_update_series.get(client_addr, None)
            self.logger.dbgmed(f'update_series: {client_addr=} - {series_entry=}')
            if series_entry is not None:
                self.logger.dbgmed(f' - {client_addr=} - items={self.sv_update_series[client_addr].items()}')
                for sid, series in self.sv_update_series[client_addr].items():
                    if (series['update'] < now) or self.sv_ser_upd_cycle > 0:
                        # self.logger.warning("update_series: {} - Processing sid={}, series={}".format(client_addr, sid, series))
                        item = self.items.return_item(series['params']['item'])
                        if item is not None and not self.is_readable(item):
                            remove.append(sid)
                            continue
                        try:
                            reply = item.series(**series['params'])
                        except Exception as e:
                            self.logger.exception(f'Problem updating series for {series["params"]}: {e}')
                            remove.append(sid)
                            continue
                        try:
                            self.sv_update_series[client_addr][reply['sid']] = {
                                'update': reply['update'],
                                'params': reply['params'],
                            }
                            del reply['update']
                            del reply['params']
                            if reply['series'] is not None:
                                series_replys.append(reply)
                        except KeyError:
                            pass  # do nothing, the client connection has been terminated

                for sid in remove:
                    try:
                        del self.sv_update_series[client_addr][sid]
                    except KeyError:
                        pass  # do nothing, the client connection has been terminated

        return series_replys

    async def cancel_series(self, data, client_addr):
        """
        Cancel the update of series data

        :param data: data of the visu's request
        :param client_addr: address of the client (visu)

        :return: answer to the visu
        """
        answer = {}
        path = data['item']
        series = data['series']

        if 'start' in data:
            start = data['start']
        else:
            start = '72h'
        if 'end' in data:
            end = data['end']
        else:
            end = 'now'
        if 'count' in data:
            count = data['count']
        else:
            count = 100

        self.logger.info(f'Series cancelation: path={path}, series={series}, start={start}, end={end}, count={count}')
        item = self.items.return_item(path)
        try:
            # reply = item.series(series, start, end, count)
            reply = await self.loop.run_in_executor(None, item.series, series, start, end, count)
            self.logger.dbghigh(f'cancel_series: reply={reply}')
            self.logger.dbghigh(f'cancel_series: self.sv_update_series={self.sv_update_series}')
        except Exception as e:
            self.logger.error(f'cancel_series: Problem fetching series for {path}: {e} - Wrong sqlite plugin?')
        else:
            answer = await self.loop.run_in_executor(
                None, self.cancel_periodic_series_updates, reply, path, client_addr
            )
        return answer

    def may_read_log(self, name: str) -> bool:
        """
        Check whether clients may read a log

        :param name: name of the memory log
        :return: True if the log is listed in the parameter ``visu_logs``
        """
        return ALL_LOGS in self.visu_logs or name in self.visu_logs

    async def cancel_log(self, data, client_addr):
        """
        Cancel the update of log data for a specified log

        :param data: data of the visu's request
        :param client_addr: address of the client (visu)

        :return: answer to the visu
        """
        answer = {}
        path = data['name']
        if 'max' in data:
            max = data['max']
        else:
            max = 100

        self.logger.info(f'Logs cancelation: path={path}, max={max}')
        to_remove = ''
        logdict = self.sv_monitor_logs.get(client_addr, {})
        to_remove = None
        for entry in logdict:
            if entry == path:
                to_remove = entry

        if to_remove is None:
            answer = {'cmd': 'log_cancel', 'error': f'Log updates for {path} were not subscribed'}
        else:
            try:
                # Delete the log-Abos here
                self.sv_monitor_logs[client_addr].remove(to_remove)
                reply = f'path={path}, max={max}'
                self.logger.info(f'cancel_log: reply=cancel log for :{reply}')
            except Exception as e:
                self.logger.error(f'cancel_log: Problem to cancel log for {path}: {e}')
                answer = {'cmd': 'log_cancel', 'error': f'Problem to cancel log for {path}: {e}'}
            else:
                if len(self.sv_monitor_logs[client_addr]) == 0:
                    try:
                        del self.sv_monitor_logs[client_addr]
                    except Exception as e:
                        self.logger.error(
                            f'cancel_log: Quere for {client_addr} is empty problem to remove client from dict : {e}'
                        )
                answer = {'cmd': 'log_cancel', 'result': f'Log updates for {path} canceled'}
        return answer

    def cancel_periodic_series_updates(self, reply, path, client_addr):
        """
        -> blocking method - called via run_in_executor()
        """
        with self._series_lock:
            try:
                del self.sv_update_series[client_addr][reply['sid']]
                if self.sv_update_series[client_addr] == {}:
                    del self.sv_update_series[client_addr]
                self.logger.info(f'Series cancelation: Series updates for path {path} canceled')
                answer = {'cmd': 'series_cancel', 'result': 'Series updates for path {} canceled'.format(path)}
            except Exception:
                self.logger.warning(f'Series cancelation: No series for path {path} found in list')
                answer = {'cmd': 'series_cancel', 'error': 'No series for path {} found in list'.format(path)}
        return answer

    async def update_visu(self):
        """
        Async task to update all active visus, if items have changed or an url command has been issued
        """
        # wait until SmartHomeNG is completly initialized
        while self._sh.shng_status['code'] != 20:
            await asyncio.sleep(1)
        self.logger.info('Task update_visu() started')

        if not self.janus_queue:
            self.janus_queue = janus.Queue()
            self.logger.dbghigh('janus queue initialized')

        while True:
            if self.janus_queue:
                queue_entry = await self.janus_queue.async_q.get()
                if queue_entry[0] == 'item':
                    item_data = queue_entry[1]
                    # item_data: set (item_name, item_value, caller, source)
                    try:
                        await self.update_item(item_data[0], item_data[1], item_data[3])
                    except Exception as e:
                        self.logger.error(f"update_visu: Error in 'await self.update_item(...)': {e}")
                elif queue_entry[0] == 'log':
                    log_entry = queue_entry[1]
                    # log_entry: dict {'name', 'log'}
                    #            log is a list and contains dicts: {'time', 'thread', 'level', 'message'}
                    # self.logger.info(f"update_visu: queue_entry = {queue_entry}")
                    try:
                        await self.update_log(log_entry)
                    except Exception as e:
                        self.logger.error(f"update_visu: Error in 'await self.update_log(...)': {e}")
                elif queue_entry[0] == 'command':
                    # send command to visu (e.g. url command)
                    command = queue_entry[1]
                    client_addr = queue_entry[2]
                    if self._websocket_of(client_addr) is None:
                        self.logger.debug(f"Command '{command}' not sent, client {client_addr} is not connected")
                        continue
                    try:
                        await self._send(client_addr, command)
                        self.logger.info(f"Sending command: '{command}'   -   to {client_addr}")
                    # except (asyncio.IncompleteReadError, asyncio.connection_closed) as e:
                    except Exception as e:
                        self.logger.error(f"Exception in 'await websocket.send(url-command)': {e}")
                else:
                    self.logger.error(f"update_visu: Unknown queueentry type '{queue_entry[0]}'")

    async def update_item(self, item_name, item_value, source):
        """
        send JSON data with new value of an item (for items that are monitored by a smartVISU)
        """
        # self.logger.warning("update_item: self.monitor['item']")
        items_list = list(self.sv_monitor_items.keys())
        for client_addr in items_list:
            items = []
            websocket = self._websocket_of(client_addr)
            if websocket is None:
                continue
            for candidate in self.sv_monitor_items.get(client_addr, []):
                try:
                    # self.logger.debug("Send update to Client {0} for candidate {1} and item_name {2}?".format(client_addr, candidate, item_name))
                    path_parts = candidate.split('.property.')
                    if path_parts[0] != item_name:
                        continue

                    if len(path_parts) == 1 and client_addr != source:
                        self.logger.debug(
                            f'Send update to Client {self.build_log_info(client_addr)} for item {path_parts[0]}'
                        )
                        items.append([path_parts[0], item_value])
                        continue

                    if len(path_parts) == 2:
                        self.logger.debug(
                            f'Send update to Client {self.build_log_info(client_addr)} for item {path_parts[0]} with property {path_parts[1]}'
                        )
                        prop = self.items.return_item(path_parts[0]).property
                        prop_attr = getattr(prop, path_parts[1])
                        items.append([candidate, prop_attr])
                        continue

                    if client_addr == source:
                        self.logger.warning(f'update_item: client_addr == source - {self.build_log_info(client_addr)}')
                        continue

                    self.logger.warning(
                        f'Could not send update to Client {self.build_log_info(client_addr)}: something is wrong with item path {item_name}, value={item_value}, source={source}'
                    )
                except Exception:
                    pass

            if len(items):  # only send an update if item/value pairs found to be send
                data = {'cmd': 'item', 'items': items}
                msg = json.dumps(data, default=self.json_serial)
                try:
                    self.logger.dbgmed(
                        f"visu >MONIT: '{msg}'   -   to {self.build_log_info(self.client_address(websocket))}"
                    )
                    await self._send(client_addr, msg)
                except Exception as e:
                    if str(e).startswith(('code = 1001', 'code = 1005', 'code = 1006')):
                        self.logger.info(
                            f"update_item: Error sending {data} - to {self.build_log_info(self.client_address(websocket))}  -  Error in 'await websocket.send(data)': {e}"
                        )
                    else:
                        self.logger.notice(
                            f"update_item: Error sending {data} - to {self.build_log_info(self.client_address(websocket))}  -  Error in 'await websocket.send(data)': {e}"
                        )

        return

    async def update_log(self, log_entry):
        """
        send JSON data with update to log
        """
        remove = []
        logs_list = list(self.sv_monitor_logs.keys())
        for client_addr in logs_list:
            if (client_addr in self.sv_clients) and client_addr not in remove:
                if log_entry['name'] in self.sv_monitor_logs.get(client_addr, []):
                    log_entry['cmd'] = 'log'
                    msg = json.dumps(log_entry, default=self.json_serial)
                    try:
                        await self._send(client_addr, msg)
                    except Exception as e:
                        if not str(e).startswith(('code = 1005', 'code = 1006')):
                            self.logger.exception(f"update_log - Error in 'await websocket.send(data)': {e}")
                        else:
                            self.logger.info(f"update_log - Error in 'await websocket.send(data)': {e}")
            else:
                self.logger.info(f'update_log: Client {self.build_log_info(client_addr)} is not active any more')
                remove.append(client_addr)

        # Remove series for clients that are not connected any more
        for client_addr in remove:
            self.sv_cancel_all_abos(client_addr)

        return

    async def request_logic(self, data, client_addr):
        """
        Request logic (trigger, enable, disable)
        """
        if 'name' not in data:
            return
        name = data['name']
        mylogic = self.logics.return_logic(name)
        if mylogic is not None:
            linfo = self.logics.get_logic_info(name)
            if linfo['visu_access']:
                if 'val' in data:
                    value = data['val']
                    self.logger.info(f"Client {self.build_log_info(client_addr)} triggerd logic {name} with '{value}'")
                    mylogic.trigger(by="'some_visu'", value=value, source=client_addr)
                if 'enabled' in data:
                    if data['enabled']:
                        self.logger.info(f'Client {self.build_log_info(client_addr)} enabled logic {name}')
                        self.logics.enable_logic(name)
                        # non-persistant enable
                        # self.visu_logics[name].enable()
                    else:
                        self.logger.info(f'Client {self.build_log_info(client_addr)} disabled logic {name}')
                        self.logics.disable_logic(name)
                        # non-persistant disable
                        # self.visu_logics[name].disable()
            else:
                self.logger.warning(
                    f'Client {self.build_log_info(client_addr)} requested logic without visu-access: {name}'
                )
        else:
            self.logger.warning(f'Client {self.build_log_info(client_addr)} requested invalid logic: {name}')
        return

    async def request_list_items(self, path, client_addr):
        """
        Build the requested list of logics
        """
        self.logger.info(f'Client {self.build_log_info(client_addr)} requested a list of defined items.')
        myitems = []
        for i in self.items.return_items():
            include = False
            #            if i.get('visu_acl', '').lower() != 'no':
            if (path == '') and ('.' not in i._path):
                include = True
            else:
                if i._path.startswith(path + '.'):
                    p = i._path[len(path + '.') :]
                    if '.' not in p:
                        include = True
            if include:
                myitem = collections.OrderedDict()
                myitem['path'] = i._path
                myitem['name'] = i._name
                myitem['type'] = i.type()
                myitems.append(myitem)

        response = collections.OrderedDict([('cmd', 'list_items'), ('items', myitems)])
        self.logger.info(f'Requested a list of defined items: {response}')
        return response

    async def request_list_logics(self, enabled, client_addr):
        """
        Build the requested list of logics
        """
        self.logger.info(f'Client {self.build_log_info(client_addr)} requested a list of defined logics.')
        logiclist = []
        for logic_name in self.logics.return_loaded_logics():
            linfo = self.logics.get_logic_info(logic_name)
            if linfo['visu_access']:
                if linfo['userlogic']:
                    logic_def = collections.OrderedDict()
                    logic_def['name'] = logic_name
                    logic_def['desc'] = linfo['description']
                    logic_def['enabled'] = 1
                    if not linfo['enabled']:
                        logic_def['enabled'] = 0
                    if (not enabled) or (logic_def['enabled'] == 1):
                        logiclist.append(logic_def)

        response = collections.OrderedDict([('cmd', 'list_logics'), ('logics', logiclist)])
        self.logger.info(f'Requested a list of defined logics: {response}')
        return response

    # ===============================================================================
    # Thread based (sync) methods of smartVISU support

    def update_visuitem(self, item, caller=None, source=None, dest=None):
        """
        This method gets called when an item value changes

        it is thread based and is called from other threads than the websocket module uses

        :param item: item object that has been changed
        :param caller: Caller that changed the item
        :param source: Source that made the caller change the item
        :param dest: Destination for the change (usually None)
        :return:
        """
        if not self.is_readable(item):
            return
        item_data = (item.property.path, item(), caller, source)
        if self.janus_queue:
            # if queue has been created from the async side
            self.janus_queue.sync_q.put(['item', item_data])
            # self.logger.warning("update_visuitem: item={}, value={}, caller={}, source={}".format(item_data[0], item_data[1], item_data[2], item_data[3]))

        return

    def update_visulog(self, event, data):
        """
        This method gets called when an item value changes

        it is thread based and is called from other threads than the websocket module uses

        :param event: Type of monitored event (only 'log' is handled)
        :param data: data of log entry
        :return:
        """
        if event != 'log':
            self.logger.warning(f'update_visulog: Unknown event {event} received.')
            return

        log_data = data.copy()  # don't filter the orignal data dict

        if not log_data['log'][0]['message'].startswith('>LogUp'):
            log_data['cmd'] = 'log'
            if self.janus_queue:
                # if queue has been created from the async side
                self.janus_queue.sync_q.put(['log', log_data])

        return

    def set_visu_url(self, url, clientip=''):
        """
        Tell the websocket client (visu) to load a specific url
        """
        for client_addr in list(self.sv_clients):
            ip, _, port = client_addr.partition(':')

            if (clientip == '') or (clientip == ip):
                command = json.dumps({'cmd': 'url', 'url': url})
                self.janus_queue.sync_q.put(['command', command, client_addr])

        return True

    def get_visu_client_info(self):
        """
        Get client info for web interface of smartvisu plugin
        :return:
        """
        client_list = []

        for client_addr, client in list(self.sv_clients.items()):
            ip, _, port = client_addr.partition(':')

            infos = {}
            infos['ip'] = ip
            infos['port'] = port
            websocket = client['websocket']
            infos['protocol'] = 'wss' if self.is_secure(websocket) else 'ws'
            infos['proto'] = client.get('proto', '')
            infos['sw'] = client.get('sw', '')
            infos['swversion'] = client.get('ver', '')
            infos['hostname'] = client.get('hostname', '')
            infos['browser'] = client.get('browser', '')
            infos['browserversion'] = client.get('bver', '')

            infos['os_name'] = client.get('os_name', '')
            infos['os_vers'] = client.get('os_vers', '')
            infos['os_vname'] = client.get('os_vname', '')
            infos['pl_type'] = client.get('pl_type', '')
            infos['pl_vendor'] = client.get('pl_vendor', '')
            client_list.append(infos)

        return client_list
