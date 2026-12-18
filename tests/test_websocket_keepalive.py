#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Error reporting of the websocket module's event loop (modules/websocket/__init__.py).

A client that vanishes without closing its connection runs into the keepalive
timeout. That is a benign disconnect and must not be logged as an asyncio error,
while every other unhandled error on the loop still is.
"""

import base64
import functools
import logging
import os
import socket
import sys
import threading
import time
import unittest
from unittest import mock

import websockets

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

from tests.test_websocket_shutdown import _free_port, _HoldOpenProtocol, _make_module

KEEPALIVE = 0.2  # seconds


class _DisconnectRecordingProtocol(_HoldOpenProtocol):
    """Payload protocol that keeps the connection open and records the error that ended it."""

    def __init__(self):
        super().__init__()
        self.error: Exception | None = None
        self.closed = threading.Event()

    async def handle_protocol(self, websocket):
        try:
            await super().handle_protocol(websocket)
        except websockets.ConnectionClosed as e:
            self.error = e
        finally:
            self.closed.set()


class TestWebsocketKeepalive(unittest.TestCase):
    def setUp(self):
        fast_serve = functools.partial(
            websockets.serve, ping_interval=KEEPALIVE, ping_timeout=KEEPALIVE, close_timeout=KEEPALIVE
        )
        patcher = mock.patch.object(websockets, 'serve', fast_serve)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.port = _free_port()
        self.protocol = _DisconnectRecordingProtocol()
        self.module = _make_module(self.port, self.protocol)
        self.module.USERS = set()
        self.module.start()
        self.addCleanup(self.module.stop)

    def _connect_silent_client(self) -> socket.socket:
        """Complete the websocket handshake on a raw socket that never answers a ping."""
        deadline = time.monotonic() + 5
        while True:
            try:
                client = socket.create_connection(('127.0.0.1', self.port), timeout=5)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.05)
        self.addCleanup(client.close)
        key = base64.b64encode(os.urandom(16)).decode()
        client.sendall(
            (
                f'GET /test HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nUpgrade: websocket\r\n'
                f'Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n'
            ).encode()
        )
        return client

    def test_keepalive_timeout_logs_no_asyncio_error(self):
        with self.assertNoLogs('asyncio', level=logging.ERROR):
            self._connect_silent_client()
            self.assertTrue(self.protocol.closed.wait(timeout=5), 'connection was not closed')
            time.sleep(KEEPALIVE)
        self.assertIn('keepalive ping timeout', str(self.protocol.error))

    def test_other_unhandled_errors_are_still_logged(self):
        self._connect_silent_client()
        self.assertTrue(self.protocol.connected.wait(timeout=5), 'client did not connect')
        loop = self.module.loop
        assert loop is not None

        for error in (ValueError('broken callback'), websockets.ConnectionClosedError(None, None)):
            reported = threading.Event()

            def fail(error=error, reported=reported):
                loop.call_soon(reported.set)
                raise error

            with self.subTest(error=error), self.assertLogs('asyncio', level=logging.ERROR) as logs:
                loop.call_soon_threadsafe(fail)
                self.assertTrue(reported.wait(timeout=5), 'callback did not run')
                self.assertIn(type(error).__name__, ' '.join(logs.output))


if __name__ == '__main__':
    unittest.main(verbosity=2)
