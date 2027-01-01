"""
Tests for modules/admin/api_plugins.py: the plugin list of shngadmin's plugin configuration page
(PluginsConfigController.read()) and the plugins offered for adding (PluginsInstalledController.read()).
"""

import json
import os
import shutil
import tempfile
import unittest
import unittest.mock
from typing import Any

from . import common
from tests.mock.core import MockSmartHome
from tests.sdp_harness import load_plugin

common.register_shng_log_levels()

import lib.shyaml as shyaml
from lib.metadata import Metadata
from modules.admin.api_plugins import PluginsConfigController, PluginsInstalledController, PluginsStateController
from modules.admin.pullimpact import PendingReloads


class _FakeModule:
    def __init__(self, sh):
        self._sh = sh
        self.pending_plugin_reloads = PendingReloads()


class TestState(unittest.TestCase):
    """GET /api/plugins/state: what etc/plugin.yaml asks for next to what is loaded and running."""

    def setUp(self):
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        self.filename = tmpdir.name + '/plugin.yaml'
        shutil.copy(common.BASE + '/tests/resources/plugin_disabled_sections.yaml', self.filename)
        self.sh = MockSmartHome()
        self.plugins = self.sh.with_plugins_from(tmpdir.name + '/plugin')
        self.controller = PluginsStateController(_FakeModule(self.sh))
        self.controller.plugins = self.plugins

    def state(self, name):
        entry = {entry['configname']: entry for entry in json.loads(self.controller.read())}[name]
        self.assertEqual('wol', entry['pluginname'])
        return entry['enabled'], entry['loaded'], entry['running']

    def test_tells_stopped_running_and_disabled_plugins_apart(self):
        plugin = self.plugins.return_plugin('lone_enabled')
        assert plugin is not None
        for running in (False, True):
            plugin.alive = running
            self.assertEqual((True, True, running), self.state('lone_enabled'))
        self.assertEqual((False, False, False), self.state('lone_disabled'))

    def test_an_enabled_plugin_that_could_not_be_loaded_is_listed(self):
        with open(self.filename, 'a', encoding='utf8') as f:
            f.write('broken:\n    plugin_name: wol\n    class_path: tests.no_such_plugin\n    class_name: X\n')

        self.assertEqual((True, False, False), self.state('broken'))

    def test_a_loaded_plugin_without_a_section_is_listed_as_not_enabled(self):
        with open(self.filename, 'w', encoding='utf8') as f:
            f.write('lone_disabled:\n    plugin_name: wol\n    plugin_enabled: false\n')

        self.assertEqual((False, True), self.state('lone_enabled')[:2])


class TestInstalledVersion(unittest.TestCase):
    """The version on disk is reported as soon as it changes, for loaded plugins and for others."""

    def setUp(self):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        self.base = base.name
        write_plugin(self.base, 'wol', '1.0.0')
        with open(self.base + '/plugin.yaml', 'w', encoding='utf8') as f:
            f.write(
                'off:\n    plugin_name: WOL\n    plugin_enabled: false\n'
                'frozen:\n    plugin_name: wol\n    plugin_version: 0.9.1\n    plugin_enabled: false\n'
                'missing:\n    plugin_name: nowhere\n    plugin_enabled: false\n'
            )
        self.sh = MockSmartHome()
        self.sh._base_dir = self.base
        self.controller = PluginsStateController(_FakeModule(self.sh))
        self.controller.plugins = self.plugins = self.sh.with_plugins_from(self.base + '/plugin')

    def version(self, name):
        entries = {entry['configname']: entry for entry in json.loads(self.controller.read())}
        return entries[name]['installed_version']

    def test_follows_an_update_of_a_plugin_that_is_not_loaded(self):
        self.assertEqual('1.0.0', self.version('off'))
        write_plugin(self.base, 'wol', '1.1.0')
        self.assertEqual('1.1.0', self.version('off'))

    def test_uses_the_files_of_the_loaded_plugin(self):
        write_plugin(self.base, 'loaded', '2.0.0')
        plugin: Any = unittest.mock.Mock(alive=True, _pause_item=None)
        plugin.get_configname.return_value = 'off'
        plugin.metadata = Metadata(self.sh, 'loaded', 'plugin')
        self.plugins._plugins.append(plugin)
        self.addCleanup(self.plugins._plugins.remove, plugin)

        write_plugin(self.base, 'loaded', '2.0.1')

        self.assertEqual('2.0.1', self.version('off'))
        self.assertEqual('2.0.0', plugin.metadata.get_version())

    def test_uses_the_files_of_a_frozen_version(self):
        write_plugin(self.base, 'wol/_pv_0_9_1', '0.9.1')
        self.assertEqual('0.9.1', self.version('frozen'))

    def test_is_empty_for_a_missing_plugin(self):
        self.assertEqual('', self.version('missing'))

    def test_is_the_version_of_the_plugin_not_another_one_in_the_file(self):
        filename = self.base + '/plugins/wol/plugin.yaml'
        for content, expected in (
            ("plugin:\n    # version: 9\n\n    type: x\n    version: '1.5'  # note\n", '1.5'),
            ('plugin:\n    type: x\nparameters:\n    version:\n        type: str\n', ''),
        ):
            with self.subTest(content=content):
                with open(filename, 'w', encoding='utf8') as f:
                    f.write(content)
                self.assertEqual(expected, self.version('off'))


class TestPausedState(unittest.TestCase):
    """A plugin stopped by setting its pause item is reported as paused, one that stopped otherwise is not."""

    def setUp(self):
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        rig = load_plugin(
            tmpdir.name,
            'tests.fixture_pause_plugin',
            'FixturePause',
            'dev:\n    pause:\n        type: bool\n',
            params={'pause_item': 'dev.pause'},
        )
        self.plugin = rig.plugin
        self.pause = rig.item('dev.pause')
        self.controller = PluginsStateController(_FakeModule(rig.sh))
        self.plugin.run()

    def state(self):
        entry = json.loads(self.controller.read())[0]
        return entry['running'], entry['paused']

    def test_running_plugin_is_not_paused(self):
        self.assertEqual((True, False), self.state())

    def test_plugin_stopped_by_its_pause_item_is_paused(self):
        self.pause(True, 'test')

        self.assertEqual((False, True), self.state())

    def test_write_back_of_the_paused_plugin_keeps_it_paused(self):
        self.pause(True, 'test')
        self.pause(True, self.plugin.get_fullname())

        self.assertEqual((False, True), self.state())

    def test_plugin_stopped_without_its_pause_item_is_not_paused(self):
        self.plugin.stop()

        self.assertEqual((False, False), self.state())

    def test_plugin_that_sets_its_pause_item_while_stopping_is_not_paused(self):
        self.plugin.stop()
        self.pause(True, self.plugin.get_fullname())

        self.assertEqual((False, False), self.state())


class TestReloadPending(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmpdir)
        shutil.copy(common.BASE + '/tests/resources/plugin_disabled_sections.yaml', self.tmpdir + '/plugin.yaml')
        self.sh = MockSmartHome()
        self.plugins = self.sh.with_plugins_from(self.tmpdir + '/plugin')
        self.module = _FakeModule(self.sh)
        self.controller = PluginsConfigController(self.module)
        self.controller.plugins = self.plugins

    def sections(self):
        return json.loads(self.controller.read())['plugin_config']

    def test_marks_the_sections_waiting_for_a_reload(self):
        self.module.pending_plugin_reloads.add(['lone_enabled'])

        sections = self.sections()

        self.assertTrue(sections['lone_enabled']['_reload_pending'])
        self.assertFalse(sections['lone_disabled']['_reload_pending'])

    def test_nothing_is_marked_by_default(self):
        self.assertFalse(any(section['_reload_pending'] for section in self.sections().values()))

    def test_tells_the_values_in_use_where_they_differ_from_the_configuration(self):
        plugin: Any = self.plugins.return_plugin('lone_enabled')
        plugin._parameters = {'port': 1, 'password': 'secret', 'host': 'same'}
        plugin._hide_parameters = {'password': True}
        self.assertEqual({}, self.sections()['lone_enabled']['_running_values'])

        with open(self.tmpdir + '/plugin.yaml', encoding='utf8') as f:
            config = f.read()
        with open(self.tmpdir + '/plugin.yaml', 'w', encoding='utf8') as f:
            f.write(config.replace('lone_enabled:\n', 'lone_enabled:\n    port: 2\n    password: other\n'))

        self.assertEqual({'password': None, 'port': 1}, self.sections()['lone_enabled']['_running_values'])
        self.assertEqual({}, self.sections()['lone_disabled']['_running_values'])

    def test_marks_a_loaded_plugin_whose_metadata_changed_on_disk(self):
        base = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, base)
        write_plugin(base, 'swapped', '1.0.0')
        self.sh._base_dir = base
        plugin: Any = self.plugins.return_plugin('lone_enabled')
        plugin.metadata = Metadata(self.sh, 'swapped', 'plugin')
        self.assertFalse(self.sections()['lone_enabled']['_reload_pending'])

        write_plugin(base, 'swapped', '1.0.1')
        self.assertTrue(self.sections()['lone_enabled']['_reload_pending'])

        plugin.metadata = Metadata(self.sh, 'swapped', 'plugin')
        self.assertFalse(self.sections()['lone_enabled']['_reload_pending'])


def write_plugin(base, name, version):
    """Writes the plugin.yaml of a plugin below base, replacing the file like git does."""
    directory = os.path.join(base, 'plugins', name)
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, 'new'), 'w') as f:
        f.write(
            f"plugin:\n    type: system\n    version: {version}\n    description:\n        de: 'x'\n        en: 'x'\n"
        )
    os.replace(os.path.join(directory, 'new'), os.path.join(directory, 'plugin.yaml'))


class TestInstalledPlugins(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.base)
        self.sh = MockSmartHome()
        self.sh._base_dir = self.base
        self.sh.shng_status = {'code': 20}
        self.sh.get_config_dir = lambda config: os.path.join(self.base, config)
        write_plugin(self.base, 'one', '1.0.0')
        write_plugin(self.base, 'two', '2.0.0')
        self.controller = PluginsInstalledController(_FakeModule(self.sh))

    def versions(self):
        return {name: data['version'] for name, data in json.loads(self.controller.read()).items()}

    def test_follows_changes_on_disk(self):
        self.assertEqual({'one': '1.0.0', 'two': '2.0.0'}, self.versions())

        write_plugin(self.base, 'one', '1.0.1')
        write_plugin(self.base, 'three', '3.0.0')
        shutil.rmtree(os.path.join(self.base, 'plugins', 'two'))

        self.assertEqual({'one': '1.0.1', 'three': '3.0.0'}, self.versions())

    def test_follows_a_directory_replaced_by_a_link(self):
        self.versions()
        plugins = os.path.join(self.base, 'plugins')
        write_plugin(os.path.join(self.base, 'elsewhere'), 'one', '9.0.0')
        os.rename(os.path.join(plugins, 'one'), os.path.join(self.base, 'original'))
        os.symlink(os.path.join(self.base, 'elsewhere', 'plugins', 'one'), os.path.join(plugins, 'one'))
        self.assertEqual('9.0.0', self.versions()['one'])

        os.remove(os.path.join(plugins, 'one'))
        os.rename(os.path.join(self.base, 'original'), os.path.join(plugins, 'one'))
        self.assertEqual('1.0.0', self.versions()['one'])

    def test_reads_unchanged_files_only_once(self):
        with unittest.mock.patch('modules.admin.api_plugins.shyaml.yaml_load', wraps=shyaml.yaml_load) as load:
            self.versions()
            self.versions()
            self.assertEqual(2, load.call_count)
            write_plugin(self.base, 'one', '1.0.1')
            self.versions()
            self.assertEqual(3, load.call_count)


class TestMissingPlugin(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmpdir)
        shutil.copy(common.BASE + '/tests/resources/plugin_disabled_sections.yaml', self.tmpdir + '/plugin.yaml')
        with open(self.tmpdir + '/plugin.yaml', 'a') as f:
            f.write('\nnot_installed:\n    plugin_name: no_such_plugin\n')
        self.sh = MockSmartHome()
        self.plugins = self.sh.with_plugins_from(self.tmpdir + '/plugin')
        self.controller = PluginsConfigController(_FakeModule(self.sh))
        self.controller.plugins = self.plugins

    def test_section_of_a_missing_plugin_does_not_break_the_list(self):
        sections = json.loads(self.controller.read())['plugin_config']

        self.assertIn('lone_enabled', sections)
        self.assertIsNone(sections['not_installed']['_meta'])
        self.assertEqual({'de': '', 'en': ''}, sections['not_installed']['_description'])
        self.assertFalse(sections['not_installed']['_loaded'])
