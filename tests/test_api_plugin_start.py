"""
Tests for starting and restarting plugins with modules/admin/api_plugin.py, and for what
GET /api/plugins/state reports about failures and changes.
"""

import json
import tempfile
import unittest
from typing import Any

from . import common
from tests.mock.core import MockSmartHome
from tests.sdp_harness import load_plugin

common.register_shng_log_levels()

from modules.admin.api_plugin import PluginController
from modules.admin.api_plugins import PluginsStateController
from modules.admin.pullimpact import PendingReloads

SECTION = """
{name}:
    plugin_name: wol
    class_path: tests.fixture_failing_plugin
    class_name: FailingPlugin
    instance: {name}
    marker: {marker}
"""


class _FakeModule:
    def __init__(self, sh):
        self._sh = sh
        self.pending_plugin_reloads = PendingReloads()


class StartTestCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.filename = directory.name + '/plugin.yaml'
        self.write_config('old')
        sh = MockSmartHome()
        self.plugins: Any = sh.with_plugins_from(directory.name + '/plugin')
        self.module = _FakeModule(sh)
        self.controller = PluginController(self.module)
        self.controller.plugins = self.plugins
        self.state_controller = PluginsStateController(self.module)
        self.state_controller.plugins = self.plugins

    def write_config(self, marker):
        """Writes sections one and two; the marker of section one is the changed setting."""
        with open(self.filename, 'w', encoding='utf8') as f:
            f.write(SECTION.format(name='one', marker=marker) + SECTION.format(name='two', marker='x'))

    def request(self, name, action):
        response = json.loads(self.controller.update(name, action))
        for loaded in ('one', 'two'):
            thread = self.plugins.get_pluginthread(loaded)
            if thread is not None and thread.ident is not None:
                thread.join(timeout=5)
        return response

    def state(self, name):
        return {entry['configname']: entry for entry in json.loads(self.state_controller.read())}[name]


class TestStart(StartTestCase):
    def test_unchanged_plugin_is_started_again_without_loading_it(self):
        self.request('one', 'start')
        self.request('one', 'stop')
        plugin = self.plugins.return_plugin('one')

        self.assertEqual({'result': 'ok'}, self.request('one', 'start'))

        self.assertIs(plugin, self.plugins.return_plugin('one'))
        self.assertTrue(plugin.alive)

    def test_changed_settings_load_only_this_instance_again(self):
        one, two = self.plugins.return_plugin('one'), self.plugins.return_plugin('two')
        self.write_config('new')
        self.assertEqual(['config'], self.state('one')['reload_reasons'])
        self.assertEqual([], self.state('two')['reload_reasons'])

        self.assertEqual('ok', self.request('one', 'start')['result'])

        self.assertIsNot(one, self.plugins.return_plugin('one'))
        self.assertTrue(self.plugins.return_plugin('one').alive)
        self.assertIs(two, self.plugins.return_plugin('two'))
        self.assertEqual([], self.state('one')['reload_reasons'])

    def test_changed_code_reloads_all_instances_and_starts_this_one(self):
        one, two = self.plugins.return_plugin('one'), self.plugins.return_plugin('two')
        self.module.pending_plugin_reloads.add(['one', 'two'])
        self.assertEqual(['code'], self.state('one')['reload_reasons'])

        self.assertEqual('ok', self.request('one', 'start')['result'])

        self.assertIsNot(one, self.plugins.return_plugin('one'))
        self.assertIsNot(two, self.plugins.return_plugin('two'))
        self.assertTrue(self.plugins.return_plugin('one').alive)
        self.assertFalse(self.plugins.return_plugin('two').alive)
        self.assertEqual([], self.state('two')['reload_reasons'])

    def test_restart_replaces_a_running_plugin(self):
        self.request('one', 'start')
        plugin = self.plugins.return_plugin('one')

        self.assertEqual('ok', self.request('one', 'restart')['result'])

        self.assertFalse(plugin.alive)
        self.assertIsNot(plugin, self.plugins.return_plugin('one'))
        self.assertTrue(self.plugins.return_plugin('one').alive)

    def test_instance_loaded_next_to_outdated_code_waits_for_a_reload_too(self):
        self.request('one', 'unload')
        self.module.pending_plugin_reloads.add(['two'])

        self.request('one', 'load')

        self.assertEqual(['code'], self.state('one')['reload_reasons'])


class TestFailures(StartTestCase):
    def test_no_failure_by_default(self):
        self.assertIsNone(self.state('one')['failure'])

    def test_failed_start_is_reported_until_it_succeeds(self):
        self.request('one', 'start')
        self.request('one', 'stop')
        plugin = self.plugins.return_plugin('one')
        plugin.fail_in = 'run'

        response = self.request('one', 'start')

        self.assertEqual({'result': 'error', 'description': 'ConnectionError: connection refused'}, response)
        state = self.state('one')
        self.assertTrue(state['running'])
        self.assertEqual('start', state['failure']['phase'])
        self.assertEqual('ConnectionError: connection refused', state['failure']['reason'])

        self.assertEqual('ok', self.request('one', 'start')['result'])
        self.assertFalse(plugin.alive)
        self.assertIsNone(self.state('one')['failure'])

    def test_failed_load_is_reported_with_its_reason(self):
        self.request('one', 'unload')
        with open(self.filename, 'w', encoding='utf8') as f:
            f.write(SECTION.format(name='one', marker='x').replace('fixture_failing_plugin', 'no_such_plugin'))

        response = self.request('one', 'load')

        self.assertEqual('error', response['result'])
        self.assertIn('no_such_plugin', response['description'])
        self.assertEqual('load', self.state('one')['failure']['phase'])


class TestStartOfAPausedPlugin(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.rig = load_plugin(
            directory.name,
            'tests.fixture_pause_plugin',
            'FixturePause',
            'dev:\n    pause:\n        type: bool\n',
            params={'pause_item': 'dev.pause'},
        )
        self.controller = PluginController(_FakeModule(self.rig.sh))

    def test_start_resets_the_pause_item_and_runs_the_plugin_once(self):
        plugin: Any = self.rig.plugin
        pause = self.rig.item('dev.pause')
        plugin.run()
        pause(True, 'test')
        self.assertFalse(plugin.alive)
        plugin.lifecycle.clear()

        response = self.controller.handle_plugin_action(plugin.get_configname(), 'start')

        self.assertEqual({'result': 'ok'}, response)
        self.assertFalse(pause())
        self.assertEqual(['run'], plugin.lifecycle)


if __name__ == '__main__':
    unittest.main(verbosity=2)
