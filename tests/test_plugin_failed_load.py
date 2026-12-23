"""Plugins that fail while they are loaded, or on single items, with a real scheduler and real items."""

import unittest
from typing import Any

from lib.scheduler import Scheduler
from tests import common
from tests.mock.core import MockSmartHome

common.register_shng_log_levels()


class _Base(unittest.TestCase):
    def setUp(self):
        self.sh: Any = MockSmartHome()
        self.sh.scheduler = Scheduler(self.sh)
        self.plugins: Any = self.sh.with_plugins_from(common.BASE + '/tests/resources/plugin')
        self.sh.with_items_from(common.BASE + '/tests/resources/item_dumps.yaml')

    def load(self, class_name):
        return self.plugins.load_plugin(
            'failing', {'plugin_name': 'wol', 'class_name': class_name, 'class_path': 'tests.failing_load_plugin'}
        )


class TestFailingParseItem(_Base):
    def test_plugin_is_loaded_and_bound_to_the_other_items(self):
        with self.assertLogs('lib.plugin', 'ERROR') as logs:
            self.assertTrue(self.load('FailingParsePlugin'))

        plugin = self.plugins.return_plugin('failing')
        others = [item for item in self.sh.items.return_items() if item.property.path != 'item1']
        self.assertTrue(others)
        self.assertCountEqual(others, plugin.get_item_list())
        for text in ('failing_load_plugin', "'item1'", 'no such device'):
            self.assertIn(text, logs.output[0])


class TestFailedLoad(_Base):
    def test_nothing_stays_registered(self):
        loaded = list(self.plugins)
        plugindict = dict(self.plugins._plugindict)
        jobs = dict(self.sh.scheduler._scheduler)
        for class_name in ('RaisingInitPlugin', 'IncompleteInitPlugin', 'InvalidVersionPlugin'):
            with self.subTest(class_name):
                self.assertFalse(self.load(class_name))

                self.assertEqual(loaded, list(self.plugins))
                self.assertIsNone(self.plugins.get_pluginthread('failing'))
                self.assertEqual(plugindict, self.plugins._plugindict)
                self.assertFalse(hasattr(self.sh, 'failing'))
                self.assertFalse(hasattr(self.plugins, 'failing'))
                self.assertEqual(jobs, self.sh.scheduler._scheduler)
                for item in self.sh.items.return_items():
                    self.assertNotIn('failing_load_plugin', repr(item.get_method_triggers()))

    def test_failure_after_registration_removes_the_plugin(self):
        loaded = list(self.plugins)
        self.sh.items.return_items = None

        with self.assertLogs('lib.plugin', 'WARNING'):
            self.assertFalse(self.load('FailingParsePlugin'))

        self.assertEqual(loaded, list(self.plugins))
        self.assertIsNone(self.plugins.get_pluginthread('failing'))
        self.assertFalse(hasattr(self.sh, 'failing'))


if __name__ == '__main__':
    unittest.main()
