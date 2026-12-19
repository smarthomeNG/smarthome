#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for modules/admin/api_stream.py's StreamController.

Calls the controller's internal helpers and edit() directly (not through
the real CherryPy dispatch/HTTP layer or an actual SSE connection) - same
convention as test_api_items.py.

Coverage
--------
Stream tokens: mint/consume, single-use, expiry, purge of expired tokens,
    client id carried through.
Stream lifecycle: idle streams emit keepalive comments, a new stream of a
    client evicts that client's older streams, streams without client id
    and streams of other clients are left alone.
Item subscriptions: add registers a real method trigger, remove
    deregisters it, subscribing and a fired trigger enqueue the expected
    event shape.
Series subscriptions: add/remove bookkeeping, due-series polling enqueues
    the expected event shape and advances next_poll, also if there is no data
    to send.
edit(): PATCH applies add/removeItems and add/removeSeries; unknown
    connection id raises 404; addItems paths naming no item come back in
    unknownItems, but only once item definitions are loaded.
Startup subscriptions: addItems received before item definitions are loaded
    stay pending, get subscribed once loading is done, and still-unknown
    paths are pushed as an unknownItems event.
"""

import json
import os
import sys
import time
import unittest
from datetime import timedelta
from unittest.mock import MagicMock, call, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

import cherrypy

import lib.config
import lib.item.item
import lib.item.items
from lib.item.items import Items
import modules.admin.api_stream as api_stream
from modules.admin.api_stream import StreamController, StreamGrant
from tests.mock.core import MockSmartHome


def _reset():
    lib.item.items._items_instance = None
    lib.item.item._items_instance = None
    Items._Items__items = []
    Items._Items__item_dict = {}
    Items._children = []
    Items.plugin_attributes = {}
    Items.plugin_attribute_prefixes = {}
    Items.plugin_prefixes_tuple = None


def _item(sh, path, itype='num', **conf):
    c = {'type': itype}
    c.update(conf)
    i = lib.item.item.Item(sh, sh.items, path, c)
    sh.items.add_item(path, i)
    return i


class _Base(unittest.TestCase):
    def setUp(self):
        _reset()
        self.sh = MockSmartHome()
        self.sh.item_load_complete = True
        module = MagicMock()
        module._sh = self.sh
        module.shtime = self.sh.shtime
        self.controller = StreamController(module)
        self.controller.items = Items.get_instance()

    def tearDown(self):
        _reset()

    def _post_body(self, data):
        body = MagicMock()
        body.read.return_value = json.dumps(data).encode('utf-8')
        request = MagicMock()
        request.body = body
        return patch.object(cherrypy, 'request', request)

    def _edit(self, data, connection_id='conn-1'):
        """PATCH *data* onto *connection_id* (created if missing); return the decoded response."""
        self.controller._streams.setdefault(connection_id, StreamController._new_entry())
        with self._post_body(data):
            return json.loads(self.controller.edit(connection_id))

    def _edit_add_items(self, paths):
        return self._edit({'addItems': paths})


class TestStreamTokens(_Base):
    def test_minted_token_is_consumable_once(self):
        token = self.controller._mint_stream_token()

        grant = self.controller._consume_stream_token(token)
        assert grant is not None
        self.assertIsNone(grant.client_id)
        self.assertIsNone(self.controller._consume_stream_token(token))

    def test_unknown_token_is_rejected(self):
        self.assertIsNone(self.controller._consume_stream_token('does-not-exist'))

    def test_expired_token_is_rejected(self):
        token = self.controller._mint_stream_token()
        self.controller._stream_tokens[token] = StreamGrant(time.time() - 1)

        self.assertIsNone(self.controller._consume_stream_token(token))

    def test_minting_purges_expired_tokens(self):
        with patch.object(api_stream, 'STREAM_TOKEN_TTL', -1):
            for _ in range(3):
                self.controller._mint_stream_token()

        token = self.controller._mint_stream_token()

        self.assertEqual(list(self.controller._stream_tokens), [token])

    def test_token_carries_client_id(self):
        token = self.controller._mint_stream_token('page-1')

        grant = self.controller._consume_stream_token(token)
        assert grant is not None
        self.assertEqual(grant.client_id, 'page-1')


class TestStreamLifecycle(_Base):
    KEEPALIVE = ': keepalive\n\n'

    def setUp(self):
        super().setUp()
        for name, value in (('SERIES_POLL_INTERVAL', 0.01), ('STREAM_KEEPALIVE_INTERVAL', 0)):
            patcher = patch.object(api_stream, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _open(self, client_id=None):
        """Open a stream generator and consume its initial 'connection' event."""
        gen = self.controller._stream_generator(client_id)
        self.assertIn('event: connection', next(gen))
        self.addCleanup(gen.close)
        return gen

    def test_idle_stream_emits_keepalive_comment(self):
        gen = self._open()

        self.assertEqual(next(gen), self.KEEPALIVE)

    def test_new_stream_of_same_client_ends_the_older_one(self):
        old = self._open('page-1')
        self._open('page-1')

        with self.assertRaises(StopIteration):
            next(old)
        self.assertEqual(len(self.controller._streams), 1)

    def test_evicted_stream_releases_its_item_triggers(self):
        item = _item(self.sh, 'a.b')
        old = self._open('page-1')
        (entry,) = self.controller._streams.values()
        self.controller._add_item_subscription(entry, 'a.b')
        self._open('page-1')

        with self.assertRaises(StopIteration):
            next(old)
        self.assertEqual(item._Item__methods_to_trigger, [])

    def test_streams_of_other_clients_are_kept(self):
        first = self._open('page-1')
        self._open('page-2')

        self.assertEqual(next(first), self.KEEPALIVE)
        self.assertEqual(len(self.controller._streams), 2)

    def test_streams_without_client_id_are_kept(self):
        first = self._open()
        self._open()

        self.assertEqual(next(first), self.KEEPALIVE)
        self.assertEqual(len(self.controller._streams), 2)


class TestItemSubscriptions(_Base):
    def setUp(self):
        super().setUp()
        self.entry = StreamController._new_entry()

    def test_add_subscription_registers_a_method_trigger(self):
        item = _item(self.sh, 'a')

        self.assertTrue(self.controller._add_item_subscription(self.entry, 'a'))
        self.assertEqual(len(item.get_method_triggers()), 1)

    def test_add_subscription_for_unknown_item_fails(self):
        self.assertFalse(self.controller._add_item_subscription(self.entry, 'does.not.exist'))
        self.assertEqual(self.entry['triggers'], {})

    def test_remove_subscription_deregisters_the_trigger(self):
        item = _item(self.sh, 'a')
        self.controller._add_item_subscription(self.entry, 'a')

        self.controller._remove_item_subscription(self.entry, 'a')

        self.assertEqual(item.get_method_triggers(), [])
        self.assertNotIn('a', self.entry['triggers'])

    def test_trigger_fire_enqueues_item_event(self):
        item = _item(self.sh, 'a')
        self.controller._add_item_subscription(self.entry, 'a')
        self.assertEqual(self.entry['queue'].get_nowait()['value'], 0)

        item(42, 'test_caller')

        event = self.entry['queue'].get_nowait()
        self.assertEqual(event['type'], 'item')
        self.assertEqual(event['path'], 'a')
        self.assertEqual(event['value'], 42)
        self.assertEqual(event['last_update_by'], 'test_caller:None')
        self.assertEqual(event['last_change_by'], 'test_caller:None')
        self.assertIsNotNone(event['last_change'])
        self.assertIsNotNone(event['last_update'])


class TestSeriesSubscriptions(_Base):
    def setUp(self):
        super().setUp()
        self.entry = StreamController._new_entry()

    def test_add_series_subscription_stores_params(self):
        self.controller._add_series_subscription(
            self.entry, {'sid': 's1', 'item': 'a', 'series': 'avg', 'start': '48h', 'end': 'now', 'count': 10}
        )

        self.assertIn('s1', self.entry['series'])
        self.assertEqual(self.entry['series']['s1']['item'], 'a')
        self.assertIsNone(self.entry['series']['s1']['next_poll'])

    def test_add_series_subscription_without_sid_is_ignored(self):
        self.assertFalse(self.controller._add_series_subscription(self.entry, {'item': 'a'}))
        self.assertEqual(self.entry['series'], {})

    def test_remove_series_subscription(self):
        self.controller._add_series_subscription(self.entry, {'sid': 's1', 'item': 'a'})

        self.controller._remove_series_subscription(self.entry, 's1')

        self.assertNotIn('s1', self.entry['series'])

    def test_poll_due_series_enqueues_reply_and_advances_next_poll(self):
        item = _item(self.sh, 'a')
        update_at = self.sh.shtime.now() + timedelta(seconds=100)
        item.series = MagicMock(return_value={'update': update_at, 'series': [[0, 1]]})
        connection_id = 'conn-1'
        self.controller._streams[connection_id] = self.entry
        self.controller._add_series_subscription(
            self.entry, {'sid': 's1', 'item': 'a', 'series': 'avg', 'start': '48h', 'end': 'now', 'count': 10}
        )

        self.controller._poll_due_series(connection_id, self.entry['queue'])

        event = self.entry['queue'].get_nowait()
        self.assertEqual(event['type'], 'series')
        self.assertEqual(event['sid'], 's1')
        self.assertEqual(event['series'], [[0, 1]])
        item.series.assert_called_once_with('avg', '48h', 'now', 10)
        self.assertEqual(self.entry['series']['s1']['next_poll'], update_at)
        self.assertGreater(self.entry['series']['s1']['next_poll'], self.sh.shtime.now())

    def test_every_poll_asks_for_the_whole_period(self):
        series = MagicMock(
            side_effect=lambda *args: {'update': self.controller.module.shtime.now(), 'series': [[0, 1]]}
        )
        self._item_with_series(series)
        self.controller._streams['conn-1'] = self.entry
        self.controller._add_series_subscription(
            self.entry, {'sid': 's1', 'item': 'a', 'series': 'avg', 'start': '48h', 'end': 'now', 'count': 10}
        )

        for _ in range(2):
            self.controller._poll_due_series('conn-1', self.entry['queue'])

        self.assertEqual(series.call_args_list, [call('avg', '48h', 'now', 10)] * 2)

    def _poll_twice(self, item_path):
        """Poll the series subscription of *item_path* twice; it must be left waiting, with nothing to send."""
        connection_id = 'conn-1'
        self.controller._streams[connection_id] = self.entry
        self.controller._add_series_subscription(self.entry, {'sid': 's1', 'item': item_path})

        self.controller._poll_due_series(connection_id, self.entry['queue'])
        self.controller._poll_due_series(connection_id, self.entry['queue'])

        self.assertGreater(self.entry['series']['s1']['next_poll'], self.controller.module.shtime.now())
        self.assertTrue(self.entry['queue'].empty())

    def _item_with_series(self, series):
        """Create item ``a`` with *series* standing in for the database plugin's method."""
        item = _item(self.sh, 'a')
        patcher = patch.object(item, 'series', series, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_empty_reply_is_not_polled_again_at_once(self):
        series = MagicMock(return_value=None)
        self._item_with_series(series)

        self._poll_twice('a')

        series.assert_called_once()

    def test_failing_query_is_not_polled_again_at_once(self):
        series = MagicMock(side_effect=RuntimeError('database gone'))
        self._item_with_series(series)

        self._poll_twice('a')

        series.assert_called_once()

    def test_item_without_series_is_not_polled_again_at_once(self):
        _item(self.sh, 'a')

        self._poll_twice('a')

    def test_missing_item_is_not_polled_again_at_once(self):
        self._poll_twice('does.not.exist')

    def test_poll_due_series_skips_not_yet_due(self):
        item = _item(self.sh, 'a')
        item.series = MagicMock()
        connection_id = 'conn-1'
        self.controller._streams[connection_id] = self.entry
        self.controller._add_series_subscription(self.entry, {'sid': 's1', 'item': 'a'})
        self.entry['series']['s1']['next_poll'] = self.sh.shtime.now() + timedelta(seconds=100)

        self.controller._poll_due_series(connection_id, self.entry['queue'])

        item.series.assert_not_called()
        self.assertTrue(self.entry['queue'].empty())


class TestLazyItemsResolution(_Base):
    """Items.get_instance() returns None at module construction time (Items
    isn't created yet during startup) - self.items must resolve lazily on
    first request, not get cached as None forever from __init__."""

    def test_edit_resolves_items_when_none_at_construction(self):
        self.controller.items = None
        item = _item(self.sh, 'a')
        connection_id = 'conn-1'
        self.controller._streams[connection_id] = StreamController._new_entry()

        with self._post_body({'addItems': ['a']}):
            self.controller.edit(connection_id)

        self.assertEqual(len(item.get_method_triggers()), 1)


class TestEdit(_Base):
    def test_edit_unknown_connection_raises_404(self):
        with self.assertRaises(cherrypy.HTTPError) as ctx:
            self.controller.edit('does-not-exist')
        self.assertEqual(ctx.exception.status, 404)

    def test_edit_applies_add_and_remove_items(self):
        item_a = _item(self.sh, 'a')
        item_b = _item(self.sh, 'b')
        connection_id = 'conn-1'
        entry = StreamController._new_entry()
        self.controller._streams[connection_id] = entry
        self.controller._add_item_subscription(entry, 'a')

        with self._post_body({'addItems': ['b'], 'removeItems': ['a']}):
            result = json.loads(self.controller.edit(connection_id))

        self.assertEqual(result['result'], 'ok')
        self.assertNotIn('a', entry['triggers'])
        self.assertIn('b', entry['triggers'])
        self.assertEqual(item_a.get_method_triggers(), [])
        self.assertEqual(len(item_b.get_method_triggers()), 1)

    def test_edit_applies_add_and_remove_series(self):
        connection_id = 'conn-1'
        entry = StreamController._new_entry()
        entry['series']['old'] = {}
        self.controller._streams[connection_id] = entry

        with self._post_body(
            {
                'addSeries': [{'sid': 'new', 'item': 'a', 'series': 'avg', 'start': '48h', 'end': 'now', 'count': 10}],
                'removeSeries': ['old'],
            }
        ):
            self.controller.edit(connection_id)

        self.assertNotIn('old', entry['series'])
        self.assertIn('new', entry['series'])

    def test_edit_reports_unknown_items_once_items_are_loaded(self):
        _item(self.sh, 'a')

        result = self._edit_add_items(['a', 'gone.item'])

        self.assertEqual(result['result'], 'ok')
        self.assertEqual(result['unknownItems'], ['gone.item'])

    def test_edit_reports_no_unknown_items_before_items_are_loaded(self):
        self.sh.item_load_complete = False

        result = self._edit_add_items(['not.loaded.yet'])

        self.assertEqual(result['unknownItems'], [])


class TestStartupSubscriptions(_Base):
    """addItems that arrive before item definitions are loaded are kept and retried once loading is done."""

    def setUp(self):
        super().setUp()
        self.sh.item_load_complete = False

    def _finish_item_loading(self, *paths):
        items = [_item(self.sh, path) for path in paths]
        self.sh.item_load_complete = True
        self.controller._resolve_pending_items('conn-1')
        return items

    def test_subscription_made_during_startup_is_registered_once_items_load(self):
        self._edit_add_items(['a'])

        (item,) = self._finish_item_loading('a')

        self.assertEqual(len(item.get_method_triggers()), 1)

    def test_pending_path_still_unknown_after_loading_is_sent_as_event(self):
        self._edit_add_items(['a', 'gone.item'])

        self._finish_item_loading('a')

        events = self.controller._streams['conn-1']['queue']
        self.assertEqual(events.get_nowait()['path'], 'a')
        self.assertEqual(events.get_nowait(), {'type': 'unknownItems', 'paths': ['gone.item']})

    def test_pending_path_removed_before_loading_is_not_subscribed(self):
        self._edit_add_items(['a'])
        self._edit({'removeItems': ['a']})

        (item,) = self._finish_item_loading('a')

        self.assertEqual(item.get_method_triggers(), [])

    def test_pending_paths_wait_while_items_are_still_loading(self):
        self._edit_add_items(['a'])
        item = _item(self.sh, 'a')

        self.controller._resolve_pending_items('conn-1')
        self.assertEqual(item.get_method_triggers(), [])

        self.sh.item_load_complete = True
        self.controller._resolve_pending_items('conn-1')
        self.assertEqual(len(item.get_method_triggers()), 1)


if __name__ == '__main__':
    unittest.main()
