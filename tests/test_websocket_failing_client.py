"""
Tests for sending to several visu clients when one of them has disconnected or fails.

The other clients are served and the sending tasks keep running.
"""

import asyncio
import json
import logging
import types
import unittest
from datetime import datetime, timezone

import janus

import tests.common as common

common.register_shng_log_levels()

from modules.websocket import sync_example
from modules.websocket.smartvisu import Protocol


class _Websocket:
    """Connection that records what is sent; `on_send` runs before each message"""

    def __init__(self, on_send=None):
        self.sent = []
        self.on_send = on_send

    async def send(self, message):
        if self.on_send:
            self.on_send()
        self.sent.append(json.loads(message))


class _Item:
    def __init__(self, series=None):
        self.conf = {}
        self.series = series


def _make_protocol(clients, items=None):
    protocol = Protocol.__new__(Protocol)
    protocol.logger = logging.getLogger('test.wsclient')
    protocol.sv_acl = 'rw'
    protocol.sv_clients = {addr: {'websocket': websocket} for addr, websocket in clients.items()}
    protocol.sv_monitor_items = {}
    protocol.sv_monitor_logs = {}
    protocol.sv_update_series = {}
    protocol.client_address = lambda websocket: 'client'
    protocol.items = types.SimpleNamespace(return_item=(items or {}).get)
    protocol.shtime = types.SimpleNamespace(now=lambda: datetime.now(timezone.utc))
    protocol._sh = types.SimpleNamespace(shng_status={'code': 20})
    return protocol


class TestSendingWithGoneClients(unittest.IsolatedAsyncioTestCase):
    async def test_url_command_for_a_gone_client_leaves_the_update_task_running(self):
        other = _Websocket()
        protocol = _make_protocol({'other': other})
        protocol.janus_queue = janus.Queue()
        task = asyncio.create_task(protocol.update_visu())
        self.addCleanup(task.cancel)
        for addr in ('gone', 'other'):
            protocol.janus_queue.sync_q.put(['command', '{"cmd": "url"}', addr])

        for _ in range(100):
            if other.sent or task.done():
                break
            await asyncio.sleep(0.01)

        self.assertFalse(task.done())
        self.assertEqual([{'cmd': 'url'}], other.sent)

    async def test_item_update_reaches_clients_after_one_that_left_meanwhile(self):
        first, last = _Websocket(), _Websocket()
        protocol = _make_protocol({'first': first, 'gone': _Websocket(), 'last': last}, {'a': _Item()})
        protocol.sv_monitor_items = {'first': ['a'], 'gone': ['a'], 'last': ['a']}
        first.on_send = lambda: protocol.sv_cancel_all_abos('gone')

        await protocol.update_item('a', 5, 'source')

        self.assertEqual([{'cmd': 'item', 'items': [['a', 5]]}], last.sent)

    async def test_log_update_reaches_clients_after_one_that_unsubscribed_meanwhile(self):
        first, last = _Websocket(), _Websocket()
        protocol = _make_protocol({'first': first, 'quiet': _Websocket(), 'last': last})
        protocol.sv_monitor_logs = {'first': ['log'], 'quiet': ['log'], 'last': ['log']}
        first.on_send = lambda: protocol.sv_monitor_logs.pop('quiet')

        await protocol.update_log({'name': 'log', 'log': []})

        self.assertEqual(1, len(last.sent))


class TestSeriesTaskWithFailingClients(unittest.IsolatedAsyncioTestCase):
    long_ago = datetime(2000, 1, 1, tzinfo=timezone.utc)

    async def _run_one_round(self, first_series):
        """Run one round of the series task; `first_series(protocol)` answers the query of the client `first`"""

        def series(sid, **kwargs):
            return {'cmd': 'series', 'series': [[1, 2]], 'sid': sid, 'params': {}, 'update': self.long_ago}

        other = _Websocket()
        items = {'first': _Item(lambda **kwargs: first_series(protocol)), 'other': _Item(series)}
        protocol = _make_protocol({'first': _Websocket(), 'other': other}, items)
        protocol.loop = asyncio.get_running_loop()
        for addr in ('first', 'other'):
            params = {'item': addr, 'sid': addr}
            protocol.sv_update_series[addr] = {addr: {'update': self.long_ago, 'params': params}}

        async def stop_after_round(seconds):
            protocol._sh.shng_status['code'] = 0

        protocol.sleep = stop_after_round
        await protocol.update_all_series()
        return protocol, other

    async def test_client_leaving_during_the_query_is_skipped(self):
        def disconnect(protocol):
            del protocol.sv_clients['first']
            return {'cmd': 'series', 'series': [[3, 4]], 'sid': 'first', 'params': {}, 'update': self.long_ago}

        protocol, other = await self._run_one_round(disconnect)

        self.assertEqual(1, len(other.sent))
        self.assertNotIn('first', protocol.sv_update_series)

    async def test_series_updates_of_a_failing_client_are_dropped(self):
        protocol, other = await self._run_one_round(lambda protocol: None)

        self.assertEqual(1, len(other.sent))
        self.assertNotIn('first', protocol.sv_update_series)


class TestSyncExample(unittest.IsolatedAsyncioTestCase):
    async def test_state_reaches_all_users_although_one_fails(self):
        def fail():
            raise ConnectionError('gone')

        users = [_Websocket(on_send=fail), _Websocket()]
        protocol = sync_example.Protocol.__new__(sync_example.Protocol)
        protocol.logger = logging.getLogger('test.wssync')
        protocol.get_users = lambda: users

        await protocol.notify_state()

        self.assertEqual('state', users[1].sent[0]['type'])


if __name__ == '__main__':
    unittest.main()
