#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
# Copyright 2016-       Martin Sinn                         m.sinn@gmx.de
# Copyright 2016        Christian Strassburg
# Copyright 2018        Stefan Widmer (smailee)
# Copyright 2011-2013   Marcus Popp                        marcus@popp.mx
#########################################################################
#  This file is part of SmartHomeNG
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
#  along with SmartHomeNG  If not, see <http://www.gnu.org/licenses/>.
##########################################################################

# TO DO
# - consolidate with module.py


"""
This library implements loading and starting of plugins of SmartHomeNG.

The methods of the class Plugins implement the API for plugins.
They can be used the following way: To call eg. **xxx()**, use the following syntax:

.. code-block:: python

        from lib.plugin import Plugins

        plugins = Plugins.get_instance()

        # to access a method (eg. xxx()):
        plugins.xxx()


:Warning: This library is part of the core of SmartHomeNG. It **should not be called directly** from plugins!

"""

import gc
import ctypes
import inspect
import sys

import copy
import json
import logging
import threading
import time
import collections
import os.path  # until Backend is modified
from types import ModuleType
from typing import NamedTuple

from importlib import import_module, invalidate_caches
from importlib.util import find_spec

import lib.config
import lib.shyaml as shyaml
import lib.translation as translation
from lib.direct_reference import unmet_url_requirements
from lib.model.smartplugin import SmartPlugin
from lib.constants import (
    DIR_PLUGINS,
    INSTANCE_DEFAULT,
    KEY_CLASS_NAME,
    KEY_CLASS_PATH,
    KEY_DEFAULT_INSTANCE,
    KEY_INSTANCE,
    YAML_FILE,
)
from lib.metadata import Metadata
from lib.utils import Utils
from lib.pluginalias import add_plugin_alias, remove_plugin_alias
from lib.plugincode import ImportedCode
from lib.pluginfailure import FailurePhase, PluginFailure, collect_load_errors, describe_exception

logger = logging.getLogger(__name__)


_plugins_instance = None  # Pointer to the initialized instance of the Plugins class (for use by static methods)
_SH = None


def namestr(obj, namespace):
    return [name for name in namespace if namespace[name] is obj]


class PyObject(ctypes.Structure):
    _fields_ = [('refcnt', ctypes.c_long)]


UNKNOWN_PLUGIN = 'unknown'
"""Plugin name of a section without ``plugin_name``"""


class PluginConfigRefresh(NamedTuple):
    """Result of :meth:`Plugins.refresh_plugin_config`"""

    conf: dict
    """Parsed content of the plugin configuration file"""
    notices: list[str]
    """Warnings for the user that result from the refreshed configuration"""


class PluginSection(NamedTuple):
    """A section of the plugin configuration, see :meth:`Plugins.find_section`"""

    name: str
    """Section name as spelled in the plugin configuration"""
    plugin: str
    """Lower case name of the plugin the section configures"""
    configured: bool = True
    """False if the section is only remembered from an earlier plugin configuration"""


class Plugins:
    """
    Plugin loader Class. Parses config file and creates a worker thread for each plugin

    :param smarthome: Instance of the smarthome master-object
    :param configfile: Basename of the plugin configuration file
    :param sections_file: yaml file that keeps the plugin name of every section seen so far; None keeps them in
                          memory only
    :type samrthome: object
    :type configfile: str

    """

    _plugins = []
    _threads = []

    _plugindict = {}

    #: honour ``class_name``/``class_path`` of a plugin.yaml section (set by tests to load fixture plugins)
    _allow_class_override = False

    def __init__(self, smarthome, configfile: str, sections_file: str | None = None):
        self._sh = smarthome
        self._configfile = configfile

        global _plugins_instance
        if _plugins_instance is not None:
            import inspect

            curframe = inspect.currentframe()
            calframe = inspect.getouterframes(curframe, 4)
            logger.critical(
                f"A second 'plugins' object has been created. There should only be ONE instance of class 'Plugins'!!! Called from: {calframe[1][1]} ({calframe[1][3]})"
            )

        _plugins_instance = self

        # until Backend plugin is modified
        self._plugin_conf_filename = configfile + YAML_FILE
        smarthome._plugin_conf = self._plugin_conf_filename  # type: ignore

        self._plugins_count = {}
        self._section_names: set[str] = set()
        self._sections_file = sections_file
        self._remembered_sections = self._load_remembered_sections()
        self._configured_sections: set[str] = set()
        self._plugins_with_default: set[str] = set()
        self._plugin_of_section: dict[str, str] = {}
        self._sections_by_folded_name: dict[str, list[str]] = {}
        self._failures: dict[str, PluginFailure] = {}
        self._loaded_sections: dict[str, dict] = {}
        self._imported_code = ImportedCode()
        self.threads_early = []
        self.threads_late = []

        # read plugin configuration (from etc/plugin.yaml) and count plugin usage
        _conf = self.refresh_plugin_config().conf
        if _conf == {}:
            return

        logger.info('Load plugins')

        # for every section (plugin) in the plugin.yaml file
        for plugin in _conf:
            logger.debug(f'Plugins, section: {plugin}')
            self.load_plugin(plugin, _conf[plugin])

        # join the start_early and start_late lists with the main thread list
        self._threads = self.threads_early + self._threads + self.threads_late

        # cleanup early/late startup
        self.threads_early = []
        self.threads_late = []

        logger.info('Load of plugins finished')
        del _conf  # clean up
        os.chdir((self._sh._base_dir))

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
            classpath = self._class_override(plg_conf)[1]
            if classpath != '':
                plugin_name = classpath.split('.')[len(classpath.split('.')) - 1].lower()
                if plugin_name.startswith('_pv'):
                    plugin_name = classpath.split('.')[len(classpath.split('.')) - 2].lower()
                logger.debug(f"Plugins __init__: pluginname = '{plugin_name}', classpath '{classpath}'")
                meta = Metadata(self._sh, plugin_name, 'plugin', (classpath + plugin_version).replace('.', os.sep))
            else:
                logger.error(f"Plugin configuration section '{plg_section}': 'plugin_name' is not defined.")
                meta = Metadata(self._sh, plugin_name, 'plugin', classpath)
        return (plugin_name + plugin_version, meta)

    def _get_conf_args(self, plg_conf):
        """
        Return the parameters/values for the actual plugin as args-dict

        :param plg_conf: loaded section of the plugin.yaml for the actual plugin
        :type plg_conf: dict

        :return: args = specified parameters and their values
        :rtype: dict
        """
        args = {}
        for arg in plg_conf:
            # ignore class_name, class_path and instance - those parameters ar not handed to the PluginWrapper
            if arg != KEY_CLASS_NAME and arg != KEY_CLASS_PATH and arg != KEY_INSTANCE:
                value = plg_conf[arg]
                if isinstance(value, str):
                    value = f"'{value}'"
                args[arg] = value
        return args

    def _get_classname_and_classpath(self, plg_conf, plugin_name):
        """
        Returns the classname and the classpath for the actual plugin

        :param plg_conf: loaded section of the plugin.yaml for the actual plugin
        :param plugin_name: Plugin name (to be used, for building classpass, if it is not specified in the configuration
        :type plg_conf: dict
        :type plugin_name: str

        :return: classname, classpass
        :rtype: str, str
        """
        classname, override_path = self._class_override(plg_conf)
        plugin_version = ''
        if plugin_name == '':
            plugin_version = plg_conf.get('plugin_version', '').lower()
            if plugin_version != '':
                plugin_version = '._pv_' + plugin_version.replace('.', '_')

        if classname == '':
            classname = self.meta.get_string('classname')
        if override_path != '':
            classpath = override_path
        elif plugin_name == '':
            classpath = ''
        else:
            classpath = DIR_PLUGINS + '.' + plugin_name
        return (classname, classpath + plugin_version)

    @classmethod
    def _count_plugin_usage(cls, conf: dict) -> dict[str, int]:
        """
        Count the sections of a plugin configuration per plugin name

        Sections with ``plugin_enabled: false`` are counted, so that switching a section on or off does not change
        the instance names of the others.

        :param conf: parsed plugin configuration
        :return: number of sections by plugin name
        """
        return dict(collections.Counter(cls._section_plugin_name(section) for section in conf.values()))

    def _unnamed_instance_notices(self, old_count: dict[str, int], conf: dict) -> list[str]:
        """
        Build warnings for plugins that just changed from single to multiple use while an instance
        is loaded under the default (unnamed) instance

        A loaded instance cannot be renamed at runtime. After a restart it would be named after its section.

        :param old_count: usage count before the refresh
        :param conf: parsed plugin configuration, used to find the plugin name of loaded instances
        :return: one warning per affected loaded instance
        """
        notices = []
        for thread in self._all_threads():
            plugin = thread.plugin
            section = conf.get(thread.name)
            if section is None or plugin.get_instance_name() or self._is_default_section(section):
                continue
            name = self._section_plugin_name(section)
            new = self._plugins_count.get(name, 0)
            if new > 1 and old_count.get(name, 0) <= 1:
                notices.append(
                    f"Plugin '{name}' is now used by {new} sections. The loaded instance from section "
                    f"'{thread.name}' keeps the default instance name until SmartHomeNG is restarted. After that it does "
                    f'not read item attributes without @ any more, unless the section sets {KEY_DEFAULT_INSTANCE}: true.'
                )
        return notices

    def refresh_plugin_config(self) -> PluginConfigRefresh:
        """
        Re-read the plugin configuration file and update the plugin usage count from it

        The usage count decides whether a plugin section gets the default instance or an instance named
        after the section. Call this before loading plugins at runtime, so that sections added or removed
        since startup are taken into account.

        :return: the parsed configuration without sections that have no parameters, and warnings for the user
                 (also logged as warnings)
        """
        conf = lib.config.parse_basename(self._configfile, configtype='plugin')
        self._section_names = set(conf)
        for name in [name for name, section in conf.items() if not isinstance(section, dict)]:
            logger.error(f"Plugin configuration section '{name}' has no parameters, the section is ignored")
            del conf[name]
        self._index_sections(conf)
        self._plugins_with_default = {
            self._section_plugin_name(section) for section in conf.values() if self._is_default_section(section)
        }
        old_count = self._plugins_count
        self._plugins_count = self._count_plugin_usage(conf)
        for name, section in conf.items():
            if name.lower() != INSTANCE_DEFAULT or self._sh._legacy_instances or not self._is_section_enabled(section):
                continue
            if self._get_instancename(name, section):
                logger.warning(
                    f"Plugin configuration section '{name}' is not the default instance of its plugin, but "
                    f"'instance: {INSTANCE_DEFAULT}' in items selects the default instance. Rename the section"
                )
        notices = self._unnamed_instance_notices(old_count, conf)
        for notice in notices:
            logger.warning(notice)
        return PluginConfigRefresh(conf, notices)

    def get_section_names(self) -> set[str]:
        """
        Return the names of all sections of the plugin configuration, including disabled ones
        """
        return set(self._section_names)

    def find_section(self, name: str) -> PluginSection | None:
        """
        Return the section of the plugin configuration that *name* refers to

        Disabled sections are found, and also sections that were removed from the configuration or commented out: they
        are remembered with their plugin.

        Upper and lower case are not distinguished, unless several section names differ in case only: then only the
        exact spelling is found.

        :param name: section name as written in an item, e.g. ``b`` of ``attr@b`` or ``instance: b``
        :return: name and plugin of the section, or None if there never was such a section
        """
        if name not in self._plugin_of_section:
            matches = self._sections_by_folded_name.get(name.casefold(), ())
            if len(matches) != 1:
                return None
            name = matches[0]
        return PluginSection(name, self._plugin_of_section[name], name in self._configured_sections)

    def _index_sections(self, conf: dict) -> None:
        """
        Build the index behind :meth:`find_section` and remember the sections of *conf*

        A section that is still loaded, but no longer part of the configuration, counts as configured. A section
        without ``plugin_name`` keeps the plugin it had before.

        :param conf: parsed plugin configuration
        """
        loaded = {thread.name for thread in self._all_threads()}
        configured = {name: plugin for name, plugin in self._plugin_of_section.items() if name in loaded}
        for name, section in conf.items():
            plugin = self._section_plugin_name(section)
            configured[name] = self._remembered_sections.get(name, plugin) if plugin == UNKNOWN_PLUGIN else plugin
        folded = {name.casefold() for name in configured}
        remembered = {name: p for name, p in self._remembered_sections.items() if name.casefold() not in folded}
        self._remember_sections(remembered | {n: p for n, p in configured.items() if p != UNKNOWN_PLUGIN})

        self._configured_sections = set(configured)
        self._plugin_of_section = remembered | configured
        self._sections_by_folded_name = {}
        for name in self._plugin_of_section:
            self._sections_by_folded_name.setdefault(name.casefold(), []).append(name)
        for names in self._sections_by_folded_name.values():
            if len(names) > 1 and self._configured_sections.issuperset(names):
                logger.error(
                    f'Plugin configuration sections {", ".join(names)} differ in upper/lower case only. Items reach '
                    f'them by the exact spelling only. Rename them, SmartHomeNG 3.0 will not accept such names'
                )

    def plugins_without_default_instance(self) -> dict[str, list[str]]:
        """
        Return the loaded plugins that have named instances only although no section is marked as default instance

        No instance of these plugins reads item attributes without ``@``, unless the item's ``instance`` names it.

        :return: names of the configured sections, including disabled ones, by plugin name
        """
        loaded: set[str] = set()
        with_default = set(self._plugins_with_default)
        for plugin in self.return_plugins():
            section = self.find_section(plugin.get_configname()) if isinstance(plugin, SmartPlugin) else None
            if section is None:
                continue
            loaded.add(section.plugin)
            if plugin.get_instance_name() == '':
                with_default.add(section.plugin)
        sections: dict[str, list[str]] = {}
        for name, plugin in self._plugin_of_section.items():
            if name in self._configured_sections and plugin in loaded - with_default:
                sections.setdefault(plugin, []).append(name)
        return sections

    def _load_remembered_sections(self) -> dict[str, str]:
        """
        Return the plugin names of the sections seen so far by section name, empty if they cannot be read
        """
        if self._sections_file is None:
            return {}
        data = shyaml.yaml_load(self._sections_file, ignore_notfound=True)
        if not isinstance(data, dict):
            return {}
        return {name: plugin for name, plugin in data.items() if isinstance(name, str) and isinstance(plugin, str)}

    def _remember_sections(self, sections: dict[str, str]) -> None:
        """
        Replace the remembered sections and save them if they changed

        :param sections: plugin names by section name
        """
        if sections == self._remembered_sections:
            return
        self._remembered_sections = sections
        if self._sections_file is None:
            return
        try:
            shyaml.yaml_save(self._sections_file, sections)
        except OSError as e:
            logger.warning(f'The names of the plugin sections cannot be saved to {self._sections_file}: {e}')

    @classmethod
    def _class_override(cls, plg_conf: dict) -> tuple[str, str]:
        """
        Return ``(class_name, class_path)`` of a plugin.yaml section; both are empty unless overriding is allowed

        :param plg_conf: loaded section of the plugin.yaml
        """
        if not cls._allow_class_override:
            return '', ''
        return plg_conf.get(KEY_CLASS_NAME, ''), plg_conf.get(KEY_CLASS_PATH, '')

    @classmethod
    def _section_plugin_name(cls, plg_conf: dict) -> str:
        """
        Return the plugin name of a plugin.yaml section

        :param plg_conf: loaded section of the plugin.yaml
        :return: lower case plugin name, or 'unknown' if the section does not define ``plugin_name``
        """
        return str(plg_conf.get('plugin_name') or cls._class_override(plg_conf)[0] or UNKNOWN_PLUGIN).lower()

    @staticmethod
    def _is_default_section(plg_conf: dict) -> bool:
        """
        Return True if a plugin.yaml section is marked as default instance

        The marks are ``instance: default`` and ``default_instance``, unless the latter has a false value.

        :param plg_conf: loaded section of the plugin.yaml
        """
        if plg_conf.get(KEY_INSTANCE) == INSTANCE_DEFAULT:
            return True
        if KEY_DEFAULT_INSTANCE not in plg_conf:
            return False
        value = plg_conf[KEY_DEFAULT_INSTANCE]
        return value is None or Utils.to_bool(value, True)

    @staticmethod
    def _is_section_enabled(plg_conf: dict) -> bool:
        """
        Return False if a plugin.yaml section is switched off with ``plugin_enabled: false``

        :param plg_conf: loaded section of the plugin.yaml
        """
        return str(plg_conf.get('plugin_enabled', None)).lower() != 'false'

    def _get_instancename(self, plg_name: str, plg_conf: dict):
        """
        Returns the instance name for the given plugin

        :param plg_name: section of the plugin.yaml for the current plugin
        :type plg_name: str
        :param plg_conf: loaded section of the plugin.yaml for the current plugin
        :type plg_conf: dict

        :return: instance name
        :rtype: str
        """
        # handle legacy instance naming - deprecated, to be removed later
        if self._sh._legacy_instances:
            instance = ''
            if KEY_INSTANCE in plg_conf:
                instance = plg_conf[KEY_INSTANCE].strip()
                if instance == 'default':
                    instance = ''
            return instance

        count = self._plugins_count.get(self._section_plugin_name(plg_conf), 0)

        # rewrite should retain prior instance naming, but enable
        # "automagic instances" if nothing is explicitly given

        # first priority: manual default setting -- or no setting and single plugin use (use no instance name)
        # we retain "instance: default" as the only recognized use of "instance:" now
        if self._is_default_section(plg_conf):
            return ''
        if count == 1:
            return ''

        # second priority: no manual settings, multiple sections, enabled or not (use section name)
        if count >= 1:
            return plg_name

        # we should not get here - we counted wrong or this is called after new plugins are loaded on the fly
        logger.warning(
            f'lib.plugins._get_instancename got a plugin usage count of 0 for plugin {plg_name} ({plg_conf.get("plugin_name", "unknown")}). This should never happen.'
        )
        # don't set instance, this isn't sensible anyway
        return ''

    def _test_duplicate_pluginconfiguration(self, plugin, classname, instance):
        """
        Returns True, if a plugin instance of the classname is already loaded by another configuration section

        :param plugin: Name of the configuration
        :param classname: Name of the class to check
        :type plugin: str
        :type classname: str

        :return: True, if plugin is already loaded
        :rtype: bool
        """
        # give a warning if a plugin uses the same class and instance twice (due to a copy & paste error)
        duplicate = False
        for p in self._plugins:
            if p.get_instance_name() == instance:
                for t in self._all_threads():
                    if t.plugin == p:
                        if t.plugin.__class__.__name__ == classname:
                            duplicate = True
                            prev_plugin = t.name
                            logger.warning(
                                f"Plugin section '{plugin}' uses same class '{p.__class__.__name__}' and instance '{'default' if instance == '' else instance}' as plugin section '{prev_plugin}'"
                            )
                            break
        return duplicate

    def __iter__(self):
        for plugin in self._plugins:
            yield plugin

    def get_loaded_plugins(self):
        """
        Returns a list with the names of all loaded plugins

        if multiple instances of a plugin are loaded, the plugin name is returned only once

        :return: list of plugin names
        :rtype: list
        """
        plgs = []
        for plugin in self._plugins:
            plgname = plugin.get_shortname()
            if plgname not in plgs:
                plgs.append(plgname)
        return sorted(plgs)

    def get_loaded_plugin_instances(self):
        """
        Returns a list of tuples of all loaded plugins with the plugin name and the instance name

        :return: list of (plugin name, instance name)
        :rtype: list of tuples
        """
        plgs = []
        for plugin in self._plugins:
            plgname = plugin.get_shortname()
            insname = plugin.get_instance_name()
            plgs.append((plgname, insname))
        return sorted(plgs)

    def _get_plugin_conf_filename(self):
        """
        Returns the name of the logic configuration file
        """
        return self._plugin_conf_filename

    # ------------------------------------------------------------------------------------
    #   Following (static) methods of the class Plugins implement the API for plugins in shNG
    # ------------------------------------------------------------------------------------

    @staticmethod
    def get_instance():
        """
        Returns the instance of the Plugins class, to be used to access the plugin-api

        Use it the following way to access the api:

        .. code-block:: python

            from lib.plugin import Plugins

            plugins = Plugins.get_instance()

            # to access a method (eg. xxx()):
            plugins.xxx()


        :return: logics instance
        :rtype: object of None
        """
        return _plugins_instance

    def get(self, plugin_name, instance=None):
        """
        Get plugin object by plugin name and instance (optional)

        :param plugin_name: name of the plugin (not the plugin configuration)
        :param instance: name of the instance of the plugin (optional)

        :return: plugin object
        """
        if instance is None:
            return self._plugindict.get(plugin_name)
        return self._plugindict.get(plugin_name + '#' + instance)

    def __call__(self, config_name):
        """get plugin object by name"""
        return self.return_plugin(config_name)

    def return_plugin(self, configname):
        """
        Returns (the object of) one loaded smartplugin with given configname

        :param name: name of the plugin to get
        :type name: str

        :return: object of the plugin
        :rtype: object
        """
        for plugin in self._plugins:
            try:
                if plugin.get_configname() == configname:
                    return plugin
            except Exception:
                pass

    def return_plugins(self):
        """
        Returns each of all loaded plugins (including instances)

        :return: list of plugin names
        :rtype: list
        """

        for plugin in self._plugins:
            yield plugin

    def get_logic_parameters(self):
        """
        Returns the definitions of all logic parameters of all loaded plugins

        :return: definitions sorted by parameter name, with the name of the plugin as additional key ``plugin``
        :rtype: collections.OrderedDict
        """
        logic_parameters = {}
        for plugin in self._plugins:
            for param, definition in (plugin._metadata.logic_parameters or {}).items():
                logic_parameters[param] = json.loads(json.dumps(definition or {}))
                logic_parameters[param]['plugin'] = plugin.get_shortname()
                logger.debug(f'Plugins.get_logic_parameters(): {param} = {logic_parameters[param]}')

        return collections.OrderedDict(sorted(logic_parameters.items()))

    def load_plugin(self, configname: str, conf: dict, even_if_disabled: bool = False) -> bool:
        """
        load plugin for given section with given config

        :param configname: name of the section in etc/plugin.yaml
        :param conf: content of the section
        :param even_if_disabled: if True, load the plugin also if the section has ``plugin_enabled: false``
        :return: True if plugin was loaded successfully, False if not (also if it is disabled)
        """
        section = copy.deepcopy(conf)
        package = self._class_override(conf)[1] or f'{DIR_PLUGINS}.{self._section_plugin_name(conf)}'
        with collect_load_errors('lib', package) as errors:
            try:
                loaded = self._load_plugin(configname, conf, even_if_disabled)
            except Exception as e:
                self._set_failure(configname, FailurePhase.LOAD, describe_exception(e))
                raise
        if loaded:
            self._failures.pop(configname, None)
            self._loaded_sections[configname] = section
        elif even_if_disabled or self._is_section_enabled(conf):
            self._set_failure(configname, FailurePhase.LOAD, errors.reason)
        return loaded

    def get_failure(self, configname: str) -> PluginFailure | None:
        """
        Return why the plugin of a section could not be loaded or started the last time this was tried

        :param configname: name of the section in etc/plugin.yaml
        :return: the failure, None if the last attempt succeeded, there was none or the plugin was unloaded since
        """
        return self._failures.get(configname)

    def _set_failure(self, configname: str, phase: FailurePhase, reason: str) -> None:
        """
        Remember the failure of a plugin

        :param configname: name of the section in etc/plugin.yaml
        :param phase: what the plugin failed at
        :param reason: error message
        """
        self._failures[configname] = PluginFailure(phase, reason, time.time())

    def changed_settings(self, configname: str, conf: dict) -> set[str]:
        """
        Tell which settings of a loaded plugin differ from the given ones

        :param configname: name of the section in etc/plugin.yaml
        :param conf: content of the section, as returned by :meth:`refresh_plugin_config`
        :return: names of the settings which only take effect when the plugin is loaded again, empty if it is not
            loaded; switching the section on or off does not count
        """
        loaded = self._loaded_sections.get(configname)
        if loaded is None:
            return set()
        missing = object()
        names = (loaded.keys() | conf.keys()) - {'plugin_enabled'}
        return {name for name in names if loaded.get(name, missing) != conf.get(name, missing)}

    def run_plugin(self, plugin: SmartPlugin) -> None:
        """
        Call ``run()`` of a loaded plugin and remember whether it failed

        :param plugin: the plugin to start
        :raises Exception: the exception raised by ``run()``
        """
        try:
            plugin.run()
        except Exception as e:
            self._set_failure(plugin.get_configname(), FailurePhase.START, describe_exception(e))
            raise
        self._failures.pop(plugin.get_configname(), None)

    def _load_plugin(self, configname: str, conf: dict, even_if_disabled: bool) -> bool:
        """
        Do the work of :meth:`load_plugin`, with the same parameters and return value
        """
        logger.debug(f'Attempting to load plugin "{conf.get("plugin_name", "(unknown)")}" from section {configname}')
        if not self._allow_class_override and (KEY_CLASS_NAME in conf or KEY_CLASS_PATH in conf):
            logger.warning(
                f"Plugin section '{configname}': '{KEY_CLASS_NAME}' and '{KEY_CLASS_PATH}' are not supported any more and are ignored, use 'plugin_name'"
            )
        plugin_name, self.meta = self._get_pluginname_and_metadata(configname, conf)
        self._sh.shng_status['details'] = plugin_name  # Namen des Plugins übertragen

        # test if plugin defines item attributes
        item_attributes = self.meta.itemdefinitions
        if item_attributes is not None:
            attribute_keys = list(item_attributes.keys())
            for attribute_name in attribute_keys:
                self._sh.items.add_plugin_attribute(plugin_name, attribute_name, item_attributes[attribute_name])

        # test if plugin defines item attribute prefixes (e.g. stateengine)
        item_attribute_prefixes = self.meta.itemprefixdefinitions
        if item_attribute_prefixes is not None:
            attribute_prefixes_keys = list(item_attribute_prefixes.keys())
            for attribute_prefix in attribute_prefixes_keys:
                self._sh.items.add_plugin_attribute_prefix(
                    plugin_name, attribute_prefix, item_attribute_prefixes[attribute_prefix]
                )

        # Test if plugin defines item structs
        item_structs = self.meta.itemstructs
        if item_structs is not None:
            struct_keys = list(item_structs.keys())
            for struct_name in struct_keys:
                self._sh.items.add_struct_definition(plugin_name, struct_name, item_structs[struct_name])

        # Test if plugin is disabled
        if not (even_if_disabled or self._is_section_enabled(conf)):
            logger.info(
                f'Section {configname} (plugin_name {conf.get("plugin_name", "unknown")}) is disabled - plugin not loaded'
            )
        elif (
            self.meta.test_shngcompatibility()
            and self.meta.test_pythoncompatibility()
            and self.meta.test_sdpcompatibility()
        ):
            classname, classpath = self._get_classname_and_classpath(conf, plugin_name)
            if (classname == '') and (classpath == ''):
                logger.error(f'Plugins, section {configname}: plugin_name is not defined')
            elif classname == '':
                logger.error(f'Plugins, section {configname}: classname is not defined in the metadata')
            elif classpath == '':
                logger.error(f'Plugins, section {configname}: plugin_name is not defined')
            else:
                args = self._get_conf_args(conf)
                instance = self._get_instancename(configname, conf).lower()
                try:
                    plugin_version = self.meta.pluginsettings.get('version', 'ersion unknown')
                    plugin_version = 'v' + plugin_version
                except Exception:
                    plugin_version = 'version unknown'
                self._test_duplicate_pluginconfiguration(configname, classname, instance)
                os.chdir((self._sh._base_dir))
                self._forget_outdated_code(classpath)
                try:
                    try:
                        plugin_thread = PluginWrapper(
                            self._sh, configname, classname, classpath, args, instance, self.meta, self._configfile
                        )
                    finally:
                        self._imported_code.remember(classpath)
                    if plugin_thread._init_complete:
                        try:
                            try:
                                startorder = self.meta.pluginsettings.get('startorder', 'normal').lower()
                            except Exception as e:
                                logger.warning(
                                    f'Plugin {str(classpath).split(".")[1]} error on getting startorder: {e}'
                                )
                                startorder = 'normal'
                            self._plugins.append(plugin_thread.plugin)  # type: ignore (plugin is set via eval)
                            # dict to get a handle to the plugin code by plugin name:
                            if self._plugindict.get(classpath.split('.')[1], None) is None:
                                # plugin not yet in plugindict
                                self._plugindict[classpath.split('.')[1]] = plugin_thread.plugin  # type: ignore
                            self._plugindict[classpath.split('.')[1] + '#' + instance] = plugin_thread.plugin  # type: ignore
                            if startorder == 'early':
                                self.threads_early.append(plugin_thread)
                            elif startorder == 'late':
                                self.threads_late.append(plugin_thread)
                            else:
                                self._threads.append(plugin_thread)
                            if instance == '':
                                logger.info(
                                    f"Initialized plugin '{str(classpath).split('.')[1]}' from section '{configname}'"
                                )
                            else:
                                logger.info(
                                    f"Initialized plugin '{str(classpath).split('.')[1]}' instance '{instance}' from section '{configname}'"
                                )
                            self._parse_existing_items(plugin_thread.plugin)
                            return True
                        except Exception as e:
                            logger.warning(
                                f"Plugin '{str(classpath).split('.')[1]}' from section '{configname}' not loaded - exception {e}"
                            )
                            self._discard_plugin(plugin_thread.plugin)
                except Exception as e:
                    logger.exception(
                        f"Plugin '{str(classpath).split('.')[1]}' {plugin_version} from section '{configname}'\nException: {e}\nrunning SmartHomeNG {self._sh.version} / plugins {self._sh.plugins_version}"
                    )
        return False

    def _parse_existing_items(self, plugin) -> None:
        """
        Call parse_item() on plugin for every item that already exists in the
        item tree. Needed when a plugin is (re-)loaded after the item tree has
        already been built — e.g. a plugin loaded at runtime, or a plugin being
        reloaded — so it doesn't miss items it would normally see during the
        regular startup sequence (items loaded, then plugins parse them).

        An item the plugin fails on is logged and skipped, like for items created
        while the plugin is loaded.

        :param plugin: the plugin instance to parse existing items for
        """
        # lib.item imports this module
        from lib.item._internal._lifecycle import bind_to_plugin

        for item in self._sh.items.return_items():
            bind_to_plugin(item, plugin, log=logger)

    def _discard_plugin(self, plugin: SmartPlugin) -> None:
        """
        Undo everything a plugin registered before loading it failed: schedulers, item bindings and references

        :param plugin: the plugin instance that is not going to be used
        """
        # without super().__init__() the plugin's item and scheduler data are shared with other plugins
        if getattr(plugin, '_smartplugin_super_init_done', False):
            plugin.scheduler_remove_all()
            for item in plugin.get_item_list():
                try:
                    plugin.remove_item(item)
                except Exception as e:
                    logger.warning(f"Plugin '{plugin.get_configname()}': error on releasing item {item}: {e}")
                for trigger in list(item.get_method_triggers()):
                    if getattr(trigger, '__self__', None) is plugin:
                        item.remove_method_trigger(trigger)
        self._remove_references(plugin)

    def _remove_references(self, plugin: SmartPlugin) -> None:
        """
        Remove a plugin from the lists of plugins and threads, from the plugin dict and from ``sh`` and ``sh.plugins``

        :param plugin: the plugin instance to forget
        """
        for thread_list in (self._threads, self.threads_early, self.threads_late):
            thread_list[:] = [thread for thread in thread_list if thread.plugin is not plugin]
        self._plugins[:] = [loaded for loaded in self._plugins if loaded is not plugin]
        for key in [key for key, loaded in self._plugindict.items() if loaded is plugin]:
            del self._plugindict[key]

        configname = plugin.get_configname()
        remove_plugin_alias(self._sh, configname, plugin)
        if getattr(self, configname, None) is plugin:
            try:
                delattr(self, configname)
            except Exception as e:
                logger.warning(f'error on removing {configname} ref from {self}: {e}')

    def unload_plugin(self, configname: str) -> bool:
        """
        Unloads (the object of) one loaded plugin with given configname

        :param name: name of the plugin to unload
        :type name: str

        :return: success or failure
        :rtype: bool
        """
        logger.info('unload_plugin -------------------------------------------------')

        myplugin = self.return_plugin(configname)
        if not myplugin:
            logger.warning(f'Plugin {configname} not found, aborting')
            return False

        instance = myplugin.get_instance_name()
        plgname = myplugin.get_shortname()

        try:
            if myplugin.alive:
                myplugin.stop()

            logger.info('unload_plugin: configname = {}, myplugin = {}'.format(configname, myplugin))

            logger.debug('Plugins._plugins ({}) = {}'.format(len(self._plugins), self._plugins))
            logger.debug('Plugins._threads ({}) = {}'.format(len(self._threads), self._threads))

            # execute de-initialization code of the plugin
            myplugin.deinit()

            self._remove_references(myplugin)
            logger.debug('Plugins._plugins nach remove ({}) = {}'.format(len(self._plugins), self._plugins))
            logger.debug('Plugins._threads nach remove ({}) = {}'.format(len(self._threads), self._threads))

            myplugin_address = id(myplugin)
            logger.debug(f'myplugin sizeof       = {sys.getsizeof(myplugin)}')
            logger.debug(f'myplugin refcnt       = {PyObject.from_address(myplugin_address).refcnt}')
            logger.debug(f'myplugin referrer     = {gc.get_referrers(myplugin)}')
            logger.debug(f'myplugin referrer cnt = {len(gc.get_referrers(myplugin))}')
            for r in gc.get_referrers(myplugin):
                logger.debug(
                    'myplugin referrer     = {} / {} / {}'.format(r, namestr(r, globals()), namestr(r, locals()))
                )
            gc.collect()
            logger.debug(f'myplugin referrer cnt2= {len(gc.get_referrers(myplugin))}')

            # remove objects itselves
            del myplugin
            self._failures.pop(configname, None)
            self._loaded_sections.pop(configname, None)

            try:
                logger.debug(f'myplugin refcnt nach del    = {PyObject.from_address(myplugin_address).refcnt}')
            except Exception:
                pass

            # 'myplugin' was deleted above, so this will always raise an exception. Might as well skip it outright...
            # try:
            #     logger.info(f'myplugin referrer cnt = {len(gc.get_referrers(myplugin))}')
            #     for r in gc.get_referrers(myplugin):
            #         logger.info(f'myplugin referrer     = {r}')
            # except Exception:
            #     pass

            logger.debug(f'Plugins._plugins nach del ({len(self._plugins)}) = {self._plugins}')
            logger.debug(f'Plugins._threads nach del ({len(self._threads)}) = {self._threads}')

            return True
        except Exception as e:
            logger.error(
                f'While unloading plugin {configname} ({plgname}#{instance}), the following error occurred: {e}'
            )
            return False

    def reload_plugin(self, configname: str) -> bool:
        """
        attempt to reload plugin code

        The plugin is unloaded, its code reloaded and the plugin loaded again. If it was running, it is restarted.

        All instances of a multi-instance plugin share their code, so all of them are replaced: they are
        unloaded in reverse order of their configuration sections, the code is reloaded once, and they are
        loaded (and, if they were running, started) again in configuration order. Instances that were not loaded stay
        unloaded, loaded ones are loaded again even if their section has been disabled meanwhile.

        :param configname: name of the plugin's section in etc/plugin.yaml; any instance of a multi-instance plugin
        :return: True if every instance was reloaded
        """
        logger.warning(f'Reloading plugin {configname}, step 1: get/check data')

        myplugin = self.return_plugin(configname)
        if not myplugin:
            logger.info(f'Plugin {configname} not found, aborting')
            return False

        mymodule = myplugin.__module__
        classpath = myplugin._classpath
        del myplugin

        # read plugin configuration (from etc/plugin.yaml)
        _conf = self.refresh_plugin_config().conf
        if _conf == {}:
            logger.warning(f'Reading plugin config {self._configfile} returned no data, check config')
            return False

        group = [
            name
            for name in _conf
            if name == configname or getattr(self.return_plugin(name), '__module__', None) == mymodule
        ]
        was_alive = {name: self.return_plugin(name).alive for name in group}
        for name in group:
            plg_conf = _conf.get(name)
            if plg_conf is None or 'plugin_name' not in plg_conf:
                logger.warning(f'No usable config section {name} found, check config')
                return False

        logger.info(f'Reloading plugin {configname}, step 2: unload plugin instances {group}')
        unloaded = []
        for name in reversed(group):
            if not self.unload_plugin(name):
                logger.warning(f'Reloading plugin {configname}: unload_plugin({name}) failed, aborting reload')
                self._restore_plugins(reversed(unloaded), _conf, was_alive)
                return False
            unloaded.append(name)

        logger.info(f'Reloading plugin {configname}, step 3: reload plugin code')
        with collect_load_errors('lib') as errors:
            reimported = self._reimport_modules(classpath, mymodule)
        if not reimported:
            logger.warning(f'Reloading plugin {configname}: error reloading plugin code')
            for name in group:
                self._set_failure(name, FailurePhase.LOAD, errors.reason)
            return False

        logger.info(f'Reloading plugin {configname}, step 4: load plugin')
        success = self._restore_plugins(group, _conf, was_alive)

        # lib.item imports this module
        from lib.item._internal._instance import report_unread_attributes

        report_unread_attributes(self._sh.items.return_items())
        return success

    def _restore_plugins(self, confignames, conf: dict, was_alive: dict) -> bool:
        """
        Loads the given plugin sections, in the given order, and starts those that were running.

        load_plugin() already calls _parse_existing_items() itself on success - a second, explicit call
        used to double-register every matching item's trigger on the same instance.

        :param confignames: names of the sections to load
        :param conf: content of etc/plugin.yaml
        :param was_alive: per section name, whether the plugin was running before it was unloaded
        :return: True if every plugin was loaded
        """
        success = True
        for name in confignames:
            if not self.load_plugin(name, conf[name], even_if_disabled=True):
                logger.warning(f'Reloading plugin {name}: load_plugin failed')
                success = False
            elif was_alive[name]:
                logger.info(f'Reloading plugin {name}, step 5: start plugin')
                self.start_plugin(name)
        return success

    def _forget_outdated_code(self, classpath: str) -> None:
        """
        Forgets the imported code of a plugin if its files changed, so that it is read from disk.

        Code in use by a loaded instance is kept: all instances of a plugin share it.

        :param classpath: the plugin's package path (e.g. 'plugins.hue2')
        """
        in_use = any(f'{plugin._classpath}.'.startswith(f'{classpath}.') for plugin in self._plugins)
        if not in_use and self._imported_code.is_changed(classpath):
            self._forget_modules(classpath, classpath)
            invalidate_caches()

    @staticmethod
    def _forget_modules(classpath: str, mymodule: str):
        """
        Removes a plugin's package, all its submodules and mymodule from sys.modules, so they are imported anew.

        :param classpath: the plugin's package path (e.g. 'plugins.hue2')
        :param mymodule: the module the plugin's class is defined in, may be outside of classpath
        """
        for name in list(sys.modules):
            if name in (classpath, mymodule) or name.startswith(classpath + '.'):
                del sys.modules[name]

    def _reimport_modules(self, classpath: str, mymodule: str) -> bool:
        """
        Imports a plugin's code from disk again, including all submodules of its package.

        The modules are imported anew instead of being passed to importlib.reload(): that works for any order and
        for circular imports, and submodules that no longer exist are gone. No instance of the plugin may be loaded.

        If the import fails, nothing of the plugin stays imported: a later load_plugin() uses the code on disk then.

        :param classpath: the plugin's package path (e.g. 'plugins.hue2')
        :param mymodule: the module the plugin's class is actually defined
            in - usually the same as classpath, but may be a submodule of it
        :return: True if the plugin's code was imported
        """
        self._forget_modules(classpath, mymodule)
        invalidate_caches()
        try:
            import_module(mymodule)
        except Exception as e:
            logger.warning(f'_reimport_modules: error importing {mymodule}: {e}')
            self._forget_modules(classpath, mymodule)
            return False
        return True

    def _all_threads(self) -> list['PluginWrapper']:
        """
        Return the threads of all loaded plugins in start order

        ``threads_early`` and ``threads_late`` hold the plugins with that startorder that were loaded at runtime.
        """
        return self.threads_early + self._threads + self.threads_late

    def start(self):
        """Start all loaded plugins, each in its own thread"""
        logger.info('Start plugins')
        for plugin in self._all_threads():
            instance = plugin.get_implementation().get_instance_name()
            if instance != '':
                instance = ", instance '" + instance + "'"
            logger.debug(f"Starting plugin '{plugin.get_implementation().get_shortname()}'{instance}")
            plugin.start()
        logger.info('Start of plugins finished')

    def stop(self):
        """Stop all loaded plugins in reverse start order"""
        logger.info('Stop plugins')
        for plugin in reversed(self._all_threads()):
            instance = plugin.get_implementation().get_instance_name()
            if instance != '':
                instance = ", instance '" + instance + "'"
            logger.debug(f"Stopping plugin '{plugin.get_implementation().get_shortname()}'{instance}")
            try:
                plugin.stop()
            except Exception as e:
                logger.warning(
                    f"Error while stopping plugin '{plugin.get_implementation().get_shortname()}'{instance}': {e}"
                )
        logger.info('Stop of plugins finished')

    def start_plugin(self, configname: str) -> bool:
        """
        Starts an already-loaded plugin via its dedicated PluginWrapper
        thread - the same path bulk startup uses - instead of calling the
        plugin's run() directly on the caller's thread.

        :param configname: name of the plugin configuration section
        :return: True if the thread was started, False otherwise
        """
        thread = self.get_pluginthread(configname)
        if thread is None:
            logger.warning(f'start_plugin: no thread found for {configname}, plugin not loaded?')
            return False
        # a Thread may only ever be started once - ident is set the moment
        # start() is called and, unlike is_alive(), stays set after the
        # thread finishes, so it correctly distinguishes "never started"
        # from "already ran (and possibly already finished)"
        if thread.ident is not None:
            logger.warning(f'start_plugin: {configname} has already been started')
            return False
        thread.start()
        return True

    def get_pluginthread(self, configname):
        """
        Returns one plugin with given name

        :return: Thread object for the given plugin name
        :rtype: object
        """
        for thread in self._all_threads():
            if thread.name == configname:
                return thread


def _log_removal_state(meta: Metadata, plg_section: str, plugin_name: str) -> None:
    """Log a warning if the metadata marks the plugin as deprecated or defunct (both are removed with the release after this one)."""
    state = meta.get_string('state')
    if state == 'deprecated':
        logger.warning(
            f"Plugin '{plugin_name}' (section '{plg_section}') is deprecated and will be removed with the next "
            'release. Consider to use a replacement instead'
        )
    elif state == 'defunct':
        logger.warning(
            f"Plugin '{plugin_name}' (section '{plg_section}') is defunct: it does not work anymore and will be "
            'removed with the next release. Remove it from the plugin configuration'
        )


class PluginWrapper(threading.Thread):
    """
    Wrapper class for loading plugins

    :param smarthome: Instance of the smarthome master-object
    :param plg_section: Section name in plugin configuration file (etc/plugin.yaml)
    :param classname: Name of the (main) class in the plugin
    :param classpath: Path to the Python file containing the class
    :param args: Parameter as specified in the configuration file (etc/plugin.yaml)
    :param instance: Name of the instance of the plugin
    :param meta:
    :type samrthome: object
    :type plg_section: str
    :type classname: str
    :type classpath: str
    :type args: dict
    :type instance: str
    :type meta: object
    """

    def __init__(
        self,
        smarthome,
        plg_section: str,
        classname: str,
        classpath: str,
        args: dict,
        instance: str,
        meta: Metadata,
        configfile: str,
    ):
        """
        Initialization of wrapper class
        """
        logger.debug(f'PluginWrapper __init__: Section {plg_section}, classname {classname}, classpath {classpath}')
        threading.Thread.__init__(self, name=plg_section)

        self._sh = smarthome
        self._init_complete = False
        self.meta = meta
        _log_removal_state(meta, plg_section, classpath.split('.')[1])

        module = None

        try:
            if self._has_unmet_references(plg_section, classpath):
                return
            # exec("import {0}".format(classpath))
            module = import_module(classpath)
        except ImportError as e:
            logger.error(f"Plugin '{plg_section}' error importing Python package: {e}")
            logger.error(f"Plugin '{plg_section}' initialization failed, plugin not loaded")
            return
        except Exception as e:
            logger.exception(f"Plugin '{plg_section}' exception during import: {e}")
            logger.error(f"Plugin '{plg_section}' initialization failed, plugin not loaded")
            return
        if not module:
            logger.error(f"Plugin '{plg_section}' import didn't return a module.")
            logger.error(f"Plugin '{plg_section}' initialization failed, plugin not loaded")
            return
        cls = getattr(module, classname)
        if not cls:
            logger.error(
                f"Plugin '{plg_section}' errorclass name '{classname}' defined in metadata, but not found in plugin code"
            )
            return

        if not (isinstance(cls, type) and issubclass(cls, SmartPlugin)):
            logger.error(
                f"Plugin '{plg_section}': class '{classname}' is not derived from SmartPlugin (classic plugins are not supported)"
            )
            logger.error(f"Plugin '{plg_section}' initialization failed, plugin not loaded")
            return

        try:
            # exec("self.plugin = {0}.{1}.__new__({0}.{1})".format(classpath, classname))
            self.plugin = cls.__new__(cls)
        except Exception as e:
            logger.error(f"Plugin '{plg_section}' initialization failed: {e}")
            logger.error(f"Plugin '{plg_section}' not loaded")
            return

        # load plugin-specific translations
        self._ptrans = translation.load_translations(
            'plugin', classpath.replace('.', '/'), 'plugin/' + classpath.split('.')[1]
        )

        # initialize attributes of the newly created plugin object instance
        self.get_implementation()._configfilename = configfile
        self.get_implementation()._set_configname(plg_section)
        self.get_implementation()._set_shortname(str(classpath).split('.')[1])
        self.get_implementation()._classpath = classpath
        self.get_implementation()._set_classname(classname)
        if self.get_implementation().ALLOW_MULTIINSTANCE is None:
            self.get_implementation().ALLOW_MULTIINSTANCE = self.meta.get_bool('multi_instance')
        if instance != '':
            logger.debug(f'set plugin {plg_section} instance to {instance}')
            self.get_implementation()._set_instance_name(instance)

        # Customized logger instance for plugin to append name of plugin instance to log text
        global _SH
        _SH = self._sh
        self.get_implementation().logger = PluginLoggingAdapter(
            logging.getLogger(classpath), {'plugininstance': self.get_implementation().get_loginstance()}
        )
        self.get_implementation()._set_sh(smarthome)
        self.get_implementation()._set_plugin_dir(
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), classpath.replace('.', os.sep))
        )
        self.get_implementation()._plgtype = self.meta.get_string('type')
        self.get_implementation().metadata = self.meta
        self.get_implementation()._itemlist = []

        try:
            self._init_plugin(plg_section, classname, classpath, args, instance, module)
        except Exception:
            self._discard_plugin()
            raise
        if not self._init_complete:
            self._discard_plugin()

    def _has_unmet_references(self, plg_section: str, classpath: str) -> bool:
        """
        Log and report the URL requirements of the plugin's requirements.txt which are not installed.

        :param plg_section: name of the plugin section
        :param classpath: package of the plugin
        :return: True if the plugin must not be loaded
        """
        spec = find_spec(classpath)
        if spec is None or not spec.submodule_search_locations:
            return False
        directory = spec.submodule_search_locations[0]
        unmet = unmet_url_requirements(os.path.join(directory, 'requirements.txt'))
        for requirement in unmet:
            logger.error(f"Plugin '{plg_section}' requirement is not installed: {requirement}")
        if unmet:
            logger.error(f"Plugin '{plg_section}' initialization failed, plugin not loaded")
        return bool(unmet)

    def _discard_plugin(self) -> None:
        """Undo what the plugin registered before its initialization failed"""
        if _plugins_instance:
            _plugins_instance._discard_plugin(self.plugin)

    def _init_plugin(
        self, plg_section: str, classname: str, classpath: str, args: dict, instance: str, module: ModuleType
    ) -> None:
        """
        Check the parameters, run ``__init__()`` of the plugin and make it available as ``sh.<section>``

        ``self._init_complete`` tells whether the plugin can be used.

        :param plg_section: Section name in plugin configuration file (etc/plugin.yaml)
        :param classname: Name of the (main) class in the plugin
        :param classpath: Path to the Python file containing the class
        :param args: Parameter as specified in the configuration file (etc/plugin.yaml)
        :param instance: Name of the instance of the plugin
        :param module: Python module containing the class
        """
        smarthome = self._sh

        # get arguments defined in __init__ of plugin's class to self.args
        # exec("self.args = inspect.getfullargspec({0}.{1}.__init__)[0][1:]".format(classpath, classname))
        plg_class_args = inspect.getfullargspec(getattr(module, classname).__init__)[0][1:]

        # get list of argument used names, if they are defined in the plugin's class
        logger.debug(f"Plugin '{classname}': args = '{str(args)}'")

        # make kwargs dict for all args which are arguments to __init__
        kwargs = {name: args[name] for name in [name for name in plg_class_args if name in args]}

        self.get_implementation()._init_complete = False
        plugin_params, params_ok, hide_params = self.meta.check_parameters(args)
        if params_ok:
            # initialize parameters the new way: Define a dict within the instance
            self.get_implementation()._parameters = plugin_params
            self.get_implementation()._hide_parameters = hide_params
            self.get_implementation()._metadata = self.meta

            # initialize the loaded instance of the plugin
            self.get_implementation()._init_complete = True  # set to false by plugin, if an initalization error occurs

            # initialize the loaded instance of the plugin
            # exec("self.plugin.__init__(smarthome{0}{1})".format("," if len(arglist) else "", argstring))
            self.plugin.__init__(smarthome, **kwargs)

            # QA guard: detect plugins that skip super().__init__(), which
            # leaves them running on SmartPlugin/MqttPlugin's class-level
            # mutable-default fallbacks (shared across every plugin instance)
            # instead of proper instance-specific state. Work now, fail later:
            # just warn for now while the 3rd-party plugin fleet gets audited;
            # TODO/FIXME: once that audit is done, uncomment the line below to
            # actually refuse to run plugins that fail this check.
            if not getattr(self.get_implementation(), '_smartplugin_super_init_done', False):
                logger.warning(
                    f"Plugin '{classpath.split('.')[1]}' (section '{plg_section}') does not call "
                    f'super().__init__() from its own __init__() method - it is running on shared '
                    f'class-level default state instead of instance-specific state, which can leak '
                    f'data between plugin instances. Please fix the plugin.'
                )
                # self.get_implementation()._init_complete = False

        # set the initialization complete status for the wrapper instance
        self._init_complete = self.get_implementation()._init_complete
        if self.get_implementation()._init_complete:
            add_plugin_alias(smarthome, self.name, self.plugin)

            # new: make the plugin a method/function of the main plugins object
            # don't overwrite existing names
            global _plugins_instance
            if _plugins_instance:
                if not hasattr(_plugins_instance, self.name):
                    setattr(_plugins_instance, self.name, self.plugin)
                else:
                    if type(getattr(_plugins_instance, self.name)) is type(self.__init__):
                        logger.warning(
                            f'plugin identifier {self.name} colliding with sh.plugins method {self.name}(), not referencing in sh.plugins'
                        )
                    else:
                        logger.warning(
                            f'plugin identifier {self.name} colliding with sh.plugins attribute {self.name}, not referencing in sh.plugins'
                        )

            try:
                code_version = self.get_implementation().PLUGIN_VERSION
            except Exception:
                code_version = None  # if plugin code without version
            if self.meta.test_version(code_version):
                # set version in plugin instance (if not defined in code)
                if code_version is None:
                    self.get_implementation().PLUGIN_VERSION = self.meta.get_version()
                # set multiinstance in plugin instance (if not defined in code)
                try:
                    self.get_implementation().ALLOW_MULTIINSTANCE
                except Exception:
                    # logger.warning(f'self.meta.get_bool('multi_instance') = {self.meta.get_bool('multi_instance')}')
                    self.get_implementation().ALLOW_MULTIINSTANCE = self.meta.get_bool('multi_instance')
                    # logger.warning(f'get_implementation().ALLOW_MULTIINSTANCE = {self.get_implementation().ALLOW_MULTIINSTANCE}')
                if not self.get_implementation()._set_multi_instance_capable(self.meta.get_bool('multi_instance')):
                    logger.error(
                        f"Plugins: Loaded plugin '{plg_section}' ALLOW_MULTIINSTANCE differs between metadata ({self.meta.get_bool('multi_instance')}) and Python code ({self.get_implementation().ALLOW_MULTIINSTANCE})"
                    )
                logger.debug(
                    f"Plugins: Loaded plugin '{plg_section}' (class '{str(self.get_implementation().__class__.__name__)}') v{self.meta.get_version()}: {self.meta.get_mlstring('description')}"
                )
            if instance != '':
                logger.debug(f'set plugin {plg_section} instance to {instance}')
                self.get_implementation()._set_instance_name(instance)
        else:
            logger.error(f"Plugin '{classpath.split('.')[1]}' initialization failed, plugin not loaded")

    def run(self):
        """
        Starts this plugin instance
        """
        try:
            if _plugins_instance:
                _plugins_instance.run_plugin(self.plugin)
            else:
                self.plugin.run()
        except Exception as e:
            logger.exception(f"Plugin '{self.plugin.get_shortname()}' exception in run() method: {e}")

    def stop(self):
        """
        Stops this plugin instance
        """
        try:
            self.plugin.stop()
        except Exception as e:
            logger.exception(f"Plugin '{self.plugin.get_shortname()}' exception in stop() method: {e}")

    def get_name(self):
        """
        Returns the name of current plugin instance

        :return: name of the current plugin instance
        :rtype: str
        """
        return self.name

    def get_ident(self):
        """
        Returns the thread ident of current plugin instance

        :return: Thread identifier of current plugin instance
        :rtype: int
        """
        return self.ident

    def get_implementation(self):
        """
        Returns the implementation of current plugin instance

        :return: the current plugin instance
        :rtype: object
        """
        return self.plugin


# addition von smai:
class PluginLoggingAdapter(logging.LoggerAdapter):
    """
    Class to append name of plugin instance to log text

    This class is used by PluginWrapper to set up a logger for the SmartPlugin class
    """

    from lib.log import Logs

    def __init__(self, logger, extra):
        logging.LoggerAdapter.__init__(self, logger, extra)
        self.logger = logger

        logging.addLevelName(_SH.logs.NOTICE_level, 'NOTICE')
        logging.addLevelName(_SH.logs.DBGHIGH_level, 'DBGHIGH')
        logging.addLevelName(_SH.logs.DBGMED_level, 'DBGMED')
        logging.addLevelName(_SH.logs.DBGLOW_level, 'DBGLOW')
        logging.addLevelName(_SH.logs.DEVELOP_level, 'DEVELOP')
        return

    def notice(self, msg, *args, **kwargs):
        """Log ``msg`` at level NOTICE."""
        self._log_custom_level(_SH.logs.NOTICE_level, msg, args, kwargs)

    def develop(self, msg, *args, **kwargs):
        """Log ``msg`` at level DEVELOP."""
        self._log_custom_level(_SH.logs.DEVELOP_level, msg, args, kwargs)

    def dbghigh(self, msg, *args, **kwargs):
        """Log ``msg`` at level DBGHIGH."""
        self._log_custom_level(_SH.logs.DBGHIGH_level, msg, args, kwargs)

    def dbgmed(self, msg, *args, **kwargs):
        """Log ``msg`` at level DBGMED."""
        self._log_custom_level(_SH.logs.DBGMED_level, msg, args, kwargs)

    def dbglow(self, msg, *args, **kwargs):
        """Log ``msg`` at level DBGLOW."""
        self._log_custom_level(_SH.logs.DBGLOW_level, msg, args, kwargs)

    def _log_custom_level(self, level: int, msg, args: tuple, kwargs: dict) -> None:
        """
        Log through ``LoggerAdapter.log()`` like the standard levels, so ``process()`` adds prefix and extra.

        The record names the caller of the level method: ``stacklevel`` skips this helper and
        that method (logging's own frames are never counted).
        """
        kwargs['stacklevel'] = kwargs.get('stacklevel', 1) + 2
        self.log(level, msg, *args, **kwargs)

    def process(self, msg, kwargs):
        kwargs['extra'] = self.extra
        return f'{self.extra["plugininstance"]}{msg}', kwargs


# end addition von smai
