#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for modules/admin/api_items.py's ItemsSyncController (``GET/POST /api/items/sync``).

Calls the controller methods directly (not through CherryPy dispatch). A real ``Items`` is loaded from YAML
files in temp dirs; the files are edited on disk after loading, as a user does between page load and sync.
"""

import collections
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

import cherrypy

import lib.item.item
import lib.item.items
import lib.plugin
from lib.item.items import Items
from lib.item.structs import Structs
from modules.admin.api_items import ItemsSyncController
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
    lib.plugin._plugins_instance = None
    lib.plugin.Plugins._plugins = []
    Structs._struct_definitions = collections.OrderedDict()
    Structs._finalized_structs = []


class _Base(unittest.TestCase):
    def setUp(self):
        _reset()
        self.addCleanup(_reset)
        self.items_tmp = tempfile.TemporaryDirectory()
        self.env_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.items_tmp.cleanup)
        self.addCleanup(self.env_tmp.cleanup)
        self.items_dir = self.items_tmp.name + os.sep
        self.env_dir = self.env_tmp.name + os.sep
        self.sh = MockSmartHome()
        self.sh._items_dir = self.items_dir
        self.sh._env_dir = self.env_dir
        self.sh._created_items_file = 'created'
        self.sh.trigger = lambda *args, **kwargs: None
        module = MagicMock()
        module._sh = self.sh
        self.controller = ItemsSyncController(module)

    def write_file(self, name, text):
        with open(os.path.join(self.items_dir, name + '.yaml'), 'w') as fh:
            fh.write('%YAML 1.1\n---\n' + text)

    def load(self):
        """Build the live tree from the files currently on disk."""
        with tempfile.TemporaryDirectory() as empty:
            self.sh.items.load_itemdefinitions(self.env_dir, self.items_dir, empty, empty)

    def plan(self):
        """GET /api/items/sync as a dict."""
        return json.loads(self.controller.read())

    def post(self, data):
        """Run POST /api/items/sync with ``data`` as JSON body; returns the controller's return value."""
        return self.post_raw(json.dumps(data).encode('utf-8'))

    def post_raw(self, raw):
        """Run POST /api/items/sync with ``raw`` bytes as request body."""
        body = MagicMock()
        body.read.return_value = raw
        request = MagicMock()
        request.body = body
        with patch.object(cherrypy, 'request', request):
            return self.controller.add()

    def assert_json_bytes(self, raw):
        """CherryPy encodes only ``text/*`` bodies: a handler answering ``application/json`` must return bytes."""
        self.assertEqual('application/json', cherrypy.response.headers['Content-Type'])
        self.assertIsInstance(raw, bytes)


class TestPlan(_Base):
    def test_get_returns_digest_and_all_kinds(self):
        self.write_file('a', 'keep:\n    type: num\n    cycle: 5\ngone:\n    type: bool\n')
        self.load()
        self.write_file(
            'a', 'keep:\n    type: num\n    cycle: 7\nfresh:\n    type: str\n    child:\n        type: num\n'
        )

        plan = self.plan()

        self.assertEqual({'digest', 'errors', 'new', 'changed', 'removed'}, set(plan))
        self.assertIsInstance(plan['digest'], str)
        self.assertEqual([], plan['errors'])
        self.assertEqual([{'path': 'fresh', 'attributes': [], 'descendants': ['fresh.child']}], plan['new'])
        self.assertEqual(
            [{'path': 'keep', 'attributes': [{'name': 'cycle', 'old': '5', 'new': '7'}], 'descendants': []}],
            plan['changed'],
        )
        self.assertEqual([{'path': 'gone', 'attributes': [], 'descendants': []}], plan['removed'])

    def test_get_reports_file_errors(self):
        self.write_file('a', 'keep:\n    type: num\n')
        self.load()
        self.write_file('broken', 'oops: [unclosed\n')

        plan = self.plan()

        self.assertEqual(1, len(plan['errors']))
        self.assertEqual({'filename', 'message', 'path'}, set(plan['errors'][0]))
        self.assertIn('broken', plan['errors'][0]['filename'])

    def test_get_changes_nothing(self):
        self.write_file('a', 'keep:\n    type: num\n')
        self.load()
        self.write_file('a', 'keep:\n    type: num\nfresh:\n    type: str\n')

        self.plan()

        self.assertIsNone(self.sh.items.return_item('fresh'))

    def test_get_without_differences_is_empty(self):
        self.write_file('a', 'keep:\n    type: num\n')
        self.load()

        plan = self.plan()

        self.assertEqual(([], [], [], []), (plan['errors'], plan['new'], plan['changed'], plan['removed']))


class TestApply(_Base):
    def test_post_with_current_digest_creates_new_items(self):
        self.write_file('a', 'keep:\n    type: num\n')
        self.load()
        self.write_file('a', 'keep:\n    type: num\nfresh:\n    type: str\n    child:\n        type: num\n')

        result = json.loads(self.post({'digest': self.plan()['digest']}))

        self.assertEqual({'created': ['fresh', 'fresh.child'], 'not_created': [], 'errors': []}, result)
        self.assertIsNotNone(self.sh.items.return_item('fresh.child'))

    def test_post_result_lists_items_that_could_not_be_created(self):
        self.write_file('a', 'keep:\n    type: num\n')
        self.load()
        self.write_file('a', 'keep:\n    type: num\nfresh:\n    type: nonsense\nother:\n    type: num\n')

        result = json.loads(self.post({'digest': self.plan()['digest']}))

        self.assertEqual(['other'], result['created'])
        self.assertEqual(['fresh'], result['not_created'])
        self.assertEqual(['fresh'], [error['path'] for error in result['errors']])
        self.assertEqual({'path', 'message'}, set(result['errors'][0]))


class TestApplyErrors(_Base):
    def setUp(self):
        super().setUp()
        self.write_file('a', 'keep:\n    type: num\n')
        self.load()
        self.write_file('a', 'keep:\n    type: num\nfresh:\n    type: str\n')
        self.addCleanup(self._reset_response_status)

    @staticmethod
    def _reset_response_status():
        cherrypy.response.status = 200

    def assert_rejected_with_400(self, raw):
        with self.assertRaises(cherrypy.HTTPError) as ctx:
            self.post_raw(raw)
        self.assertEqual(400, ctx.exception.status)
        self.assertIsNone(self.sh.items.return_item('fresh'))

    def test_post_with_broken_json_returns_400(self):
        self.assert_rejected_with_400(b'not json')

    def test_post_without_digest_returns_400(self):
        self.assert_rejected_with_400(b'{}')

    def test_post_with_empty_body_returns_400(self):
        self.assert_rejected_with_400(b'')

    def test_post_with_non_object_body_returns_400(self):
        self.assert_rejected_with_400(b'["abc"]')

    def test_post_with_non_string_digest_returns_400(self):
        self.assert_rejected_with_400(b'{"digest": 5}')
        self.assert_rejected_with_400(b'{"digest": null}')

    def test_post_with_stale_digest_returns_409_tree_changed(self):
        stale = self.plan()['digest']
        self.write_file('b', 'later:\n    type: num\n')

        raw = self.post({'digest': stale})
        self.assert_json_bytes(raw)
        body = json.loads(raw)

        self.assertEqual(409, cherrypy.response.status)
        self.assertEqual('tree_changed', body['error'])
        self.assertEqual(stale, body['expected'])
        self.assertEqual(self.plan()['digest'], body['actual'])
        self.assertIn('message', body)
        self.assertIsNone(self.sh.items.return_item('fresh'))

    def test_post_while_another_operation_runs_returns_409_busy(self):
        digest = self.plan()['digest']
        entered, release = threading.Event(), threading.Event()

        def hold():
            with self.sh.items._operation_lock.hold('test operation'):
                entered.set()
                release.wait(5)

        holder = threading.Thread(target=hold)
        holder.start()
        self.addCleanup(holder.join)
        self.addCleanup(release.set)
        entered.wait(5)

        raw = self.post({'digest': digest})
        self.assert_json_bytes(raw)
        body = json.loads(raw)

        self.assertEqual(409, cherrypy.response.status)
        self.assertEqual('busy', body['error'])
        self.assertIn('test operation', body['message'])
        self.assertIsNone(self.sh.items.return_item('fresh'))

    def test_post_with_broken_file_returns_422_with_file_errors(self):
        digest = self.plan()['digest']
        self.write_file('broken', 'oops: [unclosed\n')

        raw = self.post({'digest': digest})
        self.assert_json_bytes(raw)
        body = json.loads(raw)

        self.assertEqual(422, cherrypy.response.status)
        self.assertEqual('parse_errors', body['error'])
        self.assertEqual(1, len(body['errors']))
        self.assertEqual({'filename', 'message', 'path'}, set(body['errors'][0]))
        self.assertIsNone(self.sh.items.return_item('fresh'))


if __name__ == '__main__':
    unittest.main()
