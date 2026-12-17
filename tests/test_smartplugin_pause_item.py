#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Pause item handling of SmartPlugin."""

import tempfile
import unittest

from tests.fixture_pause_plugin import FixturePause, FixturePauseOwnUpdate, FixturePauseSeam, FixturePauseOwnHooks
from tests.sdp_harness import load_plugin

ITEMS = """
dev:
    pause:
        type: bool
    other:
        type: num
"""


class _PauseTestBase(unittest.TestCase):
    class_name = 'FixturePause'
    other_sections: dict = {}

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.rig = load_plugin(
            self._tmp.name,
            'tests.fixture_pause_plugin',
            self.class_name,
            ITEMS,
            params={'pause_item': 'dev.pause'},
            other_sections=self.other_sections,
        )
        assert isinstance(self.rig.plugin, FixturePause)
        self.plugin: FixturePause = self.rig.plugin
        self.pause = self.rig.item('dev.pause')
        self.plugin.run()
        self.plugin.lifecycle.clear()

    def tearDown(self):
        self._tmp.cleanup()


class TestBasePauseHandling(_PauseTestBase):
    def test_external_pause_stops_and_resume_runs(self):
        self.pause(True, 'test')
        self.pause(False, 'test')

        self.assertEqual(['stop', 'run'], self.plugin.lifecycle)

    def test_own_write_back_does_not_stop(self):
        self.pause(True, self.plugin.get_fullname())

        self.assertEqual([], self.plugin.lifecycle)


class TestMultiInstancePauseHandling(_PauseTestBase):
    other_sections = {'second': {'pause_item': 'dev.other'}}

    def test_instance_name_differs_from_short_name(self):
        self.assertNotEqual(self.plugin.get_shortname(), self.plugin.get_fullname())

    def test_own_write_back_does_not_stop(self):
        self.pause(True, self.plugin.get_fullname())

        self.assertEqual([], self.plugin.lifecycle)

    def test_external_pause_stops(self):
        self.pause(True, 'test')

        self.assertEqual(['stop'], self.plugin.lifecycle)


class TestPauseSeam(_PauseTestBase):
    class_name = 'FixturePauseSeam'

    def test_seam_receives_pause_states_instead_of_stop_run(self):
        assert isinstance(self.plugin, FixturePauseSeam)
        self.pause(True, 'test')
        self.pause(False, 'test')

        self.assertEqual([True, False], self.plugin.pause_requests)
        self.assertEqual([], self.plugin.lifecycle)


class TestOwnUpdateItemDelegatesPause(_PauseTestBase):
    class_name = 'FixturePauseOwnUpdate'

    def test_pause_item_is_handled_by_base(self):
        assert isinstance(self.plugin, FixturePauseOwnUpdate)
        self.pause(True, 'test')

        self.assertEqual(['stop'], self.plugin.lifecycle)
        self.assertEqual([], self.plugin.other_updates)

    def test_other_items_reach_own_update_item(self):
        assert isinstance(self.plugin, FixturePauseOwnUpdate)
        self.rig.item('dev.other')(42, 'test')

        self.assertEqual(['dev.other'], self.plugin.other_updates)


class TestRunWhilePaused(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.rig = load_plugin(
            self._tmp.name, 'tests.fixture_pause_plugin', 'FixturePause', ITEMS, params={'pause_item': 'dev.pause'}
        )
        assert isinstance(self.rig.plugin, FixturePause)
        self.plugin: FixturePause = self.rig.plugin
        self.pause = self.rig.item('dev.pause')
        self.pause(True, 'test')

    def test_run_is_noop_while_paused(self):
        self.plugin.run()

        self.assertEqual([], self.plugin.lifecycle)
        self.assertFalse(self.plugin.alive)

    def test_resume_starts_plugin_that_never_ran(self):
        self.pause(False, 'test')

        self.assertEqual(['run'], self.plugin.lifecycle)
        self.assertTrue(self.plugin.alive)

    def test_run_starts_plugin_when_not_paused(self):
        self.pause(False, 'test')
        self.plugin.lifecycle.clear()
        self.plugin.alive = False

        self.plugin.run()

        self.assertEqual(['run'], self.plugin.lifecycle)


class TestRunOverrideCallingSuper(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.rig = load_plugin(
            self._tmp.name,
            'tests.fixture_pause_plugin',
            'FixturePauseSuperRun',
            ITEMS,
            params={'pause_item': 'dev.pause'},
        )
        assert isinstance(self.rig.plugin, FixturePause)
        self.plugin: FixturePause = self.rig.plugin
        self.pause = self.rig.item('dev.pause')

    def test_paused_skips_whole_override_chain(self):
        self.pause(True, 'test')

        self.plugin.run()

        self.assertEqual([], self.plugin.lifecycle)

    def test_not_paused_runs_override_and_super_once_each(self):
        self.plugin.run()

        self.assertEqual(['child', 'run'], self.plugin.lifecycle)


class TestPluginWithOwnHooks(_PauseTestBase):
    class_name = 'FixturePauseOwnHooks'

    def test_pause_item_does_not_reach_parse_item_and_update_item(self):
        assert isinstance(self.plugin, FixturePauseOwnHooks)
        self.pause(True, 'test')

        self.assertEqual(['dev.other'], [path for path in self.plugin.parsed if path != 'dev'])
        self.assertEqual([], self.plugin.updated)
        self.assertEqual(['stop'], self.plugin.lifecycle)

    def test_other_items_still_reach_update_item(self):
        assert isinstance(self.plugin, FixturePauseOwnHooks)
        self.rig.item('dev.other')(1, 'test')

        self.assertEqual(['dev.other'], self.plugin.updated)


class TestPauseItemParsedAgain(_PauseTestBase):
    def test_pause_item_works_again_after_remove_and_parse(self):
        self.plugin.remove_item(self.pause)
        update = self.plugin.parse_item(self.pause)
        self.pause.add_method_trigger(update)
        self.plugin.lifecycle.clear()
        self.plugin.alive = True

        self.pause(True, 'test')

        self.assertEqual(['stop'], self.plugin.lifecycle)


class TestMissingPauseItem(unittest.TestCase):
    def _run_plugin(self, params: dict[str, str]) -> tuple[bool, list[str]]:
        """Load and run a plugin with ``params``; return whether it runs and what was warned."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        rig = load_plugin(tmp.name, 'tests.fixture_pause_plugin', 'FixturePause', ITEMS, params=params)
        rig.plugin.run()
        return rig.plugin.alive, [message for message in rig.logs.messages() if 'pause item' in message]

    def test_configured_but_missing_item_warns_and_plugin_runs(self):
        alive, warnings = self._run_plugin({'pause_item': 'dev.tpyo'})

        self.assertTrue(alive)
        self.assertEqual(1, len(warnings))
        self.assertIn('dev.tpyo', warnings[0])

    def test_existing_item_does_not_warn(self):
        self.assertEqual((True, []), self._run_plugin({'pause_item': 'dev.pause'}))

    def test_unconfigured_pause_item_does_not_warn(self):
        self.assertEqual((True, []), self._run_plugin({}))


if __name__ == '__main__':
    unittest.main(verbosity=2)
