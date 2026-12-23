#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests that the loggers of the admin and http modules do not log secrets at any level: passwords and tokens in
configuration data, in request bodies and in URL parameters.
"""

import base64
import io
import json
import logging
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from . import common

common.register_shng_log_levels()

import cherrypy

import lib.shyaml as shyaml
from modules.admin.api_config import ConfigController
from modules.admin.api_files import FilesController
from modules.admin.api_items import ItemsController
from modules.admin.api_logics import LogicsController
from modules.admin.api_plugin import PluginController
from modules.admin.api_services import ServicesController
from modules.admin.rest import RESTResource
from modules.http import Http

SECRET = 'hunter2-secret'


class _NoSecretsTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.sh = MagicMock()
        self.sh.get_basedir.return_value = common.BASE
        for name in ('vardir', 'structsdir', 'logicsdir', 'functionsdir', 'itemsdir', 'scenesdir'):
            getattr(self.sh, f'get_{name}').return_value = self.tmp
        self.sh.get_config_file = lambda base, *args: os.path.join(self.tmp, base + '.yaml')
        self.sh.get_config_dir = lambda name: common.BASE + '/modules' if name == 'modules' else self.tmp
        self.module = MagicMock()
        self.module._sh = self.sh

        self.log = io.StringIO()
        handler = logging.StreamHandler(self.log)
        handler.addFilter(lambda record: record.name.startswith(('modules.', 'REST')))
        root = logging.getLogger()
        self.addCleanup(root.setLevel, root.level)
        self.addCleanup(root.removeHandler, handler)
        root.addHandler(handler)
        root.setLevel(1)
        # a logging configuration loaded by another test disables existing loggers and sets levels
        for name, logger in list(logging.root.manager.loggerDict.items()):
            if isinstance(logger, logging.Logger) and name.startswith(('modules', 'REST')):
                for attribute, value in (('disabled', False), ('propagate', True), ('level', logging.NOTSET)):
                    self.addCleanup(setattr, logger, attribute, getattr(logger, attribute))
                    setattr(logger, attribute, value)
                self.addCleanup(logger.manager._clear_cache)
        root.manager._clear_cache()

    def write(self, base, text):
        with open(os.path.join(self.tmp, base + '.yaml'), 'w') as f:
            f.write(text)

    def request(self, body: str | bytes, method='PUT'):
        raw = body if isinstance(body, bytes) else body.encode()
        request = SimpleNamespace(headers={'Content-Length': str(len(raw))}, body=io.BytesIO(raw), method=method)
        return patch.object(cherrypy, 'request', request)

    def assert_not_logged(self, secret=SECRET):
        self.assertTrue(self.log.getvalue(), 'nothing was logged, the test proves nothing')
        lines = [line[:100] for line in self.log.getvalue().splitlines() if secret in line]
        self.assertEqual([], lines, 'log lines (shortened) with a secret')


class TestConfig(_NoSecretsTestCase):
    def setUp(self):
        super().setUp()
        self.write('smarthome', f'tz: Europe/Berlin\nunknown_password: {SECRET}\n')
        self.write('holidays', 'location:\n    country: DE\n')
        self.write(
            'module',
            ''.join(
                f'{name}:\n    module_name: {name}\n    password: {SECRET}\n'
                for name in ('http', 'admin', 'websocket', 'mqtt')
            ),
        )
        self.controller = ConfigController(self.module)

    def test_read(self):
        for section in (None, 'core', 'common', 'http', 'websocket', 'admin', 'mqtt'):
            with self.subTest(section=section):
                self.assertIn(SECRET, self.controller.read(section))
                self.assert_not_logged()

    def test_update(self):
        common_data = {'holidays_country': 'DE', 'holidays_province': '', 'holidays_state': None}
        common_data |= {f'holidays_custom{i}': '' for i in range(1, 6)}
        data = {'common': {'data': {**common_data, 'x': SECRET}}, 'mqtt': {'data': {'password': SECRET}}}
        self.module.mod_http.get_user_dict.return_value = {'admin': {'password_hash': ''}}
        with self.request(json.dumps(data)):
            self.controller.update('core')

        self.assert_not_logged()


class TestPluginConfig(_NoSecretsTestCase):
    def test_add_and_update(self):
        self.write('plugin', 'other:\n    plugin_name: cli\n')
        controller = PluginController(self.module)
        body = json.dumps({'config': {'plugin_name': 'mail', 'password': SECRET}})
        with patch.object(controller, 'get_config_filename', return_value=os.path.join(self.tmp, 'plugin.yaml')):
            with self.request(body):
                controller.add('mail')
            with self.request(body):
                controller.update('mail')

        saved = shyaml.yaml_load(os.path.join(self.tmp, 'plugin.yaml')) or {}
        self.assertEqual(SECRET, saved['mail']['password'])
        self.assert_not_logged()


class TestFiles(_NoSecretsTestCase):
    def test_saved_files(self):
        controller = FilesController(self.module)
        self.sh.logs = SimpleNamespace(uses_logging_yaml=False)
        self.sh.items = MagicMock()
        for save in (
            controller.save_struct_config,
            controller.save_items_config,
            controller.save_scenes_config,
            controller.save_functions_config,
            controller.save_logics_config,
            lambda name: controller.save_logging_config(),
        ):
            with self.subTest(save=save), self.request(f'x: {SECRET}\n'):
                save('name')
                self.assert_not_logged()

    def test_uploaded_backup(self):
        content = base64.b64encode(SECRET.encode())
        for datatype in (b'base64', b'other'):
            with self.subTest(datatype=datatype), self.request(b'data:application/zip;' + datatype + b',' + content):
                FilesController(self.module).get_body(binary=True)
                self.assert_not_logged(content.decode())


class TestServices(_NoSecretsTestCase):
    def test_checked_texts(self):
        controller = ServicesController(self.module)
        bodies = {
            'yamlcheck': f'mail:\n    password: {SECRET}\n',
            'yamlconvert': f'[mail]\n    password = {SECRET}\n',
            'evalcheck': json.dumps({'expression': f"'{SECRET}'", 'relative_to': ''}),
        }
        items = SimpleNamespace(structs=SimpleNamespace(_struct_definitions={}))
        for check, body in bodies.items():
            with self.subTest(check=check), self.request(body):
                with patch('modules.admin.api_services.Items.get_instance', return_value=items):
                    self.assertIn(SECRET, controller.update(check) or '')
                self.assert_not_logged()


class TestLogics(_NoSecretsTestCase):
    def test_parameters(self):
        self.write('logic', f'mail:\n    filename: mail.py\n    old_password: {SECRET}\n')
        controller = LogicsController(self.module)
        with patch.object(controller, 'logics_initialize'), self.request(json.dumps({'password': SECRET})):
            controller.plugins = controller.scheduler = controller.logics = MagicMock()
            controller.update('mail', 'saveparameters')
        with patch.object(controller, 'fill_logicdict', return_value={}):
            self.assertIn(SECRET, controller.get_logic_info('mail'))
        controller.logics._read_logics.return_value = {'mail': {'filename': 'mail.py', 'password': SECRET}}
        controller.logic_findnew([])

        self.assert_not_logged()


class TestItems(_NoSecretsTestCase):
    def test_config(self):
        controller = ItemsController(self.module)
        controller.items = MagicMock()
        for method, call in (('POST', controller.add), ('PATCH', controller.edit)):
            with self.subTest(method=method), self.request(json.dumps({'config': {'password': SECRET}}), method):
                call('mail')
                self.assert_not_logged()


class TestUrlParameters(_NoSecretsTestCase):
    def test_stream_token(self):
        class Resource(RESTResource):
            module = self.module

            def read(self, id=None, token=''):
                return token

            read.expose_resource = True

        with self.request('', 'GET'):
            Resource.logger.setLevel(logging.DEBUG)
            self.addCleanup(Resource.logger.setLevel, logging.NOTSET)
            self.assertEqual(SECRET, Resource().index(token=SECRET))
            self.assertEqual(SECRET, Resource().default('x', token=SECRET))

        self.assert_not_logged()


class TestHttpParameters(_NoSecretsTestCase):
    def test_init(self):
        http = Http.__new__(Http)
        parameters = {'password': SECRET, 'service_hashed_password': SECRET, 'port': 8383}
        setattr(http, '_parameters', parameters)

        http.__init__(self.sh)

        self.assertIn('8383', self.log.getvalue())
        self.assert_not_logged()


if __name__ == '__main__':
    unittest.main(verbosity=2)
