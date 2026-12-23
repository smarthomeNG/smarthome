#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""UDP listener of SDPConnectionNetUdpRequest, over a loopback socket."""

import socket
import unittest
from queue import Empty, Queue
from threading import Event

import builtins

setattr(builtins, 'SDP_standalone', False)

import tests.common as common  # noqa: E402

common.register_shng_log_levels()

from lib.model.sdp.carriers import ConnectionHooks, DeviceConfig  # noqa: E402
from lib.model.sdp.connection import SDPConnectionNetUdpRequest  # noqa: E402


class TestUdpListener(unittest.TestCase):
    def setUp(self):
        self.received: Queue = Queue()
        listening = Event()
        self.fail_on = None

        def on_data(by, data):
            if data == self.fail_on:
                raise ValueError('callback failed')
            self.received.put(data)

        self.connection = SDPConnectionNetUdpRequest(
            DeviceConfig.from_params({'host': '127.0.0.1'}),
            ConnectionHooks(on_data=on_data, on_connect=lambda by=None: listening.set()),
        )
        self.connection.open()
        self.assertTrue(listening.wait(5))
        sock = self.connection._sock
        assert sock is not None
        self.address = ('127.0.0.1', sock.getsockname()[1])
        self.sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def tearDown(self):
        self.connection.close()
        self.sender.close()

    def _next(self):
        try:
            return self.received.get(timeout=5)
        except Empty:
            self.fail('nothing received, listener stopped')

    def test_undecodable_packet_is_dropped(self):
        with self.assertLogs('lib.model.sdp.connection', 'WARNING'):
            self.sender.sendto(b'\xff\xfe', self.address)
            self.sender.sendto(b'valid', self.address)

            self.assertEqual('valid', self._next())

    def test_failing_callback_does_not_stop_the_listener(self):
        self.fail_on = 'bad'

        with self.assertLogs('lib.model.sdp.connection', 'ERROR'):
            self.sender.sendto(b'bad', self.address)
            self.sender.sendto(b'valid', self.address)

            self.assertEqual('valid', self._next())


if __name__ == '__main__':
    unittest.main(verbosity=2)
