#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Tcp_client.send() writes the whole message, over a local socket pair."""

import socket
import unittest
from threading import Thread

import tests.common as common

common.register_shng_log_levels()

from lib.network import Tcp_client  # noqa: E402


class TestTcpClientSend(unittest.TestCase):
    def test_message_larger_than_the_send_buffer_arrives_completely(self):
        client_socket, peer = socket.socketpair()
        self.addCleanup(client_socket.close)
        self.addCleanup(peer.close)
        client_socket.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
        client_socket.settimeout(5)
        client = Tcp_client('127.0.0.1', 65500, autoreconnect=False, autoconnect=False)
        client._socket = client_socket
        client._is_connected = True
        message = bytes(range(256)) * 8192
        received = bytearray()

        def drain():
            while len(received) < len(message):
                chunk = peer.recv(65536)
                if not chunk:
                    return
                received.extend(chunk)

        reader = Thread(target=drain, daemon=True)
        reader.start()

        self.assertTrue(client.send(message))
        client_socket.shutdown(socket.SHUT_WR)
        reader.join(5)

        self.assertEqual(len(message), len(received))
        self.assertEqual(message, bytes(received))


if __name__ == '__main__':
    unittest.main(verbosity=2)
