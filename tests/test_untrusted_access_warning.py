#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
The websocket server and the admin API log access by names that may belong to a foreign website.

Both run on real servers; the requests are answered regardless of the name.
"""

import asyncio
import http.client
import logging
import os
import sys
import threading
import time
import unittest

import cherrypy
import websockets
from cheroot.wsgi import Server

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

from lib.trustednames import TrustedNames
from modules.admin import Admin
from tests.test_websocket_shutdown import _free_port, _make_module


class _EchoProtocol:
    protocol_enabled = True

    def start_global_tasks(self, loop):
        pass

    async def handle_protocol(self, websocket):
        async for message in websocket:
            await websocket.send(message)

    async def cleanup_connection(self, websocket):
        pass


class TestWebsocketOrigin(unittest.TestCase):
    def setUp(self):
        self.port = _free_port()
        self.module = _make_module(self.port, _EchoProtocol())
        self.module.start()
        self.addCleanup(self.module.stop)

    async def _echo(self, origin):
        deadline = time.monotonic() + 10
        while True:
            try:
                async with websockets.connect(f'ws://127.0.0.1:{self.port}/test', origin=origin) as ws:
                    await ws.send('ping')
                    return await asyncio.wait_for(ws.recv(), 5)
            except ConnectionRefusedError:
                if time.monotonic() > deadline:
                    raise
                await asyncio.sleep(0.05)

    def test_foreign_origin_is_logged_and_served(self):
        with self.assertLogs(self.module.logger, 'WARNING') as logs:
            self.assertEqual('ping', asyncio.run(self._echo('https://evil.example')))

        self.assertEqual(1, len(logs.output))
        self.assertIn('https://evil.example', logs.output[0])

    def test_local_or_missing_origin_is_not_logged(self):
        with self.assertNoLogs(self.module.logger, 'WARNING'):
            for origin in ('http://192.168.1.2', None):
                self.assertEqual('ping', asyncio.run(self._echo(origin)))


class _Resource:
    exposed = True

    def GET(self):  # noqa: N802
        return b'answer'


class TestAdminApiHost(unittest.TestCase):
    def setUp(self):
        self.admin = Admin.__new__(Admin)
        self.admin.logger = logging.getLogger('test.adminhost')
        self.admin._trusted_names = TrustedNames(self.admin.logger, [])
        app = cherrypy.Application(_Resource(), '', self.admin._api_config())
        server = Server(('127.0.0.1', 0), app, numthreads=1)
        server.prepare()
        threading.Thread(target=server.serve, daemon=True).start()
        self.addCleanup(server.stop)
        self.port = server.bind_addr[1]

    def _get(self, host):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        self.addCleanup(connection.close)
        connection.request('GET', '/', headers={'Host': host})
        return connection.getresponse().read()

    def test_foreign_host_is_logged_and_served(self):
        with self.assertLogs(self.admin.logger, 'WARNING') as logs:
            self.assertEqual(b'answer', self._get('evil.example:8383'))

        self.assertEqual(1, len(logs.output))
        self.assertIn('evil.example', logs.output[0])

    def test_local_host_is_not_logged(self):
        with self.assertNoLogs(self.admin.logger, 'WARNING'):
            for host in ('192.168.1.2:8383', 'smarthome.local'):
                self.assertEqual(b'answer', self._get(host))


if __name__ == '__main__':
    unittest.main()
