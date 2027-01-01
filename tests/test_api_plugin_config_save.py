"""
Tests for modules/admin/api_plugin.py's PluginController.add()/update() - the
backend that writes a plugin section edited in shngadmin to etc/plugin.yaml.
"""

import shutil
import tempfile
import unittest
from unittest.mock import patch

import lib.shyaml as shyaml

from . import common
from tests.mock.core import MockSmartHome

common.register_shng_log_levels()

from modules.admin.api_plugin import PluginController  # noqa: E402
from modules.admin.pullimpact import PendingReloads  # noqa: E402

# What GET /api/plugins/config annotates a section with, sent back by a client that saves it unchanged.
RUNTIME_KEYS = {'_loaded': True, '_reload_pending': False, '_running': True, '_meta': {}, '_description': {}}


class _FakeModule:
    def __init__(self, sh):
        self._sh = sh
        self.pending_plugin_reloads = PendingReloads()


class _SectionSaveTestCase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmpdir)
        shutil.copy(common.BASE + '/tests/resources/plugin_disabled_sections.yaml', self.tmpdir + '/plugin.yaml')
        self.sh = MockSmartHome()
        self.controller = PluginController(_FakeModule(self.sh))
        self.controller.plugins = self.sh.with_plugins_from(self.tmpdir + '/plugin')

    def _send(self, method, section, config):
        with patch.object(self.controller, 'get_body', return_value={'config': config}):
            return getattr(self.controller, method)(section)

    def _section(self, name):
        return dict(shyaml.yaml_load_roundtrip(self.tmpdir + '/plugin.yaml')[name])


class TestSavedSectionHasNoRuntimeKeys(_SectionSaveTestCase):
    def test_update_drops_runtime_keys_and_keeps_the_parameters(self):
        config = {'plugin_name': 'wol', 'class_path': 'x', 'class_name': 'CyclePlugin', **RUNTIME_KEYS}

        self._send('update', 'lone_enabled', config)

        self.assertEqual(
            self._section('lone_enabled'), {'plugin_name': 'wol', 'class_path': 'x', 'class_name': 'CyclePlugin'}
        )

    def test_add_drops_runtime_keys(self):
        self._send('add', 'fresh', {'plugin_name': 'cli', **RUNTIME_KEYS})

        self.assertEqual(self._section('fresh'), {'plugin_name': 'cli'})


class TestSavingKeepsTheEnabledState(_SectionSaveTestCase):
    """plugin_enabled is switched by its own action; saving parameters without it leaves it as it is."""

    CONFIG = {'plugin_name': 'wol', 'class_path': 'x', 'class_name': 'CyclePlugin'}

    def test_a_disabled_section_stays_disabled(self):
        self._send('update', 'lone_disabled', dict(self.CONFIG))

        self.assertIs(self._section('lone_disabled')['plugin_enabled'], False)

    def test_an_enabled_section_stays_enabled(self):
        self._send('update', 'lone_enabled', dict(self.CONFIG))

        self.assertNotIn('plugin_enabled', self._section('lone_enabled'))

    def test_the_text_false_which_the_api_delivers_keeps_the_section_disabled(self):
        self._send('update', 'lone_disabled', {**self.CONFIG, 'plugin_enabled': 'False'})

        self.assertIs(self._section('lone_disabled')['plugin_enabled'], False)

    def test_a_state_sent_by_the_client_is_applied(self):
        self._send('update', 'lone_disabled', {**self.CONFIG, 'plugin_enabled': True})
        self._send('update', 'lone_enabled', {**self.CONFIG, 'plugin_enabled': False})

        self.assertNotIn('plugin_enabled', self._section('lone_disabled'))
        self.assertIs(self._section('lone_enabled')['plugin_enabled'], False)


class TestUnreadableConfigIsNotOverwritten(unittest.TestCase):
    """A plugin.yaml the editing loader rejects (duplicate key) keeps its content."""

    CONTENT = 'one:\n    plugin_name: cli\n    port: 1\n    port: 2\ntwo:\n    plugin_name: wol\n'

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmpdir)
        self.filename = self.tmpdir + '/plugin.yaml'
        with open(self.filename, 'w') as f:
            f.write(self.CONTENT)
        sh = MockSmartHome()
        self.controller = PluginController(_FakeModule(sh))
        self.controller.plugins = sh.with_plugins_from(self.tmpdir + '/plugin')

    def _assert_refused(self, call, *args):
        with patch.object(self.controller, 'get_body', return_value={'config': {'plugin_name': 'cli'}}):
            with self.assertRaisesRegex(ValueError, 'port'):
                call(*args)
        with open(self.filename) as f:
            self.assertEqual(self.CONTENT, f.read())

    def test_add_is_refused(self):
        self._assert_refused(self.controller.add, 'fresh')

    def test_update_is_refused(self):
        self._assert_refused(self.controller.update, 'two')

    def test_delete_is_refused(self):
        self._assert_refused(self.controller.delete, 'two')

    def test_loading_an_enabled_section_stays_possible(self):
        with patch.object(self.controller.plugins, 'start_plugin'):
            self.controller.handle_plugin_lifecycle('two', 'load')
        with open(self.filename) as f:
            self.assertEqual(self.CONTENT, f.read())


if __name__ == '__main__':
    unittest.main()
