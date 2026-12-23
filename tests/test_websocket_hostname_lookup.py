"""
Tests for the reverse DNS lookup of visu clients.

The lookup runs beside the connection: a slow name server delays neither the connection nor the event loop.
"""

import asyncio
import json
import logging
import threading
import types
import unittest
from unittest.mock import patch

import tests.common as common

common.register_shng_log_levels()

from modules.websocket import Websocket
from modules.websocket.smartvisu import Protocol


class _Websocket:
    """Connection that delivers what is put into its queue, until None"""

    remote_address = ('192.0.2.1', 54321)

    def __init__(self):
        self.incoming = asyncio.Queue()
        self.sent = asyncio.Queue()

    def __aiter__(self):
        return self

    async def __anext__(self):
        message = await self.incoming.get()
        if message is None:
            raise StopAsyncIteration
        return json.dumps(message)

    async def send(self, message):
        self.sent.put_nowait(json.loads(message))


class TestHostnameLookup(unittest.IsolatedAsyncioTestCase):
    addr = '192.0.2.1:54321'

    def setUp(self):
        self.release = threading.Event()

        def lookup(ip):
            self.release.wait(5)
            return ('visu.example', [], [ip])

        patcher = patch('socket.gethostbyaddr', side_effect=lookup)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.release.set)

        protocol = Protocol.__new__(Protocol)
        protocol.logger = logging.getLogger('test.wsdns')
        protocol.sv_clients = {}
        protocol.sv_monitor_items = {}
        protocol.sv_monitor_logs = {}
        protocol.sv_update_series = {}
        protocol.client_address = lambda ws: f'{ws.remote_address[0]}:{ws.remote_address[1]}'
        protocol.is_secure = Websocket.is_secure
        protocol._sh = types.SimpleNamespace(
            logs=types.SimpleNamespace(return_logs=lambda: {}),
            return_event_listeners=lambda event: [],
            add_event_listener=lambda events, method: None,
        )
        protocol.items = object()
        protocol.logics = object()
        self.protocol = protocol
        self.websocket = _Websocket()

    async def asyncSetUp(self):
        self.connection = asyncio.create_task(self.protocol.smartVISU_protocol_v4(self.websocket))

    async def asyncTearDown(self):
        self.release.set()
        self.websocket.incoming.put_nowait(None)
        await self.connection

    async def _request(self, message):
        self.websocket.incoming.put_nowait(message)
        return await asyncio.wait_for(self.websocket.sent.get(), 1)

    async def _hostname_after_lookup(self):
        self.release.set()
        await asyncio.gather(*self.protocol._lookups)
        return self.protocol.sv_clients[self.addr].get('hostname')

    async def test_client_is_served_while_the_lookup_runs(self):
        self.assertEqual({'cmd': 'pong'}, await self._request({'cmd': 'ping'}))
        self.assertNotIn('hostname', self.protocol.sv_clients[self.addr])
        self.assertEqual('visu.example', await self._hostname_after_lookup())

    async def test_name_sent_by_the_client_is_kept(self):
        self.websocket.incoming.put_nowait({'cmd': 'identity', 'hostname': 'panel'})
        await self._request({'cmd': 'ping'})
        self.assertEqual('panel', await self._hostname_after_lookup())


if __name__ == '__main__':
    unittest.main()
