#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Editing items that get attributes from a struct (Items.edit_item()): the live
attributes after the edit are those a restart gives, and the yaml file keeps
the struct reference unexpanded.
"""

import collections
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

from lib.item.items import Items
from lib.item.structs import Structs
from tests.test_item_yaml_multifile import _SpanningBase


def _tree(**entries):
    """Nested OrderedDict, the form in which struct definitions are stored."""
    return collections.OrderedDict(
        (key, _tree(**value) if isinstance(value, dict) else value) for key, value in entries.items()
    )


STRUCTS = {
    'widget': _tree(
        type='num',
        cycle='30',
        my_list=['one'],
        sub={'type': 'bool', 'my_attr': 'from struct', 'deep': {'type': 'str', 'my_attr': 'deep'}},
    ),
    'gadget': _tree(type='str', my_gadget='g'),
    'bound': _tree(**{'type': 'num', 'my_attr@instance': 'x', 'sub': {'type': 'num', 'my_sub@instance': 'y'}}),
}


class StakePlugin:
    """Boundary stand-in for a plugin that is paused while its items change; records the pauses."""

    STOP_ON_ITEM_CHANGE = True

    def __init__(self):
        self.alive = True
        self.stops = 0

    def get_shortname(self):
        return 'stake'

    def stop(self):
        self.alive = False
        self.stops += 1

    def run(self):
        self.alive = True

    def parse_item(self, item):
        return None

    def remove_item(self, item):
        return True


class _StructBase(_SpanningBase):
    def setUp(self):
        super().setUp()
        self._saved = Structs._struct_definitions
        Structs._struct_definitions = collections.OrderedDict(STRUCTS)

    def tearDown(self):
        Structs._struct_definitions = self._saved
        super().tearDown()

    def _item(self, path):
        return self.items.return_item(path)

    def _config(self, path):
        return self.items.current_config_for_edit(self._item(path))

    def _edit(self, path, **changes):
        """Edit like the admin form: authored config plus changes (None removes); compare with a restart."""
        config = self._config(path)
        config.update(changes)
        config = {key: value for key, value in config.items() if value is not None}
        self.items.edit_item(self._item(path), config)
        self.assertEqual(config, self._config(path))
        self.assert_restart_keeps_the_tree()


class TestEditItemWithStruct(_StructBase):
    def test_struct_attributes_survive_an_edit(self):
        self.load(fa='x:\n    struct: widget\n    remark: old\n')

        self._edit('x', remark='new')

        self.assertEqual('num', self._item('x').type())
        self.assertEqual({'x': {'struct': 'widget', 'remark': 'new'}}, self._data('fa'))

    def test_live_item_keeps_the_struct_attributes(self):
        self.load(fa='x:\n    struct: widget\n')
        item = self._item('x')

        self.items.edit_item(item, {'struct': 'widget', 'remark': 'new'})

        self.assertEqual('num', item.type())
        self.assertEqual(['one'], item.conf['my_list'])
        self.assertEqual('new', item._remark)

    def test_own_attribute_overrides_the_struct_until_it_is_removed(self):
        self.load(fa='x:\n    struct: widget\n')

        self._edit('x', cycle='60')
        self.assertEqual('60', self.items.get_source_config('x')['cycle'])
        self._edit('x', cycle=None)
        self.assertEqual('30', self.items.get_source_config('x')['cycle'])

    def test_marked_list_is_joined_with_the_list_of_the_struct(self):
        self.load(fa='x:\n    struct: widget\n')

        self._edit('x', my_list=['merge*', 'two'])

        self.assertEqual(['one', 'two'], self._item('x').conf['my_list'])
        self.assertEqual(['merge*', 'two'], self._data('fa')['x']['my_list'])

    def test_several_structs_and_a_nested_item(self):
        self.load(fa='p:\n    x:\n        struct:\n        - gadget\n        - widget\n')

        self._edit('p.x', remark='new')

        self.assertEqual('g', self._item('p.x').conf['my_gadget'])

    def test_struct_and_attributes_in_different_files(self):
        self.load(fa='x:\n    struct: widget\n', fz='x:\n    remark: old\n')

        self._edit('x', remark='new')

    def test_instance_of_the_struct_is_kept(self):
        self.load(fa='x:\n    struct: bound@two\n')

        self._edit('x', remark='new')

        self.assertEqual('x', self._item('x').conf['my_attr@two'])

    def test_not_persisted_item(self):
        self.load()
        item = self.items.create_item('x', {'struct': 'widget'}, persist=False)

        self.items.edit_item(item, {'struct': 'widget', 'remark': 'new'})

        self.assertEqual('num', item.type())


class TestEditItemBelowStruct(_StructBase):
    """An item inside a struct used by one of its ancestors: the files only hold what overrides the struct."""

    FILE = 'x:\n    struct: widget\n    sub:\n        remark: old\n'

    def test_attributes_of_the_parents_struct_survive_an_edit(self):
        self.load(fa=self.FILE)

        self._edit('x.sub', remark='new')

        self.assertEqual('from struct', self._item('x.sub').conf['my_attr'])
        self.assertEqual({'remark': 'new'}, self._data('fa')['x']['sub'])

    def test_struct_two_levels_up(self):
        self.load(
            fa='p:\n    x:\n        struct: widget\n        sub:\n            deep:\n                remark: old\n'
        )

        self._edit('p.x.sub.deep', remark='new')

        self.assertEqual('deep', self._item('p.x.sub.deep').conf['my_attr'])

    def test_own_struct_and_struct_of_the_parent(self):
        self.load(fa='x:\n    struct: widget\n    sub:\n        struct: gadget\n        remark: old\n')

        self._edit('x.sub', remark='new')

    def test_instance_and_struct_attributes_of_the_reference(self):
        self.load(
            fa='x:\n    struct: bound\n    instance: two\n    sub:\n        remark: old\n'
            'y:\n    struct:\n    - widget:\n        - my_extra: e\n    sub:\n        remark: old\n'
        )

        self._edit('x.sub', remark='new')
        self._edit('y.sub', remark='new')

    def test_unrelated_reference_cleanup_keeps_the_struct_attributes(self):
        self.load(fa='t:\n    type: num\nx:\n    struct: widget\n    sub:\n        eval: sh.t()\n')

        self.items.remove_references('t')

        self.assertEqual('from struct', self._item('x.sub').conf['my_attr'])
        self.assert_restart_keeps_the_tree()


class TestEditItemDefinedByStructOnly(_StructBase):
    """An item no file mentions: an edit writes what differs from the struct to the file with the struct reference."""

    def _edit_live(self, path, **changes):
        """Edit with the config of the admin form plus changes (None removes), then compare with a restart."""
        config = {key: value for key, value in {**self._config(path), **changes}.items() if value is not None}
        self.items.edit_item(self._item(path), config)
        self.assert_restart_keeps_the_tree()

    def test_config_shows_the_attributes_of_the_struct(self):
        self.load(fa='x:\n    struct: widget\n')

        self.assertEqual({'type': 'bool', 'my_attr': 'from struct'}, self._config('x.sub'))

    def test_only_the_difference_is_written(self):
        self.load(fa='x:\n    struct: widget\n')

        self._edit_live('x.sub', my_attr='mine', remark='new')

        self.assertEqual({'x': {'struct': 'widget', 'sub': {'my_attr': 'mine', 'remark': 'new'}}}, self._data('fa'))

    def test_item_can_be_edited_again_without_a_restart(self):
        self.load(fa='x:\n    struct: widget\n')
        self.items.edit_item(self._item('x.sub'), {**self._config('x.sub'), 'remark': 'first'})

        self._edit('x.sub', remark='second')

        self.assertEqual({'remark': 'second'}, self._data('fa')['x']['sub'])

    def test_edit_without_a_change_writes_nothing(self):
        self.load(fa='x:\n    struct: widget\n')
        before = self._text('fa')

        self._edit_live('x.sub')

        self.assertEqual(before, self._text('fa'))

    def test_removed_struct_attribute_comes_back_at_once(self):
        self.load(fa='x:\n    struct: widget\n')

        self._edit_live('x.sub', my_attr=None, remark='new')

        self.assertEqual('from struct', self._item('x.sub').conf['my_attr'])

    def test_deeper_item_first_then_its_parent(self):
        self.load(fa='p:\n    x:\n        struct: widget\n')
        deep = {**self._config('p.x.sub.deep'), 'remark': 'deep'}
        self.items.edit_item(self._item('p.x.sub.deep'), deep)

        self._edit_live('p.x.sub', remark='new')

        self.assertEqual({'deep': {'remark': 'deep'}, 'remark': 'new'}, self._data('fa')['p']['x']['sub'])

    def test_written_to_the_file_with_the_struct_reference(self):
        self.load(fa='x:\n    remark: r\n', fm='x:\n    struct: widget\n', fz='x:\n    other:\n        type: num\n')

        self._edit_live('x.sub', type='str')

        self.assertEqual({'type': 'str'}, self._data('fm')['x']['sub'])

    def test_refused_edit_changes_nothing(self):
        self.load(fa='x:\n    struct: widget\n')
        before = self._text('fa')

        with self.assertRaises(ValueError):
            self.items.edit_item(self._item('x.sub'), {'type': 'nmu'})

        self.assertEqual(before, self._text('fa'))
        self.assertIsNone(self._item('x.sub')._filename)
        self.assert_restart_keeps_the_tree()

    def test_failed_write_leaves_the_item_unpersisted(self):
        self.load(fa='x:\n    struct: widget\n')
        with mock.patch.object(self.items, '_write_yaml_file', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                self.items.edit_item(self._item('x.sub'), {**self._config('x.sub'), 'my_attr': 'mine'})

        self.assertIsNone(self._item('x.sub')._filename)
        self.assertEqual('from struct', self._item('x.sub').conf['my_attr'])

    def test_rename_of_a_referenced_item_is_persisted(self):
        Structs._struct_definitions['reader'] = _tree(sub={'type': 'num', 'eval': 'sh.t()'})
        self.load(fa='t:\n    type: num\nx:\n    struct: reader\n')

        self.items.rename_item(self._item('t'), 'u')

        self.assertEqual({'eval': 'sh.u()'}, self._data('fa')['x']['sub'])
        self.assert_restart_keeps_the_tree()

    def test_runtime_item_below_a_struct_stays_runtime_only(self):
        self.load(fa='x:\n    struct: widget\n')
        before = self._text('fa')
        item = self.items.create_item('x.mine', {'type': 'num', 'my_flag': True}, persist=False)

        self.items.edit_item(item, {'type': 'num', 'my_flag': False})

        self.assertIs(item.conf['my_flag'], False)
        self.assertIsNone(item._filename)
        self.assertEqual(before, self._text('fa'))


class TestRemoveReferencesFromStruct(_StructBase):
    """A reference written in a struct cannot be removed at the item using it: it is reported as skipped."""

    def setUp(self):
        super().setUp()
        Structs._struct_definitions['reader'] = _tree(
            type='num', eval='sh.t()', eval_trigger=['t', 'u'], sub={'type': 'num', 'eval': 'sh.t()'}
        )

    def test_reference_of_the_struct_is_reported_as_skipped(self):
        self.load(fa='t:\n    type: num\nu:\n    type: num\nx:\n    struct: reader\n')

        result = self.items.remove_references('t')

        self.assertEqual([], result['removed'])
        self.assertEqual(
            [('x', 'eval', 'sh.t()'), ('x', 'trigger', 't'), ('x.sub', 'eval', 'sh.t()')],
            sorted(result['skipped_ambiguous']),
        )
        self.assert_restart_keeps_the_tree()

    def test_own_reference_is_removed_and_the_one_of_the_struct_skipped(self):
        self.load(
            fa='t:\n    type: num\nu:\n    type: num\nx:\n    struct: reader\n    on_change: u = sh.t()\n    eval: 1\n'
        )

        result = self.items.remove_references('t')

        self.assertEqual([('x', ['on_change'])], result['removed'])
        self.assertEqual([('x', 'trigger', 't')], [e for e in result['skipped_ambiguous'] if e[0] == 'x'])
        self.assert_restart_keeps_the_tree()


class TestPluginPauseWithStruct(_StructBase):
    """The pause bracket looks at the attributes the struct provides, not only at the authored ones."""

    def setUp(self):
        super().setUp()
        self.load(fa='x:\n    struct: gadget\n    remark: old\n')
        self.plugin = StakePlugin()
        self.sh.plugins._plugins.append(self.plugin)
        self.addCleanup(self.sh.plugins._plugins.remove, self.plugin)
        Items.plugin_attributes = {'my_gadget': {'plugin': 'stake', 'attribute': {}}}

    def test_removing_the_struct_pauses_the_plugin_owning_its_attribute(self):
        self.items.edit_item(self._item('x'), {'type': 'str'})
        self.assertEqual(1, self.plugin.stops)

    def test_adding_a_struct_pauses_the_plugin_owning_its_attribute(self):
        self.items.edit_item(self._item('x'), {'type': 'str'})
        self.items.edit_item(self._item('x'), {'struct': 'gadget'})
        self.assertEqual(2, self.plugin.stops)

    def test_unrelated_edit_does_not_pause_it(self):
        self.items.edit_item(self._item('x'), {'struct': 'gadget', 'remark': 'new'})
        self.assertEqual(0, self.plugin.stops)


if __name__ == '__main__':
    unittest.main(verbosity=2)
