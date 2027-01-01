"""Tests for what lib.plugin.Plugins remembers of a plugin: its last failure and the settings it was loaded with."""

import importlib
import logging
import shutil
import tempfile
import threading
import unittest
from typing import Any
from unittest.mock import patch

from . import common
from tests.mock.core import MockSmartHome

common.register_shng_log_levels()

from lib.pluginfailure import FailurePhase, collect_load_errors

PACKAGE = 'tests.fixture_failing_plugin'
SECTION = {'plugin_name': 'wol', 'class_path': PACKAGE, 'class_name': 'FailingPlugin'}


class FailureTestCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, directory)
        self.plugins: Any = MockSmartHome().with_plugins_from(directory + '/plugin')

    def fail_in(self, place):
        """Makes the plugin fail in the given place until the end of the test, '' repairs it."""
        cls = importlib.import_module(PACKAGE).FailingPlugin
        patcher = patch.object(cls, 'fail_in', place)
        patcher.start()
        self.addCleanup(patcher.stop)

    def failure(self, name='dev'):
        failure = self.plugins.get_failure(name)
        return failure and (failure.phase, failure.reason)

    def start(self):
        self.assertTrue(self.plugins.start_plugin('dev'))
        self.plugins.get_pluginthread('dev').join(timeout=5)


class TestLoadFailure(FailureTestCase):
    def test_plugin_giving_up_reports_its_first_error(self):
        self.fail_in('init')
        self.assertFalse(self.plugins.load_plugin('dev', SECTION))
        self.assertEqual((FailurePhase.LOAD, 'no host configured'), self.failure())

    def test_exception_in_init_is_the_reason(self):
        self.fail_in('init_raises')
        self.assertFalse(self.plugins.load_plugin('dev', SECTION))
        self.assertEqual((FailurePhase.LOAD, 'ValueError: bad port'), self.failure())

    def test_missing_module_is_the_reason(self):
        self.assertFalse(self.plugins.load_plugin('dev', {**SECTION, 'class_path': 'tests.no_such_plugin'}))
        phase, reason = self.failure() or (None, '')
        self.assertEqual(FailurePhase.LOAD, phase)
        self.assertIn('no_such_plugin', reason)

    def test_failed_load_keeps_the_imported_code(self):
        cls = importlib.import_module(PACKAGE).FailingPlugin
        self.fail_in('init')
        self.assertFalse(self.plugins.load_plugin('dev', SECTION))
        self.fail_in('')
        self.assertTrue(self.plugins.load_plugin('dev', SECTION))
        self.assertIs(cls, type(self.plugins.return_plugin('dev')))

    def test_successful_load_clears_the_failure(self):
        self.fail_in('init')
        self.assertFalse(self.plugins.load_plugin('dev', SECTION))
        self.fail_in('')
        self.assertTrue(self.plugins.load_plugin('dev', SECTION))
        self.assertIsNone(self.failure())

    def test_disabled_section_is_no_failure(self):
        self.assertFalse(self.plugins.load_plugin('dev', {**SECTION, 'plugin_enabled': False}))
        self.assertIsNone(self.failure())

    def test_errors_of_other_threads_are_ignored(self):
        with collect_load_errors('lib') as errors:
            thread = threading.Thread(target=logging.getLogger('lib.other').error, args=('unrelated',))
            thread.start()
            thread.join()
        self.assertEqual('', errors.reason)


class TestStartFailure(FailureTestCase):
    def setUp(self):
        super().setUp()
        self.assertTrue(self.plugins.load_plugin('dev', SECTION))

    def test_crash_in_run_is_remembered_although_the_plugin_claims_to_run(self):
        self.fail_in('run')
        self.start()
        self.assertTrue(self.plugins.return_plugin('dev').alive)
        self.assertEqual((FailurePhase.START, 'ConnectionError: connection refused'), self.failure())

    def test_successful_start_clears_the_failure(self):
        self.fail_in('run')
        self.start()
        self.fail_in('')
        self.plugins.run_plugin(self.plugins.return_plugin('dev'))
        self.assertIsNone(self.failure())

    def test_unload_clears_the_failure(self):
        self.fail_in('run')
        self.start()
        self.assertTrue(self.plugins.unload_plugin('dev'))
        self.assertIsNone(self.failure())


class TestConfigChanged(FailureTestCase):
    def setUp(self):
        super().setUp()
        self.assertTrue(self.plugins.load_plugin('dev', {**SECTION, 'port': 1}))

    def test_other_settings_are_a_change(self):
        self.assertEqual(set(), self.plugins.changed_settings('dev', {**SECTION, 'port': 1}))
        self.assertEqual({'port', 'host'}, self.plugins.changed_settings('dev', {**SECTION, 'port': 2, 'host': 'x'}))
        self.assertEqual({'port'}, self.plugins.changed_settings('dev', SECTION))

    def test_switching_the_section_off_is_no_change(self):
        section = {**SECTION, 'port': 1, 'plugin_enabled': False}
        self.assertEqual(set(), self.plugins.changed_settings('dev', section))

    def test_plugin_that_is_not_loaded_has_no_change(self):
        self.assertTrue(self.plugins.unload_plugin('dev'))
        self.assertEqual(set(), self.plugins.changed_settings('dev', SECTION))


if __name__ == '__main__':
    unittest.main(verbosity=2)
