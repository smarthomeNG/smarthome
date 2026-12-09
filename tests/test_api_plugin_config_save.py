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


class TestSavedSectionHasNoRuntimeKeys(unittest.TestCase):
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

    def test_update_drops_runtime_keys_and_keeps_the_parameters(self):
        config = {'plugin_name': 'wol', 'class_path': 'x', 'class_name': 'CyclePlugin', **RUNTIME_KEYS}

        self._send('update', 'lone_enabled', config)

        self.assertEqual(
            self._section('lone_enabled'), {'plugin_name': 'wol', 'class_path': 'x', 'class_name': 'CyclePlugin'}
        )

    def test_add_drops_runtime_keys(self):
        self._send('add', 'fresh', {'plugin_name': 'cli', **RUNTIME_KEYS})

        self.assertEqual(self._section('fresh'), {'plugin_name': 'cli'})


if __name__ == '__main__':
    unittest.main()
