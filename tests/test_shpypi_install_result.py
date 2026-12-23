#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Tests for the result of a requirements install: a script stands in for pip."""

import os
import stat
import sys
import tempfile
import unittest
from unittest import mock

import tests.common as common

common.register_shng_log_levels()

import lib.vardir
from lib.shpypi import Shpypi


@unittest.skipIf(os.name == 'nt', 'the stand-in for pip is a shell script')
class TestInstallResult(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        lib.vardir.set_var_dir(os.path.join(self.dir, 'var'))
        self.addCleanup(lib.vardir.set_var_dir, None)
        self.shpypi = Shpypi.get_instance() or Shpypi(base=self.dir, for_tests=True)

    def _install(self, script):
        pip = os.path.join(self.dir, 'pip')
        with open(pip, 'w') as f:
            f.write('#!/bin/sh\n' + script)
        os.chmod(pip, stat.S_IRWXU)
        return self.shpypi.install_requirements('base', logging=False, pip3_command=pip)

    def test_output_on_stderr_is_no_failure(self):
        self.assertTrue(self._install('echo "DEPRECATION: something" >&2\n'))

    def test_exit_code_is_a_failure(self):
        self.assertFalse(self._install('exit 1\n'))

    def test_output_that_is_no_utf8(self):
        self.assertTrue(self._install("printf '\\377' >&2\n"))

    def test_retries_without_user_option_in_a_virtualenv(self):
        script = """case "$*" in *--user*)
    echo "Can not perform a '--user' install in this virtualenv." >&2
    exit 1;;
esac
"""
        with mock.patch('lib.shpypi.is_virtualenv', return_value=False):
            self.assertTrue(self._install(script))


if __name__ == '__main__':
    unittest.main()
