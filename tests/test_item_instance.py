#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""The ``instance`` attribute of items: own value, inheritance by child items, and the stored effective value."""

import logging
import os
import sys
import tempfile
import unittest
from collections import OrderedDict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

import lib.config
import lib.item.item
import lib.metadata
import lib.plugin
from lib.item._internal._instance import report_unread_attributes
from tests.mock.core import MockSmartHome
from tests.test_item_edit import FakePlugin
from tests.test_item_pathresolution import _make_sh, _reset as _reset_items

INSTANCE_LOGGER = 'lib.item._internal._instance'


def _reset():
    """Reset the item registry, the plugin registry and the plugin metadata."""
    _reset_items()
    lib.metadata.all_itemdefinitions.clear()
    lib.metadata.all_itemprefixdefinitions.clear()
    lib.metadata.all_prefixes_tuple = None
    lib.plugin._plugins_instance = None
    lib.plugin.Plugins._plugins = []
    lib.plugin.Plugins._threads = []
    lib.plugin.Plugins._plugindict = {}


def _load(sh, tree):
    """Create the top-level items of *tree* (dict of item configs) below sh.items."""
    for name, config in tree.items():
        item = lib.item.item.Item(sh, sh.items, name, config)
        sh.items.add_item(name, item)
        vars(sh)[name] = item


class _Base(unittest.TestCase):
    def setUp(self):
        self.sh = _make_sh()

    def tearDown(self):
        _reset()

    def conf_instance(self, path):
        return self.sh.items.return_item(path).conf.get('instance')


class TestEffectiveInstance(_Base):
    def test_own_scalar_instance_is_stored_as_list(self):
        _load(self.sh, {'room': {'instance': 'fb2'}})
        self.assertEqual(['fb2'], self.conf_instance('room'))

    def test_item_without_instance_in_the_chain_has_none(self):
        _load(self.sh, {'room': {'lamp': {'type': 'bool'}}})
        self.assertNotIn('instance', self.sh.items.return_item('room.lamp').conf)

    def test_child_inherits_the_parents_instance(self):
        _load(self.sh, {'room': {'instance': 'fb2', 'lamp': {'type': 'bool', 'sub': {'type': 'num'}}}})
        self.assertEqual(['fb2'], self.conf_instance('room.lamp'))
        self.assertEqual(['fb2'], self.conf_instance('room.lamp.sub'))

    def test_childs_own_instance_overrides_and_passes_on(self):
        _load(self.sh, {'room': {'instance': 'fb2', 'lamp': {'instance': 'fb3', 'sub': {'type': 'num'}}}})
        self.assertEqual(['fb3'], self.conf_instance('room.lamp'))
        self.assertEqual(['fb3'], self.conf_instance('room.lamp.sub'))

    def test_default_resets_to_the_empty_instance(self):
        _load(self.sh, {'room': {'instance': 'fb2', 'lamp': {'instance': 'default', 'sub': {'type': 'num'}}}})
        self.assertEqual([''], self.conf_instance('room.lamp'))
        self.assertEqual([''], self.conf_instance('room.lamp.sub'))

    def test_list_is_kept(self):
        _load(self.sh, {'room': {'instance': ['fb2', 'db_2'], 'lamp': {'type': 'bool'}}})
        self.assertEqual(['fb2', 'db_2'], self.conf_instance('room.lamp'))


class TestInstanceIsNotReportedAsUndefined(_Base):
    def test_no_undefined_attribute_notice_for_instance(self):
        with self.assertNoLogs('lib.metadata', level=0):
            _load(self.sh, {'room': {'instance': 'fb2', 'lamp': {'type': 'bool'}}})


class TestUnknownSectionReport(unittest.TestCase):
    """The plugin configuration has the sections ``wol`` (default) and ``bind`` of the plugin wol."""

    def setUp(self):
        _reset()
        self.sh = _make_sh()
        self.sh.with_plugins_from(common.BASE + '/tests/resources/plugin')

    def tearDown(self):
        _reset()

    def create(self, config):
        """Create the item ``room`` at runtime and return the log records about its instances."""
        with self.assertLogs(INSTANCE_LOGGER, level='WARNING') as logs:
            self.sh.items.create_item('room', config, persist=False)
        return logs.records

    def test_one_error_names_section_items_attributes_and_plugin(self):
        lamp = {'type': 'bool', 'wol_mac': '00:11:22:33:44:55'}
        records = self.create({'instance': 'nosuch', 'lamp': lamp, 'fan': dict(lamp), 'plain': {'type': 'num'}})
        self.assertEqual(['ERROR'], [record.levelname for record in records])
        message = records[0].getMessage()
        for part in ("'nosuch'", 'room.lamp (wol_mac)', 'room.fan (wol_mac)', 'of wol', 'all plugins'):
            self.assertIn(part, message)
        self.assertNotIn('room.plain', message)

    def test_name_without_affected_attributes_is_reported_with_the_item_that_sets_it(self):
        records = self.create({'instance': 'nosuch', 'lamp': {'type': 'bool'}})
        self.assertEqual(1, len(records))
        self.assertIn('room', records[0].getMessage())
        self.assertNotIn('room.lamp', records[0].getMessage())

    def test_attribute_that_another_entry_binds_is_not_listed(self):
        records = self.create({'instance': ['bind', 'nosuch'], 'type': 'bool', 'wol_mac': '00:11:22:33:44:55'})
        self.assertNotIn('wol_mac', records[0].getMessage())

    def test_attribute_suffix_naming_no_section_is_a_warning(self):
        records = self.create({'type': 'bool', 'wol_mac@nosuch': '00:11:22:33:44:55'})
        self.assertEqual(['WARNING'], [record.levelname for record in records])
        self.assertIn('room (wol_mac@nosuch)', records[0].getMessage())

    def test_new_child_that_inherits_the_name_is_an_error(self):
        self.create({'instance': 'nosuch'})
        room = self.sh.items.return_item('room')
        with self.assertLogs(INSTANCE_LOGGER, level='WARNING') as logs:
            self.sh.items.create_item('room.lamp', {'wol_mac': '00:11:22:33:44:55'}, parent=room, persist=False)
        self.assertEqual(['ERROR'], [record.levelname for record in logs.records])

    def test_removed_section_is_a_warning_about_its_own_plugin_only(self):
        self.sh.plugins._remembered_sections['old'] = 'wol'
        self.sh.plugins.refresh_plugin_config()
        config = {'type': 'bool', 'wol_mac': '00:11:22:33:44:55', 'knx_dpt': 1, 'instance': 'old'}
        records = self.create(config)
        self.assertEqual(['WARNING'], [record.levelname for record in records])
        self.assertIn("section of the plugin 'wol'", records[0].getMessage())
        self.assertIn('room (wol_mac)', records[0].getMessage())
        self.assertIn('plugin_enabled: false', records[0].getMessage())
        self.assertNotIn('knx', records[0].getMessage())

    def test_spellings_of_a_removed_section_are_reported_together(self):
        self.sh.plugins._remembered_sections['Old'] = 'wol'
        self.sh.plugins.refresh_plugin_config()
        mac = '00:11:22:33:44:55'
        records = self.create({'instance': 'old', 'lamp': {'wol_mac@OLD': mac}, 'fan': {'wol_mac@Old': mac}})
        self.assertEqual(1, len(records))
        for part in ("'Old'", 'room.lamp (wol_mac@OLD)', 'room.fan (wol_mac@Old)'):
            self.assertIn(part, records[0].getMessage())

    def test_known_names_are_not_reported(self):
        mac = '00:11:22:33:44:55'
        with self.assertNoLogs(INSTANCE_LOGGER, level='WARNING'):
            self.sh.items.create_item(
                'room',
                {
                    'instance': ['bind', 'WOL', 'default'],
                    'lamp': {'type': 'bool', 'wol_mac@Bind': mac, 'wol_mac@default': mac, 'wol_mac@*': mac},
                },
                persist=False,
            )

    def test_editing_an_item_reports_it_and_its_inheriting_children(self):
        room = self.sh.items.create_item(
            'room', {'lamp': {'type': 'bool', 'wol_mac': '00:11:22:33:44:55'}}, persist=False
        )
        with self.assertLogs(INSTANCE_LOGGER, level='ERROR') as logs:
            self.sh.items.edit_item(room, {'instance': 'nosuch'})
        self.assertEqual(1, len(logs.records))
        self.assertIn('room.lamp (wol_mac)', logs.records[0].getMessage())


class TestUnreadAttributesReport(unittest.TestCase):
    """A plugin with several sections, none of which is the default instance."""

    MAC = '00:11:22:33:44:55'

    def setUp(self):
        _reset()
        self.sh = _make_sh()
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.addCleanup(_reset)

    def load(self, one='', two: str | None = ''):
        """Load the sections ``one`` and ``two`` (unless it is None) of the plugin wol with additional lines."""
        text = f'one:\n    plugin_name: wol\n{one}'
        if two is not None:
            text += f'two:\n    plugin_name: wol\n{two}'
        with open(os.path.join(self.tmpdir.name, 'plugin.yaml'), 'w', encoding='utf8') as f:
            f.write(text)
        self.sh.with_plugins_from(os.path.join(self.tmpdir.name, 'plugin'))

    def messages(self, action):
        """Return what *action* logs about item instances."""
        with self.assertLogs(INSTANCE_LOGGER, level='WARNING') as logs:
            action()
            logging.getLogger(INSTANCE_LOGGER).warning('end')
        return [record.getMessage() for record in logs.records][:-1]

    def create(self, config):
        return self.messages(lambda: self.sh.items.create_item('room', config, persist=False))

    def test_attributes_no_instance_reads_are_reported_once_per_plugin(self):
        self.load()
        messages = self.create({'lamp': {'wol_mac': self.MAC}, 'fan': {'wol_mac': self.MAC}, 'type': 'bool'})
        self.assertEqual(1, len(messages))
        for part in ("'wol'", 'one, two', 'room.lamp (wol_mac)', 'room.fan (wol_mac)', 'default_instance: true'):
            self.assertIn(part, messages[0])

    def test_a_disabled_section_is_reported_like_an_enabled_one(self):
        self.load(two='    plugin_enabled: false\n')
        messages = self.create({'wol_mac': self.MAC})
        self.assertEqual(1, len(messages))
        self.assertIn('one, two', messages[0])

    def test_items_of_the_core_are_listed_last(self):
        self.load()
        for path in ('env', 'room'):
            self.sh.items.create_item(path, {'type': 'bool'}, persist=False)
        items = [self.sh.items.return_item(path) for path in ('env', 'room')]
        core = self.sh.items.create_item('env.core', {'wol_mac': self.MAC}, parent=items[0], persist=False)
        room = self.sh.items.create_item('room.lamp', {'wol_mac': self.MAC}, parent=items[1], persist=False)
        message = self.messages(lambda: report_unread_attributes([core, room]))[0]
        self.assertLess(message.index('room.lamp'), message.index('env.core'))

    def test_nothing_is_reported_if_a_section_is_marked_as_default(self):
        mark = '    default_instance: true\n'
        for sections in ({'one': mark}, {'one': mark + '    plugin_enabled: false\n'}):
            with self.subTest(sections=sections):
                _reset()
                self.sh = _make_sh()
                self.load(**sections)
                self.assertEqual([], self.create({'wol_mac': self.MAC}))

    def test_items_that_name_a_section_are_not_reported(self):
        self.load(two='    plugin_enabled: false\n')
        self.assertEqual([], self.create({'wol_mac': self.MAC, 'instance': 'two'}))

    def test_bare_attribute_next_to_one_that_is_read_is_not_reported(self):
        self.load()
        self.assertEqual([], self.create({'wol_mac@one': self.MAC, 'wol_mac': self.MAC}))

    def test_reload_after_a_second_section_was_added_reports_the_items(self):
        self.load(two=None)
        self.assertEqual([], self.create({'wol_mac': self.MAC}))
        with open(os.path.join(self.tmpdir.name, 'plugin.yaml'), 'w', encoding='utf8') as f:
            f.write('one:\n    plugin_name: wol\ntwo:\n    plugin_name: wol\n')
        messages = self.messages(lambda: self.sh.plugins.reload_plugin('one'))
        self.assertEqual(1, len(messages))
        self.assertIn('room (wol_mac)', messages[0])


class TestLegacyInstances(unittest.TestCase):
    def setUp(self):
        _reset()
        self.sh = MockSmartHome()
        self.sh.with_plugins_from(common.BASE + '/tests/resources/plugin')
        self.sh._legacy_instances = True

    def tearDown(self):
        _reset()

    def test_instance_keeps_its_struct_only_meaning(self):
        with self.assertNoLogs(INSTANCE_LOGGER, level='WARNING'):
            _load(self.sh, {'room': {'instance': 'home', 'lamp': {'type': 'bool'}}})
        self.assertNotIn('instance', self.sh.items.return_item('room').conf)
        self.assertNotIn('instance', self.sh.items.return_item('room.lamp').conf)


class TestEditItem(_Base):
    def setUp(self):
        super().setUp()
        lib.plugin.Plugins(self.sh, 'test')
        self.fake_plugin = FakePlugin()
        lib.plugin.Plugins._plugins.append(self.fake_plugin)
        self.room = self.sh.items.create_item(
            'room',
            {'instance': 'fb2', 'lamp': {'type': 'bool'}, 'own': {'type': 'bool', 'instance': 'fb3'}},
            persist=False,
        )

    def test_editing_the_parents_instance_updates_inheriting_children_only(self):
        self.sh.items.edit_item(self.room, {'instance': 'fb4'})
        self.assertEqual(['fb4'], self.conf_instance('room.lamp'))
        self.assertEqual(['fb3'], self.conf_instance('room.own'))

    def test_removing_the_parents_instance_removes_it_from_inheriting_children(self):
        self.sh.items.edit_item(self.room, {})
        self.assertIsNone(self.conf_instance('room.lamp'))
        self.assertEqual(['fb3'], self.conf_instance('room.own'))

    def test_inheriting_children_are_rebound_in_plugins(self):
        lamp = self.sh.items.return_item('room.lamp')
        own = self.sh.items.return_item('room.own')
        self.sh.items.edit_item(self.room, {'instance': 'fb4'})
        self.assertIn(lamp, self.fake_plugin.removed_items)
        self.assertEqual(2, self.fake_plugin.parsed_items.count(lamp))
        self.assertNotIn(own, self.fake_plugin.removed_items)

    def test_editable_config_of_an_inheriting_child_does_not_contain_the_inherited_instance(self):
        lamp = self.sh.items.return_item('room.lamp')
        self.assertNotIn('instance', self.sh.items.current_config_for_edit(lamp))

    def test_editable_config_keeps_the_own_instance(self):
        own = self.sh.items.return_item('room.own')
        self.assertEqual(['fb3'], self.sh.items.current_config_for_edit(own)['instance'])


class TestStructInstancePlaceholder(unittest.TestCase):
    def replaced(self, instance):
        subtree = OrderedDict([('avm_x@instance', 1), ('name', 'n')])
        lib.config.replace_struct_instance('room', subtree, instance)
        return list(subtree)

    def test_scalar_instance_is_substituted(self):
        self.assertEqual(['name', 'avm_x@fb2'], self.replaced('fb2'))

    def test_empty_instance_strips_the_placeholder(self):
        self.assertEqual(['name', 'avm_x'], self.replaced(''))

    def test_list_instance_strips_the_placeholder(self):
        self.assertEqual(['name', 'avm_x'], self.replaced(['fb2', 'db_2']))

    def test_default_keyword_strips_the_placeholder(self):
        self.assertEqual(['name', 'avm_x'], self.replaced('default'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
