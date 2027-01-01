from . import common
import os
import shutil
import tempfile
import unittest

from tests.mock.core import MockSmartHome

common.register_shng_log_levels()


class TestInstanceCountIncludesDisabledSections(unittest.TestCase):
    """
    Switching a section off with ``plugin_enabled: false`` does not change the instance names of the
    other sections of the plugin: a disabled section counts like an enabled one.
    """

    def setUp(self):
        self.sh = MockSmartHome()
        self.plugins = self.sh.with_plugins_from(common.BASE + '/tests/resources/plugin_disabled_sections')

    def test_enabled_section_next_to_a_disabled_one_is_named(self):
        thread = self.plugins.get_pluginthread('lone_enabled')
        self.assertIsNotNone(thread)
        self.assertEqual(thread.plugin.get_instance_name(), 'lone_enabled')

    def test_disabled_section_is_not_loaded(self):
        self.assertIsNone(self.plugins.get_pluginthread('lone_disabled'))

    def test_items_of_the_disabled_section_are_not_taken_over_by_the_loaded_one(self):
        plugin = self.plugins.return_plugin('lone_enabled')
        self.assertFalse(plugin.has_iattr({'wol_mac': 1}, 'wol_mac'))
        self.assertTrue(plugin.has_iattr({'wol_mac': 1, 'instance': ['lone_enabled']}, 'wol_mac'))
        self.assertFalse(plugin.has_iattr({'wol_mac': 1, 'instance': ['lone_disabled']}, 'wol_mac'))

    def test_disabled_section_is_found(self):
        self.assertEqual(self.plugins.find_section('lone_enabled'), ('lone_enabled', 'wol', True))
        self.assertEqual(self.plugins.find_section('lone_disabled'), ('lone_disabled', 'wol', True))
        self.assertIsNone(self.plugins.find_section('unknown'))


class TestInvalidSection(unittest.TestCase):
    """A section without parameters is reported and does not keep the other sections from being loaded."""

    def test_other_sections_are_loaded(self):
        valid = SECOND_SECTION.replace('    instance: second\n', '')
        for invalid in ('broken:\n', 'broken: text\n'):
            with self.subTest(section=invalid), tempfile.TemporaryDirectory() as tmpdir:
                with open(os.path.join(tmpdir, 'plugin.yaml'), 'w') as f:
                    f.write(invalid + valid)
                sh = MockSmartHome()

                with self.assertLogs('lib.plugin', 'ERROR') as logs:
                    plugins = sh.with_plugins_from(os.path.join(tmpdir, 'plugin'))

                self.assertIsNotNone(plugins.return_plugin('second'))
                self.assertIn("'broken'", logs.output[0])
                self.assertIn('broken', plugins.get_section_names())
                self.assertIsNone(plugins.find_section('broken'))


SECOND_SECTION = """
second:
    plugin_name: wol
    class_path: tests.fixture_reload_cycle_plugin
    class_name: CyclePlugin
    instance: second
"""


class TestRefreshPluginConfig(unittest.TestCase):
    """
    Plugins loaded at runtime (admin UI) must see the current plugin.yaml: the usage
    count is refreshed from disk, and a notice is raised when a count rising above 1
    leaves an already loaded instance with the default (unnamed) instance.
    """

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmpdir)
        with open(self.tmpdir + '/plugin.yaml', 'w', encoding='utf8') as f:
            f.write(SECOND_SECTION.replace('second', 'lone_enabled').replace('    instance: lone_enabled\n', ''))
        self.sh = MockSmartHome()
        self.plugins = self.sh.with_plugins_from(self.tmpdir + '/plugin')

    def _add_second_section(self):
        with open(self.tmpdir + '/plugin.yaml', 'a', encoding='utf8') as f:
            f.write(SECOND_SECTION)

    def test_refresh_updates_the_known_sections(self):
        self._add_second_section()
        with open(self.tmpdir + '/plugin.yaml', 'a', encoding='utf8') as f:
            f.write('other:\n    plugin_name: knx\n    plugin_enabled: false\n')
        self.plugins.refresh_plugin_config()
        self.assertEqual(self.plugins.find_section('second'), ('second', 'wol', True))
        self.assertEqual(self.plugins.find_section('other'), ('other', 'knx', True))

    def test_refresh_counts_section_added_after_startup(self):
        self._add_second_section()
        result = self.plugins.refresh_plugin_config()
        self.assertIn('second', result.conf)
        self.assertEqual(self.plugins._plugins_count, {'wol': 2})

    def test_runtime_loaded_second_section_gets_own_instance(self):
        self._add_second_section()
        conf = self.plugins.refresh_plugin_config().conf
        self.assertTrue(self.plugins.load_plugin('second', conf['second']))
        self.assertEqual(self.plugins.get_pluginthread('second').plugin.get_instance_name(), 'second')

    def test_notice_when_loaded_instance_keeps_default_name(self):
        self._add_second_section()
        with self.assertLogs('lib.plugin', level='WARNING') as logs:
            result = self.plugins.refresh_plugin_config()
        self.assertEqual(len(result.notices), 1)
        self.assertIn('lone_enabled', result.notices[0])
        self.assertIn(result.notices[0], '\n'.join(logs.output))

    def test_notice_is_raised_only_once(self):
        self._add_second_section()
        self.plugins.refresh_plugin_config()
        self.assertEqual(self.plugins.refresh_plugin_config().notices, [])

    def test_no_notice_without_count_change(self):
        self.assertEqual(self.plugins.refresh_plugin_config().notices, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
