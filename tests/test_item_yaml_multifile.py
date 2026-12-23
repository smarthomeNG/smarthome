#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Item trees spread over several yaml files: loading them merges the files
into one tree, and persisted structural edits (rename) must leave every
file in a state that reloads to the same tree.
"""

import os
import sys
import tempfile
import unittest

from ruamel.yaml import YAML

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

import lib.item.item
import lib.item.items
import lib.plugin
from lib.item.items import Items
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


def load_item_types(items_dir):
    """Load *items_dir* into a fresh Items instance and return {path: type} of all loaded items."""
    _reset()
    sh = MockSmartHome()
    sh._items_dir = items_dir
    with tempfile.TemporaryDirectory() as empty:
        sh.items.load_itemdefinitions(empty + os.sep, items_dir + os.sep, empty, empty)
    return {item.property.path: item.type() for item in sh.items.return_items()}


def load_item_paths(items_dir):
    """Like load_item_types(), but only the sorted paths."""
    return sorted(load_item_types(items_dir))


class _MultiFileBase(unittest.TestCase):
    def setUp(self):
        _reset()
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.addCleanup(_reset)

    def write_file(self, name, text):
        with open(os.path.join(self.tmpdir.name, name + '.yaml'), 'w') as fh:
            fh.write('%YAML 1.1\n---\n' + text)


class TestLoadingNullNodes(_MultiFileBase):
    """A key without value (``b:``) in a later file is an empty node, not a replacement of the subtree an earlier file defined."""

    DEFINITION = 'a:\n    b:\n        type: num\n        x:\n            type: num\n'

    def test_null_node_in_a_later_file_keeps_the_subtree_of_an_earlier_file(self):
        self.write_file('fa', self.DEFINITION)
        self.write_file('fz', 'a:\n    b:\n')

        self.assertEqual(['a', 'a.b', 'a.b.x'], load_item_paths(self.tmpdir.name))

    def test_null_node_in_an_earlier_file_does_not_hide_the_subtree_of_a_later_file(self):
        self.write_file('fa', 'a:\n    b:\n')
        self.write_file('fz', self.DEFINITION)

        self.assertEqual(['a', 'a.b', 'a.b.x'], load_item_paths(self.tmpdir.name))


class TestRenameWithChildrenInOtherFiles(_MultiFileBase):
    """An item's children may be defined in other files than the item itself; a rename must carry them along."""

    def setUp(self):
        super().setUp()
        self.sh = MockSmartHome()
        self.sh._items_dir = self.tmpdir.name
        self.sh._created_items_file = 'created'
        self.items = self.sh.items
        self.items.create_item('p', {'type': 'num'}, filename='fa')
        self.items.create_item('p.c', {'type': 'num'}, filename='fb')
        self.items.create_item('p.c.g', {'type': 'num'}, filename='fb')
        self.items.create_item('t', {'type': 'num'}, filename='fa')

    def _live_paths(self):
        return sorted(item.property.path for item in self.items.return_items())

    def _live_types(self):
        return {item.property.path: item.type() for item in self.items.return_items()}

    def test_rename_keeps_the_tree_reloadable_when_children_live_in_another_file(self):
        self.items.rename_item(self.items.return_item('p'), 'q')

        self.assertEqual(['q', 'q.c', 'q.c.g', 't'], self._live_paths())
        self.assertEqual(self._live_types(), load_item_types(self.tmpdir.name))

    def test_move_under_another_parent_keeps_the_tree_reloadable(self):
        self.items.rename_item(self.items.return_item('p'), 't.p')

        self.assertEqual(['t', 't.p', 't.p.c', 't.p.c.g'], self._live_paths())
        self.assertEqual(self._live_types(), load_item_types(self.tmpdir.name))

    def test_rename_into_another_file_leaves_the_children_in_their_own_file(self):
        self.items.rename_item(self.items.return_item('p'), 'q', filename='fz')

        self.assertEqual('fz', self.items.return_item('q')._filename)
        self.assertEqual('fb', self.items.return_item('q.c')._filename)
        self.assertEqual(self._live_types(), load_item_types(self.tmpdir.name))

    def test_rename_into_the_file_that_holds_the_children_keeps_both_nodes(self):
        self.items.rename_item(self.items.return_item('p'), 'q', filename='fb')

        self.assertEqual(['q', 'q.c', 'q.c.g', 't'], self._live_paths())
        self.assertEqual(self._live_types(), load_item_types(self.tmpdir.name))


class TestRemovingTheLastChild(_MultiFileBase):
    """The parent of a moved or removed last child stays an item, in the live tree and after a reload."""

    def setUp(self):
        super().setUp()
        self.sh = MockSmartHome()
        self.sh._items_dir = self.tmpdir.name
        self.sh._created_items_file = 'created'
        self.items = self.sh.items
        self.items.create_item('a', {}, filename='fa')
        self.items.create_item('a.b', {'type': 'num'}, filename='fa')

    def test_moving_the_last_child_away_keeps_the_parent_after_a_reload(self):
        self.items.rename_item(self.items.return_item('a.b'), 'c')

        self.assertEqual(['a', 'c'], load_item_paths(self.tmpdir.name))

    def test_removing_the_last_child_keeps_the_parent_after_a_reload(self):
        self.items.remove_item(self.items.return_item('a.b'))

        self.assertEqual(['a'], load_item_paths(self.tmpdir.name))


class TestEmptiedContainerBranches(_MultiFileBase):
    """A file only holds ancestors of a moved or removed item as containers; those go with it, unless an item is defined there."""

    def setUp(self):
        super().setUp()
        self.sh = MockSmartHome()
        self.sh._items_dir = self.tmpdir.name
        self.sh._created_items_file = 'created'
        self.items = self.sh.items
        self.items.create_item('p', {'type': 'num'}, filename='fa')
        self.items.create_item('p.c', {'type': 'num'}, filename='fb')
        self.items.create_item('t', {'type': 'num'}, filename='fa')

    def _file_data(self, name):
        path = os.path.join(self.tmpdir.name, name + '.yaml')
        if not os.path.isfile(path):
            return {}
        with open(path) as fh:
            return YAML(typ='safe').load(fh) or {}

    def test_moving_the_child_away_removes_the_containers_it_leaves_empty(self):
        self.items.rename_item(self.items.return_item('p.c'), 't.c')

        self.assertNotIn('p', self._file_data('fb'))
        self.assertEqual({'p': 'num', 't': 'num', 't.c': 'num'}, load_item_types(self.tmpdir.name))

    def test_removing_the_child_removes_the_containers_it_leaves_empty(self):
        self.items.remove_item(self.items.return_item('p.c'))

        self.assertNotIn('p', self._file_data('fb'))
        self.assertEqual({'p': 'num', 't': 'num'}, load_item_types(self.tmpdir.name))

    def test_container_branch_of_a_file_that_still_holds_siblings_stays(self):
        self.items.create_item('p.d', {'type': 'num'}, filename='fb')

        self.items.rename_item(self.items.return_item('p.c'), 't.c')

        self.assertEqual({'d'}, set(self._file_data('fb')['p']))


class TestNullItemNodeGate(_MultiFileBase):
    """A file written by the core never holds a live item as a null node, whatever state the file was in before."""

    def setUp(self):
        super().setUp()
        self.sh = MockSmartHome()
        self.sh._items_dir = self.tmpdir.name
        self.sh._created_items_file = 'created'
        self.items = self.sh.items
        self.items.create_item('a', {'type': 'num'}, filename='fa')
        self.items.create_item('a.b', {'type': 'num'}, filename='fa')
        self.write_file('fa', 'a:\n    type: num\n    b:\n')

    def _file_data(self, name):
        with open(os.path.join(self.tmpdir.name, name + '.yaml')) as fh:
            return YAML(typ='safe').load(fh)

    def test_saving_a_file_turns_a_null_item_node_into_an_empty_item(self):
        self.items.create_item('a.c', {'type': 'num'}, filename='fa')

        self.assertEqual({}, self._file_data('fa')['a']['b'])

    def test_null_attribute_values_are_left_alone(self):
        self.write_file('fa', 'a:\n    type: num\n    name:\n    b:\n')

        self.items.create_item('a.c', {'type': 'num'}, filename='fa')

        self.assertIsNone(self._file_data('fa')['a']['name'])


class _SpanningBase(_MultiFileBase):
    """Loads item files as at startup and compares the live tree with the one after a restart."""

    def load(self, **files):
        """Write the item files (name -> yaml text) and load them as at startup."""
        for name, text in files.items():
            self.write_file(name, text)
        self._reload()

    def _reload(self):
        _reset()
        self.sh = MockSmartHome()
        self.sh._items_dir = self.tmpdir.name
        self.items = self.sh.items
        with tempfile.TemporaryDirectory() as empty:
            self.items.load_itemdefinitions(empty + os.sep, self.tmpdir.name + os.sep, empty, empty)

    def _text(self, name):
        with open(os.path.join(self.tmpdir.name, name + '.yaml')) as fh:
            return fh.read()

    def _data(self, name):
        return YAML(typ='safe').load(self._text(name))

    def _attributes(self):
        """{path: attributes} of all live items."""
        paths = [item.property.path for item in self.items.return_items()]
        return {path: dict(self.items.get_source_config(path)) for path in paths}

    def assert_restart_keeps_the_tree(self):
        live = self._attributes()
        self._reload()
        self.assertEqual(live, self._attributes())


class TestEditSpanningItem(_SpanningBase):
    """An item defined in several files: its edit form shows all attributes, an edit changes each one where it is defined."""

    def _config(self, path='a'):
        return self.items.current_config_for_edit(self.items.return_item(path))

    def _edit(self, config, path='a'):
        """Edit the item, then check that a restart gives the same attributes as the edit."""
        self.items.edit_item(self.items.return_item(path), config)
        self.assertEqual(config, self._config(path))
        live = dict(self.items.get_source_config(path))
        self._reload()
        self.assertEqual(live, self.items.get_source_config(path))

    def test_config_is_complete_if_the_last_file_only_holds_children(self):
        self.load(fa='a:\n    type: num\n    name: x\n', fz='a:\n    b:\n        type: num\n')

        self.assertEqual({'type': 'num', 'name': 'x'}, self._config())

    def test_config_merges_the_attributes_of_all_files_and_the_last_file_wins(self):
        self.load(fa='a:\n    type: num\n    name: x\n', fz='a:\n    name: z\n    remark: r\n')

        self.assertEqual({'type': 'num', 'name': 'z', 'remark': 'r'}, self._config())

    def test_config_leaves_out_a_null_node_of_a_child_defined_elsewhere(self):
        self.load(fa='a:\n    type: num\n    b:\n', fz='a:\n    b:\n        type: num\n')

        self.assertEqual({'type': 'num'}, self._config())
        self._edit({'type': 'str'})
        self.assertIsNotNone(self.items.return_item('a.b'))

    def test_edit_leaves_a_file_with_only_children_alone(self):
        self.load(fa='a:\n    type: num\n    name: x\n', fz='a:\n    b:\n        type: num\n')
        before = self._text('fz')

        self._edit({'type': 'str', 'remark': 'new'})

        self.assertEqual(before, self._text('fz'))
        self.assertEqual({'a': {'type': 'str', 'remark': 'new'}}, self._data('fa'))

    def test_edit_changes_each_attribute_in_the_file_defining_it(self):
        self.load(fa='a:\n    type: num\n    name: x\n', fz='a:\n    remark: r\n    my_attr: m\n')

        self._edit({'type': 'num', 'name': 'y', 'remark': 's', 'my_attr': 'm', 'my_new': 'n'})

        self.assertEqual({'a': {'type': 'num', 'name': 'y', 'my_new': 'n'}}, self._data('fa'))
        self.assertEqual({'a': {'remark': 's', 'my_attr': 'm'}}, self._data('fz'))

    def test_edit_of_an_attribute_defined_twice_changes_the_effective_definition(self):
        self.load(fa='a:\n    type: num\n    name: x\n', fz='a:\n    name: z\n')

        self._edit({'type': 'num', 'name': 'new'})

        self.assertEqual('x', self._data('fa')['a']['name'])
        self.assertEqual('new', self._data('fz')['a']['name'])

    def test_removed_attribute_is_removed_from_every_file(self):
        self.load(fa='a:\n    type: num\n    name: x\n', fz='a:\n    name: z\n    remark: r\n')

        self._edit({'type': 'num', 'remark': 'r'})

        self.assertNotIn('name', self._data('fa')['a'])
        self.assertNotIn('name', self._data('fz')['a'])

    def test_removing_all_attributes_of_a_file_keeps_the_item(self):
        self.load(fa='a:\n    type: num\n', fz='a:\n    remark: r\n')

        self._edit({'type': 'num'})

        self.assertEqual(['a'], load_item_paths(self.tmpdir.name))

    def test_list_continued_with_a_merge_marker_is_edited_as_one_list(self):
        self.load(fa='a:\n    type: num\n    my_list:\n    - one\n', fz="a:\n    my_list:\n    - 'merge*'\n    - two\n")

        self.assertEqual(['one', 'two'], self._config()['my_list'])
        self._edit({'type': 'num', 'my_list': ['one', 'three']})

    def test_continued_list_of_a_nested_item_is_edited_and_copied_as_one_list(self):
        self.load(
            fa='p:\n    a:\n        my_list:\n        - one\n',
            fz="p:\n    a:\n        my_list:\n        - 'merge*'\n        - two\n",
        )

        self.assertEqual(['one', 'two'], self.items.get_source_config('p.a')['my_list'])
        self.items.copy_item(self.items.return_item('p.a'), 'p.q')
        self.assertEqual(['one', 'two'], self.items.get_source_config('p.q')['my_list'])
        self._edit({'my_list': ['one', 'three']}, path='p.a')

    def test_list_continued_with_the_unique_marker_has_no_duplicates(self):
        self.load(
            fa='a:\n    my_list:\n    - one\n    - two\n',
            fz="a:\n    my_list:\n    - 'merge_unique*'\n    - two\n    - three\n",
        )

        self.assertEqual(['one', 'two', 'three'], self.items.get_source_config('a')['my_list'])
        self.assertEqual(['one', 'two', 'three'], self._config()['my_list'])
        self._edit({'my_list': ['one', 'four']})

    def test_list_marked_in_every_file_keeps_its_marker(self):
        self.load(
            fa="p:\n    a:\n        my_list:\n        - 'merge*'\n        - one\n",
            fz="p:\n    a:\n        my_list:\n        - 'merge*'\n        - two\n",
        )

        self.assertEqual(['merge*', 'one', 'two'], self._config('p.a')['my_list'])
        self.items.edit_item(self.items.return_item('p.a'), {'my_list': ['merge*', 'one', 'three']})
        self.assertEqual(['one', 'three'], self.items.return_item('p.a').conf['my_list'])
        self.assertEqual(['merge*', 'one', 'three'], self._config('p.a')['my_list'])
        self.assert_restart_keeps_the_tree()
        self.assertEqual(['one', 'three'], self.items.get_source_config('p.a')['my_list'])

    def test_unparsable_other_file_does_not_block_the_edit(self):
        self.load(fa='a:\n    type: num\n', fz='a: [\n')

        self.items.edit_item(self.items.return_item('a'), {'type': 'str'})

        self.assertEqual({'a': {'type': 'str'}}, self._data('fa'))

    def test_references_in_a_spanning_item_follow_a_rename(self):
        self.load(
            fa='a:\n    type: num\n    eval: sh.t()\n    eval_trigger: t\n',
            fz='a:\n    b:\n        type: num\nt:\n    type: num\n',
        )

        self.items.rename_item(self.items.return_item('t'), 'u')

        self.assertEqual({'type': 'num', 'eval': 'sh.u()', 'eval_trigger': 'u'}, self._data('fa')['a'])


class TestRemoveSpanningItem(_SpanningBase):
    """Removing an item removes its definition from every file."""

    def test_removed_tree_stays_removed_after_a_restart(self):
        self.load(
            fa='a:\n    type: num\n    b:\n        name: x\nt:\n    type: num\n',
            fz='a:\n    b:\n        type: num\nu:\n    type: num\n',
        )

        self.items.remove_item(self.items.return_item('a'), recursive=True)

        self.assertEqual(['t', 'u'], load_item_paths(self.tmpdir.name))

    def test_child_that_is_not_loaded_yet_stays_in_the_other_file(self):
        self.load(fa='a:\n    type: num\n', fz='a:\n    name: x\n')
        self.write_file('fa', 'a:\n    type: num\n    new:\n        type: num\n')

        self.items.remove_item(self.items.return_item('a'))

        self.assertEqual({'a': {'new': {'type': 'num'}}}, self._data('fa'))

    def test_remove_without_persist_changes_no_file(self):
        self.load(fa='a:\n    type: num\n', fz='a:\n    name: x\n')
        before = self._text('fa'), self._text('fz')

        self.items.remove_item(self.items.return_item('a'), persist=False)

        self.assertEqual(before, (self._text('fa'), self._text('fz')))


class TestRenameSpanningItem(_SpanningBase):
    """A renamed or moved item keeps all its attributes, wherever they are defined."""

    def _rename(self, new_path, path='a', filename=None):
        self.items.rename_item(self.items.return_item(path), new_path, filename=filename)
        self.assert_restart_keeps_the_tree()

    def test_rename_follows_in_every_file(self):
        self.load(fa='a:\n    type: num\n    name: x\n', fz='a:\n    name: z\n    b:\n        type: num\n')

        self._rename('q')

        self.assertEqual({'q': {'type': 'num', 'name': 'x'}}, self._data('fa'))
        self.assertEqual({'q': {'name': 'z', 'b': {'type': 'num'}}}, self._data('fz'))

    def test_move_under_a_parent_in_a_later_file_keeps_the_effective_values(self):
        self.load(
            fa='a:\n    type: num\n    name: x\n    b:\n        type: num\n        name: bx\n',
            fm='a:\n    name: z\n    b:\n        name: bz\n',
            fz='t:\n    type: num\n',
        )

        self._rename('t.a')

        self.assertEqual('z', self.items.get_source_config('t.a')['name'])
        self.assertEqual('bz', self.items.get_source_config('t.a.b')['name'])

    def test_move_into_a_given_file_leaves_files_with_only_children(self):
        self.load(fa='a:\n    type: num\n    name: x\n', fb='a:\n    b:\n        type: num\n', fc='a:\n    name: z\n')

        self._rename('q', filename='fz')

        self.assertEqual({'q': {'type': 'num', 'name': 'z'}}, self._data('fz'))
        self.assertEqual({'q': {'b': {'type': 'num'}}}, self._data('fb'))
        self.assertEqual(['fb.yaml', 'fz.yaml'], sorted(os.listdir(self.tmpdir.name)))

    def test_child_attributes_in_a_staying_file_keep_their_precedence(self):
        self.load(
            fa='a:\n    type: num\n    b:\n        type: num\n        name: old\n', fb='a:\n    b:\n        name: new\n'
        )

        self._rename('q', filename='fz')

        self.assertEqual('new', self.items.get_source_config('q.b')['name'])

    def test_rename_below_a_spanning_parent_keeps_the_item_in_its_files(self):
        self.load(
            fa='p:\n    type: num\n    c:\n        type: num\n',
            fz='p:\n    c:\n        name: x\n    d:\n        type: num\n',
        )

        self._rename('p.e', path='p.c')

        self.assertEqual({'type': 'num'}, self._data('fa')['p']['e'])
        self.assertEqual({'name': 'x'}, self._data('fz')['p']['e'])


class TestCopySpanningItem(_SpanningBase):
    """A copy has all attributes and children of the source, in one file."""

    FILES = {
        'fa': 'a:\n    type: num\n    name: x\n    my_list:\n    - one\n    b:\n        type: num\n',
        'fz': "a:\n    name: z\n    my_list:\n    - 'merge*'\n    - two\n    b:\n        name: bz\n    c:\n        type: num\n",
    }

    def test_copy_is_complete_and_leaves_the_source_alone(self):
        self.load(**self.FILES)

        self.items.copy_item(self.items.return_item('a'), 'q')

        self.assertEqual({'type': 'num', 'name': 'z', 'my_list': ['one', 'two']}, self.items.get_source_config('q'))
        self.assertEqual({'type': 'num', 'name': 'bz'}, self.items.get_source_config('q.b'))
        self.assertIsNotNone(self.items.return_item('q.c'))
        self.assertEqual(['one'], self._data('fa')['a']['my_list'])
        self.assertNotIn('q', self._data('fz'))
        self.assert_restart_keeps_the_tree()

    def test_copy_without_children_has_all_attributes(self):
        self.load(**self.FILES)

        self.items.copy_item(self.items.return_item('a'), 'q', include_children=False)

        self.assertEqual({'type': 'num', 'name': 'z', 'my_list': ['one', 'two']}, self._data('fa')['q'])


if __name__ == '__main__':
    unittest.main()
