#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Incoming trigger wiring: trigger patterns of items and logics that already exist are wired to items
created later (``create_item``, item sync), the same way a restart would wire them.

The scheduler is replaced by a recorder that runs triggered callables synchronously; the wiring itself
(``Items._init_items``, ``Logics.wire_new_items``) is the real code.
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
import lib.logic
import lib.plugin
from lib.item.items import Items
from lib.logic import Logics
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
    lib.logic._logics_instance = None
    Structs._struct_definitions = collections.OrderedDict()
    Structs._finalized_structs = []


class _Base(unittest.TestCase):
    """Items loaded from YAML text in a temporary items dir; ``sh.trigger`` runs triggered callables inline."""

    def setUp(self):
        _reset()
        self.addCleanup(_reset)
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.sh = MockSmartHome()
        self.sh._items_dir = self.tmpdir.name
        self.sh._created_items_file = 'created'
        self.items = self.sh.items
        self.triggered: list[str] = []
        self.sh.trigger = self._run_inline

    @property
    def change_triggers(self) -> list[str]:
        """Names of the triggers caused by item changes (``items.<path>``); initial eval runs are named by bare path."""
        return [name for name in self.triggered if name.startswith('items.')]

    def _run_inline(self, name, obj=None, by='Logic', source=None, value=None, dest=None, prio=3, dt=None):
        self.triggered.append(name)
        if obj is not None:
            obj(**(value or {}))

    def load(self, text):
        with open(os.path.join(self.tmpdir.name, 'items.yaml'), 'w') as fh:
            fh.write('%YAML 1.1\n---\n' + text)
        with tempfile.TemporaryDirectory() as empty:
            self.items.load_itemdefinitions(empty + os.sep, self.tmpdir.name + os.sep, empty, empty)

    def create(self, path, **config):
        item = self.items.create_item(path, config, persist=False, create_missing_parents=True)
        self.assertIsNotNone(item)
        return item


class TestEvalTriggerPatterns(_Base):
    def test_wildcard_pattern_reaches_item_created_later(self):
        self.load('a:\n    type: foo\nsum:\n    type: num\n    eval: value * 2\n    eval_trigger: a.*.temp\n')

        temp = self.create('a.x.temp', type='num')
        temp(21)

        self.assertEqual(42, self.items.return_item('sum')())

    def test_exact_path_unresolved_at_load_fires_after_target_is_created(self):
        self.load('later_total:\n    type: num\n    eval: value + 1\n    eval_trigger: other.temp\n')

        self.create('other.temp', type='num')(9)

        self.assertEqual(10, self.items.return_item('later_total')())

    def test_each_matching_new_item_triggers_the_existing_item(self):
        self.load('a:\n    type: foo\nsum:\n    type: num\n    eval: value\n    eval_trigger: a.*.temp\n')

        self.create('a.x.temp', type='num')(1)
        self.create('a.y.temp', type='num')(2)

        self.assertEqual(2, self.items.return_item('sum')())
        self.assertEqual(['items.sum', 'items.sum'], self.change_triggers)

    def test_attribute_suffix_of_the_pattern_is_honoured(self):
        self.load('a:\n    type: foo\nsum:\n    type: num\n    eval: value\n    eval_trigger: a.*.temp:wanted\n')

        self.create('a.plain.temp', type='num')(1)
        self.create('a.marked.temp', type='num', wanted='yes')(2)

        self.assertEqual(['items.sum'], self.change_triggers)

    def test_new_item_matching_two_patterns_triggers_once(self):
        self.load(
            'a:\n    type: foo\nsum:\n    type: num\n    eval: value\n'
            '    eval_trigger:\n        - a.*.temp\n        - a.x.temp\n'
        )

        self.create('a.x.temp', type='num')(1)

        self.assertEqual(['items.sum'], self.change_triggers)

    def test_items_of_one_created_batch_referring_to_each_other_are_wired_once(self):
        self.load('a:\n    type: foo\n')
        self.items.create_item(
            'a.grp',
            {
                'type': 'foo',
                'src': {'type': 'num'},
                'sum': {'type': 'num', 'eval': 'value', 'eval_trigger': 'a.grp.src'},
            },
            persist=False,
        )
        self.triggered.clear()

        self.items.return_item('a.grp.src')(1)

        self.assertEqual(['items.a.grp.sum'], self.change_triggers)

    def test_startup_wires_each_trigger_once(self):
        self.load(
            'a:\n    type: foo\n    temp:\n        type: num\n'
            'sum:\n    type: num\n    eval: value\n    eval_trigger: a.temp\n'
        )

        self.items.return_item('a.temp')(1)

        self.assertEqual(['items.sum'], self.change_triggers)


class TestRemovedTriggerItem(_Base):
    """A removed item no longer takes part in the magic evals that combined it with others."""

    def _load_group(self, keyword):
        self.load(
            'a:\n    type: foo\n'
            + ''.join(f'    {name}:\n        type: num\n' for name in ('x', 'y', 'z'))
            + f'result:\n    type: num\n    eval: {keyword}\n    eval_trigger: a.*\n'
        )
        for name, value in (('x', 1), ('y', 2), ('z', 6)):
            self.items.return_item(f'a.{name}')(value)
        return self.items.return_item('result')

    def test_magic_evals_are_built_from_the_remaining_items(self):
        for keyword, expected in (('sum', 5), ('avg', 2.5), ('max', 3), ('min', 2)):
            with self.subTest(keyword=keyword):
                _reset()
                self.setUp()
                result = self._load_group(keyword)

                self.items.remove_item(self.items.return_item('a.z'), persist=False)
                self.items.return_item('a.x')(3)

                self.assertEqual(expected, result())

    def test_item_created_again_takes_part_again(self):
        result = self._load_group('sum')
        self.items.remove_item(self.items.return_item('a'), persist=False, recursive=True)

        self.create('a.x', type='num')(4)

        self.assertEqual(4, result())

    def test_other_evals_are_not_changed(self):
        self.load(
            'a:\n    type: num\nb:\n    type: num\n'
            'out:\n    type: num\n    eval: sh.b() * 2\n    eval_trigger:\n        - a\n        - b\n'
        )
        self.items.remove_item(self.items.return_item('a'), persist=False)

        self.items.return_item('b')(4)

        self.assertEqual(8, self.items.return_item('out')())


class TestHysteresisInput(_Base):
    def test_hysteresis_input_created_later_drives_the_output(self):
        self.load(
            'out:\n    type: bool\n    hysteresis_input: sensor.temp\n'
            '    hysteresis_upper_threshold: 25\n    hysteresis_lower_threshold: 20\n'
        )
        self.assertEqual([], self.change_triggers)

        self.create('sensor.temp', type='num')(30)

        self.assertEqual(['items.out'], self.change_triggers)
        self.assertTrue(self.items.return_item('out')())


class _SchedulerRecorder:
    """Stand-in for the scheduler of a logic: remembers the triggers it receives."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def trigger(self, name: str, *args: object, **kwargs: object) -> None:
        self.calls.append(name)


class TestLogicWatchItem(_Base):
    def load_logics(self, **logics: str | list[str]) -> Logics:
        """Create the real ``Logics`` from a logic.yaml with one section per keyword (value = ``watch_item``)."""
        lines = []
        for name, watch_item in logics.items():
            with open(os.path.join(self.tmpdir.name, f'{name}.py'), 'w') as fh:
                fh.write('pass\n')
            patterns = watch_item if isinstance(watch_item, list) else [watch_item]
            lines += [f'{name}:', f'    filename: {name}.py', '    watch_item:']
            lines += [f'        - {pattern}' for pattern in patterns]
        with open(os.path.join(self.tmpdir.name, 'logic.yaml'), 'w') as fh:
            fh.write('%YAML 1.1\n---\n' + '\n'.join(lines) + '\n')
        self.sh._logic_dir = self.tmpdir.name + os.sep
        logics_instance = Logics(self.sh, os.path.join(self.tmpdir.name, 'logic'), self.sh._env_logic_conf_basename)
        self.sh.logics = logics_instance
        self.recorder = _SchedulerRecorder()
        for logic_name in logics:
            logics_instance.return_logic(logic_name).scheduler = self.recorder
        return logics_instance

    def test_wildcard_watch_item_triggers_logic_on_item_created_later(self):
        self.load('a:\n    type: foo\n')
        self.load_logics(wild='a.*.temp')

        self.create('a.x.temp', type='num')(5)

        self.assertEqual(['logics.wild'], self.recorder.calls)

    def test_watch_item_not_matching_leaves_logic_untriggered(self):
        self.load('a:\n    type: foo\n')
        self.load_logics(wild='a.*.temp')

        self.create('a.x.humidity', type='num')(5)

        self.assertEqual([], self.recorder.calls)

    def test_each_logic_is_registered_once_per_new_item(self):
        self.load('a:\n    type: foo\n')
        self.load_logics(wild=['a.*.temp', 'a.x.temp'], other='a.x.temp')

        self.create('a.x.temp', type='num')(5)

        self.assertEqual(['logics.other', 'logics.wild'], sorted(self.recorder.calls))

    def test_logic_loaded_after_items_is_registered_once_per_item_despite_overlapping_patterns(self):
        self.load('a:\n    type: foo\n    x:\n        temp:\n            type: num\n')
        self.load_logics(wild=['a.x.temp', 'a.*.temp'])

        self.items.return_item('a.x.temp')(5)

        self.assertEqual(['logics.wild'], self.recorder.calls)

    def test_logic_loaded_after_items_is_registered_once_at_startup(self):
        self.load('a:\n    type: foo\n    x:\n        temp:\n            type: num\n')
        self.load_logics(wild='a.*.temp')

        self.items.return_item('a.x.temp')(5)

        self.assertEqual(['logics.wild'], self.recorder.calls)

    def test_items_created_without_logics_instance_do_not_fail(self):
        self.load('a:\n    type: foo\n')

        self.assertIsNone(Logics.get_instance())
        self.create('a.x.temp', type='num')


if __name__ == '__main__':
    unittest.main(verbosity=2)
