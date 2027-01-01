#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Which plugin instance reads an item attribute: ``attr@<section>`` and the item's ``instance`` name the same one."""

import logging
import os
import tempfile
import unittest

from tests import common

common.register_shng_log_levels()

from lib.item._internal._instance import normalize_instances
from tests.mock.core import MockSmartHome

SECTION = """
{name}:
    plugin_name: {plugin}
    class_path: tests.fixture_reload_cycle_plugin
    class_name: CyclePlugin
"""


def section(name: str, plugin: str = 'wol', extra: str = '') -> str:
    """Return a plugin.yaml section that loads the fixture plugin under the metadata of *plugin*."""
    return SECTION.format(name=name, plugin=plugin) + (f'    {extra}\n' if extra else '')


class BindingTestCase(unittest.TestCase):
    """Loads a plugin configuration: ``pa`` (default) and ``Pb`` of one plugin, ``db`` of another one."""

    CONFIG = section('pa', extra='default_instance: true') + section('Pb') + section('db', 'knx')

    def setUp(self):
        self.load(self.CONFIG)

    def load(self, config: str) -> None:
        """Load the plugins of the plugin configuration *config*."""
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        self.configfile = os.path.join(tmpdir.name, 'plugin')
        self.write(config)
        self.sh = MockSmartHome()
        self.plugins = self.sh.with_plugins_from(self.configfile)

    def write(self, config: str) -> None:
        """Replace the content of the plugin configuration file."""
        with open(self.configfile + '.yaml', 'w', encoding='utf8') as f:
            f.write(config)

    def readers(self, conf: dict) -> dict[str, object]:
        """Return the value of the attribute ``x`` for every loaded section that reads it."""
        conf = dict(conf)
        if 'instance' in conf:
            conf['instance'] = normalize_instances(conf['instance'])
        plugins = {p.get_configname(): p for p in self.plugins.return_plugins()}
        return {name: p.get_iattr_value(conf, 'x') for name, p in plugins.items() if p.has_iattr(conf, 'x')}


class TestSuffixAndItemInstanceAgree(BindingTestCase):
    def test_same_section_for_both_spellings(self):
        for name, reader in {'pa': 'pa', 'PA': 'pa', 'Pb': 'Pb', 'pb': 'Pb', 'PB': 'Pb', 'default': 'pa'}.items():
            with self.subTest(name=name):
                self.assertIn(reader, self.readers({f'x@{name}': 1}))
                self.assertIn(reader, self.readers({'x': 1, 'instance': name}))
                other = {'pa': 'Pb', 'Pb': 'pa'}[reader]
                self.assertNotIn(other, self.readers({f'x@{name}': 1}))
                self.assertNotIn(other, self.readers({'x': 1, 'instance': name}))

    def test_unknown_name_reaches_nobody(self):
        self.assertEqual({}, self.readers({'x@pc': 1}))
        self.assertEqual({}, self.readers({'x': 1, 'instance': 'pc'}))


class TestItemInstance(BindingTestCase):
    def test_bare_attribute_without_instance_reaches_the_default_instances(self):
        self.assertEqual({'pa': 1, 'db': 1}, self.readers({'x': 1}))

    def test_section_of_another_plugin_does_not_count(self):
        self.assertEqual({'pa': 1, 'db': 1}, self.readers({'x': 1, 'instance': 'db'}))
        self.assertEqual({'Pb': 1, 'db': 1}, self.readers({'x': 1, 'instance': 'Pb'}))

    def test_default_in_a_list_keeps_the_default_instance(self):
        self.assertEqual({'pa': 1, 'Pb': 1, 'db': 1}, self.readers({'x': 1, 'instance': ['default', 'Pb']}))

    def test_known_section_next_to_an_unknown_name_still_binds(self):
        self.assertEqual({'Pb': 1}, self.readers({'x': 1, 'instance': ['Pb', 'pc']}))


class TestPrecedence(BindingTestCase):
    def test_suffix_wins_over_the_bare_attribute(self):
        self.assertEqual({'pa': 2, 'Pb': 1, 'db': 1}, self.readers({'x': 1, 'x@pa': 2, 'instance': 'Pb'}))
        self.assertEqual(2, self.readers({'x': 1, 'x@pa': 2})['pa'])
        self.assertEqual(2, self.readers({'x': 1, 'x@pb': 2, 'instance': 'Pb'})['Pb'])

    def test_bare_attribute_wins_over_the_wildcard(self):
        self.assertEqual({'pa': 3, 'Pb': 1, 'db': 1}, self.readers({'x': 1, 'x@*': 3, 'instance': 'Pb'}))
        self.assertEqual({'pa': 1, 'Pb': 3, 'db': 1}, self.readers({'x': 1, 'x@*': 3}))

    def test_value_found_by_the_wildcard_is_written_to_a_key_only_this_instance_reads(self):
        conf = {'x@*': 1, 'instance': ['Pb']}
        self.plugins.return_plugin('pa').set_attr_value(conf, 'x', 2)
        self.assertEqual({'pa': 2, 'Pb': 1, 'db': 1}, self.readers(conf))


class TestSectionsThatAreNotLoaded(BindingTestCase):
    def test_disabled_section_keeps_its_items_from_the_default_instance_only(self):
        self.load(self.CONFIG.replace('Pb:\n', 'Pb:\n    plugin_enabled: false\n'))
        self.assertEqual({'db': 1}, self.readers({'x': 1, 'instance': 'pb'}))

    def test_section_missing_in_the_configuration_binds_nobody(self):
        self.load(section('pa') + section('db', 'knx'))
        self.assertEqual({}, self.readers({'x': 1, 'instance': 'Pb'}))

    def test_loaded_section_removed_from_the_configuration_keeps_its_binding(self):
        self.write(section('pa') + section('db', 'knx'))
        self.plugins.refresh_plugin_config()
        self.assertEqual({'Pb': 1, 'db': 1}, self.readers({'x': 1, 'instance': 'pb'}))


class TestSectionRemovedFromTheConfiguration(BindingTestCase):
    """SmartHomeNG remembers which plugin a section belonged to, over restarts."""

    WITHOUT_PB = section('pa') + section('db', 'knx')

    def setUp(self):
        super().setUp()
        self.sections_file = os.path.join(os.path.dirname(self.configfile), 'plugin_sections.yaml')
        self.restart(self.CONFIG)

    def restart(self, config: str) -> None:
        """Load the plugins anew from the plugin configuration *config*."""
        self.write(config)
        self.plugins = self.sh.with_plugins_from(self.configfile, sections_file=self.sections_file)

    def test_only_the_plugin_of_the_section_leaves_the_attributes_out(self):
        self.restart(self.WITHOUT_PB)
        self.assertEqual({'db': 1}, self.readers({'x': 1, 'instance': 'pb'}))
        self.assertEqual({}, self.readers({'x@pb': 1}))
        self.assertEqual(('Pb', 'wol', False), self.plugins.find_section('pb'))

    def test_section_stays_remembered_over_further_restarts(self):
        self.restart(self.WITHOUT_PB)
        self.restart(self.WITHOUT_PB)
        self.assertEqual({'db': 1}, self.readers({'x': 1, 'instance': 'pb'}))

    def test_name_never_seen_still_binds_nobody(self):
        self.restart(self.WITHOUT_PB)
        self.assertEqual({}, self.readers({'x': 1, 'instance': 'pc'}))

    def test_section_that_lost_its_parameters_or_its_plugin_name(self):
        for rest in ('Pb:\n', 'Pb:\n    some_parameter: 1\n    plugin_enabled: false\n'):
            with self.subTest(rest=rest):
                self.restart(self.WITHOUT_PB + rest)
                self.assertEqual({'db': 1}, self.readers({'x': 1, 'instance': 'pb'}))

    def test_configuration_wins_over_the_remembered_plugin(self):
        self.restart(section('pa') + section('Pb', 'knx'))
        self.assertEqual({'pa': 1, 'Pb': 1}, self.readers({'x': 1, 'instance': 'pb'}))

    def test_renaming_a_section_in_case_only_forgets_the_old_spelling(self):
        with self.assertNoLogs('lib.plugin', 'ERROR'):
            self.restart(self.CONFIG.replace('Pb:', 'pb:'))
        self.assertEqual('pb', self.plugins.find_section('Pb').name)

    def test_file_is_written_on_changes_only(self):
        before = os.stat(self.sections_file)
        self.restart(self.CONFIG)
        after = os.stat(self.sections_file)
        self.assertEqual((before.st_ino, before.st_mtime_ns), (after.st_ino, after.st_mtime_ns))

    def test_unusable_file_does_not_keep_the_plugins_from_being_loaded(self):
        for content in ('a: [', '- x\n', 'Pb: 5\n', ''):
            with self.subTest(content=content):
                with open(self.sections_file, 'w', encoding='utf8') as f:
                    f.write(content)
                self.restart(self.WITHOUT_PB)
                self.assertEqual({'pa': 1, 'db': 1}, self.readers({'x': 1}))
                self.assertEqual({}, self.readers({'x': 1, 'instance': 'pb'}))

    def test_unwritable_file_does_not_keep_the_plugins_from_being_loaded(self):
        self.sections_file = os.path.join(os.path.dirname(self.configfile), 'missing', 'plugin_sections.yaml')
        with self.assertLogs('lib.plugin', 'WARNING') as logs:
            self.restart(self.CONFIG)
        self.assertTrue(any('plugin_sections.yaml' in line for line in logs.output))
        self.assertEqual({'pa': 1, 'db': 1}, self.readers({'x': 1}))


class TestSectionNamesDifferingInCaseOnly(BindingTestCase):
    CONFIG = section('foo') + section('Foo')

    def test_exact_spelling_decides(self):
        for name in ('foo', 'Foo'):
            with self.subTest(name=name):
                self.assertEqual({name: 1}, self.readers({f'x@{name}': 1}))
                self.assertEqual({name: 1}, self.readers({'x': 1, 'instance': name}))
        self.assertEqual({}, self.readers({'x@FOO': 1}))

    def test_error_is_logged(self):
        with self.assertLogs('lib.plugin', 'ERROR') as logs:
            self.plugins.refresh_plugin_config()
        self.assertIn('foo, Foo', logs.output[0])


class TestPluginNameSpelling(BindingTestCase):
    CONFIG = section('one', 'wol') + section('two', 'WOL')

    def test_sections_of_one_plugin_are_counted_together(self):
        self.assertEqual(
            {'one': 'one', 'two': 'two'},
            {p.get_configname(): p.get_instance_name() for p in self.plugins.return_plugins()},
        )


class TestDefaultInstance(BindingTestCase):
    def instances(self, config: str) -> dict[str, str]:
        """Load *config* and return the instance name of every loaded section."""
        self.load(config)
        return {p.get_configname(): p.get_instance_name() for p in self.plugins.return_plugins()}

    def test_default_instance_is_a_switch(self):
        for value, instance in {'true': '', '': '', 'false': 'one', "'no'": 'one'}.items():
            with self.subTest(value=value):
                config = section('one', extra=f'default_instance: {value}') + section('two')
                self.assertEqual({'one': instance, 'two': 'two'}, self.instances(config))

    def test_lone_section_is_the_default_instance_even_with_the_switch_off(self):
        self.assertEqual({'one': ''}, self.instances(section('one', extra='default_instance: false')))

    def test_lone_enabled_section_does_not_replace_a_disabled_default_section(self):
        for mark in ('default_instance: true', 'instance: default'):
            with self.subTest(mark=mark):
                disabled = section('one', extra=f'{mark}\n    plugin_enabled: false')
                self.assertEqual({'two': 'two'}, self.instances(disabled + section('two')))
                self.assertEqual({}, self.readers({'x': 1}))
                self.assertEqual({'two': ''}, self.instances(disabled + section('two', extra='default_instance: true')))

    def test_disabling_a_section_keeps_the_names_of_the_others(self):
        for disabled in ('', 'plugin_enabled: false'):
            with self.subTest(disabled=disabled):
                instances = self.instances(section('one', extra=disabled) + section('two'))
                self.assertEqual('two', instances['two'])
                self.assertEqual({}, self.readers({'x': 1}))

    def test_a_removed_section_does_not_count(self):
        self.load(section('one') + section('two'))
        self.write(section('two'))
        conf = self.plugins.refresh_plugin_config().conf
        self.plugins.unload_plugin('one')
        self.plugins.unload_plugin('two')
        self.plugins.load_plugin('two', conf['two'])
        self.assertEqual({'two': 1}, self.readers({'x': 1}))

    def test_no_restart_notice_for_a_section_that_stays_the_default_instance(self):
        self.load(section('one', extra='default_instance: true'))
        self.write(section('one', extra='default_instance: true') + section('two'))
        self.assertEqual([], self.plugins.refresh_plugin_config().notices)


class TestSectionNamedDefault(BindingTestCase):
    def test_warning_if_it_is_not_the_default_instance(self):
        for config, expected in {
            section('default') + section('one'): 1,
            section('default', extra='default_instance: true') + section('one'): 0,
            section('default'): 0,
            section('default', extra='plugin_enabled: false') + section('one'): 0,
        }.items():
            with self.subTest(config=config):
                self.load(config)
                with self.assertLogs('lib.plugin', 'WARNING') as logs:
                    self.plugins.refresh_plugin_config()
                    logging.getLogger('lib.plugin').warning('end')
                self.assertEqual(expected, len(logs.output) - 1)


class TestUnloadedSection(BindingTestCase):
    def test_default_instance_does_not_take_over_while_a_sibling_is_unloaded(self):
        self.assertTrue(self.plugins.unload_plugin('Pb'))
        self.assertEqual({'db': 1}, self.readers({'x': 1, 'instance': 'Pb'}))


class TestLegacyInstances(BindingTestCase):
    def test_bare_attribute_and_exact_spelling_as_before(self):
        self.sh._legacy_instances = True
        self.assertEqual(1, self.readers({'x': 1, 'x@pa': 2})['pa'])
        self.assertNotIn('pa', self.readers({'x@PA': 1}))
        self.assertNotIn('pa', self.readers({'x@default': 1}))


if __name__ == '__main__':
    unittest.main(verbosity=2)
