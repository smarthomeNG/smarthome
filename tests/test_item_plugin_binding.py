#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Items and running plugins (real SmartPlugin): deleting items, and plugins failing on an item."""

import os
import sys
import unittest
from typing import Any

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

import lib.plugin
from lib.model.smartplugin import SmartPlugin
from tests.test_item_create import _make_sh, _reset


class _Plugin(SmartPlugin):
    """Uses all items with the attribute ``my_<name>``."""

    PLUGIN_VERSION = '1.0.0'

    def __init__(self, name):
        super().__init__()
        self._set_shortname(name)
        self.runs = 0

    def run(self):
        self.runs += 1
        self.alive = True

    def stop(self):
        self.alive = False

    def parse_item(self, item):
        if f'my_{self.get_shortname()}' in item.conf:
            self.add_item(item)
            return self.update_item


class _FailingPlugin(_Plugin):
    def parse_item(self, item):
        raise KeyError('no such device')


class _Base(unittest.TestCase):
    def setUp(self):
        self.items: Any = _make_sh().items
        self.addCleanup(_reset)

    def add_plugin(self, plugin):
        lib.plugin.Plugins._plugins.append(plugin)
        return plugin

    def create(self, path, **config):
        return self.items.create_item(path, {'type': 'num', **config}, persist=False)


class TestDeleteItem(_Base):
    def setUp(self):
        super().setUp()
        self.plugin = self.add_plugin(_Plugin('one'))

    def test_plugin_keeps_running_without_the_item(self):
        item, kept = self.create('gone', my_one='1'), self.create('kept', my_one='1')
        self.plugin.run()

        self.items.remove_item(item, persist=False)

        self.assertTrue(self.plugin.alive)
        self.assertEqual([kept], self.plugin.get_item_list())

    def test_plugin_is_restarted_once_for_a_whole_subtree(self):
        item = self.create('gone', my_one='1', a={'type': 'num', 'my_one': '1'}, b={'type': 'num', 'my_one': '1'})
        self.plugin.run()

        self.items.remove_item(item, persist=False, recursive=True)

        self.assertTrue(self.plugin.alive)
        self.assertEqual(2, self.plugin.runs)
        self.assertEqual([], self.plugin.get_item_list())

    def test_plugin_that_was_not_running_stays_stopped(self):
        item = self.create('gone', my_one='1')

        self.items.remove_item(item, persist=False)

        self.assertFalse(self.plugin.alive)
        self.assertEqual(0, self.plugin.runs)

    def test_plugin_without_the_item_is_not_restarted(self):
        item = self.create('gone', my_other='1')
        self.plugin.run()

        self.items.remove_item(item, persist=False)

        self.assertEqual(1, self.plugin.runs)


class TestFailingPlugin(_Base):
    def test_item_and_children_are_created_and_bound_to_the_other_plugins(self):
        self.add_plugin(_FailingPlugin('broken'))
        working = self.add_plugin(_Plugin('one'))

        with self.assertLogs('lib.item', 'ERROR') as logs:
            item = self.create('parent', my_one='1', child={'type': 'num', 'my_one': '1'})

        child = self.items.return_item('parent.child')
        self.assertIsNotNone(child)
        self.assertCountEqual([item, child], working.get_item_list())
        self.assertIn(working.update_item, item.get_method_triggers())
        for text in ('broken', 'parent.child', 'no such device'):
            self.assertIn(text, logs.output[0])


if __name__ == '__main__':
    unittest.main()
