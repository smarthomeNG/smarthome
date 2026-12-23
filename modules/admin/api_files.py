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


import base64
import os
import datetime
import logging
import json
import cherrypy

import lib.backup
from lib.item import Items
from .rest import ApiDoc, ApiParam, RESTResource, contained_path

import bin.shngversion
from lib.item_conversion import convert_yaml as convert_yaml
from lib.item_conversion import parse_for_convert as parse_for_convert
from lib.shtime import Shtime
from lib.constants import (
    DIR_ETC,
    DIR_ITEMS,
    DIR_STRUCTS,
    DIR_UF,
    DIR_SCENES,
    DIR_LOGICS,
    DIR_TPL,
    DIR_MODULES,
    BASE_LOG,
    BASE_STRUCT,
)


# ======================================================================
#  Controller for REST API /api/files
#
class FilesController(RESTResource):
    """
    Controller for REST API /api/files
    """

    def __init__(self, module):
        self._sh = module._sh
        self.module = module
        self.base_dir = self._sh.get_basedir()
        self.logger = logging.getLogger(
            __name__.split('.')[0] + '.' + __name__.split('.')[1] + '.' + __name__.split('.')[2][4:]
        )

        self.etc_dir = self._sh.get_config_dir(DIR_ETC)
        self.structs_dir = self._sh.get_structsdir()
        self.items_dir = self._sh.get_config_dir(DIR_ITEMS)
        self.functions_dir = self._sh.get_config_dir(DIR_UF)
        self.scenes_dir = self._sh.get_config_dir(DIR_SCENES)
        self.logics_dir = self._sh.get_config_dir(DIR_LOGICS)
        self.template_dir = self._sh.get_config_dir(DIR_TPL)
        self.extern_conf_dir = self._sh.get_confdir()
        self.modules_dir = self._sh.get_config_dir(DIR_MODULES)

    def get_body(self, text=False, binary=False):
        """
        Get content body of received request header (for file uploads)

        :return:
        """
        cl = cherrypy.request.headers.get('Content-Length', 0)
        if cl == 0:
            # cherrypy.reponse.headers["Status"] = "400"
            # return 'Bad request'
            raise cherrypy.HTTPError(status=411)
        rawbody = cherrypy.request.body.read(int(cl))
        self.logger.debug(f'{self.__class__.__name__}.get_body(): {len(rawbody)} bytes')
        try:
            if binary:
                wrk = rawbody.decode('ascii').split(',')
                datatype = wrk[0].split(';')
                if datatype[1] == 'base64':
                    params = base64.b64decode(wrk[1])
                else:
                    self.logger.error('ServicesController(): get_body(): cannot decode: datatype = {}'.format(datatype))
                    params = wrk[1]
            else:
                if text:
                    params = rawbody.decode('utf-8')
                else:
                    params = json.loads(rawbody.decode('utf-8'))
        except Exception as e:
            self.logger.warning('ServicesController(): get_body(): Exception {}'.format(e))
            return None
        return params

    # def strip_empty_lines(self, txt):
    #     """
    #     Remove \r from text and remove exessive empty lines from end
    #     """
    #     txt = txt.replace('\r', '').rstrip()
    #     while txt.endswith('\n'):
    #         txt = txt[:-1].rstrip()
    #     txt += '\n\n'
    #     #        self.logger.warning("strip_empty_lines: txt = {}".format(txt))
    #     return txt

    # ======================================================================
    #  /api/files/logging
    #
    def get_logging_config(self):

        self.logger.info('FilesController.get_logging_config()')
        filename = self._sh.get_config_file(BASE_LOG)
        return cherrypy.lib.static.serve_file(filename, 'application/x-download', 'attachment', 'logging.yaml')

    def save_logging_config(self):
        """
        Save logging configuration and apply it immediately.

        Backs up the current config to logging.yaml.bak before writing.
        If the new config is invalid, the backup is automatically restored.
        While the built-in debug logging (``smarthome.py -d``) is active, the file is only
        written: it is neither applied nor validated.

        :return: status dict
        """
        params = self.get_body(text=True)
        if params is None:
            self.logger.warning('FilesController.save_logging_config(): Bad request')
            raise cherrypy.HTTPError(status=411)
        self.logger.debug('FilesController.save_logging_config(): {} characters'.format(len(params)))

        filename = self._sh.get_config_file(BASE_LOG)
        bak_filename = filename + '.bak'

        # Read current config before overwriting so we can restore it on failure
        old_content = None
        try:
            with open(filename, 'r', encoding='UTF-8') as f:
                old_content = f.read()
            with open(bak_filename, 'w', encoding='UTF-8') as f:
                f.write(old_content)
            self.logger.info('FilesController.save_logging_config(): backup written to {}'.format(bak_filename))
        except Exception as e:
            self.logger.warning('FilesController.save_logging_config(): could not create backup: {}'.format(e))

        # Write new config
        with open(filename, 'w', encoding='UTF-8') as f:
            f.write(params)

        if not self._sh.logs.uses_logging_yaml:
            # logging.yaml is ignored while the built-in debug logging (-d) is active
            return json.dumps({'result': 'ok', 'config_reloaded': False, 'debug_mode': True})

        # Apply new config at runtime
        reload_ok = self._sh.logs.reload_logging_config()

        if reload_ok:
            result = {'result': 'ok', 'config_reloaded': True}
        else:
            # New config is invalid — restore previous config automatically
            if old_content is not None:
                try:
                    with open(filename, 'w', encoding='UTF-8') as f:
                        f.write(old_content)
                    self._sh.logs.reload_logging_config()
                    self.logger.warning(
                        'FilesController.save_logging_config(): invalid config rejected, previous config restored from backup'
                    )
                    result = {
                        'result': 'error',
                        'description': 'Invalid logging configuration — previous config has been restored. The backup is saved as logging.yaml.bak.',
                        'config_restored': True,
                    }
                except Exception as e:
                    self.logger.error('FilesController.save_logging_config(): failed to restore backup: {}'.format(e))
                    result = {
                        'result': 'error',
                        'description': 'Invalid logging configuration and backup restore failed: {}'.format(e),
                        'config_restored': False,
                    }
            else:
                result = {
                    'result': 'error',
                    'description': 'Invalid logging configuration — no backup was available to restore.',
                    'config_restored': False,
                }

        return json.dumps(result)

    # ======================================================================
    #  /api/files/structs
    #
    def get_structs_filelist(self):
        """Return sorted list of .yaml files in the structs directory, plus the
        relative display path so the frontend can show the correct location
        regardless of whether --config-etc is active."""
        filelist = sorted(fn for fn in os.listdir(self.structs_dir) if fn.endswith('.yaml') and not fn.startswith('._'))
        rel_dir = './' + os.path.relpath(self.structs_dir, self.base_dir)
        self.logger.info('FilesController.get_structs_filelist(): dir={} files={}'.format(rel_dir, filelist))
        return json.dumps({'dir': rel_dir, 'files': filelist})

    def get_struct_config(self, fn):
        """Serve a single struct file by base-name (without extension).

        If the file does not yet exist, return empty content without creating
        the file. Creating an empty file on GET would block the startup migration
        of etc/struct.yaml → structs/global_structs.yaml with a spurious warning.
        """
        self.logger.info('FilesController.get_struct_config({})'.format(fn))
        filepath = contained_path(self.structs_dir, fn + '.yaml')
        if not os.path.isfile(filepath):
            cherrypy.response.headers['Content-Type'] = 'text/plain; charset=utf-8'
            cherrypy.response.headers['Content-Disposition'] = f'attachment; filename="{fn}.yaml"'
            return b''
        return cherrypy.lib.static.serve_file(filepath, 'application/x-download', 'attachment', fn + '.yaml')

    def save_struct_config(self, filename):
        """
        Save a struct configuration file.

        :return: status dict
        """
        params = self.get_body(text=True)
        if params is None:
            self.logger.warning('FilesController.save_struct_config(): Bad request')
            raise cherrypy.HTTPError(status=411)
        self.logger.debug('FilesController.save_struct_config({}): {} characters'.format(filename, len(params)))

        filepath = contained_path(self.structs_dir, filename + '.yaml')
        with open(filepath, 'w', encoding='UTF-8') as f:
            f.write(params)

        return json.dumps({'result': 'ok'})

    def create_struct_config(self, filename):
        """
        Create a new struct configuration file.
        Returns HTTP 409 Conflict if a file with that name already exists.
        """
        params = self.get_body(text=True)
        if params is None:
            self.logger.warning('FilesController.create_struct_config(): Bad request')
            raise cherrypy.HTTPError(status=411)

        filepath = contained_path(self.structs_dir, filename + '.yaml')
        if os.path.exists(filepath):
            self.logger.warning('FilesController.create_struct_config(): file already exists: {}'.format(filepath))
            raise cherrypy.HTTPError(status=409, message='File already exists')

        with open(filepath, 'w', encoding='UTF-8') as f:
            f.write(params)
        self.logger.info("FilesController.create_struct_config(): created '{}'".format(filepath))
        return json.dumps({'result': 'ok'})

    def delete_struct_config(self, filename):
        """
        Delete a struct configuration file.

        :return: status dict
        """
        self.logger.debug("FilesController.delete_struct_config(): '{}'".format(filename))
        filepath = contained_path(self.structs_dir, filename + '.yaml')
        os.remove(filepath)
        return json.dumps({'result': 'ok'})

    # ======================================================================
    #  /api/files/items
    #
    def get_items_filelist(self):

        list = os.listdir(self.items_dir)
        filelist = []
        for filename in list:
            if filename.startswith('._'):
                continue
            if filename.endswith('.yaml'):
                filelist.append(filename)
            if filename.endswith('.conf'):
                filelist.append(filename)

        self.logger.info('filelist = {}'.format(filelist))
        self.logger.info('filelist.sort() = {}'.format(filelist.sort()))
        return json.dumps(sorted(filelist))

    def get_items_config(self, fn):

        self.logger.info('FilesController.get_items_config({})'.format(fn))
        filename = contained_path(self.items_dir, fn + '.yaml')
        return cherrypy.lib.static.serve_file(filename, 'application/x-download', 'attachment', fn + '.yaml')

    def save_items_config(self, filename):
        """
        Save items configuration

        :return: status dict
        """
        params = None
        params = self.get_body(text=True)
        if params is None:
            self.logger.warning('FilesController(): save_items_config(): Bad, request')
            raise cherrypy.HTTPError(status=411)
        self.logger.debug('FilesController.save_items_config(): {} characters'.format(len(params)))

        filename = contained_path(self.items_dir, filename + '.yaml')
        with open(filename, 'w', encoding='UTF-8') as f:
            f.write(params)

        result = {'result': 'ok'}
        return json.dumps(result)

    def delete_items_config(self, filename):
        """
        Delete an items configuration file

        :return: status dict
        """
        self.logger.debug("FilesController(): delete_items_config(): '{}'".format(filename))

        filename = contained_path(self.items_dir, filename + '.yaml')
        os.remove(filename)

        result = {'result': 'ok'}
        return json.dumps(result)

    # ======================================================================
    #  /api/files/scenes
    #
    def get_scenes_filelist(self):

        list = os.listdir(self.scenes_dir)
        filelist = []
        for filename in list:
            if filename.startswith('._'):
                continue
            if filename.endswith('.yaml'):
                filelist.append(filename)
            if filename.endswith('.conf'):
                filelist.append(filename)

        self.logger.info('filelist = {}'.format(filelist))
        self.logger.info('filelist.sort() = {}'.format(filelist.sort()))
        return json.dumps(sorted(filelist))

    def get_scenes_config(self, fn):

        self.logger.info('FilesController.get_scenes_config({})'.format(fn))
        filename = contained_path(self.scenes_dir, fn + '.yaml')
        return cherrypy.lib.static.serve_file(filename, 'application/x-download', 'attachment', fn + '.yaml')

    def save_scenes_config(self, filename):
        """
        Save scene configuration

        :return: status dict
        """
        params = None
        params = self.get_body(text=True)
        if params is None:
            self.logger.warning('FilesController.save_scenes_config(): Bad, request')
            raise cherrypy.HTTPError(status=411)
        self.logger.debug('FilesController.save_scenes_config(): {} characters'.format(len(params)))

        filename = contained_path(self.scenes_dir, filename + '.yaml')
        with open(filename, 'w', encoding='UTF-8') as f:
            f.write(params)

        result = {'result': 'ok'}
        return json.dumps(result)

    def delete_scenes_config(self, filename):
        """
        Delete a scene configuration file

        :return: status dict
        """
        self.logger.debug("FilesController.delete_scenes_config(): '{}'".format(filename))

        filename = contained_path(self.scenes_dir, filename + '.yaml')
        os.remove(filename)

        result = {'result': 'ok'}
        return json.dumps(result)

    # ======================================================================
    #  /api/files/functions
    #
    def get_functions_filelist(self):

        list = os.listdir(self.functions_dir)
        filelist = []
        for filename in list:
            if filename.startswith('._'):
                continue
            if filename.endswith('.py'):
                filelist.append(filename)

        self.logger.info('filelist = {}'.format(filelist))
        self.logger.info('filelist.sort() = {}'.format(filelist.sort()))
        return json.dumps(sorted(filelist))

    def get_functions_config(self, fn):

        self.logger.info('FilesController.get_functions_config({})'.format(fn))
        if fn.endswith('.tpl'):
            filename = contained_path(self.template_dir, fn)
        else:
            filename = contained_path(self.functions_dir, fn + '.py')
        return cherrypy.lib.static.serve_file(filename, 'application/x-download', 'attachment', fn + '.py')

    def save_functions_config(self, filename):
        """
        Save function library

        :return: status dict
        """
        params = None
        params = self.get_body(text=True)
        if params is None:
            self.logger.warning('FilesController.save_functions_config(): Bad, request')
            raise cherrypy.HTTPError(status=411)
        self.logger.debug('FilesController.save_functions_config(): {} characters'.format(len(params)))

        filename = contained_path(self.functions_dir, filename + '.py')
        with open(filename, 'w', encoding='UTF-8') as f:
            f.write(params)

        result = {'result': 'ok'}
        return json.dumps(result)

    def delete_functions_config(self, filename):
        """
        Delete a scene configuration file

        :return: status dict
        """
        self.logger.debug("FilesController.delete_functions_config(): '{}'".format(filename))

        filename = contained_path(self.functions_dir, filename + '.py')
        os.remove(filename)

        result = {'result': 'ok'}
        return json.dumps(result)

    # ======================================================================
    #  Create (POST) methods - refuse to overwrite existing files
    #
    def create_items_config(self, filename):
        """
        Create a new items configuration file.
        Returns HTTP 409 Conflict if a file with that name already exists.
        """
        params = self.get_body(text=True)
        if params is None:
            self.logger.warning('FilesController.create_items_config(): Bad request')
            raise cherrypy.HTTPError(status=411)

        filepath = contained_path(self.items_dir, filename + '.yaml')
        if os.path.exists(filepath):
            self.logger.warning('FilesController.create_items_config(): file already exists: {}'.format(filepath))
            raise cherrypy.HTTPError(status=409, message='File already exists')

        with open(filepath, 'w', encoding='UTF-8') as f:
            f.write(params)
        self.logger.info("FilesController.create_items_config(): created '{}'".format(filepath))
        return json.dumps({'result': 'ok'})

    def create_scenes_config(self, filename):
        """
        Create a new scene configuration file.
        Returns HTTP 409 Conflict if a file with that name already exists.
        """
        params = self.get_body(text=True)
        if params is None:
            self.logger.warning('FilesController.create_scenes_config(): Bad request')
            raise cherrypy.HTTPError(status=411)

        filepath = contained_path(self.scenes_dir, filename + '.yaml')
        if os.path.exists(filepath):
            self.logger.warning('FilesController.create_scenes_config(): file already exists: {}'.format(filepath))
            raise cherrypy.HTTPError(status=409, message='File already exists')

        with open(filepath, 'w', encoding='UTF-8') as f:
            f.write(params)
        self.logger.info("FilesController.create_scenes_config(): created '{}'".format(filepath))
        return json.dumps({'result': 'ok'})

    def create_functions_config(self, filename):
        """
        Create a new function library file.
        Returns HTTP 409 Conflict if a file with that name already exists.
        """
        params = self.get_body(text=True)
        if params is None:
            self.logger.warning('FilesController.create_functions_config(): Bad request')
            raise cherrypy.HTTPError(status=411)

        filepath = contained_path(self.functions_dir, filename + '.py')
        if os.path.exists(filepath):
            self.logger.warning('FilesController.create_functions_config(): file already exists: {}'.format(filepath))
            raise cherrypy.HTTPError(status=409, message='File already exists')

        with open(filepath, 'w', encoding='UTF-8') as f:
            f.write(params)
        self.logger.info("FilesController.create_functions_config(): created '{}'".format(filepath))
        return json.dumps({'result': 'ok'})

    # ======================================================================
    #  /api/files/logics
    #
    def get_logics_filelist(self):

        list = os.listdir(self.logics_dir)
        filelist = []
        for filename in list:
            if filename.startswith('._'):
                continue
            if filename.endswith('.py'):
                filelist.append(filename)

        self.logger.info('filelist = {}'.format(filelist))
        self.logger.info('filelist.sort() = {}'.format(filelist.sort()))
        return json.dumps(sorted(filelist))

    def get_logics_config(self, fn):

        self.logger.info('FilesController.get_logics_config({})'.format(fn))
        filename = contained_path(self.logics_dir, fn)
        return cherrypy.lib.static.serve_file(filename, 'application/x-download', 'attachment', fn)

    def save_logics_config(self, filename):
        """
        Save items configuration

        :return: status dict
        """
        params = None
        params = self.get_body(text=True)
        if params is None:
            self.logger.warning('FilesController.save_logics_config(): Bad, request')
            raise cherrypy.HTTPError(status=411)
        self.logger.debug('FilesController.save_logics_config(): {} characters'.format(len(params)))

        filename = contained_path(self.logics_dir, filename)
        with open(filename, 'w', encoding='UTF-8') as f:
            f.write(params)

        result = {'result': 'ok'}
        return json.dumps(result)

    # ======================================================================
    #  /api/files/...
    #
    def cachecheck(self):
        """
        returns a list of items as json structure
        """
        unused_cache_files = []

        if self._sh.shng_status['code'] == 20:
            # {'code': 20, 'text': 'Running'}
            cache_path = os.path.join(self._sh.get_vardir(), 'cache')
            onlyfiles = [f for f in os.listdir(cache_path) if os.path.isfile(os.path.join(cache_path, f))]

            for file in onlyfiles:
                if not file.find('.') == 0:  # filter .gitignore etc.
                    self.items = Items.get_instance()
                    item = self.items.return_item(file)
                    no_cache_file = False
                    if item is None:
                        self.logger.debug('cachecheck: no item {}'.format(file))
                        no_cache_file = True
                    elif not item._cache:
                        self.logger.debug('cachecheck: item {}, no _cache'.format(file))
                        no_cache_file = True

                    if no_cache_file:
                        file_data = {}
                        file_data['last_modified'] = datetime.datetime.fromtimestamp(
                            int(os.path.getmtime(os.path.join(cache_path, file)))
                        ).strftime('%Y-%m-%d %H:%M:%S')
                        file_data['created'] = datetime.datetime.fromtimestamp(
                            int(os.path.getctime(os.path.join(cache_path, file)))
                        ).strftime('%Y-%m-%d %H:%M:%S')
                        file_data['filename'] = file
                        file_data['filename'] = file
                        unused_cache_files.append(file_data)

        return json.dumps(unused_cache_files)

    # --------------------------------------------------------------------------------------

    def get_config_backup(self):

        filename = lib.backup.create_backup(self.extern_conf_dir, self.base_dir)
        # self.logger.warning("FilesController.get_config_backup(): filename = '{}'".format(filename))

        read_data = None
        with open(filename, 'rb') as f:
            read_data = f.read()

        return read_data

    def get_config_backup2(self):

        filename = lib.backup.create_backup(self.extern_conf_dir, self.base_dir)
        # self.logger.warning("FilesController.get_config_backup2(): filename = '{}'".format(filename))
        cherrypy.lib.static.serve_file(filename, 'application/zip', 'attachment', 'shng_config_backup.zip')
        return json.dumps({'result': 'ok'})

    def restore_config(self, filename):
        """
        Restore the configuration from an uploaded backup and restart SmartHomeNG.

        Runs only while SmartHomeNG is running (status 20); the previous status is set again if the
        upload or restore fails.

        :param filename: name of the uploaded zip file, stored below var/restore
        :return: JSON with 'result'
        """
        self.logger.info("FilesController.restore_config(filename='{}')".format(filename))

        old_shng_status = self._sh.shng_status
        if old_shng_status['code'] != 20:
            return

        self._sh.shng_status = {'code': 101, 'text': 'Restore: Uploading'}
        try:
            result = self._upload_and_restore(filename)
        finally:
            if self._sh.shng_status['code'] != 103:
                self._sh.shng_status = old_shng_status
        if result['result'] == 'ok':
            self._sh.restart('Restore Config')
        return json.dumps(result)

    def _upload_and_restore(self, filename):
        """
        Store the uploaded backup in var/restore and restore the configuration from it.

        Sets the status to 'Restore: Restoring' and, on success, 'Restart clicked'.

        :param filename: name of the uploaded zip file
        :return: dict with 'result' 'ok', 'error' or an error text
        """
        restore_dir = os.path.join(self._sh.get_vardir(), 'restore')
        if not os.path.isdir(restore_dir):
            try:
                os.makedirs(restore_dir)
            except OSError as e:
                self.logger.error('Cannot create directory - No restore was created - Error {}'.format(e))
                return {'result': 'Cannot create directory - No restore was created - Error {}'.format(e)}
            self.logger.info("FilesController.restore_config(): Directory '{}' created".format(restore_dir))
        fn = contained_path(restore_dir, filename)

        params = self.get_body(binary=True)
        if params is None:
            self.logger.warning('FilesController.restore_config(): Bad, request')
            raise cherrypy.HTTPError(status=411)

        with open(fn, 'w+b') as f:
            f.write(params)
        self.logger.info("FilesController.restore_config(): Configuration '{}' uploaded".format(filename))

        self._sh.shng_status = {'code': 102, 'text': 'Restore: Restoring'}
        if lib.backup.restore_backup(self.extern_conf_dir, self.base_dir) is None:
            return {'result': 'error'}
        self.logger.info("FilesController.restore_config(): Configuration '{}' restored".format(filename))
        self._sh.shng_status = {'code': 103, 'text': 'Restart clicked'}
        return {'result': 'ok'}

    # ======================================================================
    #  GET /api/services/
    #
    def read(self, id='', filename=''):
        """
        Handle GET requests for server API
        """
        self.logger.info("FilesController.read(id='{}', filename='{}')".format(id, filename))

        if id == 'logging':
            cherrypy.response.headers['Cache-Control'] = 'no-cache, max-age=0, must-revalidate, no-store'
            return self.get_logging_config()
        elif id == 'structs' and filename == '':
            return self.get_structs_filelist()
        elif id == 'structs':
            cherrypy.response.headers['Cache-Control'] = 'no-cache, max-age=0, must-revalidate, no-store'
            return self.get_struct_config(filename)

        elif id == 'items' and filename == '':
            return self.get_items_filelist()
        elif id == 'items':
            cherrypy.response.headers['Cache-Control'] = 'no-cache, max-age=0, must-revalidate, no-store'
            return self.get_items_config(filename)

        elif id == 'scenes' and filename == '':
            return self.get_scenes_filelist()
        elif id == 'scenes':
            cherrypy.response.headers['Cache-Control'] = 'no-cache, max-age=0, must-revalidate, no-store'
            return self.get_scenes_config(filename)

        elif id == 'functions' and filename == '':
            return self.get_functions_filelist()
        elif id == 'functions':
            cherrypy.response.headers['Cache-Control'] = 'no-cache, max-age=0, must-revalidate, no-store'
            return self.get_functions_config(filename)

        elif id == 'logics' and filename == '':
            return self.get_logics_filelist()
        elif id == 'logics':
            cherrypy.response.headers['Cache-Control'] = 'no-cache, max-age=0, must-revalidate, no-store'
            return self.get_logics_config(filename)

        elif id == 'backup':
            return self.get_config_backup()
        return None

    read.expose_resource = True
    read.authentication_needed = True
    read.api_doc = [
        ApiDoc(
            summary="File list, or one file's raw text",
            method='get',
            path='/files/{filetype}',
            tags=['files'],
            params=[
                ApiParam(
                    name='filetype',
                    location='path',
                    required=True,
                    enum=['structs', 'items', 'scenes', 'functions', 'logics', 'logging'],
                    description=(
                        'For structs/items/scenes/functions/logics: without filename, '
                        "returns that type's file list; with filename, returns that file's "
                        'raw text. `logging` (etc/logging.yaml) ignores filename.'
                    ),
                ),
                ApiParam(name='filename'),
            ],
        ),
        ApiDoc(
            summary='Download a config backup (zip of the whole etc/ dir)',
            method='get',
            path='/files/backup/',
            tags=['files'],
        ),
    ]

    def update(self, id='', filename=''):
        """
        Handle PUT requests for server API
        """
        self.logger.info("FilesController.update(id='{}', filename='{}')".format(id, filename))

        if id == 'logging':
            return self.save_logging_config()
        elif id == 'structs' and filename != '':
            return self.save_struct_config(filename)
        elif id == 'items' and filename != '':
            return self.save_items_config(filename)
        elif id == 'scenes' and filename != '':
            return self.save_scenes_config(filename)
        elif id == 'functions' and filename != '':
            return self.save_functions_config(filename)
        elif id == 'logics' and filename != '':
            return self.save_logics_config(filename)
        elif id == 'restore' and filename != '':
            return self.restore_config(filename)

        return None

    update.expose_resource = True
    update.authentication_needed = True
    update.api_doc = [
        ApiDoc(
            summary=(
                'Save/overwrite a file. For filetype=logging specifically, the response '
                'includes config_reloaded/config_restored flags - bad YAML is auto-rolled '
                'back server-side.'
            ),
            method='put',
            path='/files/{filetype}',
            tags=['files'],
            params=[
                ApiParam(
                    name='filetype',
                    location='path',
                    required=True,
                    enum=['structs', 'items', 'scenes', 'functions', 'logics', 'logging'],
                ),
                ApiParam(name='filename'),
            ],
            request_body='text/plain',
        ),
        ApiDoc(
            summary='Restore etc/ from a previously downloaded backup file',
            method='put',
            path='/files/restore',
            tags=['files'],
            params=[ApiParam(name='filename', required=True)],
            description='Not currently wired up in shngadmin - GET /files/backup/ (download) is used, but no frontend caller for restore was found.',
        ),
    ]

    def add(self, id='', filename=''):
        """
        Handle POST requests for server API (create new files, refuse to overwrite)
        """
        self.logger.info("FilesController.add(id='{}', filename='{}')".format(id, filename))

        if id == 'structs' and filename != '':
            return self.create_struct_config(filename)
        elif id == 'items' and filename != '':
            return self.create_items_config(filename)
        elif id == 'scenes' and filename != '':
            return self.create_scenes_config(filename)
        elif id == 'functions' and filename != '':
            return self.create_functions_config(filename)

        return None

    add.expose_resource = True
    add.authentication_needed = True
    add.api_doc = [
        ApiDoc(
            summary='Create a new file. Unlike PUT, returns 409 Conflict if filename already exists.',
            method='post',
            path='/files/{filetype}',
            tags=['files'],
            params=[
                ApiParam(
                    name='filetype', location='path', required=True, enum=['structs', 'items', 'scenes', 'functions']
                ),
                ApiParam(name='filename', required=True),
            ],
            request_body='text/plain',
        )
    ]

    def delete(self, id='', filename=''):
        """
        Handle DELETE requests for server API
        """
        self.logger.info("FilesController.delete(id='{}', filename='{}')".format(id, filename))

        if id == 'structs' and filename != '':
            return self.delete_struct_config(filename)
        if id == 'items' and filename != '':
            return self.delete_items_config(filename)
        if id == 'scenes' and filename != '':
            return self.delete_scenes_config(filename)
        if id == 'functions' and filename != '':
            return self.delete_functions_config(filename)

        return None

    delete.expose_resource = True
    delete.authentication_needed = True
    delete.api_doc = [
        ApiDoc(
            summary='Delete a file',
            method='delete',
            path='/files/{filetype}',
            tags=['files'],
            params=[
                ApiParam(
                    name='filetype', location='path', required=True, enum=['structs', 'items', 'scenes', 'functions']
                ),
                ApiParam(name='filename', required=True),
            ],
        )
    ]
