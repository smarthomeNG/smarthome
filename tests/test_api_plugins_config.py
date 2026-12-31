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

common.register_shng_log_levels()

import lib.shyaml as shyaml
from lib.metadata import Metadata
from modules.admin.api_plugins import PluginsConfigController, PluginsInstalledController
from modules.admin.pullimpact import PendingReloads


class _FakeModule:
    def __init__(self, sh):
        self._sh = sh
        self.pending_plugin_reloads = PendingReloads()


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
