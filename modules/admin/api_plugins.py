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
import requests
import time
import threading
from random import randrange

import lib.shyaml as shyaml
import lib.config
from lib.module import Modules
from lib.plugin import Plugins
from lib.plugincode import FileStamp, file_stamp
from lib.metadata import Metadata
from lib.constants import YAML_FILE, DIR_PLUGINS

from .api_plugin import ensure_plugin_yaml_backup
from .pluginstate import InstalledVersions, is_paused, reload_reasons, running_values
from .rest import ApiDoc, RESTResource


class PluginsController(RESTResource):
    """Mount point of the /api/plugins/* sub-resources; /api/plugins itself serves nothing."""

    def __init__(self, module):
        self._sh = module._sh
        self.base_dir = self._sh.get_basedir()
        self.plugins_dir = self._sh.get_config_dir(DIR_PLUGINS)
        self.logger = logging.getLogger(
            __name__.split('.')[0] + '.' + __name__.split('.')[1] + '.' + __name__.split('.')[2][4:]
        )

        return


class PluginsInstalledController(RESTResource):
    def __init__(self, module):
        self._sh = module._sh
        self.base_dir = self._sh.get_basedir()
        self.plugins_dir = self._sh.get_config_dir(DIR_PLUGINS)
        self.logger = logging.getLogger(
            __name__.split('.')[0] + '.' + __name__.split('.')[1] + '.' + __name__.split('.')[2][4:]
        )

        # per plugin directory: stamp of its plugin.yaml and the data read from it, None if it is not usable
        self._plugin_data: dict[str, tuple[FileStamp, dict | None]] = {}

    def _read_plugin_data(self, name: str, filename: str) -> dict | None:
        """
        Returns the data of one plugin from its plugin.yaml

        :param name: name of the plugin directory
        :param filename: full path of the plugin.yaml
        :return: data for the client, None if the file is not usable
        """
        plg_yaml = shyaml.yaml_load(filename)
        if plg_yaml is None:
            self.logger.warning(f"PluginsInstalledController.read(): Plugin '{name}': plugin.yaml cannot be read")
            return None
        plg_data = plg_yaml.get('plugin', None)
        if plg_data is None:
            self.logger.info(f"- plugin.yaml has no section 'plugin': {name}")
            return None
        return {
            'type': plg_data.get('type', ''),
            'description': plg_data.get('description', {'de': '', 'en': ''}),
            'version': plg_data.get('version', ''),
            'state': plg_data.get('state', ''),
            'documentation': plg_data.get('documentation', ''),
            'multi_instance': plg_data.get('multi_instance', ''),
            'configuration_needed': plg_data.get('configuration_needed', True),
        }

    # ======================================================================
    #  GET /api/plugins/installed
    #
    def read(self, id=None):
        """
        return an object with data about all installed plugins

        Only files that are new or changed since the last request are parsed.
        """
        self.logger.info('PluginsInstalledController(): index')
        if self._sh.shng_status['code'] < 20:
            self.logger.error('PluginsInstalledController.read(): SmartHomeNG has not yet finished initialization')
            return json.dumps({})

        known = self._plugin_data
        current = {}
        for name in sorted(os.listdir(self.plugins_dir)):
            if name[0] in ['.', '_']:
                continue
            filename = os.path.join(self.plugins_dir, name, 'plugin.yaml')
            stamp = file_stamp(filename)
            if stamp is None:
                self.logger.info(f'- no plugin.yaml: {name}')
                continue
            if name in known and known[name][0] == stamp:
                current[name] = known[name]
            else:
                current[name] = (stamp, self._read_plugin_data(name, filename))
        self._plugin_data = current

        return json.dumps({name: data for name, (_, data) in current.items() if data is not None}, sort_keys=True)

    read.expose_resource = True
    read.authentication_needed = True
    read.api_doc = [
        ApiDoc(
            summary='Full metadata for every plugin present in the plugins/ directory (not just configured ones)',
            method='get',
            path='/plugins/installed/',
            tags=['plugins'],
        )
    ]


class PluginsConfigController(RESTResource):
    def __init__(self, module):
        self.module = module
        self._sh = module._sh
        self.base_dir = self._sh.get_basedir()
        self.plugins_dir = self._sh.get_config_dir(DIR_PLUGINS)
        self.logger = logging.getLogger(
            __name__.split('.')[0] + '.' + __name__.split('.')[1] + '.' + __name__.split('.')[2][4:]
        )

        self.plugins = Plugins.get_instance()

        self.plugin_data = {}
        return

    def _get_pluginname_and_metadata(self, plg_section, plg_conf):
        """
        Return the actual plugin name and the metadata instance

        :param plg_conf: loaded section of the plugin.yaml for the actual plugin
        :type plg_conf: dict

        :return: plugin_name and metadata_instance
        :rtype: string, object
        """
        plugin_name = plg_conf.get('plugin_name', '').lower()
        plugin_version = plg_conf.get('plugin_version', '').lower()
        if plugin_version != '':
            plugin_version = '._pv_' + plugin_version.replace('.', '_')
        if plugin_name != '':
            meta = Metadata(self._sh, (plugin_name + plugin_version).replace('.', os.sep), 'plugin')
        else:
            classpath = Plugins._class_override(plg_conf)[1]
            if classpath != '':
                plugin_name = classpath.split('.')[len(classpath.split('.')) - 1].lower()
                if plugin_name.startswith('_pv'):
                    plugin_name = classpath.split('.')[len(classpath.split('.')) - 2].lower()
                self.logger.debug("Plugins __init__: pluginname = '{}', classpath '{}'".format(plugin_name, classpath))
                meta = Metadata(self._sh, plugin_name, 'plugin', (classpath + plugin_version).replace('.', os.sep))
            else:
                self.logger.error(
                    "Plugin configuration section '{}': 'plugin_name' is not defined.".format(plg_section)
                )
                meta = Metadata(self._sh, plugin_name, 'plugin', classpath)
        return (plugin_name + plugin_version, meta)

    @staticmethod
    def _plugin_description(meta) -> dict:
        """
        Return the description of a plugin from its metadata

        :param meta: loaded plugin.yaml, None if the plugin is not installed

        :return: description by language, empty texts if the metadata has none
        """
        plugin = (meta or {}).get('plugin') or {}
        return plugin.get('description') or {'de': '', 'en': ''}

    # ======================================================================
    #  GET /api/plugins/config
    #
    def read(self, id=None):
        """
        return an object with data about all configured plugins
        """
        if self.plugins is None:
            self.plugins = Plugins.get_instance()

        config_filename = self.plugins._get_plugin_conf_filename()

        info = {}
        ensure_plugin_yaml_backup(config_filename, self.logger)

        # get path to plugin configuration file, withou extension
        _conf = lib.config.parse_basename(os.path.splitext(config_filename)[0], configtype='plugin')

        for confplg in _conf:
            plg = _conf[confplg].get('plugin_name', '?')
            if plg == '?':
                plg = _conf[confplg].get('class_path', '?')
            plginstance = self.plugins.return_plugin(confplg)
            in_use = running_values(self.plugins, confplg, _conf[confplg])
            _conf[confplg]['_running_values'] = in_use
            _conf[confplg]['_loaded'] = plginstance is not None
            _conf[confplg]['_reload_pending'] = confplg in self.module.pending_plugin_reloads
            if plginstance is not None:
                # self.logger.warning("confplg {}: type(plginstance) = {}".format(confplg, type(plginstance)))
                # self.logger.warning("confplg {}: type(plginstance.metadata) = {}".format(confplg, type(plginstance.metadata)))
                try:
                    _conf[confplg]['_running'] = plginstance.alive
                except AttributeError:
                    _conf[confplg]['_running'] = False
                try:
                    if plginstance.metadata._changed_on_disk():
                        _conf[confplg]['_reload_pending'] = True
                    plginstance.metadata.get_string('type')
                    _conf[confplg]['_meta'] = plginstance.metadata.meta
                    _conf[confplg]['_description'] = plginstance.metadata.meta['plugin']['description']
                except Exception:
                    self.logger.warning('confplg {}: Passed for plginstance = {}'.format(confplg, plginstance))
            else:
                # nicht geladene Plugins
                # self.logger.warning("confplg {}: type(plginstance) = None".format(confplg))
                plugin_name, metadata = self._get_pluginname_and_metadata(confplg, _conf[confplg])
                # self.logger.warning("plugin_name = {}, meta = {}".format(plugin_name, metadata.meta))

                _conf[confplg]['_meta'] = metadata.meta
                _conf[confplg]['_description'] = self._plugin_description(metadata.meta)

        info['plugin_config'] = _conf

        return json.dumps(info)

    read.expose_resource = True
    read.authentication_needed = True
    read.api_doc = [
        ApiDoc(
            summary='Configuration of all currently configured plugins; `_reload_pending` marks loaded plugins whose files a pull updated or whose plugin.yaml changed on disk, `_running_values` has the parameters a loaded plugin uses with another value (null if the value is hidden)',
            method='get',
            path='/plugins/config/',
            tags=['plugins'],
        )
    ]


class PluginsStateController(RESTResource):
    """Wanted and actual state of every plugin, cheap enough to be polled: no metadata is parsed"""

    def __init__(self, module):
        self._sh = module._sh
        self.module = module
        self.plugins = Plugins.get_instance()
        self._installed_versions = InstalledVersions()

    def _definition_file(self, section: dict | None, plugin) -> str:
        """
        Return the path of the plugin.yaml that is used when a plugin is loaded the next time

        :param section: content of the section in etc/plugin.yaml, None if it does not exist any more
        :param plugin: the loaded plugin, None if it is not loaded
        """
        if plugin is not None:
            return plugin.metadata._filename
        section = section or {}
        directory = Plugins._section_plugin_name(section)
        version = str(section.get('plugin_version') or '').lower()
        frozen = f'_pv_{version.replace(".", "_")}' if version else ''
        return os.path.join(self._sh.get_basedir(), DIR_PLUGINS, directory, frozen, 'plugin.yaml')

    def read(self, id=None):
        """
        GET /api/plugins/state: the state of all sections of etc/plugin.yaml, and of loaded plugins whose section was removed

        :return: JSON list of objects with ``configname``, ``pluginname``, ``enabled`` (loaded at the next start),
            ``loaded``, ``running``, ``paused`` (somebody set its pause item), ``failure`` (why the last load or start
            failed: ``phase``, ``reason`` and ``time``, or null), ``reload_reasons`` (see :func:`reload_reasons`) and
            ``installed_version`` (on disk; a loaded plugin may still run another one)
        """
        plugins = self.plugins or Plugins.get_instance()
        if plugins is None:
            return json.dumps([])

        config_filename = plugins._get_plugin_conf_filename()
        conf = lib.config.parse_basename(os.path.splitext(config_filename)[0], configtype='plugin')
        sections = {name: section for name, section in conf.items() if isinstance(section, dict)}
        loaded = {plugin.get_configname(): plugin for plugin in plugins.return_plugins()}

        states = []
        for name in sections | loaded:
            section = sections.get(name)
            plugin = loaded.get(name)
            if section is not None:
                pluginname = Plugins._section_plugin_name(section)
            else:
                known = plugins.find_section(name)
                pluginname = known.plugin if known else loaded[name].get_shortname()
            running = plugin is not None and bool(getattr(plugin, 'alive', True))
            failure = plugins.get_failure(name)
            states.append(
                {
                    'configname': name,
                    'pluginname': pluginname,
                    'enabled': section is not None and Plugins._is_section_enabled(section),
                    'loaded': plugin is not None,
                    'running': running,
                    'paused': plugin is not None and is_paused(plugin),
                    'failure': failure and failure._asdict(),
                    'reload_reasons': reload_reasons(plugins, self.module.pending_plugin_reloads, name, section),
                    'installed_version': self._installed_versions.get(self._definition_file(section, plugin)),
                }
            )
        return json.dumps(states)

    read.expose_resource = True
    read.authentication_needed = True
    read.api_doc = [
        ApiDoc(
            summary='Wanted and actual state of all plugins: enabled in etc/plugin.yaml, loaded, running, paused by the pause item, last failure, reasons to load it again, version on disk',
            method='get',
            path='/plugins/state/',
            tags=['plugins'],
            response_example='[{"configname": "knx", "pluginname": "knx", "enabled": true, "loaded": true, "running": true, "paused": false, "failure": null, "reload_reasons": ["config"], "installed_version": "2.1.0"}]',
        )
    ]


class PluginsInfoController(RESTResource):
    blog_urls = {}
    _update_bloglinks_active = False

    def __init__(self, module, shng_url_root):
        self._sh = module._sh
        self.module = module
        self.shng_url_root = shng_url_root

        self.base_dir = self._sh.get_basedir()
        self.plugins_dir = self._sh.get_config_dir(DIR_PLUGINS)
        self.logger = logging.getLogger(
            __name__.split('.')[0] + '.' + __name__.split('.')[1] + '.' + __name__.split('.')[2][4:]
        )

        self.plugins = Plugins.get_instance()

        self.plugin_data = {}

        self.blog_urls = {}
        self._update_bloglinks_active = True

        # Start scheduler
        self._blog_task_name = 'modules.admin.update_blog_links'
        self._sh.scheduler.add(self._blog_task_name, self._test_for_blog_articles_task, cycle=60, offset=0)
        try:
            module.add_stop_method(self.stop, self.__class__.__name__)
        except Exception as e:
            self.logger.exception('__init__: Exception {}'.format(e))
        return

    def stop(self):
        """
        If the Controller has started threads or uses python modules that created threads,
        put cleanup code here.
        """
        self.logger.info('PluginsInfoController: Shutting down')
        self._update_bloglinks_active = False
        # Stop scheduler
        self._sh.scheduler.remove(self._blog_task_name)

        return

    def _test_for_blog_articles_task(self):
        """
        Scheduler task to test if blog articles for the loaded plugins exist
        :return:
        """

        if self.plugins is None:
            self.plugins = Plugins.get_instance()
        if self.plugins is not None and self._sh.shng_status.get('code', 0) == 20:  # Running
            self._sh.scheduler._scheduler[self._blog_task_name]['cycle'] = {
                120 * 60 + randrange(60): None
            }  # set scheduler cycle to test every 2 hours
            start = time.time()
            temp_blog_urls = {}

            try:
                for plugin in self.plugins.return_plugins():
                    if not self._update_bloglinks_active:
                        break
                    plugin_name = plugin.get_shortname()
                    if temp_blog_urls.get(plugin_name, None) is None:
                        # Link to Blog:
                        #   add link to blog, if articles exist, that have the pluginname as a tag
                        #   example: Blog articles with tag 'backend'
                        #   - https://www.smarthomeng.de/tag/backend
                        #   alternative example: Blog articles with category 'plugins' and tag 'backend'
                        #   - https://www.smarthomeng.de/category/plugins?tag=backend
                        temp_blog_urls[plugin_name] = 'https://www.smarthomeng.de/tag/' + plugin_name
                        r = requests.get(temp_blog_urls[plugin_name])
                        if r.status_code == 404:
                            temp_blog_urls[plugin_name] = ''
                        elif r.status_code != 200:
                            if r.status_code in [500, 503]:
                                self.logger.info(
                                    'www.smarthomeng.de sent status_code {} for get-request to {}'.format(
                                        r.status_code, temp_blog_urls[plugin_name]
                                    )
                                )
                            else:
                                self.logger.notice(
                                    'www.smarthomeng.de sent status_code {} for get-request to {}'.format(
                                        r.status_code, temp_blog_urls[plugin_name]
                                    )
                                )
                            temp_blog_urls[plugin_name] = ''
                    else:
                        pass
                    time.sleep(1)
            except OSError as e:
                if str(e).find('[Errno 101]') > -1:  # [Errno 101] Das Netzwerk ist nicht erreichbar
                    pass
                else:
                    self.logger.error('_test_for_blog_articles: OSError {}'.format(e))
            except Exception as e:
                self.logger.error('_test_for_blog_articles: Exception {}'.format(e))
            self.blog_urls = temp_blog_urls
            end = time.time()
            self.logger.info(
                '_test_for_blog_articles_task: Used time: {} - blog_urls = {}'.format(end - start, self.blog_urls)
            )
        else:
            self.logger.debug('_test_for_blog_articles: Plugin initialization not finished')
        return

    # ======================================================================
    #  GET /api/plugins/info
    #
    def read(self, id=None):
        """
        return a list of all configured plugin instances
        """
        self.logger.info('PluginsInfoController (index)')
        if self.plugins is None:
            self.plugins = Plugins.get_instance()

        # get data for display of page
        conf_plugins = {}
        _conf = lib.config.parse(self.plugins._get_plugin_conf_filename())

        for plugin in _conf:
            conf_plugins[plugin] = {}
            conf_plugins[plugin] = _conf[plugin]

        # Determine the base url for documentation (config and user_doc)
        if self._sh.branch == 'develop':
            documentation_base_url = 'https://smarthomeng.github.io/dev_doc/'
        else:
            documentation_base_url = 'https://smarthomeng.github.io/smarthome/'

        # self._test_for_blog_articles()
        plugin_list = []
        for x in self.plugins.return_plugins():
            plugin = dict()
            plugin['metadata'] = {}

            plugin['stopped'] = False
            # Update(s) triggered by < strong > {{p.instance._itemlist | length}} < / strong > items
            plugin['triggers'] = []
            for it in x._itemlist:
                plugin['triggers'].append(it._path)
            # self.logger.warning("{} items={}, itemlist={}".format(x.get_shortname(), len(plugin['triggers']), plugin['triggers']))

            plugin['pluginname'] = x.get_shortname()
            plugin['configname'] = x.get_configname()
            plugin['version'] = x.get_version()
            plugin['multiinstance'] = x.is_multi_instance_capable()
            plugin['instancename'] = x.get_instance_name()

            plugin['webif_url'] = ''
            if self.module.mod_http.get_webifs_for_plugin(x.get_shortname()) != []:
                for webif in self.module.mod_http.get_webifs_for_plugin(x.get_shortname()):
                    if webif['Instance'] == plugin['instancename']:
                        # plugin['webif_url'] = self.shng_url_root + webif['Mount']  # don't specify full path (for docker installations reletive path is needed)
                        plugin['webif_url'] = webif['Mount']

            plugin['blog_url'] = self.blog_urls.get(plugin['pluginname'], '')

            plugin['parameters'] = []
            if bool(x._parameters):
                #                    for p in x._parameters:
                for p in x._metadata.get_parameterlist():
                    p_dict = {}
                    p_dict['name'] = str(p)
                    p_dict['type'] = x._metadata.get_parameter_type_with_subtype(p)
                    p_dict['value'] = str(x._parameters[p])
                    p_dict['default'] = x._metadata.get_parameter_defaultvalue(p)
                    plugin['parameters'].append(p_dict)

            plugin['attributes'] = []
            for a in x._metadata.get_itemdefinitionlist():
                a_dict = {}
                a_dict['name'] = str(a)
                a_dict['type'] = x._metadata.get_itemdefinition_type_with_subtype(a)
                valid_list = x._metadata.get_itemdefinition(a, 'valid_list')
                if valid_list is not None:
                    a_dict['valid_list'] = valid_list
                valid_min = x._metadata.get_itemdefinition(a, 'valid_min')
                if valid_min is not None:
                    a_dict['valid_min'] = valid_min
                valid_max = x._metadata.get_itemdefinition(a, 'valid_max')
                if valid_max is not None:
                    a_dict['valid_max'] = valid_max
                description = x._metadata.get_itemdefinition(a, 'description')
                if description is not None:
                    a_dict['description'] = description
                plugin['attributes'].append(a_dict)

            plugin['metadata']['classpath'] = x._classpath  # str
            plugin['metadata']['classname'] = x.get_classname()

            plugin['metadata']['type'] = x._metadata.get_string('type')
            plugin['metadata']['state'] = x._metadata.get_string('state')
            plugin['metadata']['description'] = x._metadata.get_mlstring('description')
            plugin['metadata']['description_long'] = x._metadata.get_mlstring('description_long')
            plugin['metadata']['keywords'] = x._metadata.get_string('keywords')
            # documentation link from metadata
            plugin['metadata']['documentation'] = x._metadata.get_string('documentation')
            if plugin['metadata']['documentation'] is None:
                plugin['metadata']['documentation'] = ''
            if plugin['metadata']['documentation'].endswith(f'plugins/{plugin["pluginname"]}/user_doc.html'):
                plugin['metadata']['documentation'] = ''
            elif plugin['metadata']['documentation'].endswith(f'plugins_doc/config/{plugin["pluginname"]}.html'):
                plugin['metadata']['documentation'] = ''
            plugin['metadata']['support'] = x._metadata.get_string('support')
            plugin['metadata']['maintainer'] = x._metadata.get_string('maintainer')
            plugin['metadata']['tester'] = x._metadata.get_string('tester')

            # construct urls to config page and user_doc page
            plugin['documentation_config_doc'] = ''
            plugin['documentation_user_doc'] = ''
            if not plugin['pluginname'].startswith('priv_'):
                plugin['documentation_config_doc'] = (
                    documentation_base_url + f'plugins_doc/config/{plugin["pluginname"]}.html'
                )
                if os.path.isfile(os.path.join(self.plugins_dir, plugin['pluginname'], 'user_doc.rst')):
                    plugin['documentation_user_doc'] = (
                        documentation_base_url + f'plugins/{plugin["pluginname"]}/user_doc.html'
                    )

            try:
                plugin['stopped'] = not x.alive
                plugin['stoppable'] = True
            except AttributeError:
                plugin['stopped'] = False
                plugin['stoppable'] = False
            if plugin['pluginname'] == 'backend':
                plugin['stoppable'] = False

            plugin_list.append(plugin)
        #        plugins_sorted = sorted(plugin_list, key=lambda k: k['classpath'])
        plugins_sorted = sorted(plugin_list, key=lambda k: k['pluginname'] + k['instancename'])

        return json.dumps(plugins_sorted)

    read.expose_resource = True
    read.authentication_needed = True
    read.api_doc = [
        ApiDoc(
            summary='Plugin metadata for the plugin-list page', method='get', path='/plugins/info/', tags=['plugins']
        )
    ]


class PluginsAPIController(RESTResource):
    def __init__(self, module):
        self._sh = module._sh
        self.module = module

        self.base_dir = self._sh.get_basedir()
        self.plugins_dir = self._sh.get_config_dir(DIR_PLUGINS)
        self.logger = logging.getLogger(
            __name__.split('.')[0] + '.' + __name__.split('.')[1] + '.' + __name__.split('.')[2][4:]
        )

        self.plugins = Plugins.get_instance()

        self.plugin_list = []
        return

    # ======================================================================
    #  GET /api/plugins/plugin_api
    #
    def read(self, id=None):
        """
        return a list of all configured plugin instances
        """
        self.logger.info('PluginsAPIController (index)')

        if self.plugins is None:
            self.plugins = Plugins.get_instance()
        self.plugin_list = []
        for x in self.plugins.return_plugins():
            plugin_config_name = x.get_configname()
            if x.metadata is not None:
                api = x.metadata.get_plugin_function_defstrings(with_type=True, with_default=True)
                if api is not None:
                    for function in api:
                        self.plugin_list.append(plugin_config_name + '.' + function)

        return json.dumps(self.plugin_list)

    read.expose_resource = True
    read.authentication_needed = True
    read.api_doc = [ApiDoc(summary='Plugin API metadata', method='get', path='/plugins/api/', tags=['plugins'])]


class PluginsLogicParametersController(RESTResource):
    def __init__(self, module):
        self._sh = module._sh
        self.module = module

        self.base_dir = self._sh.get_basedir()
        self.plugins_dir = self._sh.get_config_dir(DIR_PLUGINS)
        self.logger = logging.getLogger(
            __name__.split('.')[0] + '.' + __name__.split('.')[1] + '.' + __name__.split('.')[2][4:]
        )

        self.plugins = Plugins.get_instance()

        self.plugin_list = []
        return

    # ======================================================================
    #  GET /api/plugins/logicparameters
    #
    def read(self, id=None):
        """
        return an object with data about the logic parameters of all configured plugins
        """
        self.plugins = Plugins.get_instance()
        return json.dumps(self.plugins.get_logic_parameters())

    read.expose_resource = True
    read.authentication_needed = True
    read.api_doc = [
        ApiDoc(
            summary='Plugin-contributed logic-parameter metadata, for the logic editor',
            method='get',
            path='/plugins/logicparams/',
            tags=['plugins'],
        )
    ]
