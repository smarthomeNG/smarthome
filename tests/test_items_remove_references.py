#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for Items.remove_references() (lib/item/items.py) — strips dangling
unambiguous references to a target item from every other item, building on
find_references() and edit_item().
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

import lib.item.item
import lib.item.items
import lib.shyaml as shyaml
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


class _PersistedBase(unittest.TestCase):
    """Items are persisted to a real tempdir file, mirroring TestEditItemPersists
    in test_item_edit.py — remove_references() needs a referencing item's
    on-disk config as the base for its rebuilt config."""

    def setUp(self):
        _reset()
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.sh = MockSmartHome()
        self.sh._items_dir = self.tmpdir.name
        self.sh._created_items_file = 'created'

    def tearDown(self):
        _reset()

    def _read_file(self, filename):
        yf = shyaml.yamlfile(os.path.join(self.tmpdir.name, filename))
        yf.load()
        return yf.data


class TestRemoveReferencesStripsTriggerEntry(_PersistedBase):
    def test_remove_references_drops_target_from_trigger_list(self):
        self.sh.items.create_item('target', {'type': 'num', 'eval': '1'}, persist=True)
        self.sh.items.create_item('source', {'type': 'num', 'eval': '2', 'trigger': ['target']}, persist=True)

        result = self.sh.items.remove_references('target')

        source = self.sh.items.return_item('source')
        self.assertIsNone(source._trigger)
        self.assertEqual(result, {'removed': [('source', ['trigger'])], 'skipped_ambiguous': []})


class TestRemoveReferencesOnChangeForms(_PersistedBase):
    """on_change as a plain string, and entries with a destination item"""

    def _remove(self, on_change):
        self.sh.items.create_item('target', {'type': 'num'})
        self.sh.items.create_item('other', {'type': 'num'})
        self.sh.items.create_item('source', {'type': 'num', 'on_change': on_change})
        result = self.sh.items.remove_references('target')
        return result, self._read_file('created')['source'].get('on_change')

    def test_plain_string(self):
        result, on_change = self._remove('sh.target()')
        self.assertIsNone(on_change)
        self.assertEqual({'removed': [('source', ['on_change'])], 'skipped_ambiguous': []}, result)

    def test_expression_assigned_to_another_item(self):
        result, on_change = self._remove(['other = sh.target()', 'other = 5'])
        self.assertEqual(['other = 5'], on_change)
        self.assertEqual({'removed': [('source', ['on_change'])], 'skipped_ambiguous': []}, result)

    def test_assignment_to_the_target_is_reported_as_skipped(self):
        result, on_change = self._remove(['target = 5', 'other = 5'])
        self.assertEqual(['target = 5', 'other = 5'], on_change)
        self.assertEqual({'removed': [], 'skipped_ambiguous': [('source', 'on_change', 'target')]}, result)

    def test_relative_reference(self):
        self.sh.items.create_item(
            'source', {'type': 'num', 'on_change': ['sh..child()', 'sh.source() + 1'], 'child': {'type': 'num'}}
        )

        result = self.sh.items.remove_references('source.child')

        self.assertEqual({'removed': [('source', ['on_change'])], 'skipped_ambiguous': []}, result)
        self.assertEqual(['sh.source() + 1'], self._read_file('created')['source']['on_change'])

    def test_ambiguous_plain_string_is_left_alone(self):
        result, on_change = self._remove('sh.target() + sh.other()')
        self.assertEqual('sh.target() + sh.other()', on_change)
        self.assertEqual([], result['removed'])


class TestRemoveReferencesStripsEvalTriggerKey(_PersistedBase):
    def test_remove_references_drops_target_from_eval_trigger_list(self):
        self.sh.items.create_item('target', {'type': 'num'}, persist=True)
        self.sh.items.create_item('other', {'type': 'num'}, persist=True)
        self.sh.items.create_item(
            'source', {'type': 'num', 'eval': '2', 'eval_trigger': ['target', 'other']}, persist=True
        )

        self.sh.items.remove_references('target')

        data = self._read_file('created')['source']
        self.assertEqual(data['eval_trigger'], ['other'])
        self.assertNotIn('trigger', data)

    def test_remove_references_drops_the_eval_trigger_key_when_a_string_matches(self):
        self.sh.items.create_item('target', {'type': 'num'}, persist=True)
        self.sh.items.create_item('source', {'type': 'num', 'eval': '2', 'eval_trigger': 'target'}, persist=True)

        self.sh.items.remove_references('target')

        data = self._read_file('created')['source']
        self.assertNotIn('eval_trigger', data)
        self.assertNotIn('trigger', data)


class TestRemoveReferencesStripsRelativeTriggers(_PersistedBase):
    def test_child_is_dropped_from_relative_triggers_and_from_the_magic_eval(self):
        children = {name: {'type': 'num', 'value': value} for name, value in (('a', 1), ('b', 2), ('c', 4))}
        source = self.sh.items.create_item(
            'source', {'type': 'num', 'eval': 'sum', 'eval_trigger': ['.a', '.b', '.c'], **children}
        )

        result = self.sh.items.remove_references('source.b')

        self.assertIn(('source', ['trigger']), result['removed'])
        self.assertEqual(['.a', '.c'], self._read_file('created')['source']['eval_trigger'])
        self.assertEqual(['source.a', 'source.c'], source._trigger)
        self.assertNotIn('source.b', source._eval)

    def test_single_relative_trigger_drops_the_key(self):
        self.sh.items.create_item(
            'source', {'type': 'num', 'eval': '2', 'eval_trigger': '.child', 'child': {'type': 'num'}}
        )

        self.sh.items.remove_references('source.child')

        self.assertNotIn('eval_trigger', self._read_file('created')['source'])


class TestRemoveReferencesClearsHysteresisInput(_PersistedBase):
    def test_remove_references_clears_hysteresis_input(self):
        self.sh.items.create_item('target', {'type': 'num', 'eval': '1'}, persist=True)
        self.sh.items.create_item('source', {'type': 'num', 'eval': '2', 'hysteresis_input': 'target'}, persist=True)

        result = self.sh.items.remove_references('target')

        source = self.sh.items.return_item('source')
        self.assertIsNone(source._hysteresis_input)
        self.assertEqual(result, {'removed': [('source', ['hysteresis_input'])], 'skipped_ambiguous': []})


class TestRemoveReferencesClearsUnambiguousEval(_PersistedBase):
    def test_remove_references_clears_whole_eval_when_unambiguous(self):
        self.sh.items.create_item('target', {'type': 'num', 'eval': '1'}, persist=True)
        self.sh.items.create_item('source', {'type': 'num', 'eval': 'sh.target() * 9 / 5 + 32'}, persist=True)

        result = self.sh.items.remove_references('target')

        source = self.sh.items.return_item('source')
        self.assertIsNone(source._eval)
        self.assertEqual(result, {'removed': [('source', ['eval'])], 'skipped_ambiguous': []})

    def test_remove_references_leaves_ambiguous_eval_untouched(self):
        self.sh.items.create_item('target', {'type': 'num', 'eval': '1'}, persist=True)
        self.sh.items.create_item('other', {'type': 'num', 'eval': '2'}, persist=True)
        self.sh.items.create_item('source', {'type': 'num', 'eval': 'sh.target() + sh.other()'}, persist=True)

        result = self.sh.items.remove_references('target')

        source = self.sh.items.return_item('source')
        self.assertEqual(source._eval, 'sh.target() + sh.other()')
        self.assertEqual(result['removed'], [])
        self.assertEqual(result['skipped_ambiguous'], [('source', 'eval', 'sh.target() + sh.other()')])


class TestRemoveReferencesFiltersOnChangeList(_PersistedBase):
    def test_remove_references_drops_only_the_matching_on_change_entry(self):
        self.sh.items.create_item('target', {'type': 'num', 'eval': '1'}, persist=True)
        self.sh.items.create_item('other', {'type': 'num', 'eval': '3'}, persist=True)
        self.sh.items.create_item(
            'source', {'type': 'num', 'on_change': ['sh.target() + 1', 'sh.other() + 2']}, persist=True
        )

        result = self.sh.items.remove_references('target')

        source = self.sh.items.return_item('source')
        self.assertEqual(source._on_change, ['sh.other() + 2'])
        self.assertEqual(result, {'removed': [('source', ['on_change'])], 'skipped_ambiguous': []})


class TestRemoveReferencesBatchesPerItem(_PersistedBase):
    def test_remove_references_combines_multiple_dangling_attrs_into_one_edit(self):
        self.sh.items.create_item('target', {'type': 'num', 'eval': '1'}, persist=True)
        self.sh.items.create_item(
            'source', {'type': 'num', 'eval': 'sh.target()', 'trigger': ['target'], 'remark': 'keep me'}, persist=True
        )

        result = self.sh.items.remove_references('target')

        source = self.sh.items.return_item('source')
        self.assertIsNone(source._eval)
        self.assertIsNone(source._trigger)
        self.assertEqual(source.property.remark, 'keep me')
        self.assertEqual(result, {'removed': [('source', ['eval', 'trigger'])], 'skipped_ambiguous': []})


class TestRemoveReferencesPersists(_PersistedBase):
    def test_remove_references_persists_the_stripped_config(self):
        self.sh.items.create_item('target', {'type': 'num', 'eval': '1'}, persist=True)
        self.sh.items.create_item('source', {'type': 'num', 'trigger': ['target']}, persist=True)

        self.sh.items.remove_references('target')

        data = self._read_file('created')
        self.assertNotIn('trigger', data['source'])
