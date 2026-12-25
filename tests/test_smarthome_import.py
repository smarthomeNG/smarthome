#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for the core requirements check in bin/smarthome.py: it may install packages and restart
SmartHomeNG, so it belongs to a start as script and not to an import.
"""

import os
import subprocess
import sys
import unittest

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

# The replaced check reports failed requirements, which ends a start before SmartHomeNG is created.
CHECK_REPLACED = """
import runpy, sys
sys.path.insert(0, sys.argv.pop(1))
from lib.shpypi import Shpypi

def check(self, *args, **kwargs):
    print('requirements checked')
    return -1

Shpypi.test_core_requirements = check
"""


class TestCoreRequirementsCheck(unittest.TestCase):
    def _run(self, code: str) -> subprocess.CompletedProcess[str]:
        """Run code in a new interpreter in which the requirements check is replaced."""
        return subprocess.run(
            [sys.executable, '-c', CHECK_REPLACED + code, BASE], cwd=BASE, capture_output=True, text=True, timeout=60
        )

    def test_import_does_not_check_requirements(self):
        result = self._run('import bin.smarthome')

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertNotIn('requirements checked', result.stdout)

    def test_start_as_script_checks_requirements(self):
        result = self._run("runpy.run_path('bin/smarthome.py', run_name='__main__')")

        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertIn('requirements checked', result.stdout)
        self.assertIn('Unable to install core requirements', result.stdout)


if __name__ == '__main__':
    unittest.main()
