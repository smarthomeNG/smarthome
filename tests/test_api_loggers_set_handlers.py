#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for modules/admin/api_loggers.py's LoggersController.set_handlers()
and delete(): attaching/detaching handlers of a real stdlib logger and persisting the result.
"""

import logging
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

from modules.admin.api_loggers import LoggersController

LOGGER_NAME = 'tests.set_handlers.logger'


def _named_handler(name):
    handler = logging.NullHandler()
    handler.name = name
    return handler


class FakeLogs:
    """Stand-in for lib.log.Logs: in-memory logging.yaml content and handler registry."""

    def __init__(self, handlers):
        self.config = {'loggers': {LOGGER_NAME: {'level': 'INFO'}}}
        self.handlers = {h.name: h for h in handlers}

    def load_logging_config_for_edit(self):
        return self.config

    def save_logging_config(self, config):
        self.config = config

    def get_handler_by_name(self, name):
        return self.handlers[name]


class FakeSh:
    _etc_dir = '/tmp'

    def __init__(self, logs):
        self.logs = logs

    def get_basedir(self):
        return '/tmp'


class FakeModule:
    def __init__(self, sh):
        self._sh = sh


class TestSetHandlers(unittest.TestCase):
    def setUp(self):
        self.logs = FakeLogs([_named_handler('file_a'), _named_handler('file_b')])
        self.controller = LoggersController(FakeModule(FakeSh(self.logs)))
        self.target = logging.getLogger(LOGGER_NAME)
        self.addCleanup(lambda: [self.target.removeHandler(h) for h in list(self.target.handlers)])

    def _names(self):
        return sorted(h.name for h in self.target.handlers)

    def test_adds_listed_handlers_and_persists(self):
        self.assertTrue(self.controller.set_handlers(LOGGER_NAME, 'file_a,file_b'))

        self.assertEqual(['file_a', 'file_b'], self._names())
        self.assertEqual(['file_a', 'file_b'], self.logs.config['loggers'][LOGGER_NAME]['handlers'])

    def test_removes_unlisted_handlers(self):
        self.controller.set_handlers(LOGGER_NAME, 'file_a,file_b')

        self.controller.set_handlers(LOGGER_NAME, 'file_b')

        self.assertEqual(['file_b'], self._names())
        self.assertEqual(['file_b'], self.logs.config['loggers'][LOGGER_NAME]['handlers'])

    def test_empty_selection_removes_all_handlers(self):
        self.controller.set_handlers(LOGGER_NAME, 'file_a,file_b')

        self.assertTrue(self.controller.set_handlers(LOGGER_NAME, ''))

        self.assertEqual([], self._names())
        self.assertEqual([], self.logs.config['loggers'][LOGGER_NAME]['handlers'])


class TestDelete(unittest.TestCase):
    def test_removes_all_handlers(self):
        logs = FakeLogs([_named_handler(name) for name in ('a', 'b', 'c', 'd')])
        controller = LoggersController(FakeModule(FakeSh(logs)))
        target = logging.getLogger(LOGGER_NAME)
        self.addCleanup(target.handlers.clear)
        controller.set_handlers(LOGGER_NAME, 'a,b,c,d')

        controller.delete(LOGGER_NAME)

        self.assertEqual([], target.handlers)
        self.assertNotIn(LOGGER_NAME, logs.config['loggers'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
