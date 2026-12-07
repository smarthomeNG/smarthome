#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
diff_item_tree(): diff of the parsed item files against the live item tree.

Every test builds a real ``Items`` from YAML files in temp dirs, changes the files on disk and diffs
``Items._parse_item_tree()`` against it.
"""

import collections
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

import lib.item.item
import lib.item.items
import lib.plugin
from lib.item._internal._treediff import AttributeDelta, ItemChange, ItemChangeKind, ItemTreeDiff, diff_item_tree
from lib.item.items import Items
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
        self.items = self.sh.items

    def write_file(self, name, text):
        with open(os.path.join(self.items_dir, name + '.yaml'), 'w') as fh:
            fh.write('%YAML 1.1\n---\n' + text)

    def load(self):
        """Build the live tree from the files currently on disk."""
        with tempfile.TemporaryDirectory() as empty:
            self.items.load_itemdefinitions(self.env_dir, self.items_dir, empty, empty)

    def diff(self) -> ItemTreeDiff:
        """Diff the files currently on disk against the live tree."""
        return diff_item_tree(self.items._parse_item_tree({}), self.items)

    def summary(self, diff: ItemTreeDiff | None = None):
        """``[(kind, path)]`` of a diff, in diff order."""
        return [(c.kind.value, c.path) for c in (diff or self.diff()).changes]


class TestNewItems(_Base):
    def test_new_file_with_subtree_gives_one_new_root_with_descendants(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file(
            'b',
            'fresh:\n    type: foo\n    c1:\n        type: num\n        deep:\n            type: num\n    c2:\n        type: num\n',
        )

        diff = self.diff()

        self.assertEqual(
            (ItemChange('fresh', ItemChangeKind.NEW, descendants=('fresh.c1', 'fresh.c1.deep', 'fresh.c2')),),
            diff.changes,
        )
        self.assertEqual((), diff.errors)


class TestChangedItems(_Base):
    def test_new_file_adding_attributes_to_an_existing_item_gives_changed_with_deltas(self):
        self.write_file('a', 'top:\n    type: foo\n    visu_acl: ro\n')
        self.load()
        self.write_file('b', 'top:\n    visu_acl: rw\n    extra: 1\n')

        diff = self.diff()

        self.assertEqual(
            (
                ItemChange(
                    'top',
                    ItemChangeKind.CHANGED,
                    attributes=(AttributeDelta('extra', None, '1'), AttributeDelta('visu_acl', 'ro', 'rw')),
                ),
            ),
            diff.changes,
        )

    def test_attribute_missing_from_the_files_is_a_delta_to_none(self):
        self.write_file('a', 'top:\n    type: foo\n    note: hello\n')
        self.load()
        self.write_file('a', 'top:\n    type: foo\n')

        self.assertEqual((AttributeDelta('note', 'hello', None),), self.diff().changes[0].attributes)

    def test_list_attribute_change_is_reported(self):
        self.write_file('a', 'top:\n    type: foo\n    seq:\n        - a\n        - b\n')
        self.load()
        self.write_file('a', 'top:\n    type: foo\n    seq:\n        - a\n        - c\n')

        self.assertEqual((AttributeDelta('seq', ['a', 'b'], ['a', 'c']),), self.diff().changes[0].attributes)

    def test_files_merging_into_the_same_item_give_no_change_when_nothing_changed_on_disk(self):
        self.write_file('aaa', 'top:\n    type: foo\n    x:\n        type: num\n        visu_acl: ro\n')
        self.write_file('zzz', 'top:\n    x:\n        visu_acl: rw\n')
        self.load()

        self.assertEqual((), self.diff().changes)

    def test_new_child_under_an_existing_container_is_new_and_the_container_is_not_changed(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file('b', 'top:\n    kid:\n        type: num\n')

        self.assertEqual([('new', 'top.kid')], self.summary())

    def test_unchanged_files_give_no_changes(self):
        self.write_file('a', 'top:\n    type: foo\n    c:\n        type: num\n        seq:\n            - 1\n')
        self.load()

        self.assertEqual((), self.diff().changes)

    def test_changes_are_ordered_by_path(self):
        self.write_file('a', 'm:\n    type: foo\n    x: 1\nb:\n    type: foo\n    x: 1\n')
        self.load()
        self.write_file('a', 'm:\n    type: foo\n    x: 2\nb:\n    type: foo\n    x: 2\nz:\n    type: foo\n')

        self.assertEqual([('changed', 'b'), ('changed', 'm'), ('new', 'z')], self.summary())

    def test_parsed_attribute_name_that_yaml_reads_as_a_bool_is_reported_as_text(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file('a', 'top:\n    type: foo\n    note: x\n    y: 1\n')

        self.assertEqual(('True', 'note'), tuple(d.name for d in self.diff().changes[0].attributes))


class TestRemovedItems(_Base):
    def test_item_deleted_from_its_file_is_removed_at_the_topmost_item_with_descendants(self):
        self.write_file(
            'a',
            'keep:\n    type: foo\ngone:\n    type: foo\n    c1:\n        type: num\n        deep:\n            type: num\n    c2:\n        type: num\n',
        )
        self.load()
        self.write_file('a', 'keep:\n    type: foo\n')

        self.assertEqual(
            (ItemChange('gone', ItemChangeKind.REMOVED, descendants=('gone.c1', 'gone.c1.deep', 'gone.c2')),),
            self.diff().changes,
        )

    def test_removed_child_of_a_kept_container_is_the_root(self):
        self.write_file('a', 'top:\n    type: foo\n    kid:\n        type: num\n        sub:\n            type: num\n')
        self.load()
        self.write_file('a', 'top:\n    type: foo\n')

        self.assertEqual([('removed', 'top.kid')], self.summary())

    def test_runtime_item_without_file_is_not_removed(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.items.create_item('top.rt', {'type': 'num'}, persist=False)
        self.items.create_item('rtroot', {'type': 'foo'}, persist=False)

        self.assertEqual((), self.diff().changes)

    def test_environment_item_is_not_removed_when_missing_from_the_env_files(self):
        with open(os.path.join(self.env_dir, 'env.yaml'), 'w') as fh:
            fh.write('%YAML 1.1\n---\nenv_top:\n    type: foo\n')
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        os.remove(os.path.join(self.env_dir, 'env.yaml'))

        self.assertEqual((), self.diff().changes)

    def test_runtime_child_below_a_removed_item_is_not_listed(self):
        self.write_file('a', 'gone:\n    type: foo\n    c:\n        type: num\n')
        self.load()
        self.items.create_item('gone.rt', {'type': 'num'}, persist=False)
        self.write_file('a', 'other:\n    type: foo\n')

        self.assertEqual(
            [
                ItemChange('gone', ItemChangeKind.REMOVED, descendants=('gone.c',)),
                ItemChange('other', ItemChangeKind.NEW),
            ],
            list(self.diff().changes),
        )

    def test_item_created_with_persist_and_reparsed_is_unchanged(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.items.create_item('top.made', {'type': 'num', 'flag': True, 'count': 5, 'seq': ['a', 1]})

        self.assertEqual((), self.diff().changes)


class TestErrorsAndDigest(_Base):
    def test_parse_errors_are_copied_to_the_diff(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        self.write_file('broken', 'oops:\n    type: [unclosed\n')

        diff = self.diff()

        self.assertEqual(['broken.yaml'], [e.filename for e in diff.errors])

    def test_same_tree_twice_gives_the_same_digest(self):
        self.write_file('a', 'top:\n    type: foo\n    x: 1\n')
        self.load()
        self.write_file('a', 'top:\n    type: foo\n    x: 2\nfresh:\n    type: foo\n')

        first, second = self.diff(), self.diff()

        self.assertEqual(first.digest, second.digest)
        self.assertRegex(first.digest, r'^[0-9a-f]{64}$')

    def test_no_changes_digest_differs_from_a_change_digest(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        unchanged = self.diff().digest
        self.write_file('b', 'fresh:\n    type: foo\n')

        self.assertNotEqual(unchanged, self.diff().digest)

    def test_any_change_of_the_diff_changes_the_digest(self):
        self.write_file('a', 'top:\n    type: foo\n    x: 1\n')
        self.load()
        digests = set()
        for value in ('2', '3'):
            self.write_file('a', f'top:\n    type: foo\n    x: {value}\n')
            digests.add(self.diff().digest)
        self.write_file('a', 'top:\n    type: foo\n    x: 3\n    z: 1\n')
        digests.add(self.diff().digest)

        self.assertEqual(3, len(digests))

    def test_parse_errors_change_the_digest(self):
        self.write_file('a', 'top:\n    type: foo\n')
        self.load()
        clean = self.diff().digest
        self.write_file('broken', 'oops:\n    type: [unclosed\n')

        self.assertNotEqual(clean, self.diff().digest)

    def test_of_kind_filters_in_diff_order(self):
        self.write_file('a', 'm:\n    type: foo\n    x: 1\ngone:\n    type: foo\n')
        self.load()
        self.write_file('a', 'm:\n    type: foo\n    x: 2\nz:\n    type: foo\n')

        diff = self.diff()

        self.assertEqual(['z'], [c.path for c in diff.of_kind(ItemChangeKind.NEW)])
        self.assertEqual(['m'], [c.path for c in diff.of_kind(ItemChangeKind.CHANGED)])
        self.assertEqual(['gone'], [c.path for c in diff.of_kind(ItemChangeKind.REMOVED)])


if __name__ == '__main__':
    unittest.main(verbosity=2)
