#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for the login of the admin interface being valid for the web interfaces of the plugins, too.

The admin API's login, a web interface and a service are requested over a real server, with a browser-like
client that sends back the cookies it got.
"""

import http.client
import json
import time
import unittest
from http.cookies import SimpleCookie
from types import SimpleNamespace

import cherrypy
import jwt

from modules.admin.webif_session import AUDIENCE, COOKIE_NAME
from tests.test_admin_password_change import NEW, NEW_HASH, OLD, OLD_HASH, ServedPagesTestCase


class _Page:
    @cherrypy.expose
    def index(self):
        return 'page'


class _SessionTestCase(ServedPagesTestCase):
    WEBIF, SERVICE, API = '/plugin/sessiontest', '/sessiontest_service', '/sessiontest_api'
    initial_hash = OLD_HASH

    def setUp(self):
        super().setUp()
        self.cookies = {}
        self.http.set_service_login('serviceuser', NEW_HASH if self.initial_hash else '')
        self.http.set_session_check(self.admin.webif_session.user)
        self.http.register_webif(_Page(), 'sessiontest', {'/': {}})
        self.http.register_service(_Page(), 'sessiontest_service', {'/': {}})
        cherrypy.tree.mount(SimpleNamespace(authenticate=self.auth, config=self.config), self.API, {'/': {}})
        self.serve(self.WEBIF, self.SERVICE, self.API)

    def request(self, method, path, body=None, token=None):
        """Send a request with the stored cookies, store those of the response; return (status, body, cookies)."""
        headers = {'Content-Type': 'application/json'}
        if self.cookies:
            headers['Cookie'] = '; '.join(f'{name}={value}' for name, value in self.cookies.items())
        if token:
            headers['Authorization'] = 'Bearer ' + token
        connection = http.client.HTTPConnection('127.0.0.1', self.server.bind_addr[1], timeout=5)
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            cookies = SimpleCookie(response.getheader('Set-Cookie', ''))
            for name, cookie in cookies.items():
                if cookie['max-age'] == '0':
                    self.cookies.pop(name, None)
                else:
                    self.cookies[name] = cookie.value
            return response.status, response.read(), cookies
        finally:
            connection.close()

    def log_in(self, username='admin', password=OLD):
        body = json.dumps({'username': username, 'password': password})
        return self.request('POST', self.API + '/authenticate/user', body)

    def webif_status(self):
        return self.request('GET', self.WEBIF + '/')[0]


class TestSession(_SessionTestCase):
    def test_login_opens_the_web_interfaces(self):
        self.assertEqual(401, self.webif_status())

        self.assertEqual(200, self.log_in()[0])

        self.assertEqual(200, self.webif_status())

    def test_failed_login_opens_nothing(self):
        self.assertEqual(401, self.log_in(password='wrong')[0])

        self.assertEqual({}, self.cookies)
        self.assertEqual(401, self.webif_status())

    def test_basic_auth_still_works_without_a_session(self):
        self.assertEqual(200, self.status(self.WEBIF, 'admin', OLD))
        self.assertEqual(401, self.status(self.WEBIF, 'admin', 'wrong'))

    def test_services_keep_their_own_login(self):
        self.log_in()

        self.assertEqual(401, self.request('GET', self.SERVICE + '/')[0])

    def test_cookie_is_kept_from_scripts_and_other_sites(self):
        _, _, cookies = self.log_in()

        cookie = cookies[COOKIE_NAME]
        self.assertTrue(cookie['httponly'])
        self.assertEqual('Strict', cookie['samesite'])
        self.assertEqual('', cookie['max-age'] + cookie['expires'])

    def test_logout_ends_the_session(self):
        self.log_in()

        self.assertEqual(200, self.request('DELETE', self.API + '/authenticate/session')[0])

        self.assertEqual(401, self.webif_status())

    def test_password_change_ends_the_session(self):
        self.log_in()

        self.save({'hashed_password': NEW_HASH})

        self.assertEqual(401, self.webif_status())
        self.log_in(password=NEW)
        self.assertEqual(200, self.webif_status())

    def test_expired_session_is_refused(self):
        self.cookies[COOKIE_NAME] = self._session(exp=time.time() - 1)
        self.assertEqual(401, self.webif_status())

        self.cookies[COOKIE_NAME] = self._session(exp=time.time() + 60)
        self.assertEqual(200, self.webif_status())

    def test_renewing_the_token_renews_the_session(self):
        token = json.loads(self.log_in()[1])['token']
        self.cookies.clear()

        self.assertEqual(200, self.request('PUT', self.API + '/authenticate/renew', '', token)[0])

        self.assertEqual(200, self.webif_status())

    def test_session_and_api_token_do_not_replace_each_other(self):
        token = json.loads(self.log_in()[1])['token']
        session = self.cookies[COOKIE_NAME]

        self.assertEqual(401, self.request('PUT', self.API + '/authenticate/renew', '', session)[0])
        self.cookies[COOKIE_NAME] = token
        self.assertEqual(401, self.webif_status())

    def test_broken_cookie_is_refused(self):
        for value in ('', 'x', 'a.b.c'):
            with self.subTest(value=value):
                self.cookies[COOKIE_NAME] = value
                self.assertEqual(401, self.webif_status())

    def _session(self, exp):
        return jwt.encode({'aud': AUDIENCE, 'exp': exp, 'name': 'x'}, self.admin.jwt_secret, algorithm='HS256')


class TestWithoutPassword(_SessionTestCase):
    initial_hash = ''

    def test_login_sets_no_cookie(self):
        self.assertEqual(200, self.log_in('', '')[0])

        self.assertEqual({}, self.cookies)
        self.assertEqual(200, self.webif_status())


if __name__ == '__main__':
    unittest.main(verbosity=2)
