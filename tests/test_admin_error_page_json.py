#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for Admin._error_page_json() (modules/admin/__init__.py) — the
JSON error body wired into the /api tree's error_page.* hooks.

Every /api/* error must go through this JSON path, not an HTML error
page: the shngadmin frontend reads error text
via ``err.error.error`` (an HttpErrorResponse's parsed JSON body), which
is undefined against an HTML response.
"""

import http.client
import json
import os
import sys
import threading
import time
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

import cherrypy
import jwt
from cheroot.wsgi import Server

import lib.item.item
from lib.item.items import Items
from modules.admin import Admin
from modules.admin.api_items import ItemsController
from tests.mock.core import MockSmartHome
from tests.test_admin_api_stream import _item, _reset

JWT_SECRET = 'error-test-secret-error-test-secret'


class _FakeAdmin:
    """Stand-in for an Admin instance — _error_page_json() only reads
    self._showtraceback, so nothing heavier is needed."""

    def __init__(self, showtraceback=False):
        self._showtraceback = showtraceback


class TestErrorPageJson(unittest.TestCase):
    def test_returns_json_with_the_error_message(self):
        result = Admin._error_page_json(_FakeAdmin(), '400 Bad Request', 'name collision', 'tb', '18')

        self.assertEqual(json.loads(result), {'error': 'name collision', 'status': '400'})

    def test_401_asks_for_a_bearer_token(self):
        cherrypy.response.headers.pop('WWW-Authenticate', None)

        Admin._error_page_json(_FakeAdmin(), '401 Unauthorized', 'Unauthorized', 'tb', '18')

        self.assertEqual('Bearer', cherrypy.response.headers.get('WWW-Authenticate'))

    def test_sets_json_content_type(self):
        Admin._error_page_json(_FakeAdmin(), '400 Bad Request', 'name collision', 'tb', '18')

        self.assertEqual(cherrypy.response.headers.get('Content-Type'), 'application/json')

    def test_omits_traceback_by_default(self):
        result = Admin._error_page_json(_FakeAdmin(), '500 Internal Server Error', 'boom', 'the traceback', '18')

        self.assertNotIn('traceback', json.loads(result))

    def test_includes_traceback_for_500_when_showtraceback_is_enabled(self):
        result = Admin._error_page_json(
            _FakeAdmin(showtraceback=True), '500 Internal Server Error', 'boom', 'the traceback', '18'
        )

        self.assertEqual(json.loads(result)['traceback'], 'the traceback')

    def test_omits_traceback_for_non_500_even_when_showtraceback_is_enabled(self):
        result = Admin._error_page_json(
            _FakeAdmin(showtraceback=True), '400 Bad Request', 'name collision', 'the traceback', '18'
        )

        self.assertNotIn('traceback', json.loads(result))


class TestApiErrorsOverHttp(unittest.TestCase):
    """An ItemsController behind the API's CherryPy configuration on a real server."""

    def setUp(self):
        _reset()
        self.addCleanup(_reset)
        lib.item.item._items_instance = None
        self.sh = MockSmartHome()
        module = MagicMock()
        module._sh = self.sh
        controller = ItemsController(module)
        controller.items = Items.get_instance()
        patcher = patch.object(controller, 'jwt_secret', JWT_SECRET)
        patcher.start()
        self.addCleanup(patcher.stop)

        admin = Admin.__new__(Admin)
        admin._showtraceback = False
        admin._trusted_names = MagicMock()
        root = type('Root', (), {'items': controller})()
        config = admin._api_config()
        # the http module's webif registration replaces the dispatcher and sets these pages globally
        config['/']['request.dispatch'] = cherrypy.dispatch.VirtualHost()
        html_pages = {f'error_page.{code}': lambda **kwargs: '<html/>' for code in (400, 404, 500)}
        patcher = patch.dict(cherrypy.config, html_pages)
        patcher.start()
        self.addCleanup(patcher.stop)
        app = cherrypy.Application(root, '', config)

        server = Server(('127.0.0.1', 0), app, numthreads=2)
        server.prepare()
        threading.Thread(target=server.serve, daemon=True).start()
        self.addCleanup(server.stop)
        self.port = server.bind_addr[1]

    def put_value(self, path, value):
        """PUT *value* to the item *path*; return ``(status, content type, decoded body)``."""
        token = jwt.encode({'exp': time.time() + 600}, JWT_SECRET, 'HS256')
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        self.addCleanup(connection.close)
        connection.request(
            'PUT', f'/items/{path}', body=json.dumps({'value': value}), headers={'Authorization': f'Bearer {token}'}
        )
        response = connection.getresponse()
        return response.status, response.getheader('Content-Type'), json.loads(response.read())

    def test_rejected_value_answers_422_with_the_items_message(self):
        item = _item(self.sh, 'a', value='1')

        status, content_type, body = self.put_value('a', '<abc>')

        self.assertEqual((status, content_type), (422, 'application/json'))
        self.assertEqual(body['status'], '422')
        self.assertIn('value "<abc>" does not match type num', body['error'])
        self.assertEqual(item(), 1)

    def test_unknown_item_answers_404_as_json(self):
        status, content_type, body = self.put_value('missing', 1)

        self.assertEqual((status, content_type), (404, 'application/json'))
        self.assertEqual(body, {'error': "Item 'missing' not found", 'status': '404'})


if __name__ == '__main__':
    unittest.main()
