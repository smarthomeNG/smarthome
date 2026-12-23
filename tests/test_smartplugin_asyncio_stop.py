#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for SmartPlugin.stop_asyncio() / put_command_to_run_queue()
(lib/model/smartplugin.py), run against a real asyncio loop thread started via
start_asyncio().
"""

import os
import sys
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

from lib.model.smartplugin import SmartPlugin

# Generous upper bound for operations that must not wait on fixed delays
FAST = 1.5


class AsyncioPlugin(SmartPlugin):
    """Minimal concrete SmartPlugin whose plugin_coro just waits for termination."""

    def run(self):
        self.alive = True
        self.start_asyncio(self.wait_for_asyncio_termination())

    def stop(self):
        self.alive = False
        self.stop_asyncio()


class CommandPlugin(AsyncioPlugin):
    """Plugin whose plugin_coro records commands from the run-queue until 'STOP'."""

    def __init__(self):
        super().__init__()
        self.commands = []
        self.received = threading.Event()

    def run(self):
        self.alive = True
        self.start_asyncio(self._consume())

    async def _consume(self):
        command = ''
        while command != 'STOP':
            command = await self.get_command_from_run_queue()
            self.commands.append(command)
            self.received.set()


class SlowStartPlugin(CommandPlugin):
    """Plugin whose asyncio thread is held back until ``proceed`` is set, before it can accept commands."""

    def __init__(self):
        super().__init__()
        self.starting = threading.Event()
        self.proceed = threading.Event()

    def set_asyncio_executor_names(self, loop):
        self.starting.set()
        self.proceed.wait(5)
        super().set_asyncio_executor_names(loop)


def _in_thread(target):
    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    return thread


def _start(plugin):
    plugin.run()
    for _ in range(200):
        if plugin.asyncio_state() == 'running':
            return
        threading.Event().wait(0.01)
    raise AssertionError('asyncio loop did not start')


class TestStopAsyncio(unittest.TestCase):
    def test_stop_returns_promptly_and_stops_the_loop_thread(self):
        plugin = AsyncioPlugin()
        _start(plugin)

        started = time.monotonic()
        plugin.stop()
        elapsed = time.monotonic() - started

        self.assertLess(elapsed, FAST)
        self.assertEqual(plugin.asyncio_state(), 'stopped')
        self.assertFalse(plugin.pluginThread.is_alive())

    def test_stop_without_running_loop_returns_promptly(self):
        plugin = AsyncioPlugin()

        started = time.monotonic()
        plugin.stop_asyncio()

        self.assertLess(time.monotonic() - started, FAST)


class TestStopWhileStarting(unittest.TestCase):
    def setUp(self):
        self.plugin = SlowStartPlugin()
        self.addCleanup(self._end_loop_thread)

    def _end_loop_thread(self):
        self.plugin.proceed.set()
        if self.plugin.pluginThread.is_alive():
            deadline = time.monotonic() + FAST
            while self.plugin.asyncio_state() != 'running' and time.monotonic() < deadline:
                time.sleep(0.01)
            self.plugin.put_command_to_run_queue('STOP')

    def test_stop_ends_a_loop_that_is_still_starting(self):
        running = _in_thread(self.plugin.run)
        self.assertTrue(self.plugin.starting.wait(FAST))
        stopping = _in_thread(self.plugin.stop)
        stopping.join(0.1)

        self.plugin.proceed.set()
        running.join(FAST)
        stopping.join(FAST)

        self.assertFalse(stopping.is_alive(), 'stop() hangs')
        self.assertFalse(self.plugin.pluginThread.is_alive())
        self.assertEqual(self.plugin.asyncio_state(), 'stopped')

    def test_loop_accepts_commands_as_soon_as_run_returns(self):
        running = _in_thread(self.plugin.run)
        self.assertTrue(self.plugin.starting.wait(FAST))
        running.join(0.1)

        self.assertTrue(running.is_alive(), 'run() returned before the loop accepts commands')
        self.plugin.proceed.set()
        running.join(FAST)
        self.plugin.put_command_to_run_queue('PING')
        self.assertTrue(self.plugin.received.wait(FAST))

    def test_failing_loop_setup_blocks_neither_run_nor_stop(self):
        def fail(loop):
            raise RuntimeError('no executor')

        self.plugin.set_asyncio_executor_names = fail
        with patch('threading.excepthook'):
            running = _in_thread(self.plugin.run)
            running.join(FAST)
        self.assertFalse(running.is_alive(), 'run() hangs')
        stopping = _in_thread(self.plugin.stop)
        stopping.join(FAST)
        self.assertFalse(stopping.is_alive(), 'stop() hangs')


class TestPutCommandToRunQueue(unittest.TestCase):
    def test_command_reaches_the_plugin_coro_and_call_returns_promptly(self):
        plugin = CommandPlugin()
        _start(plugin)
        try:
            started = time.monotonic()
            plugin.put_command_to_run_queue('PING')
            elapsed = time.monotonic() - started

            self.assertLess(elapsed, FAST)
            self.assertTrue(plugin.received.wait(FAST))
            self.assertEqual(plugin.commands, ['PING'])
        finally:
            plugin.stop()


if __name__ == '__main__':
    unittest.main()
