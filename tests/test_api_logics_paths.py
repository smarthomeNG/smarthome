#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Tests that file names given to PUT /api/logics/ (create, rename) must stay inside the logics directory."""

import os
import tempfile
import unittest
from types import SimpleNamespace

from . import common

common.register_shng_log_levels()

import cherrypy

import lib.shyaml as shyaml
from modules.admin.api_logics import LogicsController


class FakeLogics:
    """Stand-in for lib.logic.Logics: a logic.yaml and a logics directory, nothing is loaded."""

    def __init__(self, base):
        self.logics_dir = os.path.join(base, 'logics') + os.sep
        self._logic_conf = os.path.join(base, 'logic.yaml')
        os.makedirs(self.logics_dir)

    def get_logics_dir(self):
        return self.logics_dir

    def return_defined_logics(self):
        return list(shyaml.yaml_load(self._logic_conf) or {})

    def filename_used_count(self, filename):
        return 0

    def is_logic_loaded(self, name):
        return False

    def load_logic(self, name):
        return True

    def update_config_section(self, active, name, config_list):
        conf = shyaml.yaml_load_roundtrip(self._logic_conf) or {}
        conf[name] = {key: value for key, value, _ in config_list}
        shyaml.yaml_save_roundtrip(self._logic_conf, conf)


class TestLogicFileNames(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = tmp.name
        self.logics = FakeLogics(self.base)
        with open(self.logics._logic_conf, 'w') as f:
            f.write('old:\n    filename: old.py\n')
        with open(os.path.join(self.logics.logics_dir, 'old.py'), 'w') as f:
            f.write('# old\n')
        sh = SimpleNamespace(get_basedir=lambda: common.BASE, get_config_dir=lambda name: self.logics.logics_dir)
        self.controller = LogicsController(SimpleNamespace(_sh=sh))
        setattr(self.controller, 'logics', self.logics)

    def test_create_outside_logics_dir_is_refused(self):
        with self.assertRaises(cherrypy.HTTPError) as raised:
            self.controller.set_logic_state('new', 'create', '../evil')

        self.assertEqual(400, raised.exception.status)
        self.assertFalse(os.path.exists(os.path.join(self.base, 'evil.py')))
        self.assertEqual(['old'], self.logics.return_defined_logics())

    def test_rename_to_outside_logics_dir_is_refused(self):
        with self.assertRaises(cherrypy.HTTPError) as raised:
            self.controller.set_logic_state('old', 'rename', 'old', '../evil')

        self.assertEqual(400, raised.exception.status)
        self.assertFalse(os.path.exists(os.path.join(self.base, 'evil.py')))
        self.assertEqual(['old.py'], os.listdir(self.logics.logics_dir))

    def test_create_and_rename_inside_logics_dir(self):
        self.controller.set_logic_state('new', 'create', 'New')
        self.controller.set_logic_state('new', 'rename', 'new', 'other')

        self.assertEqual({'old.py', 'other.py'}, set(os.listdir(self.logics.logics_dir)))


if __name__ == '__main__':
    unittest.main(verbosity=2)
