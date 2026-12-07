#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
``Items.plan_item_sync()`` / ``Items.sync_new_items()``: new items from the item files are created in the
live tree without a restart, behaving like a restart for them; changed and removed items are left alone.

Every test builds a real ``Items`` from YAML files in temp dirs and edits the files on disk afterwards.
``sh.trigger`` runs triggered callables inline, so initial evals have run when ``sync_new_items()`` returns.
"""

import collections
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

import lib.item.item
import lib.item.items
import lib.plugin
from lib.item._internal._treediff import ItemChangeKind, ItemSyncResult, ItemTreeChangedError, ItemTreeParseError
from lib.item.items import Items, ItemOperationBusyError
from lib.item.structs import Structs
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
        self.sh.trigger = self._run_inline
        self.items = self.sh.items

    def _run_inline(self, name, obj=None, by='Logic', source=None, value=None, dest=None, prio=3, dt=None):
        if obj is not None:
            obj(**(value or {}))

    def write_file(self, name, text):
        with open(os.path.join(self.items_dir, name + '.yaml'), 'w') as fh:
            fh.write('%YAML 1.1\n---\n' + text)

    def load(self):
        """Build the live tree from the files currently on disk."""
        with tempfile.TemporaryDirectory() as empty:
            self.items.load_itemdefinitions(self.env_dir, self.items_dir, empty, empty)

    def live(self, path):
        return self.items.return_item(path)


class TestSyncNewItems(_Base):
    def test_new_file_item_goes_live_with_its_attributes_and_filename(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file('b', 'fresh:\n    type: num\n    note: hello\n')

        plan = self.items.plan_item_sync()
        self.assertEqual([('fresh', ItemChangeKind.NEW)], [(c.path, c.kind) for c in plan.changes])

        result = self.items.sync_new_items()

        self.assertEqual(ItemSyncResult(created=('fresh',), not_created=(), errors=()), result)
        fresh = self.live('fresh')
        self.assertEqual('hello', fresh.conf['note'])
        self.assertEqual('b', fresh._filename)
        self.assertIs(fresh, getattr(self.sh, 'fresh'))

    def test_new_item_runs_its_initial_eval(self):
        self.write_file('a', 'top:\n    type: num\n')
        self.load()
        self.write_file('b', 'doubled:\n    type: num\n    eval: 21 * 2\n    eval_trigger: top\n')

        self.items.sync_new_items()

        self.assertEqual(42, self.live('doubled')())

    def test_existing_item_with_wildcard_eval_trigger_is_wired_to_the_new_item(self):
        self.write_file(
            'a', 'room:\n    type: foo\nsum:\n    type: num\n    eval: value\n    eval_trigger: room.*.temp\n'
        )
        self.load()
        self.write_file('b', 'room:\n    kitchen:\n        type: foo\n        temp:\n            type: num\n')

        self.items.sync_new_items()
        self.live('room.kitchen.temp')(21)

        self.assertEqual(21, self.live('sum')())

    def test_new_child_added_to_an_existing_file_is_created_below_its_live_parent(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file(
            'a', 'top:\n    type: foo\n    child:\n        type: num\n        deep:\n            type: num\n'
        )

        result = self.items.sync_new_items()

        self.assertEqual(('top.child', 'top.child.deep'), result.created)
        self.assertIn(self.live('top.child'), self.live('top').return_children())
        self.assertIs(self.live('top.child'), self.live('top').child)
        self.assertEqual('a', self.live('top.child')._filename)

    def test_new_items_refer_to_each_other(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file('b', 'src:\n    type: num\nmirror:\n    type: num\n    eval: value\n    eval_trigger: src\n')

        self.items.sync_new_items()
        self.live('src')(7)

        self.assertEqual(7, self.live('mirror')())

    def test_second_sync_finds_nothing_to_do(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file('b', 'fresh:\n    type: num\n    sub:\n        type: num\n')
        self.items.sync_new_items()

        self.assertEqual((), self.items.plan_item_sync().changes)
        self.assertEqual(ItemSyncResult((), (), ()), self.items.sync_new_items())


class TestChangedAndRemovedAreLeftAlone(_Base):
    def test_changed_and_removed_items_stay_as_they_are(self):
        self.write_file('a', 'keep:\n    type: num\n    note: old\ngone:\n    type: num\n')
        self.load()
        self.write_file('a', 'keep:\n    type: num\n    note: new\n')
        self.write_file('b', 'fresh:\n    type: num\n')
        plan = self.items.plan_item_sync()
        self.assertEqual(
            {ItemChangeKind.NEW, ItemChangeKind.CHANGED, ItemChangeKind.REMOVED}, {c.kind for c in plan.changes}
        )

        result = self.items.sync_new_items()

        self.assertEqual(('fresh',), result.created)
        self.assertEqual('old', self.live('keep').conf['note'])
        self.assertIsNotNone(self.live('gone'))
        after = self.items.plan_item_sync()
        self.assertEqual({ItemChangeKind.CHANGED, ItemChangeKind.REMOVED}, {c.kind for c in after.changes})

    def test_nothing_is_written_to_the_item_files(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file('b', 'fresh:\n    type: num\n')
        before = sorted(os.listdir(self.items_dir))

        self.items.sync_new_items()

        self.assertEqual(before, sorted(os.listdir(self.items_dir)))


class TestRefusals(_Base):
    def test_broken_file_refuses_and_creates_nothing(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file('b', 'fresh:\n    type: num\n')
        self.write_file('broken', 'oops: [unclosed\n')

        with self.assertRaises(ItemTreeParseError) as ctx:
            self.items.sync_new_items()

        self.assertEqual(1, len(ctx.exception.errors))
        self.assertEqual('broken.yaml', os.path.basename(ctx.exception.errors[0].filename))
        self.assertIsNone(self.live('fresh'))

    def test_changed_files_since_the_plan_refuse_and_create_nothing(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file('b', 'fresh:\n    type: num\n')
        digest = self.items.plan_item_sync().digest
        self.write_file('c', 'sneaked_in:\n    type: num\n')

        with self.assertRaises(ItemTreeChangedError) as ctx:
            self.items.sync_new_items(expected_digest=digest)

        self.assertEqual(digest, ctx.exception.expected)
        self.assertEqual(self.items.plan_item_sync().digest, ctx.exception.actual)
        self.assertIsNone(self.live('fresh'))
        self.assertIsNone(self.live('sneaked_in'))

    def test_matching_digest_applies_the_sync(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file('b', 'fresh:\n    type: num\n')

        result = self.items.sync_new_items(expected_digest=self.items.plan_item_sync().digest)

        self.assertEqual(('fresh',), result.created)

    def test_structural_operation_in_progress_refuses_with_busy_error(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file('b', 'fresh:\n    type: num\n')
        holding, release = threading.Event(), threading.Event()

        def hold_lock():
            with self.items._operation_lock.hold('rename_item(other)'):
                holding.set()
                release.wait(timeout=10)

        thread = threading.Thread(target=hold_lock)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(release.set)
        self.assertTrue(holding.wait(timeout=10))

        with self.assertRaises(ItemOperationBusyError):
            self.items.sync_new_items()

        self.assertIsNone(self.live('fresh'))
        self.assertEqual(('fresh',), tuple(c.path for c in self.items.plan_item_sync().changes))


class TestBestEffortConstruction(_Base):
    def test_erroneous_child_is_not_created_but_its_siblings_are(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file(
            'b',
            'fresh:\n    type: foo\n    good:\n        type: num\n    bad:\n        type: nonsense\n    other:\n        type: str\n',
        )

        result = self.items.sync_new_items()

        self.assertEqual(('fresh', 'fresh.good', 'fresh.other'), result.created)
        self.assertEqual(('fresh.bad',), result.not_created)
        self.assertEqual((), result.errors)

    def test_root_name_collision_is_an_error_and_the_other_roots_are_created(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file('b', 'items:\n    type: num\n    sub:\n        type: num\nfresh:\n    type: num\n')

        result = self.items.sync_new_items()

        self.assertEqual(('fresh',), result.created)
        self.assertEqual(('items', 'items.sub'), result.not_created)
        self.assertEqual(['items'], [e.path for e in result.errors])
        self.assertIsNone(self.live('items'))
        self.assertIsNotNone(self.live('fresh'))

    def test_root_with_invalid_type_is_reported_and_the_other_roots_are_created(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file('b', 'broken_root:\n    type: nonsense\nfresh:\n    type: num\n')

        result = self.items.sync_new_items()

        self.assertEqual(('fresh',), result.created)
        self.assertEqual(('broken_root',), result.not_created)
        self.assertEqual(['broken_root'], [e.path for e in result.errors])
        self.assertIsNone(self.live('broken_root'))
