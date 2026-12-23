#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Tests for restarting SmartHomeNG with the options of the running process."""

import logging
import os
import sys
import tempfile
import time
import unittest

import tests.common as common

common.register_shng_log_levels()

import bin.smarthome as smarthome_cli
import lib.daemon
from lib.smarthome import SmartHome

RECORDER = """
import json, os, sys
with open(os.path.join(os.path.dirname(__file__), 'args.tmp'), 'w') as f:
    json.dump(sys.argv[1:], f)
os.rename(f.name, f.name[:-3] + 'json')
"""


class TestRestartOptions(unittest.TestCase):
    """persistent_options() keeps what a restarted process needs, with absolute directories."""

    def _options(self, *argv):
        return smarthome_cli.persistent_options(smarthome_cli.argparser.parse_args(list(argv)))

    def test_no_options(self):
        self.assertEqual([], self._options())

    def test_mode_options_are_dropped(self):
        self.assertEqual([], self._options('-r'))

    def test_all_persistent_options(self):
        options = self._options('-e', '-c', '/srv/my conf', '-u', '/srv/my var', '-p', 'python -m pip', '-f')

        self.assertEqual(['-p', 'python -m pip', '-c', '/srv/my conf', '-u', '/srv/my var', '-e'], options)

    def test_relative_directories_are_made_absolute(self):
        options = self._options('-c', 'conf', '-u', 'var2')

        self.assertEqual(['-c', os.path.abspath('conf'), '-u', os.path.abspath('var2')], options)


class TestSmartHomeRestart(unittest.TestCase):
    """restart() starts a real process: a stand-in for bin/smarthome.py that records its arguments."""

    def test_restarted_process_gets_the_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = os.path.join(tmp, "my shng's dir")
            os.makedirs(os.path.join(base, 'bin'))
            with open(os.path.join(base, 'bin', 'smarthome.py'), 'w') as f:
                f.write(RECORDER)
            self.addCleanup(lib.daemon.set_restart_options, [])
            lib.daemon.set_restart_options(['-c', '/srv/my conf', '-e'])
            sh = SmartHome.__new__(SmartHome)
            sh._mode = 'default'
            sh._base_dir = base
            sh.shng_status = {'code': 20}
            sh._logger = sh._logger_main = logging.getLogger(__name__)

            with self.assertRaises(SystemExit):
                sh.restart('test')

            recorded = os.path.join(base, 'bin', 'args.json')
            deadline = time.monotonic() + 10
            while not os.path.exists(recorded) and time.monotonic() < deadline:
                time.sleep(0.02)
            with open(recorded) as f:
                self.assertEqual('["-c", "/srv/my conf", "-e", "-r"]', f.read())


if __name__ == '__main__':
    unittest.main()
