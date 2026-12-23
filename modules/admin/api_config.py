#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
#  Copyright 2018-      Martin Sinn                         m.sinn@gmx.de
#########################################################################
#  This file is part of SmartHomeNG.
#
#  SmartHomeNG is free software: you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  SmartHomeNG is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with SmartHomeNG.  If not, see <http://www.gnu.org/licenses/>.
#########################################################################


import os
import logging
import json
import pathlib
from typing import NamedTuple

import cherrypy

import lib.shyaml as shyaml
from lib.utils import Utils
from lib.constants import DIR_ETC, DIR_MODULES, BASE_SH, BASE_HOLIDAY, BASE_MODULE

from .rest import ApiDoc, ApiParam, RESTResource


PASSWORD_PARAMS = (('password', 'hashed_password'), ('service_password', 'service_hashed_password'))


class Login(NamedTuple):
    """Login of the web interfaces or of the services; an empty ``hashed_password`` means that no login is needed."""

    user: str
    hashed_password: str


def hash_plain_passwords(http_data: dict) -> None:
    """
    Replace plaintext passwords in the http section data from the admin frontend by salted hashes.

    A plaintext password is only hashed if no hash is given for it; the plaintext entry is always cleared
    (None removes the key from etc/module.yaml).

    :param http_data: parameters of the http module as sent by the admin frontend, changed in place
    """
    for plain_key, hash_key in PASSWORD_PARAMS:
        plaintext = http_data.get(plain_key)
        if not plaintext:
            continue
        if not http_data.get(hash_key):
            http_data[hash_key] = Utils.hash_password(plaintext)
        http_data[plain_key] = None


class ConfigController(RESTResource):
    """
    Support for reading and writing the core's configuration (including modules)
    """

    def __init__(self, module):
        self._sh = module._sh
        self.module = module
        self.base_dir = self._sh.get_basedir()
        self.logger = logging.getLogger(
            __name__.split('.')[0] + '.' + __name__.split('.')[1] + '.' + __name__.split('.')[2][4:]
        )

        self.etc_dir = self._sh.get_config_dir(DIR_ETC)
        self.modules_dir = self._sh.get_config_dir(DIR_MODULES)

        self.core_conf = shyaml.yaml_load(os.path.join(self.modules_dir, 'core', 'module.yaml'))
        self.http_conf = shyaml.yaml_load(os.path.join(self.modules_dir, 'http', 'module.yaml'))
        self.websocket_conf = shyaml.yaml_load(os.path.join(self.modules_dir, 'websocket', 'module.yaml'))
        self.admin_conf = shyaml.yaml_load(os.path.join(self.modules_dir, 'admin', 'module.yaml'))
        self.mqtt_conf = shyaml.yaml_load(os.path.join(self.modules_dir, 'mqtt', 'module.yaml'))

        return

    def update_configdict(self, config_dict, data, section='unknown'):
        """
        Update loaded config dict from data received from the admin frontend
        """
        update_data = data.get(section, {}).get('data', {})
        for key in update_data:
            # self.logger.info("  - update: {}: {} = {}".format(section, key, update_data[key]))
            if update_data[key] is None:
                config_dict.pop(key, None)
            else:
                config_dict[key] = update_data[key]
        return

    def _changed_login(self, http_data: dict) -> Login | None:
        """
        Return the new login of the web interfaces

        :param http_data: parameters of the http module, plaintext passwords already hashed
        :return: the new login, None if http_data does not change it
        """
        [(user, account)] = self.module.mod_http.get_user_dict().items()
        return self._updated_login(Login(user, account['password_hash'] or ''), http_data, 'user', 'hashed_password')

    def _changed_service_login(self, http_data: dict) -> Login | None:
        """
        Return the new login of the services

        :param http_data: parameters of the http module, plaintext passwords already hashed
        :return: the new login, None if http_data does not change it
        """
        mod_http = self.module.mod_http
        current = Login(mod_http.get_service_user(), mod_http.get_service_password() or '')
        return self._updated_login(current, http_data, 'service_user', 'service_hashed_password')

    def _updated_login(self, current: Login, http_data: dict, user_key: str, hash_key: str) -> Login | None:
        """
        Compare a login in the http section data from the admin frontend with the one of the running http module.

        :param current: login of the running http module
        :param http_data: parameters of the http module, plaintext passwords already hashed
        :param user_key: name of the parameter with the user name
        :param hash_key: name of the parameter with the password hash
        :return: the new login, None if http_data does not change it
        """
        new = current
        if user_key in http_data:
            parameters = (self.http_conf or {})['parameters']
            new = new._replace(user=http_data[user_key] or parameters[user_key]['default'])
        if hash_key in http_data:
            new = new._replace(hashed_password=http_data[hash_key] or '')
        return None if new == current else new

    def apply_live_params(self, saved_conf):
        """
        Apply the options of etc/smarthome.yaml flagged ``live: True`` in modules/core/module.yaml
        to the running core. Options that are not flagged need a restart to take effect.

        An option missing from saved_conf is reset to its default from module.yaml, or unset
        if it has none.

        :param saved_conf: content of etc/smarthome.yaml as just saved
        """
        for name, meta in self.core_conf.get('parameters', {}).items():
            if not meta.get('live'):
                continue
            attr = '_' + name
            if name in saved_conf:
                value = saved_conf[name]
            elif 'default' in meta:
                value = meta['default']
            else:
                if hasattr(self._sh, attr):
                    delattr(self._sh, attr)
                continue
            if meta.get('type') == 'bool':
                value = Utils.to_bool(value, bool(meta.get('default', False)))
            setattr(self._sh, attr, value)

    # ======================================================================
    #  Read holidays
    #
    def read_holidays(self):
        self.holidays_confdata = shyaml.yaml_load(self._sh.get_config_file(BASE_HOLIDAY))
        if self.holidays_confdata.get('location', None) is not None:
            self.core_confdata['holidays_country'] = self.holidays_confdata['location'].get('country', '')
            self.core_confdata['holidays_province'] = self.holidays_confdata['location'].get('province', '')
            self.core_confdata['holidays_state'] = self.holidays_confdata['location'].get('state', '')

        for i in range(1, 6):
            self.core_confdata['holidays_custom' + str(i)] = ''
        try:
            for i in range(1, 6):
                if isinstance(self.holidays_confdata['custom'][i - 1], dict):
                    self.core_confdata['holidays_custom' + str(i)] = json.dumps(self.holidays_confdata['custom'][i - 1])
                else:
                    self.core_confdata['holidays_custom' + str(i)] = self.holidays_confdata['custom'][i - 1]
        except Exception:
            pass
        return

    # ======================================================================
    #  Update holidays
    #
    def update_holidays(self, data):
        filename = self._sh.get_config_file(BASE_HOLIDAY)
        self.holidays_confdata = shyaml.yaml_load_roundtrip(filename, raise_on_error=True)
        self.logger.info("update_holidays: self.holidays_confdata = '{}'".format(self.holidays_confdata))

        if self.holidays_confdata.get('location', None) is None:
            self.holidays_confdata['location'] = {}

        self.holidays_confdata['location']['country'] = data['common']['data']['holidays_country']
        self.holidays_confdata['location']['province'] = data['common']['data']['holidays_province']
        self.holidays_confdata['location']['state'] = data['common']['data']['holidays_state']
        del data['common']['data']['holidays_country']
        del data['common']['data']['holidays_province']
        del data['common']['data']['holidays_state']

        if self.holidays_confdata.get('custom', None) is None:
            self.holidays_confdata['custom'] = []

        try:
            if len(self.holidays_confdata['custom']) > 5:
                for i in range(1, 6):
                    custom = data['common']['data']['holidays_custom' + str(i)]
                    if custom is not None and custom != '':
                        self.holidays_confdata['custom'][i - 1] = custom
            else:
                self.holidays_confdata['custom'] = []
                for i in range(1, 6):
                    custom = data['common']['data']['holidays_custom' + str(i)]
                    if custom is not None and custom != '':
                        self.holidays_confdata['custom'].append(custom)

            for i in range(1, 6):
                del data['common']['data']['holidays_custom' + str(i)]
        except Exception as e:
            self.logger.critical('update_holidays: Exception {}'.format(e))

        if self.holidays_confdata['custom'] == []:
            # self.holidays_confdata['custom'] = None
            del self.holidays_confdata['custom']

        if self.holidays_confdata['location']['state'] is None:
            del self.holidays_confdata['location']['state']

        self.logger.info("update_holidays: self.holidays_confdata = '{}'".format(self.holidays_confdata))
        shyaml.yaml_save_roundtrip(filename, self.holidays_confdata, create_backup=True)
        return

    # ======================================================================
    #  Handling of http REST requests
    #
    def read(self, id=None):
        """
        Handle GET requests
        """
        self.logger.info('ConfigController.read(): config = {}'.format(id))

        self.core_confdata = shyaml.yaml_load(self._sh.get_config_file(BASE_SH))
        self.read_holidays()

        self.module_confdata = shyaml.yaml_load(self._sh.get_config_file(BASE_MODULE))

        result = {}
        if (not id) or id == 'core':
            result['common'] = {}
            result['common']['data'] = self.core_confdata
            result['common']['meta'] = self.core_conf
            result['http'] = {}
            result['http']['data'] = self.module_confdata.get('http', {})
            result['http']['meta'] = self.http_conf
            result['websocket'] = {}
            result['websocket']['data'] = self.module_confdata.get('websocket', {})
            result['websocket']['meta'] = self.websocket_conf
            if result['websocket']['data'].get('enabled', None) is None:
                result['websocket']['data']['enabled'] = True
            result['admin'] = {}
            result['admin']['data'] = self.module_confdata.get('admin', {})
            result['admin']['meta'] = self.admin_conf
            result['mqtt'] = {}
            result['mqtt']['data'] = self.module_confdata.get('mqtt', {})
            if result['mqtt']['data'].get('enabled', None) is None:
                result['mqtt']['data']['enabled'] = True
            result['mqtt']['meta'] = self.mqtt_conf
            return json.dumps(result)

        if id == 'common':
            result['data'] = self.core_confdata
            result['meta'] = self.core_conf
            return json.dumps(result)

        if id == 'http':
            result['data'] = self.module_confdata.get('http', {})
            result['meta'] = self.http_conf
            return json.dumps(result)

        if id == 'websocket':
            result['data'] = self.module_confdata.get('websocket', {})
            result['meta'] = self.websocket_conf
            return json.dumps(result)

        if id == 'admin':
            result['data'] = self.module_confdata.get('admin', {})
            result['meta'] = self.admin_conf
            return json.dumps(result)

        if id == 'mqtt':
            result['data'] = self.module_confdata.get('mqtt', {})
            if result['data'].get('enabled', None) is None:
                result['data']['enabled'] = True
            result['meta'] = self.mqtt_conf
            return json.dumps(result)

        if id == 'check_config_etc':
            return self.check_config_etc()

        raise cherrypy.NotFound

    read.expose_resource = True
    read.authentication_needed = True
    read.api_doc = [
        ApiDoc(
            summary='Get all config sections (common, http, websocket, admin, mqtt) in one call',
            method='get',
            path='/config/',
            tags=['config'],
        ),
        ApiDoc(
            summary='Get a single config section (not currently called by shngadmin - it always fetches everything via GET /config/)',
            method='get',
            path='/config/{section}',
            tags=['config'],
            params=[
                ApiParam(
                    name='section',
                    location='path',
                    required=True,
                    enum=['common', 'http', 'websocket', 'admin', 'mqtt'],
                )
            ],
        ),
        ApiDoc(
            summary='Dry-run the etc/ config-directory migration check and report conflicts / files to migrate',
            method='get',
            path='/config/check_config_etc/',
            tags=['config'],
        ),
    ]

    @cherrypy.expose
    def update(self, id=None):
        """
        Handle PUT requests
        """
        self.logger.info('ConfigController() update: config {}'.format(id))
        if id == 'enable_config_etc':
            return self.enable_config_etc()

        if id in ['common', 'http', 'admin', 'mqtt', 'core']:
            # get http headers
            cl = cherrypy.request.headers.get('Content-Length', 0)
            if cl == 0:
                raise cherrypy.HTTPError(status=411)
            rawbody = cherrypy.request.body.read(int(cl))
            data = json.loads(rawbody.decode('utf-8'))
            hash_plain_passwords(data.get('http', {}).get('data', {}))
            self.logger.info(f'  - update: sections = {list(data)}')

            # load all files before saving the first one, so an unreadable file prevents a partial update
            self.core_confdata = shyaml.yaml_load_roundtrip(self._sh.get_config_file(BASE_SH), raise_on_error=True)
            self.module_confdata = shyaml.yaml_load_roundtrip(
                self._sh.get_config_file(BASE_MODULE), raise_on_error=True
            )

            # update holidays and remove keys from self.core_confdata
            self.update_holidays(data)

            http_data = data.get('http', {}).get('data', {})
            new_login = self._changed_login(http_data)
            new_service_login = self._changed_service_login(http_data)
            new_secret = None
            if new_login and new_login.hashed_password:
                # stored before the password, so a failure here leaves the old password in place
                new_secret = self.module.create_jwt_secret()

            # update etc/smarthome.yaml with data from admin frontend
            self.update_configdict(self.core_confdata, data, 'common')
            shyaml.yaml_save_roundtrip(self._sh.get_config_file(BASE_SH), self.core_confdata, create_backup=True)
            self.apply_live_params(self.core_confdata)

            # update etc/module.yaml with data from admin frontend
            self.update_configdict(self.module_confdata['http'], data, 'http')
            self.update_configdict(self.module_confdata['admin'], data, 'admin')

            if self.module_confdata.get('websocket', None) is None:
                self.module_confdata['websocket'] = {}
                self.module_confdata['websocket']['module_name'] = 'websocket'
            self.update_configdict(self.module_confdata['websocket'], data, 'websocket')
            self.logger.info('Update: self.websocket_conf = {}'.format(self.websocket_conf))
            if self.module_confdata['websocket'].get('enabled', None) is None:
                self.module_confdata['websocket']['enabled'] = True
            if self.module_confdata['websocket']['enabled']:
                self.module_confdata['websocket'].pop('enabled', None)
            # self.logger.warning("Update: ['websocket'] = {}".format(self.module_confdata['websocket']))
            # self.logger.warning("Update: - enabled = {}".format(self.module_confdata['websocket'].get('enabled', None)))

            if self.module_confdata.get('mqtt', None) is None:
                self.module_confdata['mqtt'] = {}
                self.module_confdata['mqtt']['module_name'] = 'mqtt'
            self.update_configdict(self.module_confdata['mqtt'], data, 'mqtt')
            self.logger.info('Update: self.mqtt_conf = {}'.format(self.mqtt_conf))
            if self.module_confdata['mqtt'].get('enabled', None) is None:
                self.module_confdata['mqtt']['enabled'] = False
            if self.module_confdata['mqtt']['enabled']:
                self.module_confdata['mqtt'].pop('enabled', None)
            self.logger.info(f"Update: ['mqtt'] keys = {list(self.module_confdata['mqtt'])}")
            self.logger.info('Update: - enabled = {}'.format(self.module_confdata['mqtt'].get('enabled', None)))
            shyaml.yaml_save_roundtrip(self._sh.get_config_file(BASE_MODULE), self.module_confdata, create_backup=True)

            if new_login:
                self.module.mod_http.set_login(new_login.user, new_login.hashed_password)
            if new_service_login:
                self.module.mod_http.set_service_login(new_service_login.user, new_service_login.hashed_password)
            if new_secret:
                self.module.activate_jwt_secret(new_secret)

            result = {'result': 'ok'}
            return json.dumps(result)

        result = {'result': 'error'}
        return json.dumps(result)

    update.expose_resource = True
    update.authentication_needed = True
    update.api_doc = [
        ApiDoc(
            summary=(
                'Save config. Despite the path, this writes the common+http+websocket+admin+mqtt '
                'sections together in one call, regardless of which of core/common/http/admin/mqtt '
                'is used - shngadmin always uses `core`.'
            ),
            method='put',
            path='/config/core',
            tags=['config'],
            request_body='application/json',
            description="Full config object, same shape as GET /config/'s response.",
        ),
        ApiDoc(
            summary='(Re-)enable the etc/ config directory after a check_config_etc pass',
            method='put',
            path='/config/enable_config_etc/',
            tags=['config'],
        ),
    ]

    # ======================================================================
    #  config_etc migration check
    #
    def check_config_etc(self):
        """
        Dry-run the config_etc migration and report conflicts / files to migrate.
        Returns JSON with keys: result, already_enabled, safe, conflicts, to_migrate,
        already_done, not_present.
        """
        base = pathlib.Path(self.base_dir)
        etc = pathlib.Path(self.etc_dir)

        core_conf = shyaml.yaml_load(self._sh.get_config_file(BASE_SH))
        already_enabled = bool(core_conf.get('config_etc', False))

        dirnames = ['items', 'logics', 'structs', 'scenes', 'functions']
        conflicts = {}
        to_migrate = {}
        already_done = []
        not_present = []

        for dirname in dirnames:
            old_dir = base / dirname
            new_dir = etc / dirname
            if not old_dir.exists():
                if new_dir.exists():
                    already_done.append(dirname)
                else:
                    not_present.append(dirname)
                continue
            dir_conflicts = []
            dir_to_migrate = []
            for entry in old_dir.glob('*'):
                target = new_dir / entry.name
                if target.exists():
                    dir_conflicts.append(entry.name)
                else:
                    dir_to_migrate.append(entry.name)
            if dir_conflicts:
                conflicts[dirname] = dir_conflicts
            if dir_to_migrate:
                to_migrate[dirname] = dir_to_migrate

        return json.dumps(
            {
                'result': 'ok',
                'already_enabled': already_enabled,
                'safe': len(conflicts) == 0,
                'conflicts': conflicts,
                'to_migrate': to_migrate,
                'already_done': already_done,
                'not_present': not_present,
            }
        )

    # ======================================================================
    #  Enable config_etc in smarthome.yaml
    #
    def enable_config_etc(self):
        """
        Write config_etc: true to etc/smarthome.yaml so migration runs on next restart.
        """
        try:
            conf_file = self._sh.get_config_file(BASE_SH)
            conf = shyaml.yaml_load_roundtrip(conf_file, raise_on_error=True)
            if conf is None:
                conf = {}
            conf['config_etc'] = True
            shyaml.yaml_save_roundtrip(conf_file, conf, create_backup=True)
            self.logger.info('enable_config_etc: config_etc set to True in smarthome.yaml')
            return json.dumps({'result': 'ok'})
        except Exception as e:
            self.logger.error(f'enable_config_etc: {e}')
            return json.dumps({'result': 'error', 'description': str(e)})

    def REST_instantiate(self, param):
        """
        instantiate a REST resource based on the id

        this method MUST be overridden in your class. it will be passed
        the id (from the url fragment) and should return a model object
        corresponding to the resource.

        if the object doesn't exist, it should return None rather than throwing
        an error. if this method returns None and it is a PUT request,
        REST_create() will be called so you can actually create the resource.
        """
        return param
