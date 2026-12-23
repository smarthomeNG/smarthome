#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
# Copyright 2018-       Martin Sinn                         m.sinn@gmx.de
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
#  along with SmartHomeNG. If not, see <http://www.gnu.org/licenses/>.
#########################################################################


# try:
#    import pkg_resources
# except:
#    print()
#    print("ERROR: setuptools are not installed")
#    print("Install with 'pip3 install setuptools'")
#    print()
#    exit(1)

import logging
import os
import pathlib
import sys
import fnmatch
import datetime
import time
import re
import shlex
import shutil
import subprocess

# to be able to run first pypi check in commandline mode
try:
    import requests
    import xmltodict
except Exception:
    pass

# Nicht hier importieren!!! shpypi muss auch ohne geladene Packages (hier: ruamel.yaml) lauffähig sein
# import lib.shyaml as shyaml
from typing import NotRequired, TypedDict

from lib.direct_reference import (
    DirectReference,
    canonical_name,
    installed_distribution,
    installed_distributions,
    is_satisfied,
    marker_applies,
    parse_direct_reference,
    requirement_name,
    unmet_url_requirements,
    url_requirement,
)
from lib.utils import Utils
from lib.utils import Version
from lib.constants import YAML_FILE
from lib.vardir import get_var_dir


_shpypi_instance = None  # Pointer to the initialized instance of the Shpypi class (for use by static methods)

PIP_REFERENCE_TIMEOUT = 600
"""Seconds pip may take to install a direct reference"""


class Requirement(TypedDict):
    """What a requirements file asks of one package; empty if its markers exclude this Python."""

    min: NotRequired[str]
    max: NotRequired[str]
    references: NotRequired[list[DirectReference]]


def is_virtualenv() -> bool:
    """Return True if the running interpreter is inside a virtual environment."""
    return sys.prefix != sys.base_prefix


class Shpypi:
    def __init__(self, sh=None, base=None, version=None, for_tests=False):
        """

        :param smarthome:

        NOTE: During initialization (and initial calls to some methods, the logging interface is not yet initialized!!!
        """
        self.logger = logging.getLogger(__name__)
        self.for_tests = for_tests

        global _shpypi_instance
        if _shpypi_instance is not None:
            import inspect

            curframe = inspect.currentframe()
            calframe = inspect.getouterframes(curframe, 4)
            self.logger.critical(
                "A second 'shpypi' object has been created. There should only be ONE instance of class 'Shpypi'!!! Called from: {} {} ({})".format(
                    calframe[1][1], calframe[1][2], calframe[1][3]
                )
            )

        _shpypi_instance = self
        self.req_files = Requirements_files(version, self.for_tests)
        # package name -> installed as referenced, for the packages required by URL
        self._direct_references: dict[str, bool] = {}

        self.scheduler_crontab = ['init', '7 3 * *']

        self.sh = sh
        if sh is None:
            self.logger.debug('SmartHomeNG is None')
            if base:
                self._sh_dir = base
                self._error = False
        else:
            self._sh_dir = sh.get_basedir()  # anders bestimmen für tools/build_requirements.py

            self._error = False
        self.logger.debug("SmartHomeNG is using '{}' as base directory".format(self._sh_dir))
        return

    # --------------------------------------------------------------------------------------------
    #   Following (static) method of the class Shpypi implement the API for PyPI checking in shNG
    # --------------------------------------------------------------------------------------------

    @staticmethod
    def get_instance():
        """
         Returns the instance of the Shpypi class, to be used to access the shpypi-API

        .. code-block:: python

            from lib.shpypi import Shtime
            shtime = Shpypi.get_instance()

            # to access a method (eg. to get timezone info):
            shtime.tzinfo()


         :return: shinfo instance
         :rtype: object or None
        """
        if _shpypi_instance is None:
            return None
        else:
            return _shpypi_instance

    def set_scheduler_crontab(self, crontab):
        """
        Set schedule for shpypi task

        :param crontab: crontab entry for the update task for PyPI releases
        """
        self.scheduler_crontab = ['init', crontab]

    def get_installed_packages(self):
        """
        Returns a dict with the versions of the installed packages

        When problems with requirements occur, it probably has to do with multiple Python 3 versions beeing installed
        Make sure, the packages are installed into the Python version you are using to start SmartHomeNG

            instead of using
                [sudo] pip[3] install [--upgrade] <package(s)>,
            use
                [sudo] <python used to start SmartHomeNG> -m pip[3] install [--upgrade] <package(s)>

        How to change from default to alternative Python version on Debian Linux:

            https://linuxconfig.org/how-to-change-from-default-to-alternative-python-version-on-debian-linux

        :return: dict of package and version
        :rtype: dict
        """

        installed_packages_dict = {}
        for dist in installed_distributions():
            installed_packages_dict.setdefault(dist.metadata['Name'].lower(), dist.version)

        self.logger.info(f'get_installed_packages: installed_packages_dict = {installed_packages_dict}')
        return installed_packages_dict

    # def get_installed_packages(self):
    #     """
    #     Returns a dict with the versions of the installed packages
    #
    #     :return: dict of package and version
    #     :rtype: dict
    #     """
    #     import subprocess
    #
    #     test = subprocess.check_output(['pip3', 'freeze'])
    #     test_list = test.decode().split('\n')
    #     test_dict = {}
    #     self.logger.info("shpypi: Installed Python packages:")
    #     for pkg in test_list:
    #         if '==' in pkg:
    #             p,v = pkg.split('==')
    #             self.logger.info(" - {}: v{}".format(p, v))
    #             test_dict[p.lower()] = v
    #     return test_dict

    def test_requirements(self, filepath, logging=True, hard_requirement=True):
        if logging:
            self.logger.info("test_requirements: filepath '{}' is being checked".format(filepath))

        req_dict = self.parse_requirementsfile(filepath)
        inst_dict = self.get_installed_packages()
        # self.logger.info(f"test_requirements: inst_dict={inst_dict}")
        # self.logger.info(f"test_requirements: req_dict={req_dict}")

        requirements_met = True
        for req_pkg in req_dict:
            if not req_dict[req_pkg] or 'references' in req_dict[req_pkg]:
                continue
            inst_vers = inst_dict.get(req_pkg.lower(), '-')
            min = req_dict[req_pkg].get('min', '*')
            max = req_dict[req_pkg].get('max', '*')
            if min == '*':
                min_met = True
            else:
                min_met = self._compare_versions(min, inst_vers, '<=')
            if max == '*':
                max_met = True
            else:
                max_met = self._compare_versions(inst_vers, max, '<=')

            if inst_vers == '-' or (not min_met) or (not max_met):
                requirements_met = False
                if logging:
                    if hard_requirement:
                        if inst_vers == '-' and min == '*':
                            self.logger.warning(f"test_requirements: '{req_pkg}' not installed, any version needed")
                        elif inst_vers == '-':
                            self.logger.warning(f"test_requirements: '{req_pkg}' not installed. Minimum v{min} needed")
                        elif not min_met:
                            self.logger.warning(
                                f"test_requirements: '{req_pkg}' v{inst_vers} too old. Minimum v{min} needed"
                            )
                        else:
                            self.logger.warning(
                                f"test_requirements: '{req_pkg}' v{inst_vers} too new. Maximum v{max} needed"
                            )
                else:
                    if not self._error:
                        print()
                        self._error = True
                    if inst_vers == '-' and min == '*':
                        print(f"test_requirements: '{req_pkg}' not installed, any version needed")
                    elif inst_vers == '-':
                        print(f"test_requirements: '{req_pkg}' not installed. Minimum v{min} needed")
                    elif not min_met:
                        print(f"test_requirements: '{req_pkg}' v{inst_vers} too old. Minimum v{min} needed")
                    else:
                        print(f"test_requirements: '{req_pkg}' v{inst_vers} too new. Maximum v{max} needed")

        return requirements_met

    def test_core_requirements(self, logging=True, pip3_command=None):

        # build an actual requirements file for core+modules
        # req_files = Requirements_files(self.sh)
        self.req_files.create_requirementsfile('base')
        if self.req_files.core_url_requirements:
            for fname, requirement in self.req_files.core_url_requirements:
                message = f'{fname}: SmartHomeNG and its modules must not require packages by URL: {requirement}'
                if logging:
                    self.logger.error(message)
                else:
                    print(f'ERROR: {message}')
            return -1
        self.req_files.create_requirementsfile('all')
        self.req_files.create_requirementsfile('core')

        # test if the requirements of the core.txt file are met
        complete_filename = os.path.join(self._sh_dir, 'requirements', 'core.txt')
        requirements_met = self.test_requirements(os.path.join(complete_filename), logging)

        if requirements_met:
            try:
                os.remove(complete_filename)
            except FileNotFoundError:
                pass
            return 1
        else:
            result = self._install_and_verify('core', complete_filename, logging, pip3_command)
            if result == -1 and logging:
                self.logger.error('test_core_requirements: Python package requirements not met - Should terminate')
            return result

    _conf_plugin_filelist = []

    def test_base_requirements(self, sh=None):

        if sh is not None:
            self.sh = sh
        # build an actual requirements file for core+modules
        # req_files = Requirements_files(self.sh)
        self.req_files.create_requirementsfile('base')

        # test if the requirements of the base.txt file are met
        filepath = os.path.join(self._sh_dir, 'requirements', 'base.txt')
        requirements_met = self.test_requirements(filepath, logging)

        if requirements_met:
            return 1
        result = self._install_and_verify('base', filepath, logging)
        if result == -1:
            self.logger.info('test_base_requirements: Python package requirements not met')
        return result

    def test_conf_plugins_requirements(self, plugin_conf_basename, plugins_dir):
        # import lib.shyaml here, so test_base_requirements() can be run even if ruamel.yaml package is not installed
        import lib.shyaml as shyaml

        if not os.path.isfile(plugin_conf_basename + YAML_FILE):
            self.logger.warning(
                'Requirments for configured plugins were not checked because the plugin configuration is not in YAML format'
            )
            return True

        plugin_conf = shyaml.yaml_load(plugin_conf_basename + YAML_FILE, ordered=False)

        req_dict = {}
        if plugin_conf is not None:
            for plugin_instance in plugin_conf:
                plugin = plugin_conf[plugin_instance].get('plugin_name', None) or ''

                filename = os.path.join(plugins_dir, plugin, 'requirements.txt')

                if not os.path.isdir(os.path.join(plugins_dir, plugin)):
                    if plugin != plugin.lower():
                        self.logger.warning(
                            f"There is no plugin '{plugin}' - Change the configuration parameter 'plugin_name: {plugin}' to lowercase 'plugin_name: {plugin.lower()}'"
                        )
                        filename = os.path.join(plugins_dir, plugin.lower(), 'requirements.txt')
                    else:
                        self.logger.error(f'There is no plugin {plugin}')

                if not os.path.isfile(filename):
                    filename = ''
                else:
                    if plugin != '':
                        req_dict[plugin] = filename

        self._conf_plugin_filelist = []
        for plugin in req_dict:
            use_it, msg = self.req_files._test_plugin_versions(req_dict[plugin])
            if use_it:
                self._conf_plugin_filelist.append(req_dict[plugin])
            else:
                self.logger.info(f'Not appended: ({msg}) conf_all: {req_dict[plugin]}')

        # req_files = Requirements_files(self.sh)
        self.req_files.set_conf_plugin_files(self._conf_plugin_filelist)
        self.req_files.create_requirementsfile('conf_all')
        # clear list to prevent adding plugin requirements to base.txt
        self.req_files.set_conf_plugin_files([])

        filepath = os.path.join(self._sh_dir, 'requirements', 'conf_all.txt')
        result = 1
        if not self.test_requirements(filepath, True):
            result = self._install_and_verify(self._index_requirements('conf_all'), filepath, logging)
            if result == -1:
                self.logger.info(
                    'test_conf_plugins_requirements: Python package requirements for configured plugins not met'
                )
                return result
        if self.install_direct_references(filepath):
            result = 0
        for requirements in self._conf_plugin_filelist:
            plugin = os.path.basename(os.path.dirname(requirements))
            for requirement in unmet_url_requirements(requirements):
                self.logger.error(f"Plugin '{plugin}' will not be loaded, requirement is not installed: {requirement}")
        return result

    def _install_and_verify(self, req_type: str, filepath: str, logging=True, pip3_command=None) -> int:
        """
        Install a requirements file and tell whether a restart helps.

        :param req_type: name of the file in the requirements directory which pip installs
        :param filepath: requirements file which has to be met afterwards
        :return: 0 to restart, 1 to continue without restart as the requirements stay unmet, -1 if pip failed
        """
        if not self.install_requirements(req_type, logging, pip3_command):
            return -1
        if self.test_requirements(filepath, logging):
            return 0
        message = f'Requirements in {filepath} are still not met after installing them - not restarting'
        if logging:
            self.logger.error(message)
        else:
            print(message)
        return 1

    def _index_requirements(self, req_type: str) -> str:
        """
        Return the name of the requirements file for the packages installed from the package index.

        Writes a copy without the packages which are required by direct reference, if there are any.

        :param req_type: name of a generated file in the requirements directory
        :return: ``req_type``, or the name of the copy
        """
        directory = os.path.join(self._sh_dir, 'requirements')
        with open(os.path.join(directory, req_type + '.txt'), encoding='utf8') as infile:
            lines = infile.readlines()
        parsed = (parse_direct_reference(line) for line in lines)
        referenced = {reference.name for reference in parsed if reference and marker_applies(reference.marker)}
        if not referenced:
            return req_type
        with open(os.path.join(directory, req_type + '_index.txt'), 'w', encoding='utf8') as outfile:
            outfile.writelines(line for line in lines if requirement_name(line) not in referenced)
        return req_type + '_index'

    def install_direct_references(self, filepath: str) -> bool:
        """
        Install the unmet direct references of a requirements file, each package on its own.

        A failure is logged and does not stop SmartHomeNG: the plugins needing the package are not loaded.
        Packages referenced with differing URLs or refs are not installed.

        :param filepath: requirements file
        :return: True if a package was installed, so that SmartHomeNG has to be restarted
        """
        installed_any = False
        for name, requirement in self.parse_requirementsfile(filepath).items():
            references = requirement.get('references')
            if not references:
                continue
            if len({reference.target for reference in references}) > 1:
                self.logger.error(f"Not installing '{name}': it is required with differing URLs or refs")
                continue
            reference = references[0]
            distribution = installed_distribution(name)
            if distribution and is_satisfied(reference, distribution.origin):
                self._warn_version_bounds(name, distribution.version, requirement)
                continue
            if reference.vcs == 'git' and shutil.which('git') is None:
                self.logger.error(f"Cannot install '{reference.requirement}': git is not installed")
                continue
            if reference.vcs and reference.ref is None:
                self.logger.warning(f"'{reference.requirement}' names no tag or commit and is never updated")
            lines = list(dict.fromkeys(reference.requirement for reference in references))
            # pip keeps an installed package of the same version, whatever URL or ref is asked for
            if distribution and not self._pip_install(['--force-reinstall', '--no-deps', *lines]):
                continue
            if not self._pip_install(lines):
                continue
            distribution = installed_distribution(name)
            if distribution and is_satisfied(reference, distribution.origin):
                installed_any = True
                self._warn_version_bounds(name, distribution.version, requirement)
            else:
                self.logger.error(f"'{reference.requirement}' is not met although pip reported success")
        return installed_any

    def _warn_version_bounds(self, name: str, version: str, requirement: Requirement) -> None:
        """Warn if a package installed by direct reference is outside of the version bounds of other lines."""
        minimum, maximum = requirement.get('min', '*'), requirement.get('max', '*')
        too_old = minimum != '*' and not self._compare_versions(minimum, version, '<=')
        too_new = maximum != '*' and not self._compare_versions(version, maximum, '<=')
        if too_old or too_new:
            self.logger.warning(f"'{name}' v{version} from its URL is outside of the required {minimum} - {maximum}")

    def _pip_install(self, arguments: list[str]) -> bool:
        """
        Run ``pip install`` without a shell and without letting git ask for input.

        :param arguments: options and requirements for ``pip install``
        :return: True if pip succeeded
        """
        pip_command = self.get_pip_command()
        command = [pip_command] if os.path.isfile(pip_command) else shlex.split(pip_command)
        command += ['install', '--no-input', '--no-warn-script-location', *arguments]
        if not is_virtualenv():
            command.append('--user')
        self.logger.info(f'> {shlex.join(command)}')
        environment = dict(os.environ, GIT_TERMINAL_PROMPT='0')
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                encoding='utf-8',
                errors='replace',
                env=environment,
                timeout=PIP_REFERENCE_TIMEOUT,
            )
        except (OSError, subprocess.TimeoutExpired) as e:
            self.logger.error(f'{shlex.join(command)} failed: {e}')
            return False
        if result.returncode != 0:
            self.logger.error(f'{shlex.join(command)} failed:\n{result.stderr}')
        return result.returncode == 0

    def get_pip_command(self):
        """
        returns the correct pip command
        """
        try:
            pip_command = self.sh._pip_command
            if logging:
                self.logger.warning("PIP command read from smarthome.yaml: '{}'".format(pip_command))
            return pip_command
        except Exception:
            pass

        if self.sh:
            # print("self.sh.python_bin="+self.sh.python_bin)
            python_bin_path = os.path.split(self.sh.python_bin)[0]
        else:
            python_bin_path = os.path.split(sys.executable)[0]
        # print("python_bin_path={}".format(python_bin_path))

        if not os.name == 'nt':
            pip_command = os.path.join(python_bin_path, 'pip3')
            if not os.path.isfile(pip_command):
                python_bin_path, python_bin_executable = os.path.split(os.__file__)
                pip_command = os.path.join(
                    python_bin_path[: python_bin_path.find('/lib')], 'bin', ('pip' + python_bin_path[-3:])
                )
                if not os.path.isfile(pip_command):
                    # use pip3 if pip3.x does not exist
                    pip_command = os.path.join(python_bin_path[: python_bin_path.find('/lib')], 'bin', 'pip3')
        else:
            pip_command = pathlib.Path(python_bin_path) / 'scripts' / 'pip.exe'
            if not pip_command.is_file():
                pass

        return str(pip_command)

    def create_pip_list(self, dest_file):
        pip_command = self.get_pip_command()

        command_line = f'{self._shell_command(pip_command)} list >{self._shell_quote(dest_file)}'
        if logging:
            self.logger.info('> ' + command_line)
        else:
            # print('> ' + command_line)
            pass
        stdout, stderr = Utils.execute_subprocess(command_line)
        return

    @staticmethod
    def _shell_quote(path: str) -> str:
        """
        Quote a path for use in a shell command line

        :param path: path to quote
        :return: the path as a single shell word
        """
        return subprocess.list2cmdline([path]) if os.name == 'nt' else shlex.quote(path)

    @classmethod
    def _shell_command(cls, pip_command: str) -> str:
        """
        Return the pip command as start of a shell command line

        :param pip_command: path of the pip executable, or a command with arguments (e.g. ``python3 -m pip``)
        :return: quoted path or the unchanged command
        """
        return cls._shell_quote(pip_command) if os.path.isfile(pip_command) else pip_command

    @classmethod
    def build_install_command(cls, pip_command: str, req_filepath: str, in_virtualenv: bool | None = None) -> str:
        """
        Build the pip command line to install a requirements file

        pip rejects ``--user`` inside a virtual environment, so it is only added outside of one.

        :param pip_command: pip executable (or command) to call
        :param req_filepath: requirements file to install
        :param in_virtualenv: whether to build for a virtual environment; auto-detected if None
        :return: the command line
        """
        if in_virtualenv is None:
            in_virtualenv = is_virtualenv()
        user_flag = '' if in_virtualenv else ' --user'
        return (
            f'{cls._shell_command(pip_command)} install -r {cls._shell_quote(req_filepath)}'
            f'{user_flag} --no-warn-script-location'
        )

    def install_requirements(self, req_type, logging=True, pip3_command=None):
        req_type_display = req_type
        if req_type.startswith('conf_all'):
            req_type_display = 'plugin'
        os.path.join(self._sh_dir, 'requirements', req_type + '.txt')
        if logging:
            try:
                self.logger.notice(
                    'Installing ' + req_type_display + ' requirements for the current user, please wait...'
                )
            except AttributeError:
                self.logger.warning(
                    'Installing ' + req_type_display + ' requirements for the current user, please wait...'
                )
        else:
            print()
            print('Installing ' + req_type_display + ' requirements for the current user, please wait...')

        if pip3_command:
            pip_command = pip3_command
            msg = 'configured'
        else:
            pip_command = self.get_pip_command()
            msg = 'auto-determined'
        try:
            self.logger.notice(f"Using {msg} PIP: '{pip_command}'")
        except AttributeError:
            self.logger.warning(f"Using {msg} PIP: '{pip_command}'")

        req_filepath = os.path.join(self._sh_dir, 'requirements', req_type + '.txt')
        command_line = self.build_install_command(pip_command, req_filepath)
        if logging:
            self.logger.info('> ' + command_line)
        else:
            # print('> ' + command_line)
            pass
        returncode, stdout, stderr = self._run_install_command(command_line)

        # ToDo
        # create_directories is available in lib.smarthome.py but shpypi.py might be started prior to SH object creation
        # thus it is needed to create the var/log directory here
        log_dir = os.path.join(get_var_dir(), 'log')
        os.makedirs(log_dir, exist_ok=True)

        pip_log_name = os.path.join(log_dir, 'pip3_outout.log')
        with open(pip_log_name, 'w', encoding='utf8') as outfile:
            outfile.write(stdout)
        if stderr != '':
            pip_log_name = os.path.join(log_dir, 'pip3_error.log')
            with open(pip_log_name, 'w', encoding='utf8') as outfile:
                outfile.write(stderr)
            if returncode != 0 and '--user' in command_line and 'virtualenv' in stderr and '--user' in stderr:
                if logging:
                    try:
                        self.logger.notice(
                            'Running in a virtualenv environment - installing '
                            + req_type_display
                            + ' requirements only to current virtual environment, please wait...'
                        )
                    except AttributeError:
                        self.logger.warning(
                            'Running in a virtualenv environment - installing '
                            + req_type_display
                            + ' requirements only to current virtual environment, please wait...'
                        )
                else:
                    print()
                    print('Running in a virtual environment environment,')
                    print(
                        'installing '
                        + req_type_display
                        + ' requirements only to current virtual environment, please wait...'
                    )
                returncode, stdout, stderr = self._run_install_command(
                    self.build_install_command(pip_command, req_filepath, in_virtualenv=True)
                )
        if logging:
            self.logger.debug("stdout = 'Output from PIP command:\n{}'".format(stdout))
        if not logging:
            print()

        if returncode == 0:
            if logging:
                try:
                    self.logger.notice(req_type_display + ' requirements installed')
                except AttributeError:
                    self.logger.warning(req_type_display + ' requirements installed')
            else:
                print(req_type_display + ' requirements installed')
                print()
            # print('len(stdout)=' + str(len(str(stdout))))
            # print(stdout)
            return True
        else:
            if logging:
                self.logger.error(stderr)
            else:
                print('ERROR:')
                print(stderr)
        return False

    @staticmethod
    def _run_install_command(command_line: str) -> tuple[int, str, str]:
        """
        Run a pip command line through the shell.

        :param command_line: command to run
        :return: exit code, output on stdout and output on stderr
        """
        result = subprocess.run(command_line, shell=True, capture_output=True, encoding='utf-8', errors='replace')
        return result.returncode, result.stdout, result.stderr

    def parse_requirementsfile(self, file_path) -> dict:
        """
        Parses the requirements file and returns the requirements as a dict

        The resulting dict has the package name as the key and the requirements string as the value

        Syntax of requirements-string:
        - operator: <, <=, ==, >=, >>
        - source: <name of plugin> or 'core'
        - version_relation: <operator><version>
        - pyversion_relation: <operator><pyversion>
        - version_relations: <version_relation>,<version_relation>
        - py_vers_requirement: <version_relations>;<pyversion_relation>
        - py_vers_requirements: <py_vers_requirement> | <py_vers_requirement>
        - requirement_string: <py_vers_requirements> (<source>)


        :param file_path: pathname to file with python requirements
        :type file_path: str

        :return: canonical or lower case package name -> Requirement
        :rtype: dict
        """

        self.logger.info('parse_requirementsfile: file_path = {}'.format(file_path))
        do_log = file_path.endswith('conf_all.txt')

        req_dict = {}
        references: dict[str, list[DirectReference]] = {}
        try:
            fobj = open(file_path, encoding='utf8')
        except OSError:
            return req_dict

        # process file
        for rline in fobj:
            reference = parse_direct_reference(rline)
            if reference:
                if marker_applies(reference.marker):
                    references.setdefault(reference.name, []).append(reference)
                continue
            line_raw = self._remove_comments(rline)

            if len(line_raw) > 0:
                try:
                    line, line_pyvers = line_raw.split(';')
                    line_pyvers = ';' + line_pyvers
                except ValueError:
                    line = line_raw
                    line_pyvers = ''

                if '>' in line:
                    key = line[0 : line.find('>')].lower().strip()
                    if key in req_dict:
                        req_dict[key] += ' | ' + line[line.find('>') : len(line)].lower().strip() + line_pyvers
                    else:
                        req_dict[key] = line[line.find('>') : len(line)].lower().strip() + line_pyvers

                elif '<' in line:
                    key = line[0 : line.find('<')].lower().strip()
                    if key in req_dict:
                        req_dict[key] += ' | ' + line[line.find('<') : len(line)].lower().strip() + line_pyvers
                    else:
                        req_dict[key] = line[line.find('<') : len(line)].lower().strip() + line_pyvers

                elif '=' in line:
                    key = line[0 : line.find('=')].lower().strip()
                    if key in req_dict:
                        req_dict[key] += ' | ' + line[line.find('=') : len(line)].lower().strip() + line_pyvers
                    else:
                        req_dict[key] = line[line.find('=') : len(line)].lower().strip() + line_pyvers

                else:
                    key = line.lower().strip()
                    if key in req_dict:
                        req_dict[key] += ' | ' + '==*' + line_pyvers
                    else:
                        req_dict[key] = '==*' + line_pyvers
                if do_log:
                    self.logger.info(
                        "parse_requirementsfile: line_raw = '{}', req_dict['{}'] = '{}'".format(
                            line_raw, key, req_dict[key]
                        )
                    )

        fobj.close()

        result_dict = {}
        if do_log:
            self.logger.debug("parse_requirementsfile: req_dict = '{}'".format(req_dict))
        for pkg in req_dict:
            if do_log:
                self.logger.debug('parse_requirementsfile  : pkg = {}, req_dict[pkg] = {}'.format(pkg, req_dict[pkg]))
            result_dict[pkg] = self._split_requirement(req_dict[pkg], do_log)
            if do_log:
                self.logger.info(
                    "parse_requirementsfile: pkg = {}, result_dict[pkg] = '{}'".format(pkg, result_dict[pkg])
                )
            if type(result_dict[pkg]) is list:
                self.logger.warning(' - {}: MULTIPLE requirements {}'.format(pkg, result_dict[pkg]))
            # self.logger.warning(" - {}: req_str = '{}', requirements = {}".format(pkg, req_dict[pkg], result_dict[pkg]))
        # self.logger.warning("parse_requirementsfile: result_dict = {}".format(result_dict))

        for name, direct in references.items():
            key = next((key for key in result_dict if canonical_name(key) == name), name)
            result_dict[key] = {'min': '*', 'max': '*', **result_dict.get(key, {}), 'references': direct}

        return result_dict

    package_list = []  # list of packages - gets filled by get_packagelist()

    def set_packagedata(self, name, add=False):
        """
        Add a package dict to the list (if the package name does not jet exist) and return the index to that list entry

        :param name: name of the Python packahe
        :type name: str

        :return: index of the packages' dict within the list
        :rtype: int
        """
        list_index = next((index for (index, d) in enumerate(self.package_list) if d['name'] == name), None)
        if list_index is None and add:
            package = {}
            package['name'] = name
            package['vers_installed'] = '-'
            package['is_required'] = False
            #            package['is_required_for_modules'] = False
            package['is_required_for_plugins'] = False
            package['is_required_for_testsuite'] = False
            package['is_required_for_docbuild'] = False
            package['required_group'] = '6'
            package['sort'] = self._build_sortstring(package)

            package['vers_req_min'] = ''
            package['vers_req_max'] = ''
            package['vers_req_msg'] = ''
            package['vers_req_source'] = ''

            package['vers_ok'] = False
            package['vers_recent'] = False
            package['pypi_version'] = '--'
            package['pypi_version_ok'] = True
            package['pypi_version_not_available_msg'] = ''
            package['pypi_doc_url'] = ''

            self.package_list.append(package)
            list_index = len(self.package_list) - 1

        return list_index

    def get_packagelist(self):
        """
        Get the combined list of installed and required packages

        :return: Complete list of package date
        :rtype: list
        """

        self.package_list = []
        self._direct_references = {}

        # process required base packages
        required_packages = self.parse_requirementsfile(os.path.join(self._sh_dir, 'requirements', 'base.txt'))
        self.logger.info('get_packagelist: required_packages = {}'.format(required_packages))

        for pkg_name in required_packages:
            if (
                required_packages[pkg_name] != {}
            ):  # ignore empty requirements (e.g. requirement exists only for other Python version
                index = self.set_packagedata(pkg_name, add=True)
                if index is not None:
                    package = self.package_list[index]

                    package['is_required'] = True
                    package['sort'] = self._build_sortstring(package)

                    package['vers_req_min'] = required_packages[pkg_name].get('min', '*')
                    package['vers_req_max'] = required_packages[pkg_name].get('max', '*')
                    package['vers_req_msg'] = ''
                    package['vers_req_source'] = ''
                    package['sort'] = self._build_sortstring(package)

        # process installed packages
        installed_packages = self.get_installed_packages()
        self.logger.info('get_packagelist: installed_packages = {}'.format(installed_packages))
        for pkg_name in installed_packages:
            index = self.set_packagedata(pkg_name, add=True)
            if index is not None:
                package = self.package_list[index]

                package['vers_installed'] = installed_packages[pkg_name]

        self.logger.info('get_packagelist: package_list = {}'.format(self.package_list))

        # process required (all) packages
        required_packages = self.parse_requirementsfile(os.path.join(self._sh_dir, 'requirements', 'all.txt'))
        self.logger.info('get_packagelist: required_packages = {}'.format(required_packages))

        for pkg_name in required_packages:
            if (
                required_packages[pkg_name] != {}
            ):  # ignore empty requirements (e.g. requirement exists only for other Python version
                references = required_packages[pkg_name].get('references')
                index = self.set_packagedata(pkg_name, add=False)
                if index is None and references:
                    matches = (i for i, d in enumerate(self.package_list) if canonical_name(d['name']) == pkg_name)
                    index = next(matches, None)
                if index is not None:
                    package = self.package_list[index]

                    if not package['is_required']:
                        package['is_required_for_plugins'] = True
                        package['sort'] = self._build_sortstring(package)

                    self.logger.debug('Package name, type: {}, {}'.format(pkg_name, type(required_packages[pkg_name])))
                    self.logger.debug('Package value: {}'.format(required_packages[pkg_name]))
                    package['vers_req_min'] = required_packages[pkg_name].get('min', '*')
                    package['vers_req_max'] = required_packages[pkg_name].get('max', '*')
                    package['vers_req_msg'] = ''
                    package['vers_req_source'] = ''
                    if references:
                        self._mark_direct_reference(package, references)

        # process required doc-packages
        required_packages = self.parse_requirementsfile(os.path.join(self._sh_dir, 'doc', 'requirements.txt'))
        self.logger.info('get_packagelist: required_doc_packages = {}'.format(required_packages))

        for pkg_name in required_packages:
            if (
                required_packages[pkg_name] != {}
            ):  # ignore empty requirements (e.g. requirement exists only for other Python version
                index = self.set_packagedata(pkg_name, add=True)
                if index is not None:
                    package = self.package_list[index]

                    if not package['is_required']:
                        package['is_required_for_docbuild'] = True
                        package['sort'] = self._build_sortstring(package)

                    if package['vers_req_min'] == '':
                        package['vers_req_min'] = required_packages[pkg_name].get('min', '*')
                    if package['vers_req_max'] == '':
                        package['vers_req_max'] = required_packages[pkg_name].get('max', '*')
                    package['vers_req_msg'] = ''
                    package['vers_req_source'] = ''

        # process required test-packages
        required_packages = self.parse_requirementsfile(os.path.join(self._sh_dir, 'tests', 'requirements.txt'))
        self.logger.info('get_packagelist: required_test_packages = {}'.format(required_packages))

        for pkg_name in required_packages:
            if (
                required_packages[pkg_name] != {}
            ):  # ignore empty requirements (e.g. requirement exists only for other Python version
                index = self.set_packagedata(pkg_name, add=True)
                package = self.package_list[index]

                if not package['is_required']:
                    package['is_required_for_testsuite'] = True
                    package['sort'] = self._build_sortstring(package)

                if package['vers_req_min'] == '' and package['vers_req_max'] == '':
                    package['vers_req_min'] = required_packages[pkg_name].get('min', '*')
                    package['vers_req_max'] = required_packages[pkg_name].get('max', '*')
                package['vers_req_msg'] = ''
                package['vers_req_source'] = ''

        self.pypi_timeout = 4
        # check if pypi service is reachable
        if self.pypi_timeout > 0:
            try:
                import socket

                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(self.pypi_timeout)
                # sock.connect(('pypi.python.org', 443))
                sock.connect(('pypi.org', 443))
                sock.close()
            except OSError:
                pass

        # look for PyPI release data of the packages
        from lib.scheduler import Scheduler

        if self.pypi_timeout > 0:
            self.scheduler = Scheduler.get_instance()
            self.scheduler.add('shpypi.get_releasedata', self.lookup_pypi_releasedata, cron=self.scheduler_crontab)
        else:
            self.lookup_pypi_releasedata(False)

        sorted_package_list = sorted(self.package_list, key=lambda k: k['sort'], reverse=False)
        self.logger.info('get_packagelist: Returning sorted_package_list = {}'.format(sorted_package_list))
        return sorted_package_list

    def _mark_direct_reference(self, package: dict, references: list[DirectReference]) -> None:
        """
        Fill the release data of a package required by URL, which PyPI knows nothing about.

        :param package: entry of the package list
        :param references: references which require the package
        """
        distribution = installed_distribution(package['name'])
        satisfied = distribution is not None and any(is_satisfied(ref, distribution.origin) for ref in references)
        self._direct_references[package['name']] = satisfied
        # not '--': that stands for a lookup which is still pending
        package['pypi_version'] = ''
        package['pypi_version_not_available_msg'] = 'direct reference'

    def lookup_pypi_releasedata(self, pypi_available=True):
        self.logger.debug('lookup_pypi_releasedata: pypi_available={}'.format(pypi_available))
        for package in self.package_list:
            if package['name'] not in self._direct_references:
                if pypi_available:
                    self.get_package_releases_data(package)
                    # scheduler.add(self, name, obj, prio=3, cron=None, cycle=None, value=None, offset=None, next=None, from_smartplugin=False):
                    # self._sh.scheduler.add(self._itemname_prefix + self._path, self, cron=self._crontab, cycle=cycle)
                else:
                    self.logger.warning('get_packagelist ({}): PyPI nicht erreichbar'.format(package))
                    if package['pypi_version'] == '':
                        package['pypi_version'] = '--'
                    package['pypi_version_not_available_msg'] = 'PyPI nicht erreichbar'

            # check if installed version is ok and recent
            try:
                self.check_package_version_data(package)
            except Exception as e:
                self.logger.exception(f'lookup_pypi_releasedata: Package {package} - Exception: {e}')
        return

    def check_package_version_data(self, package):
        # check if installed version is ok and recent
        if package['vers_installed'] != '-':
            min = package['vers_req_min']
            max = package['vers_req_max']
            recent = package['pypi_version']
            inst_vers = package['vers_installed']
            if min is None or min == '*':
                min = '*'
                min_met = True
            else:
                min_met = self._compare_versions(min, inst_vers, '<=')
            if max is None or max == '*':
                max = '*'
                max_met = True
            else:
                max_met = self._compare_versions(inst_vers, max, '<=')
            if min_met and max_met and self._direct_references.get(package['name'], True):
                package['vers_ok'] = True
            recent_met = self._compare_versions(inst_vers, recent, '==')
            if recent_met:
                package['vers_recent'] = True
            if max != '*':
                pypi_ok = self._compare_versions(recent, max, '<=')
                if not pypi_ok:
                    package['pypi_version_ok'] = False
        return

    def get_releasedata_frompypi(self, package):
        """
        Get data of available releases from pypi.org via
        :param package:
        :return:
        """
        result = []
        try:
            r = requests.get('https://pypi.org/rss/project/' + package + '/releases.xml')
        except Exception as e:
            self.logger.info('get_releasedata_frompypi: Error: {0}'.format(e))
            return result

        if r.status_code == 200:
            xmldict = xmltodict.parse(r.text)

            pypi_item_list = xmldict['rss']['channel']['item']
            if isinstance(pypi_item_list, dict):
                pypi_item_list = [pypi_item_list]
            for i in pypi_item_list:
                result.append(dict(i))

        return result

    def get_package_releases_data(self, package):
        """
        Get version/release data from pypi.org for a specific package

        :param instance:
        :param owner:
        :return:
        """
        max_tries = 5  # number of times getting version data from pypi.org is tried

        version_read = False
        reads = 0
        while (not version_read) and (reads < max_tries):
            package['pypi_version'] = '--'
            package['pypi_version_not_available_msg'] = '?'
            package['pypi_version_ok'] = False
            package['pypi_doc_url'] = ''

            available = self.get_releasedata_frompypi(package['name'])
            self.logger.debug(
                'get_package_releases_data: -> pypi package: project_name {}, availabe = {}'.format(
                    package['name'], available
                )
            )
            reads += 1
            try:
                package['pypi_version'] = available[0]['title']
                package['pypi_version_not_available_msg'] = ''
                package['pypi_version_ok'] = True
                package['pypi_doc_url'] = 'https://pypi.org/pypi/' + package['name']
                version_read = True
            except Exception:
                pass

            self.logger.debug(
                'get_package_releases_data ({}): Version {}'.format(package['name'], package['pypi_version'])
            )

        if reads >= max_tries:
            self.logger.info(f'get_package_releases_data: pypi.org returned no data for package {package["name"]}')
        return

    def _build_sortstring(self, package):
        """
        Build and return the sort string, based on on the is_required_* elements of the requirements dict

        :param package: package requirements
        :type package: dict

        :return: sortstring
        :rtype: str
        """
        result = ''
        if package['is_required']:
            result = '1'
        #        elif package['is_required_for_modules']:
        #            result = '2'
        elif package['is_required_for_plugins']:
            result = '3'
        elif package['is_required_for_testsuite']:
            result = '4'
        elif package['is_required_for_docbuild']:
            result = '5'
        else:
            result = '6'

        package['required_group'] = result
        result += package['name']
        return result

    def _remove_comments(self, rline):
        """
        :param rline: line from which comments are to be removed
        :type rline: str

        :return: processed line
        :rtype: str
        """
        line = ''
        if len(rline) > 0:
            # remove comments ans strip leading-/trailing spaces
            if rline.find('#') == -1:
                line = rline
            else:
                line = rline[0 : rline.find('#')]
        return line.lower().strip()

    def _split_requirement(self, req_str, do_log=False):
        """
        Split requirement string

        :param req_str:
        :return:
        """
        pyversion = '{0}.{1}'.format(sys.version_info[0], sys.version_info[1])

        # Split requirement string into list of requirements (with python version)
        requirements_list = req_str.split('|')
        result_list = []
        for i in range(0, len(requirements_list)):
            # Split requirement (with python version) into list of requirement and python version
            requirement = requirements_list[i].split(
                ';'
            )  # split requirement into list of requirement and pyvers requirement
            if do_log:
                self.logger.debug(
                    '- _split_requirement *1: {} -> requirement = {}'.format(requirements_list[i], requirement)
                )
            if len(requirement) == 1:
                result_list.append(self._split_requirement_to_min_max(requirement[0]))
            else:
                # python version sppecified in requirement
                for j in range(0, len(requirement)):
                    requirement[j] = requirement[j].strip()
                if do_log:
                    self.logger.info(
                        '- _split_requirement *2: {} -> requirement = {}'.format(requirements_list[i], requirement)
                    )
                if requirement[1].startswith('python_version'):
                    requirement[1] = requirement[1].replace('python_version', '')

                operator, version = self._split_operator(requirement[1])
                if self._compare_versions(pyversion, version, operator):
                    result_list.append(self._split_requirement_to_min_max(requirement[0]))

        # Es wurde bisher eine Liste von dicts zurückgeliefert, wenn es mehr als einen Eintrag gab. Das
        # führte dann später zu Fehlern, weil als Ergbnis eine Liste und keine Dictionaries erwartet wurden.
        # Das sollte jetzt behoben sein. Die Werte werden kosolidiert.
        if len(result_list) > 1:
            set_min = '*'
            set_max = '*'
            for result_entry in result_list:
                val_min = result_entry.get('min', None)
                if val_min is not None and val_min != '*':
                    if set_min == '*' or val_min > set_min:
                        set_min = val_min
                val_max = result_entry.get('max', None)
                if val_max is not None and val_max != '*':
                    if set_max == '*' or val_max < set_max:
                        set_max = val_max
            result = {}
            result['min'] = set_min
            result['max'] = set_max
            return result

        if len(result_list) == 0:
            return {}

        return result_list[0]

    def _split_operator(self, reqstring):
        """
        split operator and version from string

        :param reqstring: string containing operator and version
        :type reqstring: str

        :return: operator, version
        :rtype: str, str
        """
        version = ''
        if type(reqstring) is not str:
            self.logger.warning('_split_operator: reqstring = {}'.format(reqstring))
        reqstring = reqstring.strip()
        for operator in ['==', '<=', '>=', '<', '>']:
            if reqstring.startswith(operator):
                # strip operator (and quotes)
                version = Utils.strip_quotes(reqstring[len(operator) :].strip())
                break
        if version == '':
            return '', reqstring.strip()
        else:
            return operator.strip(), version.strip()

    def _split_requirement_to_min_max(self, requirement):
        result = {}
        reqs = requirement.split(',')
        for req in reqs:
            operator, version = self._split_operator(req)
            if operator in ['>=', '==']:
                result['min'] = version
            if operator in ['<=', '==']:
                result['max'] = version
            if operator == '>':
                result['min'] = self._get_bounding_version(version, above=True)
            if operator == '<':
                result['max'] = self._get_bounding_version(version, below=True)

        return result

    def _get_bounding_version(self, version: str, below: bool = False, above: bool = False) -> str:
        """
        calculate bounding version number to store requirements like
        version < 2.0 --> bounding version will be 1.999.999.999
        version < 0.20 --> bounding version will be 0.19.999.999
        version > 2.2 --> bounding version will be 2.2.0.1

        If below == above, version is returned unchanged

        :param version: version number
        :param below: True means bounding version below given version
        :param above: True means bounding version above given version
        :type version: str
        :type below: bool
        :type above: bool

        :return: modified version number
        :rtype: str
        """
        if above == below:
            return version
        parts = self._version_to_list(version)
        if above:
            parts[-1] += 1
        else:
            # subtract 1 from the last part, borrowing from the parts before it
            for i in reversed(range(len(parts))):
                if parts[i] > 0:
                    parts[i] -= 1
                    break
                parts[i] = 999
        return '.'.join(str(part) for part in parts)

    def _compare_versions(self, vers1, vers2, operator):
        """
        Compare two version numbers and return if the condition is met

        :param vers1:
        :param vers2:
        :param operator:
        :type vers1: str
        :type vers2: str
        :type operator: str

        :return: true if condition is met
        :rtype: bool
        """
        v1 = self._version_to_list(vers1)
        v2 = self._version_to_list(vers2)

        result = False
        if v1 == v2 and operator in ['>=', '==', '<=']:
            result = True
        if v1 < v2 and operator in ['<', '<=']:
            result = True
        if v1 > v2 and operator in ['>', '>=']:
            result = True

        self.logger.debug(
            "_compare_versions: - - - vers1 = {}, vers2 = {}, v1 = {}, v2 = {}, operator = '{}', result = {}".format(
                vers1, vers2, v1, v2, operator, result
            )
        )
        return result

    def _version_to_list(self, vers):
        """
        Split version number to list and get rid of non-numeric parts

        :param vers:

        :return: version as list
        :rtype: list
        """
        # create list with [major,minor,revision,build]
        vsplit = vers.split('.')
        while len(vsplit) < 4:
            vsplit.append('0')

        # get rid of non numeric parts
        vlist = []
        for v in vsplit:
            vi = 0
            try:
                vi = int(v)
            except Exception:
                pass
            vlist.append(vi)

        return vlist


# ===================================================================================================
#
# The following class can create requirements-files for one of the following selections:
#
#  - core
#  - modules
#  - base (core + modules)
#  - plugins (all plugins in directory ../plugins
#  - all (core + modules + plugins)
#


class Requirements_files:
    _module_files = []
    _plugin_files = []
    _core_files = []  # to be a list in the future
    _user_files = []

    def __init__(self, version='0.0.0', for_tests=False):

        self.logger = logging.getLogger(__name__)

        self.for_tests = for_tests
        self._conf_plugin_files = []
        self._conf_plugin_files_label = 'configured plugin '
        # (file, requirement) of the last build: URL requirements of lib and modules
        self.core_url_requirements: list[tuple[str, str]] = []

        self.shng_version = Version.format(version)
        vi = sys.version_info
        self.py_version = Version.format(str(vi[0]) + '.' + str(vi[1]) + '.' + str(vi[2]))

        self.sh_basedir = os.sep.join(os.path.realpath(__file__).split(os.sep)[:-2])
        self.logger.debug("Requirements_files is using '{}' as base directory".format(self.sh_basedir))
        return

    def _seperate_operator_version(self, op_vers):
        """
        Seperate operator and version number into a list of two seperate strings

        :param op_vers:

        :return: list containing 2 elements (operator, version)
        :rtype: list
        """
        op_vers = op_vers.strip()
        if op_vers.startswith('>='):
            op = '>='
            vers = op_vers[2:]
        elif op_vers.startswith('>'):
            op = '>'
            vers = op_vers[1:]
        elif op_vers.startswith('=='):
            op = '=='
            vers = op_vers[2:]
        elif op_vers.startswith('<='):
            op = '<='
            vers = op_vers[2:]
        elif op_vers.startswith('<'):
            op = '<'
            vers = op_vers[1:]
        else:
            op = ''
            vers = op_vers
        vers = vers.strip()

        return [op, vers]

    def _build_packagelist(self, requirements):
        """
        Build a list of dicts with package information

        :return: list of package-dicts
        :rtype: list
        """

        # build list of package requirement dicts
        packagelist = []
        self.logger.debug("_build_packagelist: Req_files: requirements = '{}'".format(requirements))
        for key in requirements:
            packaged = {}
            wrk = re.split('<|>|=', key)
            packaged['pkg'] = wrk[0].strip()
            if packaged['pkg'].startswith('#'):
                continue
            self.logger.debug(
                "_build_packagelist: Req_files: - key: '{}', wrk = '{}', packaged = '{}'".format(key, wrk, packaged)
            )

            pkg = key[len(packaged['pkg']) :]
            if pkg.find(';') == -1:
                # keine python_version angegeben
                packaged['py_vers'] = ''
                wrk = re.split(',', pkg)
                wrk2 = []
                for r in wrk:
                    r2 = self._seperate_operator_version(r)
                    wrk2.append(r2)
                packaged['req'] = wrk2
            else:
                # python_version angegeben
                wrk = re.split(';', pkg)
                if wrk[1].startswith('python_version'):
                    wrk[1] = wrk[1][len('python_version') :]
                packaged['py_vers'] = wrk[1]
                wrk = re.split(',', wrk[0])
                wrk2 = []
                for r in wrk:
                    r2 = self._seperate_operator_version(r)
                    wrk2.append(r2)
                packaged['req'] = wrk2

            requirements[key]
            packaged['used_by'] = requirements[key]
            packaged['key'] = packaged['pkg'] + '+' + packaged['py_vers']
            packagelist.append(packaged)

        # reassemble pip reqirements entries
        for p in packagelist:
            wrk = p['pkg']
            wrk += p['req'][0][0] + p['req'][0][1]
            if len(p['req']) > 1:
                wrk += ',' + p['req'][1][0] + p['req'][1][1]
            if p['py_vers'] != '':
                wrk += ';' + 'python_version' + p['py_vers']
            p['requests'] = wrk

        self.logger.debug("Req_files: _build_packagelist: packagelist = '{}'".format(packagelist))
        return packagelist

    def _test_plugin_versions(self, filename):

        # import lib.shyaml here, so test_base_requirements() can be run even if ruamel.yaml package is not installed
        import lib.shyaml as shyaml

        metaname = filename[:-16] + 'plugin.yaml'
        meta = shyaml.yaml_load(metaname, ignore_notfound=True)
        if meta is None:
            # self.logger.warning(f"{metaname} not found")
            return False, ''
        else:
            sh_minversion = Version.format(meta['plugin'].get('sh_minversion', ''))
            sh_maxversion = Version.format(meta['plugin'].get('sh_maxversion', ''))
            py_minversion = Version.format(meta['plugin'].get('py_minversion', ''))
            # py_maxversion = Version.format(meta['plugin'].get('py_maxversion', ''))
            py_maxversion = meta['plugin'].get('py_maxversion', '')  # w/o format to enable max 3.8 -> 3.8.999
            if sh_minversion != '':
                self.logger.debug(f'sh_minversion={sh_minversion}, self.shng_version={self.shng_version}')
                if Version.compare(sh_minversion, self.shng_version, '>'):
                    self.logger.debug(
                        f'meta data: {metaname} - meta: sh_minversion={sh_minversion}, sh_maxversion={sh_maxversion}'
                    )
                    return False, 'SmartHomeNG min version'
            if sh_maxversion != '':
                self.logger.debug(f'sh_maxversion={sh_maxversion}, self.shng_version={self.shng_version}')
                if Version.compare(sh_maxversion, self.shng_version, '<'):
                    self.logger.debug(
                        f'meta data: {metaname} - meta: sh_minversion={sh_minversion}, sh_maxversion={sh_maxversion}'
                    )
                    return False, 'SmartHomeNG max version'

            if py_minversion != '':
                self.logger.debug(f'py_minversion={py_minversion}, self.py_version={self.py_version}')
                if Version.compare(py_minversion, self.py_version, '>'):
                    self.logger.debug(
                        f'meta data: {metaname} - meta: py_minversion={py_minversion}, py_maxversion={py_maxversion}'
                    )
                    return False, 'Python min version'
            if py_maxversion != '':
                max = str(py_maxversion)
                if len(max.split('.')) == 2:
                    # if given max version has only two parts, make it the max for that version: 3.8 -> 3.8.999
                    max += '.999'
                py_maxversion = Version.format(str(max))

                self.logger.debug(f'py_maxversion={py_maxversion}, self.py_version={self.py_version}')
                if Version.compare(py_maxversion, self.py_version, '<'):
                    self.logger.debug(
                        f'meta data: {metaname} - meta: py_minversion={py_minversion}, py_maxversion={py_maxversion}'
                    )
                    return False, 'Python max version'
            # if sh_minversion != '' or sh_maxversion != '' or py_minversion != '' or py_maxversion != '':
            #    self.logger.warning(f"meta data: {metaname} - meta: sh_minversion={sh_minversion}, sh_maxversion={sh_maxversion}, py_minversion={py_minversion}, py_maxversion={py_maxversion}")
        return True, ''

    def _get_filelist(self, selection):
        """
        returns a list of files with all paths for a requirements.txt within a
        certain selection subpath.
        Currently selection is one of 'modules', 'lib', 'plugins'

        On a native Linux without specialities this is normally "/usr/local/smarthome"
        When inspecting the plugins then all requirements.txt for previous plugin versions should be omitted from the list.
        The names of previous plugins subdirectories start with "_pv"
        """
        self.logger.debug("_get_filelist for '{}'".format(selection))
        file_list = []
        basedir_level = self.sh_basedir.count(os.sep)
        for root, dirnames, filenames in os.walk(self.sh_basedir + os.sep + selection):
            level = root.count(os.sep)
            # self.logger.debug("level = {}: root = {}".format(level, root))
            if (selection == 'plugins' and '_pv' not in root) or (level < basedir_level + 3):
                for filename in fnmatch.filter(filenames, 'requirements.txt'):
                    use_it = True
                    msg = ''
                    if selection == 'plugins':
                        if self.for_tests:
                            use_it, msg = self._test_plugin_versions(os.path.join(root, filename))
                    if use_it:
                        # print("level = {}: root = {}".format(level, root))
                        file_list.append(os.path.join(root, filename))
                        self.logger.debug("found '{}'".format(os.path.join(root, filename)))
                    else:
                        self.logger.info(f'Not appended: ({msg}) all: {root}')
        self.logger.debug("_get_filelist found '{}'".format(file_list))
        return file_list

    def _build_filelists(self, selection):

        self.logger.debug(f'_build_filelists: selection={selection}')
        self._module_files = []
        self._plugin_files = []
        self._core_files = []  # to be a list in the future
        self._user_files = []

        if selection in ['modules', 'base', 'all', 'conf_all']:
            # build list of all modules with requirements
            self._module_files = self._get_filelist('modules')

        if selection in ['plugins', 'all']:
            # build list of all plugins with requirements
            self._plugin_files = self._get_filelist('plugins')

        if selection in ['conf_plugins', 'conf_all']:
            # List of requirements for configured packages is prebuilt
            # self._conf_plugin_files = self._conf_plugin_files
            pass

        if selection in ['core', 'base', 'all', 'conf_all']:
            # Read core requirements
            self._core_files = self._get_filelist('lib')

        if selection in ['core', 'all', 'conf_all']:
            # Read requirements for userfunctions and logics
            self._user_files = self._get_filelist('functions')
            self._user_files += self._get_filelist('logics')

        # self.logger.warning(f"_build_filelists: selection={selection=}\n- {self._module_files=}\n- {self._core_files=}\n- {self._plugin_files=}\n- {self._user_files=}\n- {self._plugin_files=}\n- {self._conf_plugin_files=}")

        return

    def _read_requirementfile(self, fname, requirements, add_info, references=None):
        """
        Add the lines of a requirements file to the collected requirements.

        :param fname: requirements file
        :param requirements: line -> sources, extended by this file
        :param add_info: description of the source
        :param references: line -> (DirectReference, sources) for plugin files; None if the file
                           must not require packages by URL
        """

        package = ''.join((fname.split(os.sep))[-2:-1])

        with open(fname, encoding='utf8') as ifile:
            for line in ifile:
                if len(line.rstrip()) != 0:
                    #                self.setdefault(line.rstrip(), []).append('SmartHomeNG ' + package)
                    if add_info.endswith(' '):
                        info = add_info + "'" + package + "'"
                    else:
                        info = add_info + package
                    url = url_requirement(line)
                    reference = parse_direct_reference(line)
                    if url is None:
                        requirements.setdefault(line.rstrip(), []).append(info)
                    elif references is None:
                        if add_info.startswith('SmartHomeNG'):
                            self.core_url_requirements.append((fname, url))
                        self.logger.error(f"{fname}: only plugins may require packages by URL, ignoring '{url}'")
                    elif reference is None:
                        self.logger.error(f"{fname}: a URL requirement is written 'name @ url', ignoring '{url}'")
                    else:
                        references.setdefault(reference.requirement, (reference, []))[1].append(info)
        return

    def __read_requirementfiles(self):

        requirements = {}
        references = {}
        self.core_url_requirements = []

        # Read requirements for core
        # self.logger.warning(f"__read_requirementfiles: self._core_files={self._core_files}")
        for fname in self._core_files:
            self._read_requirementfile(fname, requirements, 'SmartHomeNG-')

        # Read requirements for modules
        # self.logger.warning(f"__read_requirementfiles: self._module_files={self._module_files}")
        for fname in self._module_files:
            self._read_requirementfile(fname, requirements, 'SmartHomeNG-module ')

        # Read requirements for plugins
        # self.logger.warning(f"__read_requirementfiles: self._plugin_files={self._plugin_files}")
        for fname in self._plugin_files:
            self._read_requirementfile(fname, requirements, 'plugin ', references)

        # Read requirements for configured plugins
        # self.logger.warning(f"__read_requirementfiles: self._conf_plugin_files={self._conf_plugin_files}")
        for fname in self._conf_plugin_files:
            self._read_requirementfile(fname, requirements, self._conf_plugin_files_label, references)

        # Read user defined requirements for userfunctions (and logics)
        # self.logger.warning(f"__read_requirementfiles: self._user_files={self._user_files}")
        for fname in self._user_files:
            self._read_requirementfile(fname, requirements, 'user-defined ')

        return requirements, references

    def _log_conflicting_references(self, references: dict) -> None:
        """
        Log the packages which plugins reference with differing URLs or refs.

        :param references: line -> (DirectReference, sources)
        """
        packages = {}
        for reference, sources in references.values():
            if marker_applies(reference.marker):
                targets = packages.setdefault(reference.name, {})
                targets.setdefault(reference.target, []).append(f'{reference.requirement} ({", ".join(sources)})')
        for name, targets in packages.items():
            if len(targets) > 1:
                required = '; '.join(line for lines in targets.values() for line in lines)
                self.logger.error(f"Conflicting requirements for '{name}': {required}")

    def _consolidate_requirements(self, packagelist):

        for package in packagelist:
            package['sort'] = package['key'] + '+' + package['req'][0][0] + package['req'][0][1]

        # sort = <package>+<python-version req (if specified)+reqversion>
        packagelist_sorted = sorted(packagelist, key=lambda k: k['sort'])
        self.logger.info('_consolidate_requirements: packagelist_sorted={}'.format(packagelist_sorted))

        packagelist_consolidated = []
        self.logger.debug("Req_files: _consolidate_requirements: packagelist_sorted = '{}'".format(packagelist_sorted))
        for p in packagelist_sorted:
            self.logger.debug("Req_files: -  p = '{}'".format(p))
            # check each package requirement entry against the consolidated list
            for idx, package_consolidated in enumerate(packagelist_consolidated):
                # test if a package already has an entry in the consolidated requirements list
                if p['key'] == package_consolidated['key']:
                    # check if the requirement operators are equal
                    if p['req'][0][0] == package_consolidated['req'][0][0]:
                        # if the requirement operators are equal: check if => and version is met
                        if p['req'][0][0] == '>=' and (p['req'][0][1]) >= package_consolidated['req'][0][1]:
                            # if operator is >= and version of p >= version of package_consolidated
                            if package_consolidated['used_by'] != p['used_by']:
                                # join list of plugins that use the package
                                pl = package_consolidated['used_by']
                                pl.extend(p['used_by'])
                                p['used_by'] = pl
                                packagelist_consolidated[idx] = p
                            break
                        elif p['req'][0][0] == '==' and (p['req'][0][1]) >= package_consolidated['req'][0][1]:
                            # if operator is == and version of p >= version of package_consolidated
                            # join list of plugins that use the package and set this package requirement in consolidated
                            pl = package_consolidated['used_by']
                            pl.extend(p['used_by'])
                            p['used_by'] = pl
                            packagelist_consolidated[idx] = p
                        else:
                            print(
                                '?gleiche? Version von {}: consolidated = {}, further = {}, used by {}'.format(
                                    package_consolidated['pkg'],
                                    package_consolidated['req'][0][1],
                                    p['req'][0][1],
                                    p['used_by'],
                                )
                            )
                            break
                    elif package_consolidated['req'][0][0] == '==':
                        # if the requirements are not equal
                        # if operator is ==
                        if p['req'][0][0] == '>=' and (package_consolidated['req'][0][1] >= p['req'][0][1]):
                            # if package req is >= and consolidated req is ==, add only packege to used by
                            pl = package_consolidated['used_by']
                            pl.extend(p['used_by'])
                            packagelist_consolidated[idx]['used_by'] = pl
                            break
                        else:
                            print('ERROR: Requirements cannot be reconciled')
                            print(
                                package_consolidated['pkg']
                                + ': '
                                + package_consolidated['req'][0][0]
                                + package_consolidated['req'][0][1]
                                + ' is incompatible to '
                                + p['req'][0][0]
                                + p['req'][0][1]
                            )
                            packagelist_consolidated.append(p)
                    elif p['req'][0][0] == '==':
                        # p Gleichheit p['key']=py-vapid+: >< / >1.8.2<
                        print(
                            f"p Gleichheit p['key']='{p['key']}': package_consolidated >{package_consolidated['req'][0][1]}< / p['req'] >{p['req'][0][1]}<"
                        )
                        print(f'p = {p}')
                    elif package_consolidated['req'][0][0] == '':
                        # if consolidated version has no special requirements
                        self.logger.debug(
                            '_consolidate_requirements: package_consolidated requirement w/o version - pkg={}'.format(
                                package_consolidated['pkg']
                            )
                        )
                        # join list of plugins that use the package
                        pl = package_consolidated['used_by']
                        pl.extend(p['used_by'])
                        p['used_by'] = pl
                        packagelist_consolidated[idx] = p
                        break

            else:
                packagelist_consolidated.append(p)

        self.logger.debug(
            "Req_files: _consolidate_requirements: packagelist_consolidated = '{}'".format(packagelist_consolidated)
        )
        return packagelist_consolidated

    def _write_header(self, ofile, filename):
        pip_statement = 'pip3 install -r ' + filename
        pip_statement = pip_statement.ljust(49)
        ofile.write('\n')
        ofile.write('#   +--------------------------------------------------+\n')
        ofile.write('#   |                 SmartHomeNG                      |\n')
        ofile.write("#   |            DON'T EDIT THIS FILE                  |\n")
        ofile.write('#   |           THIS FILE IS GENERATED                 |\n')
        ofile.write('#   |              BY lib/shpypi.py                    |\n')
        ofile.write(
            '#   |            ON ' + datetime.datetime.now().strftime('%d.%m.%Y %H:%M') + '                   |\n'
        )
        ofile.write('#   |                                                  |\n')
        ofile.write('#   |               INSTALL WITH:                      |\n')
        ofile.write('#   | ' + pip_statement + '|\n')
        ofile.write('#   +--------------------------------------------------+\n')
        ofile.write('\n')

    def _write_resultfile(self, selection, packagelist_consolidated, requirements, references):

        for key in requirements:
            requirements[key] = sorted(requirements[key], key=lambda name: (len(name.split('.')), name))

        # pprint.pprint(requirements)

        filename = 'requirements' + os.sep + selection + '.txt'
        complete_filename = self.sh_basedir + os.sep + filename

        if packagelist_consolidated or references:
            with open(complete_filename, 'w', encoding='utf8') as outfile:
                self._write_header(outfile, filename)

                for pkg in packagelist_consolidated:
                    for req in pkg['used_by']:
                        outfile.write('# {}\n'.format(req))
                    outfile.write('{}\n\n'.format(pkg['requests']))
                for line, (_, sources) in sorted(references.items()):
                    outfile.writelines(f'# {source}\n' for source in sources)
                    outfile.write(f'{line}\n\n')
        else:
            self.logger.error('_write_resultfile: packagelist_consolidated is empty'.format())

        return complete_filename

    def set_conf_plugin_files(self, conf_plugin_filelist, label='configured plugin '):
        self._conf_plugin_files = conf_plugin_filelist
        self._conf_plugin_files_label = label

    def create_requirementsfile(self, selection):
        """
        Ths method creates a requirements-file for one of the following selections:

          - core
          - modules
          - base (core + modules)
          - plugins (all plugins in directory ../plugins
          - all (core + modules + plugins)

        :param selection: 'core' | 'modules' | 'base' | 'plugins' | 'all' | 'conf_plugins' | 'conf_all'
        :type selection: str

        :return: None
        """

        # build list of all packages
        selection = selection.lower()
        self.logger.debug("create_requirementsfile for '{}'".format(selection))
        self._build_filelists(selection)

        requirements, references = self.__read_requirementfiles()
        if selection in ['conf_plugins', 'conf_all']:
            self._log_conflicting_references(references)

        # build list of package requirement dicts
        packagelist = self._build_packagelist(requirements)

        # consolidate requirements
        packagelist_consolidated = self._consolidate_requirements(packagelist)

        self.logger.info('create_requirementsfile: selection={}, packagelist={}'.format(selection, packagelist))
        self.logger.info(
            'create_requirementsfile: selection={}, packagelist_consolidated={}'.format(
                selection, packagelist_consolidated
            )
        )

        return self._write_resultfile(selection, packagelist_consolidated, requirements, references)
