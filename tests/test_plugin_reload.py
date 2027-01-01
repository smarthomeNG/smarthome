from . import common
import os
import shutil
import sys
import tempfile
import threading
import unittest
from typing import Any

import lib.shyaml as shyaml
from tests.mock.core import MockSmartHome

common.register_shng_log_levels()


class TestGetPluginthreadEarlyOrder(unittest.TestCase):
    """
    Regression test for lib/plugin.py's get_pluginthread(): plugins loaded at
    runtime (i.e. any load_plugin() call outside the initial bulk __init__
    loop) with startorder: early/late in their plugin.yaml get appended to
    Plugins.threads_early/threads_late instead of Plugins._threads - those two
    lists are only ever merged into _threads once, inside __init__, never
    again afterward. get_pluginthread() must also find such a plugin once
    loaded post-startup, or unload_plugin() fails (self._threads.remove(None)
    raises ValueError, silently caught, unload_plugin returns False). Affects
    plugins/database, plugins/influxdb, plugins/influxdb2 (all
    startorder: early).
    """

    def setUp(self):
        self.sh = MockSmartHome()
        self.plugins = self.sh.with_plugins_from(common.BASE + '/tests/resources/plugin')

    def test_runtime_loaded_early_order_plugin_is_findable(self):
        loaded = self.plugins.load_plugin(
            'earlytest', {'class_path': 'tests.fixture_earlyorder_plugin', 'class_name': 'EarlyOrderPlugin'}
        )
        self.assertTrue(loaded)

        self.assertIsNotNone(
            self.plugins.get_pluginthread('earlytest'),
            'get_pluginthread() must find a startorder: early plugin loaded at runtime',
        )

    def test_runtime_loaded_early_order_plugin_can_be_unloaded(self):
        loaded = self.plugins.load_plugin(
            'earlytest', {'class_path': 'tests.fixture_earlyorder_plugin', 'class_name': 'EarlyOrderPlugin'}
        )
        self.assertTrue(loaded)

        self.assertTrue(
            self.plugins.unload_plugin('earlytest'),
            'unload_plugin() must succeed for a startorder: early plugin loaded at runtime',
        )

    def test_runtime_loaded_early_order_plugin_is_stopped_once_and_after_the_normal_plugins(self):
        stopped = []
        for name, conf in (
            ('earlytest', {'class_path': 'tests.fixture_earlyorder_plugin', 'class_name': 'EarlyOrderPlugin'}),
            ('normaltest', {'plugin_name': 'wol', 'class_path': 'tests.threaded_run_plugin'}),
        ):
            conf = {'class_name': 'ThreadedRunPlugin', **conf}
            self.assertTrue(self.plugins.load_plugin(name, conf))
            plugin: Any = self.plugins.return_plugin(name)
            plugin.stop = lambda name=name: stopped.append(name)

        self.plugins.stop()

        self.assertEqual(['normaltest', 'earlytest'], stopped)


class TestStartPlugin(unittest.TestCase):
    """
    Plugins.start_plugin() must start an already-loaded plugin via its own
    dedicated PluginWrapper thread (thread.start()), the same path bulk
    startup uses (Plugins.start()) - not by calling myplugin.run() directly
    on the caller's thread.
    """

    def setUp(self):
        self.sh = MockSmartHome()
        self.plugins = self.sh.with_plugins_from(common.BASE + '/tests/resources/plugin')

    def test_start_plugin_runs_on_dedicated_thread_not_caller(self):
        loaded = self.plugins.load_plugin(
            'threadedtest',
            {
                'plugin_name': 'wol',
                'class_name': 'ThreadedRunPlugin',
                'class_path': 'tests.threaded_run_plugin',
                'instance': 'threadedtest',
            },
        )
        self.assertTrue(loaded)
        myplugin = self.plugins.return_plugin('threadedtest')
        self.assertFalse(myplugin.alive)

        result = self.plugins.start_plugin('threadedtest')
        self.assertTrue(result)

        thread = self.plugins.get_pluginthread('threadedtest')
        thread.join(timeout=2)

        self.assertTrue(myplugin.alive)
        self.assertIsNotNone(myplugin.run_thread, 'run() must have executed')
        self.assertNotEqual(
            myplugin.run_thread, threading.current_thread(), 'run() must not execute synchronously on the caller thread'
        )

    def test_start_plugin_returns_false_for_unknown_configname(self):
        self.assertFalse(self.plugins.start_plugin('doesnotexist'))

    def test_start_plugin_does_not_crash_once_thread_has_already_finished(self):
        # ThreadedRunPlugin.run() returns immediately, so its PluginWrapper
        # thread naturally finishes right after start() - is_alive() goes
        # back to False, same as a thread that was *never* started.
        # threading.Thread.start() may only ever be called once per thread
        # object regardless of is_alive() - calling it a second time raises
        # RuntimeError, which start_plugin() must not let escape.
        loaded = self.plugins.load_plugin(
            'threadedtest2',
            {
                'plugin_name': 'wol',
                'class_name': 'ThreadedRunPlugin',
                'class_path': 'tests.threaded_run_plugin',
                'instance': 'threadedtest2',
            },
        )
        self.assertTrue(loaded)
        self.assertTrue(self.plugins.start_plugin('threadedtest2'))

        thread = self.plugins.get_pluginthread('threadedtest2')
        thread.join(timeout=2)
        self.assertFalse(thread.is_alive(), 'fixture plugin run() should have already returned')

        self.assertFalse(self.plugins.start_plugin('threadedtest2'))


class TestReloadPluginReturnValues(unittest.TestCase):
    """
    reload_plugin() must return False when unload_plugin() or load_plugin()
    (steps it calls internally) fails, not report success to callers (e.g.
    the admin API) while actually leaving the plugin unloaded - or, when
    unload_plugin() itself fails, leaving a second, fresh instance
    registered alongside a still-present, half-unloaded original under the
    same configname.

    Uses tests/resources/plugin_reload.yaml, a dedicated fixture (not the
    shared tests/resources/plugin.yaml), because reload_plugin() re-reads
    its config from disk on every call - the configname under test has to
    exist there, not just in an in-memory dict.
    """

    def setUp(self):
        self.sh = MockSmartHome()
        self.plugins = self.sh.with_plugins_from(common.BASE + '/tests/resources/plugin_reload')

    def test_reload_returns_false_and_leaves_original_untouched_when_unload_fails(self):
        loaded = self.plugins.load_plugin(
            'failingstop',
            {
                'plugin_name': 'wol',
                'class_name': 'FailingStopPlugin',
                'class_path': 'tests.reload_failing_stop_plugin',
                'instance': 'failingstop',
            },
        )
        self.assertTrue(loaded)
        original = self.plugins.return_plugin('failingstop')
        original.alive = True  # simulate a currently-running plugin, same flag unload_plugin() itself checks

        result = self.plugins.reload_plugin('failingstop')

        self.assertFalse(result, 'reload_plugin() must report failure when unload_plugin() fails')
        self.assertIs(
            self.plugins.return_plugin('failingstop'),
            original,
            'the original instance must still be registered, untouched, after a failed unload',
        )

    def test_reload_returns_false_when_load_fails_after_successful_unload(self):
        # reload_plugin() re-reads its config from disk on every call, so
        # changing class_name between the initial load and the reload
        # call is a real, on-disk config change - exactly what re-reading
        # on every reload is meant to pick up - not a mocked failure.
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, ignore_errors=True)
        conf_path = os.path.join(tmpdir, 'plugin_reload_dynamic')

        def write_conf(class_name):
            with open(conf_path + '.yaml', 'w') as f:
                f.write(
                    'broken:\n'
                    '    plugin_name: wol\n'
                    f'    class_name: {class_name}\n'
                    '    class_path: tests.qa_guard_good_plugin\n'
                )

        # with_plugins_from() bulk-loads every section present in conf_path
        # at construction time (same as etc/plugin.yaml at real startup) - no
        # separate load_plugin() call needed/wanted here, that would just
        # register a second, duplicate instance under the same configname.
        write_conf('GoodPlugin')
        sh2 = MockSmartHome()
        plugins2 = sh2.with_plugins_from(conf_path)
        self.assertIsNotNone(plugins2.return_plugin('broken'))

        write_conf('NoSuchPlugin')
        result = plugins2.reload_plugin('broken')

        self.assertFalse(result, 'reload_plugin() must report failure when load_plugin() fails on reread config')
        self.assertIsNone(
            plugins2.return_plugin('broken'),
            'a plugin that cannot be loaded must not still be registered after a failed reload',
        )


class TestReloadSubmodules(unittest.TestCase):
    """
    reload_plugin() only ever reload()-ed the plugin's own top-level module
    (mymodule = myplugin.__module__). Real plugins commonly import their own
    sibling submodules (e.g. hue2's __init__.py does `from .webif import
    WebInterface`) - reload()-ing only the top-level module re-executes
    `from .helper import get_message`, but since tests.fixture_reload_
    submodule_plugin.helper is still cached in sys.modules from the original
    load, that import just rebinds to the same, unchanged function - code
    edits to the submodule never take effect.
    """

    HELPER_PATH = os.path.join(common.BASE, 'tests', 'fixture_reload_submodule_plugin', 'helper.py')

    def setUp(self):
        self.sh = MockSmartHome()
        self.plugins = self.sh.with_plugins_from(common.BASE + '/tests/resources/plugin_reload')
        with open(self.HELPER_PATH) as f:
            original_source = f.read()
        self.addCleanup(self._write_helper, original_source)

    def _write_helper(self, source):
        with open(self.HELPER_PATH, 'w') as f:
            f.write(source)

    def test_reload_picks_up_changes_in_a_locally_imported_submodule(self):
        myplugin = self.plugins.return_plugin('submodulereload')
        self.assertEqual(myplugin.get_message(), 'original')

        self._write_helper("def get_message():\n    return 'updated'\n")

        result = self.plugins.reload_plugin('submodulereload')
        self.assertTrue(result)

        myplugin = self.plugins.return_plugin('submodulereload')
        self.assertEqual(
            myplugin.get_message(),
            'updated',
            'reload_plugin() must pick up code changes in a locally-imported submodule, not just the top-level module',
        )

    LEAF_PATH = os.path.join(common.BASE, 'tests', 'fixture_reload_submodule_plugin', 'leaf_dependency.py')

    def test_reload_order_lets_a_dependent_submodule_see_a_deeper_submodules_changes(self):
        # dependent_formatter.py imports from leaf_dependency.py. If
        # dependent_formatter reloads before leaf_dependency does, its
        # `from .leaf_dependency import get_value` line rebinds to a still-
        # stale get_value - the edit below would then never surface through
        # format_value(), even though leaf_dependency.py itself did reload.
        with open(self.LEAF_PATH) as f:
            original_source = f.read()
        self.addCleanup(lambda: open(self.LEAF_PATH, 'w').write(original_source))

        myplugin = self.plugins.return_plugin('submodulereload')
        self.assertEqual(myplugin.get_formatted_value(), '[original]')

        with open(self.LEAF_PATH, 'w') as f:
            f.write("def get_value():\n    return 'updated'\n")

        result = self.plugins.reload_plugin('submodulereload')
        self.assertTrue(result)

        myplugin = self.plugins.return_plugin('submodulereload')
        self.assertEqual(
            myplugin.get_formatted_value(),
            '[updated]',
            'reload_plugin() must reload a dependency submodule before the sibling that imports from it',
        )

    TYPED_PATH = os.path.join(common.BASE, 'tests', 'fixture_reload_submodule_plugin', 'typed_helper.py')

    def test_reload_picks_up_changes_in_a_submodule_importing_its_package_for_type_checking(self):
        with open(self.TYPED_PATH) as f:
            original_source = f.read()
        self.addCleanup(lambda: open(self.TYPED_PATH, 'w').write(original_source))

        myplugin = self.plugins.return_plugin('submodulereload')
        self.assertEqual(myplugin.get_typed_value(), 'original')

        with open(self.TYPED_PATH, 'w') as f:
            f.write(original_source.replace("return 'original'", "return 'updated'"))

        result = self.plugins.reload_plugin('submodulereload')
        self.assertTrue(result)

        myplugin = self.plugins.return_plugin('submodulereload')
        self.assertEqual(
            myplugin.get_typed_value(),
            'updated',
            'an import below `if TYPE_CHECKING:` is no import cycle and must not disable submodule reloading',
        )

    FIXTURE_DIR = os.path.dirname(HELPER_PATH)

    def _message(self) -> str:
        """Returns the message of the loaded plugin, which comes from helper.py."""
        plugin: Any = self.plugins.return_plugin('submodulereload')
        return plugin.get_message()

    def _add_module(self, *path):
        """Lets helper.py use an additional module, returns the full path of the module's file."""
        filename = os.path.join(self.FIXTURE_DIR, *path)
        self.addCleanup(shutil.rmtree, os.path.join(self.FIXTURE_DIR, 'extra'), ignore_errors=True)
        os.makedirs(os.path.dirname(filename), exist_ok=True)
        with open(filename, 'w') as f:
            f.write("def get_extra():\n    return 'from the additional module'\n")
        self._write_helper(
            'from . import extra\nfrom .extra.values import get_extra\n\n\ndef get_message():\n    return get_extra()\n'
        )
        return filename

    def test_reload_after_a_submodule_was_removed(self):
        with open(self.HELPER_PATH) as f:
            original_source = f.read()
        filename = self._add_module('extra', 'values.py')
        init = os.path.join(os.path.dirname(filename), '__init__.py')
        open(init, 'w').close()
        self.assertTrue(self.plugins.reload_plugin('submodulereload'))
        self.assertEqual(self._message(), 'from the additional module')

        # like git, leave a directory that contains untracked files (__pycache__)
        os.remove(filename)
        os.remove(init)
        os.makedirs(os.path.join(self.FIXTURE_DIR, 'extra', '__pycache__'), exist_ok=True)
        self._write_helper(original_source)

        self.assertTrue(self.plugins.reload_plugin('submodulereload'))
        self.assertEqual(self._message(), 'original')
        package = 'tests.fixture_reload_submodule_plugin'
        self.assertNotIn(f'{package}.extra', sys.modules)
        self.assertNotIn(f'{package}.extra.values', sys.modules)
        self.assertFalse(hasattr(sys.modules[package], 'extra'))

    def test_load_after_a_failed_reload_uses_the_code_on_disk(self):
        conf = self.plugins.refresh_plugin_config().conf['submodulereload']
        self._write_helper('this is no python code\n')
        self.assertFalse(self.plugins.reload_plugin('submodulereload'))

        self._write_helper("def get_message():\n    return 'repaired'\n")

        self.assertTrue(self.plugins.load_plugin('submodulereload', conf))
        self.assertEqual(self._message(), 'repaired')

    def _load_again(self):
        conf = self.plugins.refresh_plugin_config().conf['submodulereload']
        return self.plugins.load_plugin('submodulereload', conf)

    def test_load_after_unload_uses_the_code_on_disk(self):
        self._write_helper("def get_message():\n    return 'updated'\n")

        self.assertTrue(self.plugins.unload_plugin('submodulereload'))
        self.assertTrue(self._load_again())

        self.assertEqual(self.plugins.return_plugin('submodulereload').get_message(), 'updated')

    def test_load_after_a_failed_load_uses_the_code_on_disk(self):
        self.assertTrue(self.plugins.unload_plugin('submodulereload'))
        self._write_helper("raise RuntimeError('broken')\n")
        self.assertFalse(self._load_again())
        self._write_helper("def get_message():\n    return 'repaired'\n")

        self.assertTrue(self._load_again())

        self.assertEqual(self.plugins.return_plugin('submodulereload').get_message(), 'repaired')

    def test_unchanged_code_stays_imported(self):
        """Whoever imported the plugin before keeps its classes, such as another plugin or a test."""
        cls = type(self.plugins.return_plugin('submodulereload'))

        self.assertTrue(self.plugins.unload_plugin('submodulereload'))
        self.assertTrue(self._load_again())

        self.assertIs(cls, type(self.plugins.return_plugin('submodulereload')))

    def test_code_changed_after_the_unload_is_used(self):
        self.assertTrue(self.plugins.unload_plugin('submodulereload'))
        self._write_helper("def get_message():\n    return 'updated later'\n")

        self.assertTrue(self._load_again())

        self.assertEqual(self.plugins.return_plugin('submodulereload').get_message(), 'updated later')

    def test_unload_keeps_the_code_while_another_instance_uses_it(self):
        conf = self.plugins.refresh_plugin_config().conf['submodulereload']
        self.assertTrue(self.plugins.load_plugin('sibling', {**conf, 'instance': 'sibling'}))
        module = sys.modules[self.plugins.return_plugin('sibling').__module__]

        self.assertTrue(self.plugins.unload_plugin('submodulereload'))

        self.assertIs(module, sys.modules[module.__name__])

    def test_reload_does_not_raise_on_a_circular_import_among_submodules(self):
        # module_a.py and module_b.py (tests/fixture_reload_cycle_plugin/)
        # import from each other, so there is no order to reload them in.
        myplugin = self.plugins.return_plugin('cyclereload')
        self.assertEqual(myplugin.get_cycle_value(), 'a+b(of tests.fixture_reload_cycle_plugin.module_a)')

        result = self.plugins.reload_plugin('cyclereload')

        self.assertTrue(result, 'reload_plugin() must not fail just because its submodules have a circular import')
        myplugin = self.plugins.return_plugin('cyclereload')
        self.assertEqual(
            myplugin.get_cycle_value(),
            'a+b(of tests.fixture_reload_cycle_plugin.module_a)',
            'the plugin must still be functional after the reload',
        )


class TestReloadDoesNotDuplicateItemTriggers(unittest.TestCase):
    """
    reload_plugin() must call _parse_existing_items() on the freshly
    reloaded instance exactly once (via load_plugin()'s own internal call),
    not again explicitly itself. Registering the same instance's
    update_item on every matching item twice would leak a trigger on every
    reload: item.remove_method_trigger() is a plain list.remove() (only
    removes the first matching entry), and deinit()'s cleanup runs once per
    item, so one of the two duplicate entries survives every unload and
    becomes permanently orphaned the moment that instance is later replaced
    by another reload.
    """

    def setUp(self):
        self.sh = MockSmartHome()
        self.plugins = self.sh.with_plugins_from(common.BASE + '/tests/resources/plugin_reload')
        self.sh.with_items_from(common.BASE + '/tests/resources/item_dumps.yaml')

    def _triggers_for(self, item, plugin):
        return [m for m in item.get_method_triggers() if getattr(m, '__self__', None) is plugin]

    def test_reload_registers_the_new_instance_exactly_once_per_item(self):
        item = self.sh.items.return_item('item1')
        original = self.plugins.return_plugin('itembinding')
        self.assertEqual(len(self._triggers_for(item, original)), 1)

        result = self.plugins.reload_plugin('itembinding')
        self.assertTrue(result)

        reloaded = self.plugins.return_plugin('itembinding')
        self.assertIsNot(reloaded, original)
        self.assertEqual(
            len(self._triggers_for(item, reloaded)),
            1,
            'reload_plugin() must not register the same freshly-reloaded instance twice on the same item',
        )

    def test_reload_does_not_leave_a_permanently_orphaned_trigger_on_the_next_unload(self):
        item = self.sh.items.return_item('item1')

        self.assertTrue(self.plugins.reload_plugin('itembinding'))
        first_reload = self.plugins.return_plugin('itembinding')

        self.assertTrue(self.plugins.reload_plugin('itembinding'))

        # unparse_item()'s cleanup (called during the second reload's
        # internal unload) removes list.remove()'s *first* matching entry -
        # if first_reload was ever double-registered, one entry survives
        # this unconditionally, orphaned, since first_reload is gone for
        # good the moment the second reload's load_plugin() runs.
        self.assertEqual(
            len(self._triggers_for(item, first_reload)),
            0,
            'no trigger for a since-replaced plugin instance should survive the next reload',
        )


if __name__ == '__main__':
    unittest.main(verbosity=2)


class TestReloadMultiInstancePlugin(unittest.TestCase):
    """
    A plugin configured in several sections shares one module: reloading its code
    replaces every instance. reload_plugin() on any one of them therefore unloads
    all instances, reloads the code once and loads them all again.

    Uses the multia/multib sections of tests/resources/plugin_reload.yaml.
    """

    def setUp(self):
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        self.configfile = os.path.join(tmpdir.name, 'plugin')
        shutil.copy(common.BASE + '/tests/resources/plugin_reload.yaml', self.configfile + '.yaml')
        self.sh = MockSmartHome()
        self.plugins = self.sh.with_plugins_from(self.configfile)

    def test_reload_replaces_every_instance_of_the_plugin(self):
        old_a = self.plugins.return_plugin('multia')
        old_b = self.plugins.return_plugin('multib')
        self.assertIsNotNone(old_a)
        self.assertIsNotNone(old_b)

        result = self.plugins.reload_plugin('multia')

        self.assertTrue(result)
        self.assertIsNot(self.plugins.return_plugin('multia'), old_a)
        self.assertIsNot(self.plugins.return_plugin('multib'), old_b)

    def test_reload_restarts_only_the_instances_that_were_running(self):
        self.assertTrue(self.plugins.start_plugin('multia'))
        self.plugins.get_pluginthread('multia').join(timeout=2)
        self.assertTrue(self.plugins.return_plugin('multia').alive)
        self.assertFalse(self.plugins.return_plugin('multib').alive)

        self.assertTrue(self.plugins.reload_plugin('multib'))

        self.plugins.get_pluginthread('multia').join(timeout=2)
        self.assertTrue(self.plugins.return_plugin('multia').alive)
        self.assertFalse(self.plugins.return_plugin('multib').alive)

    def _disable(self, name):
        """Switch a section off in the plugin configuration, leaving the loaded plugins alone."""
        conf = shyaml.yaml_load_roundtrip(self.configfile)
        assert conf is not None
        conf[name]['plugin_enabled'] = False
        shyaml.yaml_save_roundtrip(self.configfile, conf, False)

    def test_reload_keeps_disabled_instances_that_are_loaded(self):
        for name in ('multia', 'multib'):
            with self.subTest(reloaded=name):
                self._disable('multia')
                old = self.plugins.return_plugin('multia')

                self.assertTrue(self.plugins.reload_plugin(name))

                self.assertIsNotNone(self.plugins.return_plugin('multia'))
                self.assertIsNot(self.plugins.return_plugin('multia'), old)
                self.assertEqual('multia', self.plugins.return_plugin('multia').get_instance_name())

    def test_reload_does_not_load_instances_that_were_not_loaded(self):
        self.assertTrue(self.plugins.unload_plugin('multia'))
        self._disable('multia')

        self.assertTrue(self.plugins.reload_plugin('multib'))

        self.assertIsNone(self.plugins.return_plugin('multia'))

    def test_reload_restores_unloaded_instances_when_a_later_unload_fails(self):
        # reverse unload order: failingsibling goes first (succeeds), failingstop fails while running
        stuck = self.plugins.return_plugin('failingstop')
        stuck.alive = True
        sibling = self.plugins.return_plugin('failingsibling')
        self.assertIsNotNone(sibling)

        result = self.plugins.reload_plugin('failingstop')

        self.assertFalse(result)
        self.assertIs(self.plugins.return_plugin('failingstop'), stuck)
        self.assertIsNotNone(self.plugins.return_plugin('failingsibling'), 'the unloaded sibling must be loaded again')
