#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Item._source_config: the normalized, struct-expanded config an item was built from
(without child dicts and ``_filename``). It must equal the attributes lib.config
parses for the same item from the item files, so a later diff of the parsed files
against the live tree sees no difference for an unchanged item.
"""

import collections
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

import lib.config
import lib.item.item
import lib.item.items
import lib.plugin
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


def parsed_attributes(items_dir, struct_dict=None):
    """{item path: attributes} of the item files in *items_dir*, as lib.config parses them (no child dicts, no ``_filename``)."""
    tree = lib.config.parse_itemsdir(
        items_dir + os.sep, collections.OrderedDict(), addfilenames=True, struct_dict=struct_dict
    )
    result = {}

    def walk(prefix, node):
        for name, value in node.items():
            if isinstance(value, dict):
                path = f'{prefix}.{name}' if prefix else name
                result[path] = {k: v for k, v in value.items() if not isinstance(v, dict) and k != '_filename'}
                walk(path, value)

    walk('', tree)
    return result


class _Base(unittest.TestCase):
    def setUp(self):
        _reset()
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.addCleanup(_reset)
        self.sh = MockSmartHome()
        self.sh._items_dir = self.tmpdir.name
        self.sh._created_items_file = 'created'
        self.items = self.sh.items

    def write_file(self, name, text):
        with open(os.path.join(self.tmpdir.name, name + '.yaml'), 'w') as fh:
            fh.write('%YAML 1.1\n---\n' + text)

    def load_from_files(self):
        with tempfile.TemporaryDirectory() as empty:
            self.items.load_itemdefinitions(empty + os.sep, self.tmpdir.name + os.sep, empty, empty)

    def live_snapshots(self):
        return {item.property.path: item._source_config for item in self.items.return_items()}

    def assert_snapshots_equal_parse(self):
        expected = parsed_attributes(self.tmpdir.name, self.items.structs._struct_definitions)
        self.assertEqual(expected, self.live_snapshots())


class TestSnapshotOfLoadedItems(_Base):
    def test_snapshot_equals_parsed_attributes(self):
        self.write_file(
            'a',
            'top:\n'
            '    type: foo\n'
            '    child:\n'
            '        type: num\n'
            '        visu_acl: rw\n'
            '        sqlite_database: 5\n'
            '        eval: sh.top.child() * 2\n'
            '        list_attr:\n'
            '            - one\n'
            '            - 2\n'
            '        grandchild:\n'
            '            type: bool\n',
        )

        self.load_from_files()

        self.assertEqual(['top', 'top.child', 'top.child.grandchild'], sorted(self.live_snapshots()))
        self.assert_snapshots_equal_parse()

    def test_snapshot_keeps_unprocessed_values_the_item_rewrites(self):
        self.write_file(
            'a',
            'top:\n'
            '    type: foo\n'
            '    src:\n'
            '        type: num\n'
            '    dst:\n'
            '        type: num\n'
            '        eval: sh.top.src()\n'
            '        eval_trigger: top.src\n',
        )

        self.load_from_files()

        self.assertEqual('top.src', self.items.return_item('top.dst')._source_config['eval_trigger'])
        self.assert_snapshots_equal_parse()

    def test_item_spanning_two_files_has_the_merged_attributes_later_file_winning(self):
        self.write_file(
            'aaa', 'top:\n    type: foo\n    x:\n        type: num\n        visu_acl: ro\n        only_a: 1\n'
        )
        self.write_file('zzz', 'top:\n    x:\n        visu_acl: rw\n        only_z: 2\n')

        self.load_from_files()

        snapshot = self.items.return_item('top.x')._source_config
        self.assertEqual('rw', snapshot['visu_acl'])
        self.assertEqual({'type', 'visu_acl', 'only_a', 'only_z'}, set(snapshot))
        self.assert_snapshots_equal_parse()


class TestSnapshotOfCreatedItems(_Base):
    def test_python_values_equal_the_reparse_of_the_persisted_file(self):
        self.items.create_item('top', {'type': 'foo'})
        self.items.create_item(
            'top.x', {'type': 'num', 'flag': True, 'count': 5, 'text': 'line one\nline two', 'seq': ['a', 1]}
        )

        self.assertEqual('True', self.items.return_item('top.x')._source_config['flag'])
        self.assert_snapshots_equal_parse()

    def test_struct_reference_is_expanded_like_the_reparse(self):
        struct = collections.OrderedDict({'type': 'num', 'sub': collections.OrderedDict({'type': 'bool'})})
        self.items.structs.add_struct_definition('', 'test.widget', struct)

        self.items.create_item('x', {'struct': 'test.widget', 'custom': 'kept'})

        self.assertEqual({'x', 'x.sub'}, set(self.live_snapshots()))
        self.assertEqual('num', self.items.return_item('x')._source_config['type'])
        self.assert_snapshots_equal_parse()

    def test_nested_child_config_gets_its_own_snapshot_without_the_child_dict(self):
        self.items.create_item('top', {'type': 'foo', 'sub': {'type': 'num', 'cycle': 30}})

        self.assertEqual({'type': 'foo'}, self.items.return_item('top')._source_config)
        self.assertEqual({'type': 'num', 'cycle': '30'}, self.items.return_item('top.sub')._source_config)


class TestSnapshotAfterEditAndRename(_Base):
    def test_edit_item_replaces_the_snapshot(self):
        item = self.items.create_item('x', {'type': 'num', 'old_attr': 'a'})

        self.items.edit_item(item, {'type': 'bool', 'new_attr': 7})

        self.assertEqual({'type': 'bool', 'new_attr': '7'}, item._source_config)
        self.assert_snapshots_equal_parse()

    def test_rename_item_keeps_the_snapshot(self):
        self.items.create_item('p', {'type': 'foo'})
        self.items.create_item('p.c', {'type': 'num', 'custom': 'v'})
        before = self.items.return_item('p.c')._source_config

        self.items.rename_item(self.items.return_item('p.c'), 'p.d')

        self.assertEqual(before, self.items.return_item('p.d')._source_config)
        self.assert_snapshots_equal_parse()


if __name__ == '__main__':
    unittest.main(verbosity=2)
