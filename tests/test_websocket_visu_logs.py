#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""The parameter visu_logs of the websocket module limits the logs a visu may read and subscribe to."""

import logging
import types
import unittest

import tests.common as common

common.register_shng_log_levels()

from lib.metadata import Metadata
from modules.websocket.smartvisu import Protocol
from tests.mock.core import MockSmartHome
from tests.test_websocket_item_read_acl import _Websocket, _make_protocol

ENTRIES = ['entry 1', 'entry 2']


class _Log:
    def export(self, number):
        return ENTRIES[:number]


class _RecordingWebsocket(_Websocket):
    """Connection that records the log subscriptions before it ends"""

    def __init__(self, messages, protocol):
        super().__init__(messages)
        self._protocol = protocol
        self.subscribed = []

    async def __anext__(self):
        if not self._messages:
            self.subscribed = [list(names) for names in self._protocol.sv_monitor_logs.values()]
        return await super().__anext__()


def _visu_logs(config):
    """Return Protocol.visu_logs for a section of etc/module.yaml"""
    parameters, _, _ = Metadata(MockSmartHome(), 'websocket', 'module').check_parameters(config)
    ws_server = types.SimpleNamespace(_sh=None, client_address=None, is_secure=None, get_parameter_value=parameters.get)
    return Protocol(ws_server, 'test.wsvisulogs').visu_logs


class TestVisuLogs(unittest.IsolatedAsyncioTestCase):
    async def _read(self, visu_logs, name='env.core'):
        """Request a log; return the subscriptions and the answers"""
        protocol = _make_protocol({})
        protocol.logger = logging.getLogger('test.wsvisulogs')
        protocol.visu_logs = visu_logs
        logs = {'env.core': _Log(), 'secret': _Log()}
        protocol._sh.logs = types.SimpleNamespace(return_logs=lambda: logs)
        websocket = _RecordingWebsocket([{'cmd': 'log', 'name': name, 'max': 1}], protocol)
        await protocol.smartVISU_protocol_v4(websocket)
        return websocket.subscribed, websocket.sent

    async def test_all_logs_are_readable_by_default(self):
        for name in ('env.core', 'secret'):
            subscribed, sent = await self._read(_visu_logs({}), name)
            self.assertEqual([[name]], subscribed)
            self.assertEqual(ENTRIES[:1], sent[0]['log'])

    async def test_listed_log_is_readable(self):
        for config in (['env.core'], 'env.core'):
            subscribed, sent = await self._read(_visu_logs({'visu_logs': config}))
            self.assertEqual([['env.core']], subscribed)
            self.assertEqual(ENTRIES[:1], sent[0]['log'])

    async def test_other_logs_are_neither_sent_nor_subscribed(self):
        for config in (['env.core'], [], ''):
            with self.subTest(config=config):
                with self.assertLogs('test.wsvisulogs', 'WARNING') as logs:
                    subscribed, sent = await self._read(_visu_logs({'visu_logs': config}), 'secret')
                self.assertEqual([], subscribed)
                self.assertFalse(any('log' in answer for answer in sent))
                self.assertIn('visu_logs', logs.output[0])


if __name__ == '__main__':
    unittest.main()
