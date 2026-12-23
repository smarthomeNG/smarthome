#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Tests for lib/daemon.py: real processes, started by the tests themselves."""

import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest

import tests.common as common

common.register_shng_log_levels()

import lib.daemon

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

INSTANCE = """
import os, sys, time
sys.path.insert(0, sys.argv[1])
import lib.daemon
lib.daemon.write_pidfile(os.getpid(), sys.argv[2])
print('ready', flush=True)
time.sleep(60)
"""

DAEMON = """
import os, sys
sys.path.insert(0, sys.argv[1])
import lib.daemon
os.chdir(sys.argv[2])
lib.daemon.daemonize(os.path.join(sys.argv[2], 'test.pid'))
os.mkdir('directory')
open('file', 'w').close()
os.rename('file', 'done')
"""


@unittest.skipIf(os.name == 'nt', 'no daemon mode on Windows')
class TestDaemonFilePermissions(unittest.TestCase):
    def test_files_are_writable_for_owner_and_group_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, '-c', DAEMON, BASE, tmp], check=True, timeout=30, capture_output=True)
            done = os.path.join(tmp, 'done')
            deadline = time.monotonic() + 10
            while not os.path.exists(done) and time.monotonic() < deadline:
                time.sleep(0.02)

            self.assertEqual(0o664, stat.S_IMODE(os.stat(done).st_mode))
            self.assertEqual(0o775, stat.S_IMODE(os.stat(os.path.join(tmp, 'directory')).st_mode))


@unittest.skipIf(os.name == 'nt', 'no pidfile on Windows')
class TestPidfileSignals(unittest.TestCase):
    """Only the process holding the lock on the pidfile is signalled."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pidfile = os.path.join(tmp.name, 'smarthome.pid')

    def _process(self, *args):
        process = subprocess.Popen([sys.executable, *args], stdout=subprocess.PIPE, text=True)
        assert process.stdout is not None
        self.addCleanup(process.wait)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.kill)
        return process

    def _instance(self):
        process = self._process('-c', INSTANCE, BASE, self.pidfile)
        assert process.stdout is not None
        self.assertEqual('ready\n', process.stdout.readline())
        return process

    def _stale(self):
        process = self._process('-c', 'import time; time.sleep(60)')
        with open(self.pidfile, 'w') as f:
            f.write(str(process.pid))
        return process

    def test_kill_terminates_the_running_instance(self):
        instance = self._instance()

        lib.daemon.kill(self.pidfile, 10)

        self.assertIsNotNone(instance.wait(timeout=5))

    def test_kill_leaves_the_process_of_a_stale_pidfile_alone(self):
        other = self._stale()

        with self.assertLogs('lib.daemon', 'WARNING') as logs:
            lib.daemon.kill(self.pidfile, 3)

        self.assertIsNone(other.poll())
        self.assertIn('stale', ' '.join(logs.output).lower())
        self.assertIn(self.pidfile, ' '.join(logs.output))

    def test_kill_without_pidfile_and_without_warning_does_nothing(self):
        lib.daemon.kill(self.pidfile, 1, pid0_warning=False)

    def test_running_pid(self):
        self.assertEqual(0, lib.daemon.running_pid(self.pidfile))
        self._stale()
        self.assertEqual(0, lib.daemon.running_pid(self.pidfile))
        instance = self._instance()
        self.assertEqual(instance.pid, lib.daemon.running_pid(self.pidfile))

    def test_reload_logics_leaves_the_process_of_a_stale_pidfile_alone(self):
        import bin.smarthome as smarthome_cli

        other = self._stale()
        self.addCleanup(setattr, smarthome_cli, 'PIDFILE', smarthome_cli.PIDFILE)
        smarthome_cli.PIDFILE = self.pidfile

        smarthome_cli._reload_logics()

        with self.assertRaises(subprocess.TimeoutExpired):
            other.wait(timeout=1)


if __name__ == '__main__':
    unittest.main()
