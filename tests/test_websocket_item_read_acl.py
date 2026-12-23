"""
Tests for the read ACL of items in the smartvisu websocket protocol.

``deny`` excludes an item from reading and writing, ``ro`` and ``rw`` items are readable.
The protocol is driven through its connection handler and its item trigger.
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

from modules.websocket import Websocket
from modules.websocket.smartvisu import Protocol


class _Websocket:
    """Connection that delivers a fixed list of messages and records what is sent"""

    remote_address = ('127.0.0.1', 54321)

    def __init__(self, messages=()):
        self._messages = [json.dumps(m) for m in messages]
        self.sent = []

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._messages:
            raise StopAsyncIteration
        return self._messages.pop(0)

    async def send(self, message):
        self.sent.append(json.loads(message))


class _Item:
    """Item with a value, a configuration and method triggers"""

    def __init__(self, path, conf, value=1):
        self.conf = conf
        self.value = value
        self.property = types.SimpleNamespace(path=path, name=path)
        self._triggers = []

    def __call__(self, value=None, *args):
        if value is None:
            return self.value
        self.value = value

    def get_method_triggers(self):
        return self._triggers

    def add_method_trigger(self, method):
        self._triggers.append(method)


def _make_protocol(items, default_acl='rw'):
    protocol = Protocol.__new__(Protocol)
    protocol.logger = logging.getLogger('test.wsacl')
    protocol.sv_acl = default_acl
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
    protocol.items = types.SimpleNamespace(return_item=items.get)
    protocol.logics = object()
    return protocol


def _items():
    return {
        'plain': _Item('plain', {}),
        'readonly': _Item('readonly', {'visu_acl': 'ro'}),
        'writable': _Item('writable', {'visu_acl': 'rw'}),
        'denied': _Item('denied', {'visu_acl': 'deny'}),
        'denied_acl': _Item('denied_acl', {'acl': 'deny'}),
        'denied_case': _Item('denied_case', {'visu_acl': 'Deny'}),
    }


class TestMonitorReadAcl(unittest.IsolatedAsyncioTestCase):
    async def _monitor(self, protocol, names):
        websocket = _Websocket([{'cmd': 'monitor', 'items': names}])
        await protocol.smartVISU_protocol_v4(websocket)
        return websocket.sent[0]['items']

    async def test_denied_items_are_left_out_of_the_initial_values(self):
        items = _items()
        answer = await self._monitor(_make_protocol(items), list(items) + ['denied.property.name'])
        self.assertEqual(['plain', 'readonly', 'writable'], [name for name, _ in answer])

    async def test_items_without_acl_follow_a_denying_default(self):
        items = _items()
        answer = await self._monitor(_make_protocol(items, default_acl='deny'), list(items))
        self.assertEqual(['readonly', 'writable'], [name for name, _ in answer])


class TestItemChangeReadAcl(unittest.IsolatedAsyncioTestCase):
    async def _queued_after_change(self, item):
        protocol = _make_protocol({})
        protocol.janus_queue = janus.Queue()
        protocol.update_visuitem(item, 'caller', 'source')
        return protocol.janus_queue.sync_q.qsize()

    async def test_changes_of_readable_items_are_passed_on(self):
        items = _items()
        for name in ('plain', 'readonly', 'writable'):
            with self.subTest(name):
                self.assertEqual(1, await self._queued_after_change(items[name]))

    async def test_changes_of_denied_items_are_not_passed_on(self):
        items = _items()
        for name in ('denied', 'denied_acl', 'denied_case'):
            with self.subTest(name):
                self.assertEqual(0, await self._queued_after_change(items[name]))


def _series_item(path, conf, update_due):
    """Item with a series method answering like the database plugin"""
    item = _Item(path, conf)

    def series(func, start, end='now', count=100, **kwargs):
        sid = f'{path}|{func}|{start}|{end}|{count}'
        params = {'item': path, 'func': func, 'start': start, 'end': end, 'sid': sid}
        return {'cmd': 'series', 'series': [[1, 2]], 'sid': sid, 'params': params, 'update': update_due}

    item.series = series
    return item


class TestSeriesReadAcl(unittest.IsolatedAsyncioTestCase):
    long_ago = datetime(2000, 1, 1, tzinfo=timezone.utc)

    async def _request(self, protocol, path):
        protocol.loop = asyncio.get_running_loop()
        protocol.sv_clients['127.0.0.1:54321'] = {'websocket': _Websocket()}
        data = {'item': path, 'series': 'avg', 'start': '1d'}
        return await protocol.prepare_series(data, '127.0.0.1:54321')

    async def test_readable_item_delivers_data_and_updates(self):
        protocol = _make_protocol({'a': _series_item('a', {'visu_acl': 'ro'}, self.long_ago)})
        self.assertEqual([[1, 2]], (await self._request(protocol, 'a'))['series'])
        self.assertIn('a|avg|1d|now|100', protocol.sv_update_series['127.0.0.1:54321'])

    async def test_denied_item_delivers_an_empty_series_without_updates(self):
        protocol = _make_protocol({'a': _series_item('a', {'visu_acl': 'deny'}, self.long_ago)})
        answer = await self._request(protocol, 'a')
        self.assertEqual({'cmd': 'series', 'sid': 'a|avg|1d|now|100', 'series': []}, answer)
        self.assertEqual({}, protocol.sv_update_series)

    async def test_updates_end_when_item_becomes_denied(self):
        item = _series_item('a', {}, self.long_ago)
        protocol = _make_protocol({'a': item})
        protocol.shtime = types.SimpleNamespace(now=lambda: datetime.now(timezone.utc))
        await self._request(protocol, 'a')
        self.assertEqual(1, len(protocol.update_series('127.0.0.1:54321')))

        item.conf['visu_acl'] = 'deny'
        self.assertEqual([], protocol.update_series('127.0.0.1:54321'))
        self.assertEqual({}, protocol.sv_update_series['127.0.0.1:54321'])


if __name__ == '__main__':
    unittest.main()
