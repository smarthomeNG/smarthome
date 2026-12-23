#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Tcp_client handles a lost connection once, whichever thread notices it, over local TCP connections."""

import socket
import threading
import time
import unittest

import tests.common as common

common.register_shng_log_levels()

from lib.network import Tcp_client  # noqa: E402

WAIT = 5
MESSAGE_TOO_LARGE_FOR_THE_BUFFERS = b'x' * 50_000_000


class TestTcpClientDisconnect(unittest.TestCase):
    def setUp(self):
        self.server = socket.create_server(('127.0.0.1', 0))
        self.server.settimeout(WAIT)
        self.addCleanup(self.server.close)
        self.connected = threading.Semaphore(0)
        self.disconnects = []
        self.received = []

    def _connect(self, autoreconnect):
        client = Tcp_client(
            '127.0.0.1', self.server.getsockname()[1], autoreconnect=autoreconnect, timeout=1, rate_limit=10
        )
        client.set_callbacks(
            connected=lambda c: self.connected.release(),
            disconnected=lambda c: self.disconnects.append(threading.current_thread().name),
            data_received=lambda c, data: self.received.append(data),
        )
        self.addCleanup(client.close)
        client.connect()
        peer = self._accept()
        self.assertTrue(self.connected.acquire(timeout=WAIT))
        return client, peer

    def _accept(self):
        peer, _ = self.server.accept()
        peer.settimeout(WAIT)
        self.addCleanup(peer.close)
        return peer

    def _receive_threads(self, client):
        return [t for t in threading.enumerate() if t.name == f'TCP_Client {client._id}']

    def _wait_for(self, condition):
        end = time.monotonic() + WAIT
        while not condition() and time.monotonic() < end:
            time.sleep(0.02)
        self.assertTrue(condition())

    def test_failed_send_shuts_the_connection_down(self):
        client, peer = self._connect(autoreconnect=False)
        # keeps the socket from being closed by garbage collection
        lost_socket = client._socket
        assert lost_socket is not None
        self.addCleanup(lost_socket.close)

        self.assertFalse(client.send(MESSAGE_TOO_LARGE_FOR_THE_BUFFERS))

        while peer.recv(1 << 20):
            pass
        self._wait_for(lambda: not self._receive_threads(client))
        self.assertEqual(1, len(self.disconnects))
        self.assertFalse(client.connected())

    def test_failed_send_reconnects_once(self):
        client, _ = self._connect(autoreconnect=True)

        self.assertFalse(client.send(MESSAGE_TOO_LARGE_FOR_THE_BUFFERS))

        peer = self._accept()
        self.assertTrue(self.connected.acquire(timeout=WAIT))
        self._wait_for(lambda: len(self._receive_threads(client)) == 1)
        peer.sendall(b'hello')
        self._wait_for(lambda: self.received)
        self.assertEqual([b'hello'], self.received)
        self.assertEqual(1, len(self.disconnects))
        self.assertTrue(client.connected())
        self.server.settimeout(0.5)
        with self.assertRaises(TimeoutError):
            self.server.accept()

    def test_connection_closed_by_peer_reconnects_once(self):
        client, peer = self._connect(autoreconnect=True)
        self._wait_for(lambda: self._receive_threads(client))
        time.sleep(0.2)
        peer.close()

        peer = self._accept()
        self.assertTrue(self.connected.acquire(timeout=WAIT))
        self._wait_for(lambda: len(self._receive_threads(client)) == 1)
        peer.sendall(b'hello')
        self._wait_for(lambda: self.received)
        self.assertEqual([b'hello'], self.received)
        self.assertEqual(1, len(self.disconnects))


if __name__ == '__main__':
    unittest.main(verbosity=2)
