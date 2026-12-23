#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Tests for lib/daemon.py: a real daemonized process, started from a subprocess."""

import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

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


if __name__ == '__main__':
    unittest.main()
