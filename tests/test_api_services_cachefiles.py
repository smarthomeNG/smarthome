#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Tests for PUT /api/services/cachefile_delete of modules/admin/api_services.py."""

import json
import os
import tempfile
import unittest
from types import SimpleNamespace

from . import common

common.register_shng_log_levels()

import cherrypy

from modules.admin.api_services import ServicesController


class TestCachefileDelete(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.var_dir = os.path.join(tmp.name, 'var')
        os.makedirs(os.path.join(self.var_dir, 'cache'))
        self.outside = self._create(tmp.name, 'outside.txt')
        self.cached = [self._create(self.var_dir, 'cache', name) for name in ('a.b', 'c.d')]
        sh = SimpleNamespace(
            get_basedir=lambda: common.BASE, get_config_dir=lambda name: tmp.name, get_vardir=lambda: self.var_dir
        )
        self.controller = ServicesController(SimpleNamespace(_sh=sh))

    @staticmethod
    def _create(*parts):
        path = os.path.join(*parts)
        with open(path, 'w') as f:
            f.write('x')
        return path

    def _existing(self):
        return [path for path in [self.outside, *self.cached] if os.path.exists(path)]

    def test_deletes_one_file(self):
        self.assertEqual({'result': 'ok'}, json.loads(self.controller.cachefile_delete('a.b')))
        self.assertEqual([self.outside, self.cached[1]], self._existing())

    def test_deletes_a_list_of_files(self):
        self.controller.update('cachefile_delete', '["a.b", "c.d"]')
        self.assertEqual([self.outside], self._existing())

    def test_unknown_file_is_an_error(self):
        self.assertEqual('error', json.loads(self.controller.cachefile_delete('x.y'))['result'])

    def test_names_outside_the_cache_are_refused_and_nothing_is_deleted(self):
        for name in ('../../outside.txt', self.outside, '["a.b", "../../outside.txt"]'):
            with self.subTest(name=name), self.assertRaises(cherrypy.HTTPError) as raised:
                self.controller.update('cachefile_delete', name)
            self.assertEqual(400, raised.exception.status)
            self.assertEqual([self.outside, *self.cached], self._existing())


if __name__ == '__main__':
    unittest.main(verbosity=2)
