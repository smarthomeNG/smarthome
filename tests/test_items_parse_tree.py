#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Items._parse_item_tree(): the one full read of env_dir + items_dir shared by
startup (load_itemdefinitions) and the item sync, and Items._init_items(): the
shared prerun -> scheduler -> run sequence over a batch of items.
"""

import collections
import os
import sys
import tempfile
import unittest
from typing import Any

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

import lib.item.item
import lib.item.items
import lib.plugin
from lib.item._internal._treediff import ParsedItemTree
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
        self.items = self.sh.items

    @staticmethod
    def write_file(directory, name, text):
        with open(os.path.join(directory, name + '.yaml'), 'w') as fh:
            fh.write('%YAML 1.1\n---\n' + text)

    def parse(self, struct_dict=None):
        return self.items._parse_item_tree(struct_dict if struct_dict is not None else {}, self.env_dir, self.items_dir)


class TestParseItemTree(_Base):
    def test_returns_parsed_tree_without_errors(self):
        self.write_file(self.items_dir, 'a', 'top:\n    type: foo\n    child:\n        type: num\n')

        parsed = self.parse()

        self.assertIsInstance(parsed, ParsedItemTree)
        self.assertEqual((), parsed.errors)
        self.assertEqual('num', parsed.conf['top']['child']['type'])

    def test_broken_file_is_reported_and_other_files_are_still_returned(self):
        self.write_file(self.items_dir, 'good', 'good_top:\n    type: foo\n')
        self.write_file(self.items_dir, 'broken', 'broken_top:\n    type: [unclosed\n')

        parsed = self.parse()

        self.assertIn('good_top', parsed.conf)
        self.assertEqual(['broken.yaml'], [e.filename for e in parsed.errors])

    def test_broken_env_file_is_reported_too(self):
        self.write_file(self.env_dir, 'env', 'env_top:\n    type: [unclosed\n')
        self.write_file(self.items_dir, 'a', 'top:\n    type: foo\n')

        parsed = self.parse()

        self.assertIn('top', parsed.conf)
        self.assertEqual(['env.yaml'], [e.filename for e in parsed.errors])

    def test_env_items_are_included_without_filename_and_items_carry_theirs(self):
        self.write_file(self.env_dir, 'env', 'env_top:\n    type: foo\n')
        self.write_file(self.items_dir, 'a', 'top:\n    type: foo\n')

        parsed = self.parse()

        self.assertNotIn('_filename', parsed.conf['env_top'])
        self.assertEqual('a', parsed.conf['top']['_filename'])

    def test_struct_dict_is_used_for_items_dir(self):
        struct = collections.OrderedDict({'type': 'num', 'sub': collections.OrderedDict({'type': 'bool'})})
        self.write_file(self.items_dir, 'a', 'x:\n    struct: test.widget\n')

        parsed = self.parse({'test.widget': struct})

        self.assertEqual((), parsed.errors)
        self.assertEqual('bool', parsed.conf['x']['sub']['type'])

    def test_directories_default_to_those_of_the_smarthome_instance(self):
        self.write_file(self.env_dir, 'env', 'env_top:\n    type: foo\n')
        self.write_file(self.items_dir, 'a', 'top:\n    type: foo\n')
        self.sh._env_dir = self.env_dir
        self.sh._items_dir = self.items_dir

        parsed = self.items._parse_item_tree({})

        self.assertEqual({'env_top', 'top'}, set(parsed.conf))

    def test_empty_directories_give_an_empty_tree(self):
        parsed = self.parse()

        self.assertEqual({}, dict(parsed.conf))
        self.assertEqual((), parsed.errors)


class TestLoadItemdefinitionsUsesParsedTree(_Base):
    def load(self):
        with tempfile.TemporaryDirectory() as empty:
            self.items.load_itemdefinitions(self.env_dir, self.items_dir, empty, empty)

    def test_startup_loads_remaining_files_despite_a_broken_one(self):
        self.write_file(self.items_dir, 'good', 'good_top:\n    type: foo\n')
        self.write_file(self.items_dir, 'broken', 'broken_top:\n    type: [unclosed\n')

        self.load()

        self.assertIsNotNone(self.items.return_item('good_top'))

    def test_startup_loads_env_and_item_files(self):
        self.write_file(self.env_dir, 'env', 'env_top:\n    type: foo\n')
        self.write_file(self.items_dir, 'a', 'top:\n    type: foo\n')

        self.load()

        self.assertEqual({'env_top', 'top'}, {i.property.path for i in self.items.return_items()})

    def test_startup_starts_schedulers_and_runs_initial_evals(self):
        scheduled: list[str] = []
        self.sh.scheduler.add = lambda name, *args, **kwargs: scheduled.append(name)
        self.sh.trigger = lambda name, obj=None, value=None, **kwargs: obj(**(value or {}))
        self.write_file(
            self.items_dir,
            'a',
            'tick:\n    type: num\n    cycle: 60 = 1\n'
            'src:\n    type: num\n    value: 3\n'
            'doubled:\n    type: num\n    eval: sh.src() * 2\n    eval_trigger: src\n',
        )

        self.load()

        self.assertIn('items.tick', scheduled)
        self.assertEqual(6, self.items.return_item('doubled')())


class TestInitItems(_Base):
    def make_items(self, *paths):
        items = [self.items.create_item(p, {'type': 'num'}, persist=False) for p in paths]
        self.calls = []
        for item in items:
            for phase in ('_init_prerun', '_init_start_scheduler', '_init_run'):
                setattr(item, phase, lambda p=phase, i=item: self.calls.append((p, i.property.path)))
        return items

    def test_runs_each_phase_over_the_whole_batch_before_the_next_phase(self):
        batch = self.make_items('a', 'b')

        self.items._init_items(batch)

        self.assertEqual(
            [
                ('_init_prerun', 'a'),
                ('_init_prerun', 'b'),
                ('_init_start_scheduler', 'a'),
                ('_init_start_scheduler', 'b'),
                ('_init_run', 'a'),
                ('_init_run', 'b'),
            ],
            self.calls,
        )

    def test_only_touches_items_of_the_batch(self):
        a, b = self.make_items('a', 'b')

        self.items._init_items([a])

        self.assertEqual({'a'}, {path for _phase, path in self.calls})

    def test_reports_each_phase_to_the_callback(self):
        batch = self.make_items('a')
        phases = []

        self.items._init_items(batch, on_phase=phases.append)

        self.assertEqual(['prerun', 'start scheduler', 'eval-run'], phases)

    def test_failing_item_does_not_keep_the_others_from_being_initialized(self):
        items: Any = self.items
        batch: list[Any] = self.make_items('bad', 'good')

        def fail():
            raise ValueError('invalid crontab')

        batch[0]._init_start_scheduler = fail
        with self.assertLogs('lib.item.items', 'ERROR') as logs:
            errors = items._init_items(batch)

        self.assertEqual(['bad'], [error.path for error in errors])
        self.assertIn('bad', logs.output[0])
        self.assertIn('invalid crontab', logs.output[0])
        self.assertIn(('_init_start_scheduler', 'good'), self.calls)
        self.assertIn(('_init_run', 'good'), self.calls)


if __name__ == '__main__':
    unittest.main(verbosity=2)
