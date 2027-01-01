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
import shutil
import logging
import json
import cherrypy

import lib.shyaml as shyaml
import lib.config
from lib.module import Modules
from lib.plugin import Plugins
from lib.metadata import Metadata
from lib.model.smartplugin import SmartPlugin
from lib.constants import KEY_INSTANCE, YAML_FILE, DIR_PLUGINS

from .pluginstate import ReloadReason, is_paused, reload_reasons
from .rest import ApiDoc, ApiParam, RESTResource


BACKUP_FILENAME = 'plugin_before_admin_config.yaml'


def ensure_plugin_yaml_backup(config_filename: str, logger) -> None:
    """
    Copy ``etc/plugin.yaml`` to ``etc/plugin_before_admin_config.yaml`` once, before the admin API first touches it

    :param config_filename: path of the plugin configuration file
    :param logger: logger for the notice about the created copy
    """
    backup = os.path.join(os.path.dirname(config_filename), BACKUP_FILENAME)
    if not os.path.isfile(backup):
        shutil.copy2(config_filename, backup)
        logger.warning('Created a backup copy of plugin.yaml ({})'.format(backup))


def section_to_save(config: dict) -> dict:
    """
    *config* without the runtime annotations GET /api/plugins/config adds to a
    section (``_loaded``, ``_meta``, ... - every key starting with '_'), so a
    client sending a fetched section back unchanged doesn't persist them.
    """
    return {key: value for key, value in config.items() if not str(key).startswith('_')}


class PluginController(RESTResource):
    def __init__(self, module):
        self._sh = module._sh
        self.module = module
        self.base_dir = self._sh.get_basedir()
        self.plugins_dir = self._sh.get_config_dir(DIR_PLUGINS)
        self.logger = logging.getLogger(
            __name__.split('.')[0] + '.' + __name__.split('.')[1] + '.' + __name__.split('.')[2][4:]
        )
        self.logger.info('PluginController(): __init__')
        self.plugins = Plugins.get_instance()

        self.plugin_data = {}
        return

    def get_body(self):
        """
        Get content body of received request header

        :return:
        """
        cl = cherrypy.request.headers.get('Content-Length', 0)
        if cl == 0:
            # cherrypy.reponse.headers["Status"] = "400"
            # return 'Bad request'
            raise cherrypy.HTTPError(status=411)
        rawbody = cherrypy.request.body.read(int(cl))
        self.logger.debug(f'PluginController.get_body(): {len(rawbody)} bytes')
        try:
            params = json.loads(rawbody.decode('utf-8'))
        except Exception as e:
            self.logger.warning('PluginController(): ___(): Exception {}'.format(e))
            return None
        return params

    def get_config_filename(self):

        if self.plugins is None:
            self.plugins = Plugins.get_instance()

        return self.plugins._get_plugin_conf_filename()

    # ======================================================================
    #  GET /api/plugin
    #
    def read(self, id=None):
        """
        return an object with type info about all installed plugins
        """
        self.logger.info("PluginController(): index('{}')".format(id))

        config_filename = self.get_config_filename()

        info = {}
        ensure_plugin_yaml_backup(config_filename, self.logger)

        # get path to plugin configuration file, without extension
        _conf = lib.config.parse_basename(os.path.splitext(config_filename)[0], configtype='plugin')

        plg_found = False
        if id is not None:
            for confplg in _conf:
                if (confplg == id) or (id is None):
                    self.logger.info(f"PluginController(): index('{id}') - confplg {confplg}")
                    info['config'] = _conf[confplg]
                    plg_found = True

            if plg_found:
                return json.dumps(info)

        raise cherrypy.NotFound

    read.expose_resource = True
    read.api_doc = [
        ApiDoc(
            summary='Single plugin config section',
            method='get',
            path='/plugin/{pluginSection}',
            tags=['plugin'],
            params=[ApiParam(name='pluginSection', location='path', required=True)],
            description='Not currently called by shngadmin - it fetches all plugin configs at once via GET /plugins/config/.',
        )
    ]
    read.authentication_needed = True

    def _find_legacy_instance_collision(self, new_id, plugin_conf):
        """
        Legacy-instance-mode only: a section's explicit 'instance' value is
        an arbitrary string, independent of any section name, so a new
        section named e.g. 'bar' can silently collide with an existing
        section's `instance: bar` even though no section is literally named
        'bar' yet (the plain "section already exists" check above doesn't
        catch this). Both would then resolve to the same runtime instance
        name and, in turn, claim the same @bar-suffixed items.

        Not needed for non-legacy instance naming: there, a resolved
        instance name is always '' or a section's own name, which the
        section-existence check already guards against.

        Encapsulated on purpose - remove this method and its one call site
        in add() when legacy_instances support is eventually dropped.

        :return: the colliding section's id, or None
        """
        if not self._sh._legacy_instances:
            return None
        new_id_lower = new_id.lower()
        for existing_id, existing_sect in plugin_conf.items():
            if not isinstance(existing_sect, dict):
                continue
            existing_instance = existing_sect.get(KEY_INSTANCE)
            if isinstance(existing_instance, str) and existing_instance.strip().lower() == new_id_lower:
                return existing_id
        return None

    def add(self, id=None):
        self.logger.info("PluginController(): add('{}')".format(id))

        params = self.get_body()
        if params is None:
            self.logger.warning("PluginController(): add(): section '{}': Bad, add request".format(id))
            raise cherrypy.HTTPError(status=411)
        self.logger.info(f"PluginController.add(): section '{id}', parameters {list(params.get('config', {}))}")

        config_filename = self.get_config_filename()

        ensure_plugin_yaml_backup(config_filename, self.logger)
        response = {}
        plugin_conf = shyaml.yaml_load_roundtrip(config_filename, raise_on_error=True)
        sect = plugin_conf.get(id)
        colliding_section = None if sect is not None else self._find_legacy_instance_collision(id, plugin_conf)
        if sect is not None:
            response = {'result': 'error', 'description': "Configuration section '{}' already exists".format(id)}
        elif colliding_section is not None:
            response = {
                'result': 'error',
                'description': "Configuration name '{}' collides with the instance name already used by section '{}'".format(
                    id, colliding_section
                ),
            }
        else:
            config = section_to_save(params.get('config', {}))
            # If another section already configures the same plugin_name, this
            # is a multi-instance setup - set instance to the new section name.
            # id is already guaranteed unique (checked above), so this can't
            # collide with any sibling's instance name, whether that sibling
            # has an explicit instance set or not.
            new_plugin_name = config.get('plugin_name')
            if new_plugin_name is not None and any(
                isinstance(existing, dict) and existing.get('plugin_name') == new_plugin_name
                for existing in plugin_conf.values()
            ):
                config[KEY_INSTANCE] = id
            plugin_conf[id] = config
            shyaml.yaml_save_roundtrip(config_filename, plugin_conf, False)
            response = {'result': 'ok'}

        self.logger.info('PluginController(): add(): response = {}'.format(response))
        return json.dumps(response)

    add.expose_resource = True
    add.authentication_needed = True
    add.api_doc = [
        ApiDoc(
            summary='Add a new plugin config section',
            method='post',
            path='/plugin/{pluginSection}',
            tags=['plugin'],
            params=[ApiParam(name='pluginSection', location='path', required=True)],
            request_body='application/json',
            description='Full plugin config object.',
            response_example='{"result": "ok"}',
        )
    ]

    def _loader(self) -> Plugins:
        """
        Return the plugin loader, which may not have existed yet when this controller was created

        :return: the plugin loader
        """
        if self.plugins is None:
            self.plugins = Plugins.get_instance()
        assert self.plugins is not None
        return self.plugins

    def handle_plugin_action(self, id: str, action: str) -> dict:
        """
        Start, stop or restart the loaded plugin of section ``id``

        Starting and restarting use the plugin's current code and settings: if they changed since it was loaded, it is
        loaded again. Changed code is reloaded for all instances of the plugin, which restarts the running ones.

        :param id: section name in etc/plugin.yaml
        :param action: 'start', 'stop' or 'restart'
        :return: response of the request
        """
        plugins = self._loader()
        plugin = plugins.return_plugin(id)
        if plugin is None:
            return {'result': 'error', 'description': "No running plugin instance found for '{}'".format(id)}

        self.logger.info(f"PluginController.handle_plugin_action(): {action} plugin '{id}'")
        if action == 'stop':
            plugin.stop()
            return {'result': 'ok'}

        failed = plugins.get_failure(id) is not None
        if action == 'start' and plugin.alive and not failed and not is_paused(plugin):
            return {'result': 'ok'}
        response = self._renew_plugin(id, always=action == 'restart' or (plugin.alive and failed))
        if response['result'] != 'ok':
            return response
        return self._run_plugin(id) or response

    def _renew_plugin(self, id: str, always: bool) -> dict:
        """
        Load a loaded plugin again if its code or settings changed

        :param id: section name in etc/plugin.yaml
        :param always: load it again even if nothing changed
        :return: response of the request
        """
        plugins = self._loader()
        section = plugins.refresh_plugin_config().conf.get(id)
        reasons = reload_reasons(plugins, self.module.pending_plugin_reloads, id, section)
        if ReloadReason.CODE in reasons:
            return self.handle_plugin_lifecycle(id, 'reload')
        if section is None or not (reasons or always):
            return {'result': 'ok'}
        response = self.handle_plugin_lifecycle(id, 'unload')
        return self._load_plugin(id) if response['result'] == 'ok' else response

    def _run_plugin(self, id: str) -> dict | None:
        """
        Run a loaded plugin, a paused one by resetting its pause item

        :param id: section name in etc/plugin.yaml
        :return: response of the request if running failed, otherwise None
        """
        plugins = self._loader()
        plugin = plugins.return_plugin(id)
        thread = plugins.get_pluginthread(id)
        if plugin is None or thread is None:
            return {'result': 'error', 'description': f"Plugin '{id}' is not loaded"}
        known_failure = plugins.get_failure(id)
        if plugin._pause_item is not None and plugin._pause_item():
            plugin._pause_item(False, 'admin')
        elif thread.ident is None:
            plugins.start_plugin(id)
        elif not plugin.alive:
            try:
                plugins.run_plugin(plugin)
            except Exception as e:
                self.logger.exception(f"Plugin '{id}' exception in run() method: {e}")
        failure = plugins.get_failure(id)
        if failure is None or failure is known_failure:
            return None
        return {'result': 'error', 'description': failure.reason}

    def _load_plugin(self, id: str) -> dict:
        """
        Load the plugin of section ``id`` without starting it

        :param id: section name in etc/plugin.yaml
        :return: response of the request
        """
        plugins = self._loader()
        refreshed = plugins.refresh_plugin_config()
        plg_conf = refreshed.conf.get(id)
        if plg_conf is None:
            return {'result': 'error', 'description': "No configuration section '{}' found".format(id)}
        if not plugins.load_plugin(id, plg_conf, even_if_disabled=True):
            failure = plugins.get_failure(id)
            reason = failure.reason if failure else ''
            return {'result': 'error', 'description': reason or "load_plugin('{}') returned False".format(id)}
        pending = self.module.pending_plugin_reloads
        if any(configname in pending for configname in self._instances(id)):
            pending.add([id])
        response: dict[str, str | list[str]] = {'result': 'ok'}
        if refreshed.notices:
            response['warnings'] = refreshed.notices
        return response

    def _instances(self, id: str) -> list[str]:
        """
        List the loaded instances sharing their code with a plugin

        :param id: section name of a loaded plugin
        :return: section names, including ``id``
        """
        plugins = self._loader()
        module = type(plugins.return_plugin(id)).__module__
        return [plugin.get_configname() for plugin in plugins.return_plugins() if plugin.__module__ == module]

    def _set_section_enabled(self, id: str, enabled: bool) -> bool | None:
        """
        Switch section ``id`` of etc/plugin.yaml on or off for the next start

        Loaded plugins are not touched. A section already in the requested state is not rewritten.

        :param id: section name in etc/plugin.yaml
        :param enabled: False writes ``plugin_enabled: false``, True removes the entry
        :return: True if the section was changed, False if it already was in that state, None if it does not exist
        """
        config_filename = self.get_config_filename()
        ensure_plugin_yaml_backup(config_filename, self.logger)
        plugin_conf = shyaml.yaml_load_roundtrip(config_filename, raise_on_error=True)
        sect = plugin_conf.get(id)
        if sect is None:
            return None
        if Plugins._is_section_enabled(sect) == enabled:
            return False
        if enabled:
            del sect['plugin_enabled']
        else:
            sect['plugin_enabled'] = False
        shyaml.yaml_save_roundtrip(config_filename, plugin_conf, False)
        self.logger.info(f"PluginController: {'Enabled' if enabled else 'Disabled'} plugin section '{id}'")
        return True

    def handle_plugin_switch(self, id: str, action: str) -> dict:
        """
        Enable or disable section ``id`` for the next start

        :param id: section name in etc/plugin.yaml
        :param action: 'enable' or 'disable'
        :return: response of the request
        """
        if self._set_section_enabled(id, action == 'enable') is None:
            return {'result': 'error', 'description': f"Configuration section '{id}' does not exist"}
        return {'result': 'ok'}

    def handle_plugin_lifecycle(self, id, action):
        """
        Load, unload or reload the plugin of section ``id``

        None of them changes etc/plugin.yaml: a disabled section can be loaded, but is not loaded at the next start.
        """
        plugins = self._loader()

        if action == 'load':
            if plugins.return_plugin(id):
                return {'result': 'error', 'description': "Plugin '{}' is already loaded".format(id)}
            response = self._load_plugin(id)
            if response['result'] == 'ok':
                plugins.start_plugin(id)
            return response

        elif action == 'unload':
            if plugins.return_plugin(id) is None:
                return {'result': 'error', 'description': "Plugin '{}' is not loaded".format(id)}
            result = plugins.unload_plugin(id)
            if result:
                self.module.pending_plugin_reloads.discard(id)
            return (
                {'result': 'ok'}
                if result
                else {'result': 'error', 'description': "unload_plugin('{}') returned False".format(id)}
            )

        elif action == 'reload':
            if plugins.return_plugin(id) is None:
                return {'result': 'error', 'description': "Plugin '{}' is not loaded".format(id)}
            instances = self._instances(id)
            result = plugins.reload_plugin(id)
            if result:
                for configname in instances:
                    self.module.pending_plugin_reloads.discard(configname)
            return (
                {'result': 'ok'}
                if result
                else {'result': 'error', 'description': "reload_plugin('{}') returned False".format(id)}
            )

        return {'result': 'error', 'description': "Unknown lifecycle action '{}'".format(action)}

    def update(self, id='', action=''):
        self.logger.info("PluginController.update(id='{}', action='{}')".format(id, action))

        if action == '':
            # Update section for plugin in etc/plugin.yaml
            params = self.get_body()
            if params is None:
                self.logger.warning("PluginController.update(): section '{}': Bad, add request".format(id))
                raise cherrypy.HTTPError(status=411)
            self.logger.info(f"PluginController.update(): section '{id}', parameters {list(params.get('config', {}))}")

            config_filename = self.get_config_filename()

            ensure_plugin_yaml_backup(config_filename, self.logger)
            response = {}
            plugin_conf = shyaml.yaml_load_roundtrip(config_filename, raise_on_error=True)
            sect = plugin_conf.get(id)
            if sect is None:
                response = {'result': 'error', 'description': "Configuration section '{}' does not exist".format(id)}
            else:
                config = {'plugin_enabled': sect.get('plugin_enabled'), **section_to_save(params.get('config', {}))}
                if Plugins._is_section_enabled(config):
                    del config['plugin_enabled']
                else:
                    config['plugin_enabled'] = False
                plugin_conf[id] = config
                shyaml.yaml_save_roundtrip(config_filename, plugin_conf, False)
                response = {'result': 'ok'}
        elif action in ['start', 'stop', 'restart']:
            response = self.handle_plugin_action(id, action)
        elif action in ['load', 'unload', 'reload']:
            response = self.handle_plugin_lifecycle(id, action)
        elif action in ['enable', 'disable']:
            response = self.handle_plugin_switch(id, action)
        else:
            response = {'result': 'error', 'description': "Plugin '{}': unknown action '{}'".format(id, action)}
            self.logger.warning('PluginController.update(): ' + response['description'])

        self.logger.info('PluginController.update(): response = {}'.format(response))
        return json.dumps(response)

    update.expose_resource = True
    update.authentication_needed = True
    update.api_doc = [
        ApiDoc(
            summary="Update one plugin's config section in etc/plugin.yaml",
            method='put',
            path='/plugin/{pluginSection}',
            tags=['plugin'],
            params=[ApiParam(name='pluginSection', location='path', required=True)],
            request_body='application/json',
            description='Full plugin config object. Without "plugin_enabled" the section stays enabled or disabled as it is.',
            response_example='{"result": "ok"}',
        ),
        ApiDoc(
            summary='Plugin lifecycle/state control, dispatched via action in PluginController.update()',
            method='put',
            path='/plugin/{pluginConfigName}',
            tags=['plugin'],
            params=[
                ApiParam(name='pluginConfigName', location='path', required=True),
                ApiParam(
                    name='action',
                    required=True,
                    enum=['start', 'stop', 'restart', 'load', 'unload', 'reload', 'enable', 'disable'],
                ),
                ApiParam(name='filename'),
            ],
            description='A successful load may add "warnings" (list of strings) to the response, to be shown to the user. '
            'Actions enable and disable change "plugin_enabled" in etc/plugin.yaml, which takes effect at the next start. '
            'The other actions do not change the file; load also works for a disabled section. Actions start and restart '
            'load the plugin again if its code or settings changed; changed code is reloaded for all its instances.',
            response_example='{"result": "ok", "warnings": ["..."]}',
        ),
    ]

    @cherrypy.expose
    def delete(self, id=None):
        self.logger.info("PluginController(): delete('{}')".format(id))

        config_filename = self.get_config_filename()

        ensure_plugin_yaml_backup(config_filename, self.logger)
        response = {}
        plugin_conf = shyaml.yaml_load_roundtrip(config_filename, raise_on_error=True)
        sect = plugin_conf.pop(id, None)
        if sect is None:
            response = {'result': 'error', 'description': "Configuration section '{}' does not exist".format(id)}
        else:
            shyaml.yaml_save_roundtrip(config_filename, plugin_conf, False)
            response = {'result': 'ok'}

        self.logger.info('PluginController(): delete(): response = {}'.format(response))
        return json.dumps(response)

    delete.expose_resource = True
    delete.authentication_needed = True
    delete.api_doc = [
        ApiDoc(
            summary='Delete a plugin config section',
            method='delete',
            path='/plugin/{pluginSection}',
            tags=['plugin'],
            params=[ApiParam(name='pluginSection', location='path', required=True)],
        )
    ]
