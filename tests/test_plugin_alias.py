#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""The deprecated plugin access sh.<section> still works and is reported once for each place using it."""

import os
import tempfile
import unittest

from tests import common

common.register_shng_log_levels()

from lib.item._internal._eval import run_eval
from lib.item.item import Item
from tests.mock.core import MockSmartHome

SECTION = """
myplugin:
    plugin_name: wol
    class_path: tests.fixture_reload_cycle_plugin
    class_name: CyclePlugin
"""


class TestPluginAlias(unittest.TestCase):
    def setUp(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, 'plugin.yaml'), 'w') as f:
                f.write(SECTION)
            self.sh = MockSmartHome()
            self.plugins = self.sh.with_plugins_from(os.path.join(tmpdir, 'plugin'))
        self.plugin = self.plugins.return_plugin('myplugin')
        self.assertIsNotNone(self.plugin)

    def test_alias_returns_the_plugin_and_names_replacement_and_caller(self):
        with self.assertLogs('lib.pluginalias', 'WARNING') as logs:
            self.assertIs(self.plugin, self.sh.myplugin)
        self.assertIn('sh.plugins.myplugin', logs.output[0])
        self.assertIn(__file__, logs.output[0])

    def test_each_place_is_reported_once(self):
        with self.assertLogs('lib.pluginalias', 'WARNING') as logs:
            for _ in range(3):
                self.sh.myplugin
            self.sh.myplugin
        self.assertEqual(2, len(logs.output))

    def test_replacement_is_not_reported(self):
        with self.assertNoLogs('lib.pluginalias', 'WARNING'):
            self.assertIs(self.plugin, self.sh.plugins.myplugin)

    def test_expression_is_reported_with_the_path_of_its_item(self):
        items = []
        for path in ('first', 'second'):
            item = Item(self.sh, self.sh, path, {'type': 'bool', 'eval': 'sh.myplugin is not None'})
            items.append(item)
        with self.assertLogs('lib.pluginalias', 'WARNING') as logs:
            for item in items:
                run_eval(item)
        self.assertEqual(2, len(logs.output))
        self.assertIn("item 'first'", logs.output[0])
        self.assertIn("item 'second'", logs.output[1])

    def test_attribute_of_sh_takes_precedence(self):
        self.sh.myplugin = 'item'
        with self.assertNoLogs('lib.pluginalias', 'WARNING'):
            self.assertEqual('item', self.sh.myplugin)

    def test_creating_an_item_named_like_the_plugin_is_not_reported(self):
        items = self.sh.items
        assert items is not None
        with self.assertNoLogs('lib.pluginalias', 'WARNING'):
            item = items.create_item('myplugin', {'type': 'bool'}, persist=False)
        self.assertIsNotNone(item)

    def test_unloaded_plugin_has_no_alias(self):
        with self.assertNoLogs('lib.pluginalias', 'WARNING'):
            self.assertTrue(self.plugins.unload_plugin('myplugin'))
            self.assertFalse(hasattr(self.sh, 'myplugin'))

    def test_unknown_name_raises_attribute_error(self):
        with self.assertRaisesRegex(AttributeError, "no attribute 'unknown'"):
            self.sh.unknown


if __name__ == '__main__':
    unittest.main()
