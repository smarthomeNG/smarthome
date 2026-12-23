#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for changing the http login in the admin UI (PUT /api/config/core): the new login is effective
without a restart, tokens issued before are refused, and a failed save leaves the old login usable.
"""

import io
import json
import logging
import os
import stat
import tempfile
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from . import common

common.register_shng_log_levels()

import cherrypy

import lib.shyaml as shyaml
from lib.utils import Utils
from modules.admin import Admin
from modules.admin.api_auth import AuthController
from modules.admin.api_config import ConfigController
from modules.admin.rest import RESTResource
from modules.http import Http

OLD, NEW = 'old-password', 'new-password'
OLD_HASH, NEW_HASH = Utils.hash_password(OLD), Utils.hash_password(NEW)


class _Sh:
    def __init__(self, tmp):
        self.tmp = tmp

    def get_basedir(self):
        return common.BASE

    def get_vardir(self):
        return os.path.join(self.tmp, 'var')

    def get_config_dir(self, name):
        return os.path.join(common.BASE, name)

    def get_config_file(self, base):
        return os.path.join(self.tmp, base + '.yaml')


def make_http(user='admin', password_hash=''):
    http = Http.__new__(Http)
    http.logger = logging.getLogger('modules.http.test')
    http._user_dict = {}
    http._user = user
    http._hashed_password = password_hash
    http.get_user_dict()
    return http


class PasswordChangeTestCase(unittest.TestCase):
    initial_hash = ''

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.sh = _Sh(tmp.name)
        self._write('smarthome', 'default_language: de\n')
        self._write('holidays', 'location:\n    country: DE\n')
        hash_line = f'    hashed_password: {self.initial_hash}\n' if self.initial_hash else ''
        self._write('module', f'http:\n    module_name: http\n{hash_line}admin:\n    module_name: admin\n')

        self.addCleanup(setattr, RESTResource, 'jwt_secret', RESTResource.jwt_secret)
        self.http = make_http(password_hash=self.initial_hash)
        self.admin = self._start_admin()
        self.auth = AuthController(self.admin)
        self.config = ConfigController(self.admin)

    def _write(self, base, text):
        with open(self.sh.get_config_file(base), 'w') as f:
            f.write(text)

    def _start_admin(self):
        """Return an Admin module as after a start: the secret is loaded from var/admin/jwt_secret."""
        admin = Admin.__new__(Admin)
        admin._sh = self.sh
        admin._shortname = 'admin'
        admin.logger = logging.getLogger('modules.admin.test')
        admin.mod_http = self.http
        setattr(admin, 'shtime', SimpleNamespace(now=lambda: datetime.now(timezone.utc)))
        admin.login_expiration = 8
        admin.login_autorenew = True
        admin.rest_dispatch_force_exception = False
        admin.jwt_secret = admin._load_or_create_jwt_secret()
        RESTResource.jwt_secret = admin.jwt_secret
        return admin

    def _request(self, payload=None, token=None):
        body = json.dumps(payload).encode()
        headers = {'Content-Length': str(len(body))}
        if token:
            headers['Authorization'] = 'Bearer ' + token
        request = SimpleNamespace(headers=headers, body=io.BytesIO(body), remote=SimpleNamespace(ip='192.0.2.1'))
        return patch.multiple(cherrypy, request=request, url=lambda *a, **k: 'http://shng.test:8383/api')

    def login(self, username, password):
        with self._request({'username': username, 'password': password}):
            return json.loads(self.auth.authenticate())['token']

    def assert_login_refused(self, username, password):
        with self.assertRaises(cherrypy.HTTPError) as raised:
            self.login(username, password)
        self.assertEqual(401, raised.exception.status)

    def is_accepted(self, token, controller=None):
        with self._request(token=token):
            return (controller or self.config).REST_test_jwt_token()[0]

    def save(self, http_data):
        common_data = {'holidays_country': 'DE', 'holidays_province': '', 'holidays_state': None}
        common_data |= {f'holidays_custom{i}': '' for i in range(1, 6)}
        with self._request({'common': {'data': common_data}, 'http': {'data': http_data}}):
            return json.loads(self.config.update('core'))


class TestFirstPassword(PasswordChangeTestCase):
    def test_password_is_required_without_restart(self):
        self.save({'user': None, 'hashed_password': NEW_HASH})

        self.assert_login_refused('x', 'wrong')
        self.assert_login_refused('', '')
        self.assertTrue(self.is_accepted(self.login('admin', NEW)))

    def test_anonymous_token_is_refused_afterwards(self):
        token = self.login('', '')
        self.assertTrue(self.is_accepted(token))

        self.save({'hashed_password': NEW_HASH})

        self.assertFalse(self.is_accepted(token))


class TestPasswordChange(PasswordChangeTestCase):
    initial_hash = OLD_HASH

    def test_only_the_new_password_is_accepted(self):
        self.save({'hashed_password': NEW_HASH})

        self.assert_login_refused('admin', OLD)
        self.login('admin', NEW)

    def test_plugin_webinterfaces_accept_only_the_new_password(self):
        self.save({'hashed_password': NEW_HASH})

        self.assertFalse(self.http.validate_password('realm', 'admin', OLD))
        self.assertTrue(self.http.validate_password('realm', 'admin', NEW))

    def test_user_name_changed_with_the_password_is_effective_too(self):
        self.save({'user': 'root', 'hashed_password': NEW_HASH})

        self.login('root', NEW)
        self.assert_login_refused('admin', NEW)
        self.assert_login_refused('admin', OLD)

    def test_old_token_is_refused_by_all_controllers_and_after_a_restart(self):
        token = self.login('admin', OLD)

        self.save({'hashed_password': NEW_HASH})

        self.assertFalse(self.is_accepted(token))
        self.assertFalse(self.is_accepted(token, self.auth))
        self._start_admin()
        self.assertFalse(self.is_accepted(token))

    def test_new_token_survives_a_restart(self):
        self.save({'hashed_password': NEW_HASH})
        token = self.login('admin', NEW)

        self._start_admin()

        self.assertTrue(self.is_accepted(token))

    def test_secret_file_is_readable_by_the_owner_only(self):
        self.save({'hashed_password': NEW_HASH})

        secret_dir = os.path.join(self.sh.get_vardir(), 'admin')
        self.assertEqual(['jwt_secret'], os.listdir(secret_dir))
        self.assertEqual(0o600, stat.S_IMODE(os.stat(os.path.join(secret_dir, 'jwt_secret')).st_mode))

    def test_old_token_cannot_be_renewed(self):
        token = self.login('admin', OLD)
        self.save({'hashed_password': NEW_HASH})

        with self._request(token=token), self.assertRaises(cherrypy.HTTPError) as raised:
            self.auth.renew_token()

        self.assertEqual(401, raised.exception.status)

    def test_other_settings_keep_login_and_tokens(self):
        token = self.login('admin', OLD)

        self.save({'user': None, 'hashed_password': OLD_HASH, 'threads': 9})
        self.save({'threads': 10})

        self.assertTrue(self.is_accepted(token))
        self.assert_login_refused('admin', NEW)
        self.login('admin', OLD)

    def test_removed_password_needs_no_login(self):
        self.save({'hashed_password': None})

        self.assertTrue(self.is_accepted(self.login('', '')))


class TestFailedSave(PasswordChangeTestCase):
    initial_hash = OLD_HASH

    def _assert_old_login_works(self, token):
        self.assertTrue(self.is_accepted(token))
        self.assertTrue(self.is_accepted(self.login('admin', OLD)))
        self.assert_login_refused('admin', NEW)

    def test_module_yaml_cannot_be_saved(self):
        token = self.login('admin', OLD)
        real_save = shyaml.yaml_save_roundtrip

        def save(filename, *args, **kwargs):
            if filename == self.sh.get_config_file('module'):
                raise OSError('disk full')
            real_save(filename, *args, **kwargs)

        with patch.object(shyaml, 'yaml_save_roundtrip', save), self.assertRaises(OSError):
            self.save({'hashed_password': NEW_HASH})

        self._assert_old_login_works(token)

    def test_secret_cannot_be_saved(self):
        token = self.login('admin', OLD)

        with patch('modules.admin.os.replace', side_effect=OSError('disk full')), self.assertRaises(OSError):
            self.save({'hashed_password': NEW_HASH})

        self._assert_old_login_works(token)
        self.assertEqual(['jwt_secret'], os.listdir(os.path.join(self.sh.get_vardir(), 'admin')))
        saved = shyaml.yaml_load(self.sh.get_config_file('module')) or {}
        self.assertEqual(OLD_HASH, saved['http']['hashed_password'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
