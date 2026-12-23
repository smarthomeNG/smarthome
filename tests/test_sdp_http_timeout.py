#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""HTTP request timeout of SDPConnectionNetTcpRequest."""

import builtins
import socket
import unittest
from threading import Thread
from unittest.mock import patch

setattr(builtins, 'SDP_standalone', False)

import tests.common as common  # noqa: E402

common.register_shng_log_levels()

from lib.model.sdp.carriers import ConnectionHooks, DeviceConfig  # noqa: E402
from lib.model.sdp.connection import SDPConnectionNetTcpRequest  # noqa: E402


def _connection(**params):
    connection = SDPConnectionNetTcpRequest(DeviceConfig.from_params(params), ConnectionHooks())
    connection.open()
    return connection


class TestHttpTimeout(unittest.TestCase):
    def test_silent_server_raises_oserror_after_configured_timeout(self):
        server = socket.create_server(('127.0.0.1', 0))
        url = f'http://127.0.0.1:{server.getsockname()[1]}/'
        connection = _connection(timeout=0.2)
        errors = []

        def send():
            try:
                connection.send({'payload': url})
            except Exception as e:
                errors.append(e)

        worker = Thread(target=send, daemon=True)
        worker.start()
        worker.join(5)
        hung = worker.is_alive()
        server.close()
        worker.join(5)

        self.assertFalse(hung, 'request did not time out')
        self.assertEqual(1, len(errors))
        self.assertIsInstance(errors[0], OSError)

    def test_unconfigured_timeout_is_ten_seconds(self):
        with patch('requests.request') as request:
            request.return_value.status_code = 200

            _connection().send({'payload': 'http://device/'})

        self.assertEqual(10, request.call_args.kwargs['timeout'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
