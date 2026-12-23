"""Filtering the items of a plugin by their config data."""

import unittest
from typing import Any

from tests import common
from tests.mock.core import MockSmartHome

common.register_shng_log_levels()

from lib.model.smartplugin import SmartPlugin


class TestFilterByConfigData(unittest.TestCase):
    def setUp(self):
        items: Any = MockSmartHome().items
        self.plugin = SmartPlugin()
        config_data = {'match': {'key': 'abc'}, 'other': {'key': 'xyz'}, 'number': {'key': 5}, 'without_key': {}}
        for path, data in config_data.items():
            self.plugin.add_item(items.create_item(path, {'type': 'num'}, persist=False), data)

    def test_items_without_a_comparable_value_do_not_match(self):
        for mode, value in (('start', 'ab'), ('end', 'bc'), ('', 'abc')):
            with self.subTest(mode=mode):
                items = self.plugin.get_item_list('key', value, mode)

                self.assertEqual(['match'], [item.property.path for item in items])
                self.assertEqual(['match'], self.plugin.get_item_path_list('key', value, mode))


if __name__ == '__main__':
    unittest.main()
