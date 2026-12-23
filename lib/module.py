#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
# Copyright 2017-       Martin Sinn                         m.sinn@gmx.de
#########################################################################
#  This file is part of SmartHomeNG
#
#  SmartHomeNG is free software: you can redistribute it and/or modifyNode.js Design Patterns - Second Edition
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
# - consolidate with plugin.py


"""
This library implements loading and starting of core modules of SmartHomeNG.

The methods of the class Modules implement the API for modules.
They can be used the following way: To call eg. **xxx()**, use the following syntax:

.. code-block:: python

        from lib.module import Modules

        modules = Modules.get_instance()

        # to access a method (eg. enable_logic()):
        moddules.xxx()

:Warning: This library is part of the core of SmartHomeNG. It **should not be called directly** from plugins!

"""

import logging

# import threading
import inspect
import os

import sys
import importlib

import lib.config
import lib.translation as translation
from lib.constants import KEY_CLASS_NAME, KEY_CLASS_PATH, KEY_INSTANCE, DIR_MODULES
from lib.utils import Utils
from lib.metadata import Metadata

logger = logging.getLogger(__name__)


_modules_instance = None  # Pointer to the initialized instance of the Modules class (for use by static methods)


class Modules:
    """
    Module loader class. Parses config file and creates an instance for each module.
    To start the modules, the start() method has to be called.

    :param smarthome: Instance of the smarthome master-object
    :param configfile: Basename of the module configuration file
    :type samrthome: object
    :type configfile: str
    """

    _modules = []
    _moduledict = {}

    def __init__(self, smarthome, configfile):
        self._sh = smarthome
        self._basedir = smarthome.get_basedir()
        #        self._sh._moduledict = {}

        global _modules_instance
        if _modules_instance is not None:
            import inspect

            curframe = inspect.currentframe()
            calframe = inspect.getouterframes(curframe, 4)
            logger.critical(
                f"A second 'modules' object has been created. There should only be ONE instance of class 'Modules'!!! Called from: {calframe[1][1]} ({calframe[1][3]})"
            )

        _modules_instance = self

        # read module configuration (from etc/module.yaml)
        _conf = lib.config.parse_basename(configfile, configtype='module')
        if _conf == {}:
            return

        for module in _conf:
            logger.debug(f'Modules, section: {module}')
            if not isinstance(_conf[module], dict):
                logger.error(f"Module configuration section '{module}' has no parameters, the section is ignored")
                continue
            module_name, self.meta = self._get_modulename_and_metadata(module, _conf[module])
            if module_name != '' and self.meta is not None:
                if self.meta.test_shngcompatibility() and self.meta.test_pythoncompatibility():
                    args = self._get_conf_args(_conf[module])
                    classname, classpath = self._get_classname_and_classpath(_conf[module], module_name)
                    if not self._test_duplicate_configuration(module, classname):
                        try:
                            self._load_module(module, classname, classpath, args)
                        except Exception as e:
                            logger.exception(f'Module {module} exception: {e}')
            else:
                logger.warning(f"Section '{module}' ignored")

        logger.info(f'Loaded Modules: {str(self.return_modules())}')

        # clean up (module configuration from module.yaml)
        del _conf  # clean up

        return

    def _get_modulename_and_metadata(self, module, mod_conf):
        """
        Return the actual module name and the metadata instance

        :param mod_conf: loaded section of the module.yaml for the actual module
        :type mod_conf: dict

        :return: module_name and metadata_instance
        :rtype: string, object
        """
        module_name = mod_conf.get('module_name', '').lower()
        meta = None
        if module_name != '':
            module_dir = os.path.join(self._sh.get_config_dir(DIR_MODULES), module_name)
            if os.path.isdir(module_dir):
                meta = Metadata(self._sh, module_name, 'module')
            else:
                logger.warning(f"Section '{module}': No module directory {module_dir} found")
        else:
            classpath = mod_conf.get(KEY_CLASS_PATH, '')
            if classpath != '':
                module_name = classpath.split('.')[len(classpath.split('.')) - 1].lower()
                logger.info(
                    f"Section '{module}': module_name '{module_name}' was extracted from classpath '{classpath}'"
                )
                meta = Metadata(self._sh, module_name, 'module', classpath)
            else:
                logger.info(f"Section '{module}': No attribute 'module_name' found in configuration")
        return (module_name, meta)

    def _get_conf_args(self, mod_conf):
        """
        Return the parameters/values for the actual module as args-dict

        :param mod_conf: loaded section of the module.yaml for the actual module
        :type mod_conf: dict

        :return: args = specified parameters and their values
        :rtype: dict
        """
        args = {}
        for arg in mod_conf:
            if arg != KEY_CLASS_NAME and arg != KEY_CLASS_PATH and arg != KEY_INSTANCE:
                value = mod_conf[arg]
                if isinstance(value, str):
                    value = f"'{value}'"
                args[arg] = value
        return args

    def _get_classname_and_classpath(self, mod_conf, module_name):
        """
        Returns the classname and the classpath for the actual module

        :param mod_conf: loaded section of the module.yaml for the actual module
        :param module_name: Module name (to be used, for building classpass, if it is not specified in the configuration
        :type mod_conf: dict
        :type module_name: str

        :return: classname, classpass
        :rtype: str, str
        """
        classname = self.meta.get_string('classname')
        if classname == '':
            classname = mod_conf.get(KEY_CLASS_NAME, '')
        try:
            classpath = mod_conf[KEY_CLASS_PATH]
        except KeyError:
            classpath = DIR_MODULES + '.' + module_name
        return (classname, classpath)

    def _test_duplicate_configuration(self, module, classname):
        """
        Returns True, if a module instance of the classname is already loaded by another configuration section

        :param module: Name of the configuration
        :param classname: Name of the class to check
        :type module: str
        :type classname: str

        :return: True, if module is already loaded
        :rtype: bool
        """
        # give a warning if a module uses the same class twice
        duplicate = False
        for m in self._modules:
            if m.__class__.__name__ == classname:
                duplicate = True
                logger.warning(
                    f"Modules, section '{module}': Multiple module instances of class '{classname}' detected, additional instance not initialized"
                )
        return duplicate

    @staticmethod
    def _unwrap_conf_string(value):
        """
        _get_conf_args() wraps original string config values as "'value'" (for the
        exec()-based call-string builder this method feeds). Undo that
        wrapping to recover the real string for use as an actual keyword argument
        value. Non-string values (bool/int/list/dict/... from YAML) pass through
        unchanged -- _get_conf_args() never wraps those.
        """
        if isinstance(value, str) and len(value) >= 2 and value[0] == "'" and value[-1] == "'":
            return value[1:-1]
        return value

    def _load_module(self, name, classname, classpath, args):
        """
        Module Loader. Loads one module defined by the parameters classname and classpath.
        Parameters defined in the configuration file are passed to this function as 'args'

        :param name: Section name in module configuration file (etc/module.yaml)
        :param classname: Name of the (main) class in the module
        :param classpath: Path to the Python file containing the class
        :param args: Parameter as specified in the configuration file (etc/module.yaml)
        :type name: str
        :type classname: str
        :type classpath: str
        :type args: dict

        :return: loaded module
        :rtype: object
        """

        enabled = Utils.strip_quotes(args.get('enabled', 'true').lower())
        if enabled == 'false':
            logger.warning(f"Not loading module {classname} from section '{name}': Module is disabled")
            return

        logger.info(f"Loading module '{name}': args = '{args}'")
        # Load an instance of the module
        try:
            module_obj = importlib.import_module(classpath)
        except Exception as e:
            logger.critical(f"Module '{name}' ({classpath}) exception during import of __init__.py: {e}")
            return None

        try:
            module_cls = getattr(module_obj, classname)
            loadedmodule = module_cls.__new__(module_cls)
        except Exception as e:
            logger.error(f"Module '{name}' ({classpath}) exception during initialization (__new__): {e}")
            return None

        # load module-specific translations
        translation.load_translations('module', classpath.replace('.', '/'), 'module/' + classpath.split('.')[1])
        #        translation.load_translations('global', classpath.replace('.', '/'), 'module/'+classpath.split('.')[1])

        # get arguments defined in __init__ of module's class
        try:
            self.args = inspect.getfullargspec(module_cls.__init__)[0][1:]
        except Exception as e:
            logger.critical(
                f"Module '{name}' exception during 'inspect.getfullargspec({classpath}.{classname}.__init__)[0][1:]': {e}"
            )
            return None
        # logger.notice("- self.args = '{self.args}'")

        # get list of argument used names, if they are defined in the module's class
        logger.info(f"Module '{classname}': args = '{str(args)}'")
        arglist = [n for n in self.args if n in args]

        loadedmodule._init_complete = False
        (module_params, params_ok, hide_params) = self.meta.check_parameters(args)
        if params_ok:
            if module_params != {}:
                # module_params values are already cast to their declared type by
                # check_parameters(), use them as-is
                init_kwargs = {n: module_params.get(n, '') for n in arglist}
            else:
                # no module metadata parameters declared: fall back to the raw config args
                init_kwargs = {n: self._unwrap_conf_string(args[n]) for n in arglist}

            # initialize parameters the new way: Define a dict within the instance
            loadedmodule._parameters = module_params
            loadedmodule._metadata = self.meta

            # initialize the loaded instance of the module
            loadedmodule._init_complete = True  # set to false by module, if an initalization error occurs
            loadedmodule.__init__(self._sh, **init_kwargs)

        if loadedmodule._init_complete:
            try:
                code_version = loadedmodule.version
            except AttributeError:
                code_version = None  # if module code without version
            if self.meta.test_version(code_version):
                logger.info(
                    f"Modules: Loaded module '{name}' (class '{str(loadedmodule.__class__.__name__)}') v{self.meta.get_version()}: {self.meta.get_mlstring('description')}"
                )
                self._moduledict[name] = loadedmodule
                self._modules.append(self._moduledict[name])
                return loadedmodule
            else:
                logger.error(f'Module {name} not started: Module version mismatch')
                return None
        else:
            logger.error(f"Modules: Module '{classpath.split('.')[1]}' initialization failed, module not loaded")
            return None

    # ------------------------------------------------------------------------------------
    #   Following (static) methods of the class Modules implement the API for modules in shNG
    # ------------------------------------------------------------------------------------

    @staticmethod
    def get_instance():
        """
        Returns the instance of the Modules class, to be used to access the modules-api

        Use it the following way to access the api:

        .. code-block:: python

            from lib.module import Modules

            modules = Modules.get_instance()

            # to access a method (eg. xxx()):
            modules.xxx()


        :return: modules instance
        :rtype: object of None
        """
        if _modules_instance is None:
            return None
        else:
            return _modules_instance

    def return_modules(self):
        """
        Returns a list with the names of all loaded modules

        :return: list of module names
        :rtype: list
        """
        result = []
        for module_key in self._moduledict.keys():
            result.append(module_key)
        return result

    def get_module(self, name):
        """
        Returns the module object for the module named by the parameter
        or None, if the named module is not loaded

        :param name: Name of the module to return
        :type name: str

        :return: list of module names
        :rtype: object
        """
        return self._moduledict.get(name)

    def start(self):
        """
        Start all modules

        Call start routine of module in case the module wants to start any threads
        """
        logger.info('Start Modules')

        for module in self.return_modules():
            logger.debug(f'Starting {module} Module')
            self.m = self.get_module(module)
            self.m.start()

    def stop(self):
        """
        Stop all modules

        Call stop routine of module to clean up in case the module has started any threads
        """
        logger.info('Stop Modules')

        module_list = self.return_modules()
        # stop modules in revered order (module started first is stopped last)
        module_list.reverse()
        for module in module_list:
            logger.debug(f'Stopping {module} Module')
            self.m = self.get_module(module)
            try:
                self.m.stop()
            #            except:
            #                pass
            except Exception as e:
                logger.warning(f"Error while stopping module '{module}'\n-> {e}")
