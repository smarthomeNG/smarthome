#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
A refused create_item() or edit_item() leaves item tree, item files, scheduler jobs and plugin bindings as they
were (real scheduler, item files and SmartPlugin).
"""

import os
import sys
import tempfile
import unittest
from typing import Any

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

from ruamel.yaml import YAML

import lib.scheduler
import lib.triggertimes
from lib.item._internal._hysteresis import run_hysteresis
from tests.test_item_create import _make_sh, _reset
from tests.test_item_plugin_binding import _Base as _PluginBase
from tests.test_item_plugin_binding import _Plugin

FILE_TEXT = (
    'target:\n'
    '    type: num\n'
    '    my_one: 1\n'
    '    eval: sh.src() * 2\n'
    '    eval_trigger: src\n'
    '    cycle: 300\n'
    '    crontab: 0 8 * *\n'
    'src:\n'
    '    type: num\n'
)


class _Base(_PluginBase):
    def setUp(self):
        self.sh: Any = _make_sh()
        self.items: Any = self.sh.items
        self.addCleanup(_reset)

        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        self.file = os.path.join(tempdir.name, 'f.yaml')
        self.sh._items_dir = tempdir.name
        self.sh._created_items_file = 'f'

        for module, name in ((lib.scheduler, '_scheduler_instance'), (lib.triggertimes, '_triggertimes_instance')):
            self.addCleanup(setattr, module, name, getattr(module, name))
            setattr(module, name, None)
        self.sh.triggertimes = lib.triggertimes.TriggerTimes(self.sh)
        self.scheduler = self.sh.scheduler = lib.scheduler.Scheduler(self.sh)
        self.scheduler.shtime = self.sh.shtime
        # the class attribute holds the jobs of all instances, also those of other tests
        self.scheduler._scheduler = {}

        self.plugin = self.add_plugin(_Plugin('one'))
        self.plugin.STOP_ON_ITEM_CHANGE = False

    def file_text(self) -> str:
        if not os.path.exists(self.file):
            return ''
        with open(self.file) as f:
            return f.read()

    def job_names(self):
        return sorted(self.scheduler)


class TestRefusedCreate(_Base):
    def setUp(self):
        super().setUp()
        self.items.create_item('kept', {'type': 'num'})
        self.plugin.run()
        self.text = self.file_text()

    def assert_nothing_created(self):
        self.assertEqual([item.property.path for item in self.items.return_items()], ['kept'])
        self.assertEqual([item.property.path for item in self.items.get_toplevel_items()], ['kept'])
        self.assertFalse(hasattr(self.sh, 'new'))
        self.assertEqual(self.file_text(), self.text)
        self.assertEqual(self.job_names(), [])
        self.assertEqual(self.plugin.get_item_list(), [])
        self.assertTrue(self.plugin.alive)

    def test_unknown_type(self):
        with self.assertRaisesRegex(ValueError, "'nmu' unknown"):
            self.items.create_item('new', {'type': 'nmu'})
        self.assert_nothing_created()

    def test_value_not_matching_the_type(self):
        with self.assertRaises(ValueError):
            self.items.create_item(
                'new', {'type': 'num', 'value': 'abc', 'child': {'type': 'num', 'my_one': '1', 'sub': {}}}
            )
        self.assert_nothing_created()

    def test_invalid_crontab(self):
        with self.assertRaises(ValueError):
            self.items.create_item(
                'new', {'type': 'num', 'my_one': '1', 'child': {'type': 'num', 'crontab': '0 8 * * xyz'}}
            )
        self.assert_nothing_created()

    def test_name_collision(self):
        self.assertIsNone(self.items.create_item('return_item', {'type': 'num'}))
        self.assert_nothing_created()

    def test_file_cannot_hold_the_item(self):
        with open(self.file, 'a') as f:
            f.write('new: 5\n')
        self.text = self.file_text()
        parent = self.items.create_item('new', {'type': 'num'}, persist=False)
        with self.assertRaises(ValueError):
            self.items.create_item('new.child', {'type': 'num'})
        self.items.remove_item(parent, persist=False)
        self.assert_nothing_created()

    def test_file_cannot_be_written(self):
        def fail(*args):
            raise OSError('no space left on device')

        self.items._write_yaml_file = fail
        with self.assertRaises(OSError):
            self.items.create_item('new', {'type': 'num', 'my_one': '1'})
        self.assert_nothing_created()

    def test_magic_eval_of_another_item_does_not_refer_to_the_item(self):
        self.items.create_item('kept.a', {'type': 'num', 'value': 3}, persist=False)
        total = self.items.create_item('sum', {'type': 'num', 'eval': 'sum', 'eval_trigger': 'kept.*'}, persist=False)
        before = total.property.eval

        with self.assertRaises(ValueError):
            self.items.create_item('kept.b', {'type': 'num', 'crontab': '0 8 * * xyz'}, persist=False)

        self.assertEqual(total.property.eval, before)

    def test_items_created_by_a_plugin_meanwhile_stay(self):
        def parse_item(item):
            if item.property.path == 'new':
                self.items.create_item('new.sub', {'type': 'num'}, parent=item)
                self.items.create_item('separate', {'type': 'num'})

        self.plugin.parse_item = parse_item

        with self.assertRaises(ValueError):
            self.items.create_item('new', {'type': 'num', 'crontab': '0 8 * * xyz'})
        self.assertIsNone(self.items.return_item('new.sub'))
        self.assertIsNotNone(self.items.return_item('separate'))

        self.items.remove_item(self.items.return_item('separate'))
        self.items.create_item('new', {'type': 'num'})
        saved = YAML(typ='safe').load(self.file_text())
        self.assertEqual(saved['new'], {'type': 'num', 'sub': {'type': 'num'}})

    def test_item_can_be_created_after_the_refusal(self):
        for config in ({'type': 'nmu'}, {'type': 'num', 'crontab': '0 8 * * xyz'}):
            with self.assertRaises(ValueError):
                self.items.create_item('new', config)

        self.assertIsNotNone(self.items.create_item('new', {'type': 'num'}))
        self.assertIn('new:', self.file_text())


class TestRefusedEdit(_Base):
    REFUSED: dict[str, dict[str, Any]] = {
        'unknown type': {'type': 'nmu'},
        'crontab': {'type': 'num', 'crontab': '0 8 * * xyz'},
        'crontab list': {'type': 'num', 'crontab': ['0 9 * *', 'init+1m']},
        'crontab number': {'type': 'num', 'crontab': 5},
        'threshold': {'type': 'num', 'threshold': 'a:b'},
        'trigger pattern': {'type': 'num', 'eval': '1', 'eval_trigger': 'a('},
    }

    def setUp(self):
        super().setUp()
        with open(self.file, 'w') as f:
            f.write(FILE_TEXT)
        self.items.create_item('src', {'type': 'num'}, persist=False)
        self.target = self.items.create_item(
            'target',
            {
                'type': 'num',
                'my_one': '1',
                'eval': 'sh.src() * 2',
                'eval_trigger': 'src',
                'cycle': '300',
                'crontab': '0 8 * *',
            },
            persist=False,
        )
        self.src = self.items.return_item('src')
        self.target._filename = 'f'
        self.plugin.run()
        self.target.set(7)
        self.target.timer(600, 8)

    def state(self):
        target = self.target
        jobs = {name: dict(self.scheduler.get(name) or {}) for name in self.scheduler}
        return {
            'attributes': {
                name: value
                for name, value in vars(target).items()
                if not name.startswith('_Item__') and name != '_lock'
            },
            'conf': dict(target.conf),
            'property': target.property.my_one,
            'jobs': jobs,
            'src triggers': list(self.src.get_item_triggers()),
            'plugin items': self.plugin.get_item_list(),
            'method triggers': list(target.get_method_triggers()),
            'runs': self.plugin.runs,
            'alive': self.plugin.alive,
            'file': self.file_text(),
        }

    def assert_refused(self, config, error: type[Exception] = ValueError):
        before = self.state()
        with self.assertRaises(error):
            self.items.edit_item(self.target, config)
        self.assertEqual(self.state(), before)

    def test_invalid_config(self):
        for name, config in self.REFUSED.items():
            with self.subTest(name):
                self.assert_refused(config)

    def test_file_that_cannot_be_parsed(self):
        with open(self.file, 'a') as f:
            f.write('broken: [\n')
        self.assert_refused({'type': 'num'})

    def test_running_fade_and_hysteresis_timer_continue(self):
        self.items.create_item('sensor', {'type': 'num'}, persist=False)
        output = self.items.create_item(
            'output',
            {
                'type': 'bool',
                'hysteresis_input': 'sensor',
                'hysteresis_upper_threshold': '20 ; 60',
                'hysteresis_lower_threshold': '10 ; 60',
            },
            persist=False,
        )
        run_hysteresis(output, value=30)
        self.target._fading = True

        for item in (output, self.target):
            with self.assertRaises(ValueError):
                self.items.edit_item(item, {'type': 'nmu'})

        self.assertIn('items.output-UpTimer', self.job_names())
        self.assertTrue(output._hysteresis_upper_timer_active)
        self.assertTrue(self.target._fading)

    def test_item_is_usable_after_the_refusal(self):
        with self.assertRaises(ValueError):
            self.items.edit_item(self.target, {'type': 'nmu'})

        self.target.set(9)
        self.assertEqual(self.target(), 9)
        self.items.edit_item(self.target, {'type': 'str', 'my_one': '2'})
        self.assertEqual((self.target.property.type, self.target()), ('str', '9'))
        self.assertEqual(self.plugin.get_item_list(), [self.target])

    def test_failure_while_the_edit_is_applied_is_undone(self):
        """Not detectable up front: the item keeps config, value, bindings and jobs; a running timer is lost."""

        def fail(*args):
            raise OSError('no space left on device')

        before = self.state()
        self.items._write_yaml_file = fail
        with self.assertRaises(OSError):
            self.items.edit_item(self.target, {'type': 'str', 'value': '1', 'crontab': '0 9 * *'})

        after = self.state()
        self.assertIn('items.target-Timer', before['jobs'])
        for name in ('conf', 'property', 'src triggers', 'plugin items', 'method triggers', 'alive', 'file'):
            self.assertEqual(after[name], before[name], name)
        self.assertEqual(self.target(), 7)
        self.assertEqual(self.target.property.eval, 'sh.src() * 2')
        self.assertEqual(list(after['jobs']), ['items.target'])
        self.assertEqual(after['jobs']['items.target']['cron'], {'0 8 * *': None})


if __name__ == '__main__':
    unittest.main()
