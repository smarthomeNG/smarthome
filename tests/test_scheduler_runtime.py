#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for the scheduler's running-task tracking (runtime, runtime_warn warnings, stack dumps).

Tasks run through the real ``Scheduler._task()`` on real threads; a ``threading.Event``
keeps a task "hanging" until the test (or tearDown) releases it.
"""

import math
import os
import sys
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

from lib.logic import Logic
from tests.test_scheduler import _make_scheduler

JOIN_TIMEOUT = 5

HANGING_LOGIC_CODE = 'logic.entered.set()\nlogic.release.wait(5)\n'

BUSY_LOGIC_CODE = 'logic.entered.set()\nwhile not logic.release.is_set():\n    pass\n'

POLLING_LOGIC_CODE = 'logic.entered.set()\nwhile not logic.release.is_set():\n    logic.release.wait(0.05)\n'

COUNTING_LOGIC_CODE = 'logic.runs.append(trigger["value"])\nlogic.entered.set()\nlogic.release.wait(5)\n'


def _elapsed(task, seconds):
    """``now`` value at which ``task`` has run at least ``seconds`` (float addition can land just below)."""
    now = task.started + seconds
    while now - task.started < seconds:
        now = math.nextafter(now, math.inf)
    return now


class _HangingTask:
    """Scheduler task (method type) that blocks until released."""

    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()

    def __call__(self):
        self.entered.set()
        self.release.wait(JOIN_TIMEOUT)


class _TaskTestCase(unittest.TestCase):
    """Scheduler fixture plus helpers that run hanging tasks on worker threads; tearDown releases and joins them."""

    def setUp(self):
        self.sched, _ = _make_scheduler()
        self.sched._sh._runtime_warn = 120
        self.sched._sh.shng_status = {'code': 20, 'text': 'Running'}
        self.sched.mqtt = MagicMock()
        self.threads = []
        self.releases = []
        self.logic_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        for release in self.releases:
            release.set()
        for t in self.threads:
            t.join(JOIN_TIMEOUT)
        self.logic_dir.cleanup()

    def _make_logic(self, name, code=HANGING_LOGIC_CODE, **attributes):
        """
        Build a real ``Logic`` from ``code``; the default code blocks until ``logic.release`` is set.

        ``logic.entered`` is set once the logic code runs.
        """
        pathname = os.path.join(self.logic_dir.name, f'{name}.py')
        with open(pathname, 'w', encoding='UTF-8') as f:
            f.write(code)
        logics = MagicMock()
        logics.shtime = self.sched.shtime
        with patch('lib.logic.Logics.get_instance'):
            logic = Logic(self.sched._sh, name, {'pathname': pathname, **attributes}, logics)
        logic.entered = threading.Event()
        logic.release = threading.Event()
        self.releases.append(logic.release)
        return logic

    def _run_hanging_logic(self, name, code=HANGING_LOGIC_CODE, **attributes):
        """Start a hanging logic on a worker thread and wait until its code runs; returns (logic, thread)."""
        logic = self._make_logic(name, code, **attributes)
        t = self._run_in_worker(f'logics.{name}', logic)
        self.assertTrue(logic.entered.wait(JOIN_TIMEOUT))
        return logic, t

    def _run_hanging_method(self, name='plugins.foo.poll'):
        """Start a hanging method task on a worker thread and wait until it runs; returns (task, thread)."""
        task = _HangingTask()
        self.releases.append(task.release)
        t = self._run_in_worker(name, task)
        self.assertTrue(task.entered.wait(JOIN_TIMEOUT))
        return task, t

    def _run_in_worker(self, name, obj, value=None):
        """Run ``obj`` via ``Scheduler._task()`` on its own thread, as a worker would."""
        t = threading.Thread(target=self.sched._task, args=(name, obj, 'Test', None, None, value), daemon=True)
        t.start()
        self.threads.append(t)
        return t


class TestRunningTasks(_TaskTestCase):
    def test_running_method_is_listed_and_removed_when_done(self):
        task, t = self._run_hanging_method('plugins.foo.poll')

        [running] = self.sched.get_running_tasks()
        self.assertEqual(running.name, 'plugins.foo.poll')
        self.assertEqual(running.task_type, 'method')
        self.assertEqual(running.thread_ident, t.ident)

        task.release.set()
        t.join(JOIN_TIMEOUT)
        self.assertEqual(self.sched.get_running_tasks(), [])

    def test_task_escaping_with_base_exception_is_removed_and_worker_marked_idle(self):
        class _Abort(BaseException):
            pass

        def abort():
            raise _Abort

        thread_names = []

        def worker():
            try:
                self.sched._task('plugins.foo.abort', abort, 'Test', None, None, None)
            except _Abort:
                thread_names.append(threading.current_thread().name)

        t = threading.Thread(target=worker)
        t.start()
        t.join(JOIN_TIMEOUT)

        self.assertEqual(thread_names, ['idle'])
        self.assertEqual(self.sched.get_running_tasks(), [])

    def test_running_logic_carries_trigger_and_own_runtime_warn(self):
        self._run_hanging_logic('slow', runtime_warn=5)

        [running] = self.sched.get_running_tasks()
        self.assertEqual(running.task_type, 'logic')
        self.assertEqual(running.name, 'logics.slow')
        self.assertEqual(running.runtime_warn, 5)
        self.assertEqual(running.trigger['by'], 'Test')

    def test_logic_without_runtime_warn_uses_global_threshold(self):
        self._run_hanging_logic('plain')

        [running] = self.sched.get_running_tasks()
        self.assertEqual(running.runtime_warn, 120)

    def test_invalid_logic_runtime_warn_is_logged_and_falls_back_to_global(self):
        with self.assertLogs('lib.scheduler', 'WARNING') as logs:
            self._run_hanging_logic('broken', runtime_warn='soon')

        [running] = self.sched.get_running_tasks()
        self.assertEqual(running.runtime_warn, 120)
        self.assertIn("invalid runtime_warn 'soon'", logs.output[0])

    def test_invalid_global_runtime_warn_is_logged_once_and_replaced_by_default(self):
        self.sched._sh._runtime_warn = 'abc'

        with self.assertLogs('lib.scheduler', 'WARNING') as logs:
            self._run_hanging_method('plugins.foo.a')
            self._run_hanging_method('plugins.foo.b')

        self.assertEqual(len(logs.output), 1)
        self.assertIn("invalid runtime_warn 'abc'", logs.output[0])
        self.assertEqual({t.runtime_warn for t in self.sched.get_running_tasks()}, {120})


class TestRuntimeWarnings(_TaskTestCase):
    def test_logic_warns_at_runtime_warn_and_each_doubling(self):
        self._run_hanging_logic('slow', runtime_warn=5)
        [running] = self.sched.get_running_tasks()

        with self.assertNoLogs('logics.slow', 'WARNING'):
            self.sched._check_task_runtimes(now=running.started + 4.9)
        with self.assertLogs('logics.slow', 'WARNING') as logs:
            self.sched._check_task_runtimes(now=_elapsed(running, 5))
        self.assertEqual(len(logs.output), 1)
        self.assertIn('running for 5 s', logs.output[0])
        with self.assertNoLogs('logics.slow', 'WARNING'):
            self.sched._check_task_runtimes(now=running.started + 9.9)
        with self.assertLogs('logics.slow', 'WARNING') as logs:
            self.sched._check_task_runtimes(now=_elapsed(running, 10))
        self.assertIn('running for 10 s', logs.output[0])

    def test_warning_carries_no_stack_and_debug_logs_it_separately(self):
        self._run_hanging_logic('slow', runtime_warn=5)
        [running] = self.sched.get_running_tasks()

        with self.assertLogs('logics.slow', 'DEBUG') as logs:
            self.sched._check_task_runtimes(now=_elapsed(running, 5))

        warning, stack = logs.records
        self.assertEqual(('WARNING', 'DEBUG'), (warning.levelname, stack.levelname))
        self.assertNotIn('logic.release.wait(5)', warning.getMessage())
        self.assertIn('running for 5 s', stack.getMessage())
        self.assertIn('logic.release.wait(5)', stack.getMessage())

    def test_stack_is_not_collected_while_debug_is_off(self):
        self._run_hanging_logic('slow', runtime_warn=5)
        [running] = self.sched.get_running_tasks()

        with patch.object(self.sched, 'get_task_stack') as get_task_stack:
            with self.assertLogs('logics.slow', 'WARNING'):
                self.sched._check_task_runtimes(now=_elapsed(running, 5))

        get_task_stack.assert_not_called()

    def test_skipped_thresholds_produce_one_warning_and_next_one_after_highest(self):
        self._run_hanging_logic('slow', runtime_warn=5)
        [running] = self.sched.get_running_tasks()

        with self.assertLogs('logics.slow', 'WARNING') as logs:
            self.sched._check_task_runtimes(now=running.started + 25)
        self.assertEqual(len(logs.output), 1)
        with self.assertNoLogs('logics.slow', 'WARNING'):
            self.sched._check_task_runtimes(now=running.started + 39.9)
        with self.assertLogs('logics.slow', 'WARNING'):
            self.sched._check_task_runtimes(now=_elapsed(running, 40))

    def test_warned_logic_logs_notice_when_it_finishes(self):
        logic, t = self._run_hanging_logic('slow', runtime_warn=5)
        [running] = self.sched.get_running_tasks()
        with self.assertLogs('logics.slow', 'WARNING'):
            self.sched._check_task_runtimes(now=_elapsed(running, 5))

        with self.assertLogs('logics.slow', 'INFO') as logs:
            logic.release.set()
            t.join(JOIN_TIMEOUT)
        self.assertEqual(logs.records[-1].levelname, 'NOTICE')
        self.assertIn('finished after', logs.records[-1].getMessage())

    def test_runtime_warn_zero_disables_warnings(self):
        self._run_hanging_logic('long', runtime_warn=0)
        [running] = self.sched.get_running_tasks()

        with self.assertNoLogs('logics.long', 'WARNING'):
            self.sched._check_task_runtimes(now=running.started + 10_000)

    def test_method_warning_goes_to_scheduler_logger(self):
        self.sched._sh._runtime_warn = 5
        self._run_hanging_method('plugins.foo.poll')
        [running] = self.sched.get_running_tasks()

        with self.assertLogs('lib.scheduler', 'WARNING') as logs:
            self.sched._check_task_runtimes(now=_elapsed(running, 5))
        self.assertIn('plugins.foo.poll', logs.output[0])


class TestCancelTask(_TaskTestCase):
    def test_busy_logic_is_cancelled_and_logged(self):
        logic, t = self._run_hanging_logic('busy', BUSY_LOGIC_CODE)
        [running] = self.sched.get_running_tasks()

        with self.assertLogs('logics.busy', 'WARNING') as logs:
            self.assertEqual(self.sched.cancel_task(running.thread_ident, running.task_id), 'requested')
            t.join(JOIN_TIMEOUT)

        self.assertFalse(t.is_alive())
        self.assertIn('cancelled after', logs.output[-1])
        self.assertIn('busy.py', logs.output[-1])
        self.assertEqual(self.sched.get_running_tasks(), [])
        self.assertIsNone(logic.last_run())

    def test_polling_logic_is_cancelled_when_its_wait_returns(self):
        _, t = self._run_hanging_logic('poll', POLLING_LOGIC_CODE)
        [running] = self.sched.get_running_tasks()

        self.sched.cancel_task(running.thread_ident, running.task_id)
        t.join(JOIN_TIMEOUT)

        self.assertFalse(t.is_alive())
        self.assertEqual(self.sched.get_running_tasks(), [])

    def test_method_is_not_cancellable(self):
        self._run_hanging_method('plugins.foo.poll')
        [running] = self.sched.get_running_tasks()

        self.assertFalse(running.cancellable)
        self.assertEqual(self.sched.cancel_task(running.thread_ident, running.task_id), 'not_cancellable')

    def test_other_task_id_on_same_thread_is_not_found(self):
        self._run_hanging_logic('slow')
        [running] = self.sched.get_running_tasks()

        self.assertEqual(self.sched.cancel_task(running.thread_ident, running.task_id + 1), 'not_found')
        [still_running] = self.sched.get_running_tasks()
        self.assertIsNone(still_running.cancel_requested_at)

    def test_repeated_requests_are_counted_and_keep_first_request_time(self):
        self._run_hanging_logic('slow')
        [running] = self.sched.get_running_tasks()

        self.sched.cancel_task(running.thread_ident, running.task_id)
        [first] = self.sched.get_running_tasks()
        self.sched.cancel_task(running.thread_ident, running.task_id)
        [second] = self.sched.get_running_tasks()

        self.assertEqual(second.cancel_requests, 2)
        self.assertEqual(second.cancel_requested_at, first.cancel_requested_at)

    def test_runtime_cancel_requests_cancellation_once_exceeded(self):
        _, t = self._run_hanging_logic('busy', BUSY_LOGIC_CODE, runtime_cancel=8)
        [running] = self.sched.get_running_tasks()

        self.sched._check_task_runtimes(now=running.started + 7.9)
        [still_running] = self.sched.get_running_tasks()
        self.assertIsNone(still_running.cancel_requested_at)

        with self.assertLogs('logics.busy', 'WARNING') as logs:
            self.sched._check_task_runtimes(now=_elapsed(running, 8))
            t.join(JOIN_TIMEOUT)
        self.assertFalse(t.is_alive())
        self.assertIn('cancelled after', logs.output[-1])


class _WorkerLoopTestCase(_TaskTestCase):
    """A real ``Scheduler._worker()`` loop serving the run queue; tests start ``self.worker`` themselves."""

    def setUp(self):
        super().setUp()
        self.sched.alive = True
        self.worker = threading.Thread(target=self.sched._worker, daemon=True)

    def tearDown(self):
        self.sched.alive = False
        with self.sched._runc:
            self.sched._runc.notify_all()
        super().tearDown()
        if self.worker.is_alive():
            self.worker.join(JOIN_TIMEOUT)

    def _queue(self, name, obj):
        self.sched.trigger(name, obj, by='Test')


class TestWorkerLoop(_WorkerLoopTestCase):
    def test_task_queued_without_waiting_worker_starts_without_wait_timeout(self):
        task = _HangingTask()
        task.release.set()
        self._queue('plugins.foo.queued', task)

        self.worker.start()

        self.assertTrue(task.entered.wait(0.5))

    def test_worker_runs_next_task_after_cancelled_one(self):
        self.worker.start()
        logic = self._make_logic('busy', BUSY_LOGIC_CODE)
        self._queue('logics.busy', logic)
        self.assertTrue(logic.entered.wait(JOIN_TIMEOUT))
        [running] = self.sched.get_running_tasks()
        self.sched.cancel_task(running.thread_ident, running.task_id)

        follow_up = _HangingTask()
        follow_up.release.set()
        self._queue('plugins.foo.next', follow_up)

        self.assertTrue(follow_up.entered.wait(JOIN_TIMEOUT))
        self.assertTrue(self.worker.is_alive())


class TestOverlap(_WorkerLoopTestCase):
    """``on_overlap`` (logic.yaml): what a trigger does while the same logic is still running."""

    def _start_counting_logic(self, name, **attributes):
        """Start a hanging logic that records each run's trigger value in ``logic.runs``; returns the logic."""
        logic = self._make_logic(name, COUNTING_LOGIC_CODE, **attributes)
        logic.runs = []
        self._run_in_worker(f'logics.{name}', logic, value=1)
        self.assertTrue(logic.entered.wait(JOIN_TIMEOUT))
        return logic

    def _run_again(self, logic, value):
        """Run ``logic`` a second time on its own worker thread and wait until that run has returned."""
        logic.entered.clear()
        t = self._run_in_worker(f'logics.{logic.name}', logic, value=value)
        t.join(JOIN_TIMEOUT)
        return t

    def test_skip_drops_run_while_logic_is_running(self):
        logic = self._start_counting_logic('single', on_overlap='skip')

        t = self._run_again(logic, 2)

        self.assertFalse(t.is_alive())
        self.assertEqual(logic.runs, [1])
        [running] = self.sched.get_running_tasks()
        self.assertEqual(running.trigger['value'], 1)

    def test_rerun_last_runs_once_more_with_last_trigger_after_running_one_ends(self):
        self.worker.start()
        logic = self._start_counting_logic('coalesce', on_overlap='rerun_last')
        self._run_again(logic, 2)
        self._run_again(logic, 3)

        logic.release.set()

        self.assertTrue(logic.entered.wait(JOIN_TIMEOUT))
        self.assertEqual(logic.runs, [1, 3])

    def test_cancelled_run_lets_next_trigger_run(self):
        logic, t = self._run_hanging_logic('single', BUSY_LOGIC_CODE, on_overlap='skip')
        [running] = self.sched.get_running_tasks()
        self.sched.cancel_task(running.thread_ident, running.task_id)
        t.join(JOIN_TIMEOUT)

        logic.entered.clear()
        logic.release.set()
        self._run_in_worker('logics.single', logic)

        self.assertTrue(logic.entered.wait(JOIN_TIMEOUT))

    def test_parallel_by_default(self):
        logic = self._start_counting_logic('multi')
        logic.entered.clear()

        self._run_in_worker('logics.multi', logic, value=2)

        self.assertTrue(logic.entered.wait(JOIN_TIMEOUT))
        self.assertEqual(sorted(logic.runs), [1, 2])
        self.assertEqual(len(self.sched.get_running_tasks()), 2)

    def test_invalid_on_overlap_is_logged_and_falls_back_to_parallel(self):
        with self.assertLogs('lib.logic', 'WARNING') as logs:
            logic = self._make_logic('typo', on_overlap='once')

        self.assertEqual(logic.on_overlap, 'parallel')
        self.assertIn('once', logs.output[0])


if __name__ == '__main__':
    unittest.main()
