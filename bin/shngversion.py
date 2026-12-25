#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
# Copyright 2017-     Martin Sinn                           m.sinn@gmx.de
#########################################################################
#  This file is part of SmartHomeNG.
#  https://github.com/smarthomeNG/smarthome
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

import os
import re
import sys
import subprocess
import datetime
import functools
from typing import NamedTuple

sys.path.append('..')

try:
    import plugins.__init__ as plugin_vers
except ImportError:  # SmartHomeNG can run without a plugins folder
    plugin_vers = None
from lib.utils import Version

# Update auf 1.3d   wg. neuer item features on_update, on_change
# Update auf 1.3e   wg. neuer logic features for visu_websocket
# Update auf 1.3f   wg. Vorbereitung Release Candidate

# Update auf 1.4a   wg. Kennzeichnung des Stands als "nach dem v1.4 Release"
# Update auf 1.4b   wg. Kennzeichnung des Stands als "nach dem v1.4.1 Release"
# Update auf 1.4.2
# Update auf 1.4c   wg. Kennzeichnung des Stands als "nach dem v1.4.2 Release"
# Update auf 1.4d   wg. SmartPlugin Anpassung (get_configname())"
# Update auf 1.4e   wg. lib.item Anpassung (trigger_condition)"
# Update auf 1.5    wg. Release"
# Update auf 1.5.1  wg. Hotfix Release
# Update auf 1.5a   wg. Changes in lib.shtime
# Update auf 1.5b   wg. Einführung von lib.shpypi
# Update auf 1.5c   wg. Einführung von bin.shngversion.get_shng_branch()
# Update auf 1.5d   wg. Einführung von Item Strukturen
# Update auf 1.5e   wg. Einführung von Item Property 'attributes'

# Update auf 1.6    wg. Release
# Update auf 1.6a   wg. Kennzeichnung des Stands als "nach dem v1.6 Release"
# Update auf 1.6b   wg. ÄNnderung bei RelativsPath Auflösung & Doku Änderungen

# Update auf 1.7    wg. Release
# Update auf 1.7a   wg. Kennzeichnung des Stands als "nach dem v1.7 Release"

# Update auf 1.7.1  wg. Release
# Update auf 1.7.1a wg. Kennzeichnung des Stands als "nach dem v1.7.1 Release"

# Update auf 1.7.2  wg. Release
# Update auf 1.7.2a wg. Kennzeichnung des Stands als "nach dem v1.7.2 Release"
# Update auf 1.7.2b wg. Einführung von valid_list_ci in den Metadaten
# Update auf 1.7.2c wg. SmartPlugin Erweiterung: Update etc/plugin.yaml section

# Update auf 1.8      wg. Release
# Update auf 1.8a     wg. Kennzeichnung des Stands als "nach dem v1.8 Release"

# Update auf 1.8.1    wg. Release
# Update auf 1.8.1a   wg. Kennzeichnung des Stands als "nach dem v1.8.1 Release"

# Update auf 1.8.2    wg. Release
# Update auf 1.8.2a   wg. Kennzeichnung des Stands als "nach dem v1.8.2 Release"
# Update auf 1.8.2b   wg. Erweiterung des Item Loggings"
# Update auf 1.8.2c   wg. Wegen Anpassungen an mem-logging / lib.log
# Update auf 1.8.2d   wg. Unterstützung für User-Functions

# Update auf 1.9.0    wg. Release
# Update auf 1.9a     wg. Kennzeichnung des Stands als "nach dem v1.9.0 Release"

# Update auf 1.9.1    wg. Release
# Update auf 1.9.1.1  wg. Kennzeichnung des Stands als "nach dem v1.9.1 Release"
# Update auf 1.9.1.2  wg. zusätzlicher Log Level"

# Update auf 1.9.2    wg. Release
# Update auf 1.9.2.1  wg. Kennzeichnung des Repo Stands als "nach dem v1.9.2 Release"
# Update auf 1.9.2.2  wg. Globals innerhalb von Logiken"

# Update auf 1.9.3    wg. Release
# Update auf 1.9.3.1  wg. Kennzeichnung des Repo Stands als "nach dem v1.9.3 Release"
# Update auf 1.9.3.2  wg. weitere Loglevel für Plugins; Nutzung Überstzungen für module/http"
# Update auf 1.9.3.3  wg. Änderungen an SmartPlugin
# Update auf 1.9.3.4  wg. Änderungen an SmartPlugin: device_command -> mapping
# Update auf 1.9.3.5  wg. Veränderungen am websocket Modul

# Update auf 1.9.4    wg. Release
# Update auf 1.9.4.1  wg. Kennzeichnung des Repo Stands als "nach dem v1.9.4 Release"

# Update auf 1.9.5    wg. Release
# Update auf 1.9.5.1  wg. Kennzeichnung des Repo Stands als "nach dem v1.9.5 Release"
# Update auf 1.9.5.2  wg. lib.plugin Erweiterung: Neue Methode get der Klasse plugins
# Update auf 1.9.5.3  wg. Implementierung der ersten Version des adm Protokolls im Websocket Modul
# Update auf 1.9.5.4  wg. Implementierung der lib.env zur Nutzung in Logiken und env Attributen
# Update auf 1.9.5.5  wg. Modifikation von SmartPlugin und mqtt Modul (Datentyp 'dict/str')
# Update auf 1.9.5.6  wg. Initialem Support für Zugriff auf Elemente von dict-/list-Items

# Update auf 1.10.0    wg. Release
# Update auf 1.10.0.1  wg. Kennzeichnung des Repo Stands als "nach dem v1.10.0 Release"
# Update auf 1.10.0.2  wg. smartplugin: Added support for the use of asyncio in plugins
# Update auf 1.10.0.3  wg. smartplugin: Added support for suspend/resume and functions for pause_item

# Update auf 1.11.0    wg. Release
# Update auf 1.11.0.1  wg. Kennzeichnung des Repo Stands als "nach dem v1.11.0 Release"
# Update auf 1.11.0.2  wg. initialem Support für Python 3.13

# Update auf 1.12.0    wg. Release
# Update auf 1.12.0.1  wg. Kennzeichnung des Repo Stands als "nach dem v1.12.0 Release"

# Update auf 1.12.1    wg. Release
# Update auf 1.12.1.1  wg. Kennzeichnung des Repo Stands als "nach dem v1.12.1 Release"

# Update auf 1.12.2    wg. Release
# Update auf 1.12.2.1  wg. Kennzeichnung des Repo Stands als "nach dem v1.12.2 Release"
# Update auf 1.12.2.2  wg. Kennzeichnung für sh_minversion

# Update auf 2.0.0-dev.1 wg. Umstellung auf Semantic Versioning (siehe doc/dev/public_api.md)
# Update auf 2.0.0-dev.2 wg. Kennzeichnung für sh_minversion der Plugins, die den 2.0 Core brauchen

# Update auf 2.0.0     wg. Release
# Update auf 2.1.0-dev.0 wg. Kennzeichnung des Repo Stands als "nach dem v2.0.0 Release"
# Update auf 2.1.0-dev.1 wg. Kennzeichnung für sh_minversion des mcp Plugins (strict Item-Schreibzugriffe)
# Update auf 2.1.0-dev.2 wg. Kennzeichnung für sh_minversion: pause_item im SmartPlugin

# Update auf 2.1.0-dev.3 wg. Kennzeichnung für sh_minversion: Plugin-Requirements nach pep508
shNG_version = '2.1.0-dev.3'
shNG_branch = 'develop'
shNG_releasedate = '25. November 2026'

# ---------------------------------------------------------------------------------
BASE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


class GitData(NamedTuple):
    """
    What git reports about a checkout

    Without usable git data, ``error`` holds the reason, the commit fields are empty and ``branch`` is the branch
    stored in the source code.
    """

    commit: str
    commit_short: str
    branch: str
    describe: str
    error: str = ''


def _git(path: str, *args: str) -> str:
    """
    Run a git command in the repository at path

    :return: output of the command
    :raises OSError: git can not be executed
    :raises subprocess.CalledProcessError: git reports an error, its message is in ``stderr``
    """
    # -C instead of os.chdir(): the cwd is shared by all threads of the process
    return subprocess.run(['git', '-C', path, *args], capture_output=True, text=True, check=True).stdout.strip()


def _stored_branch(sub: str = '') -> str:
    """Return the branch stored in the source code of the core (default) or of the plugins (``sub='plugins'``)"""
    if sub == 'plugins' and plugin_vers is not None:
        return getattr(plugin_vers, 'plugin_branch', lambda: shNG_branch)()
    return shNG_branch


def read_git_data(sub: str = '') -> GitData:
    """
    Read the git data of the checkout on disk, which can be newer than the running code

    :param sub: subdirectory with its own repository ('plugins'), empty for the core
    """
    path = os.path.join(BASE, sub)
    try:
        return GitData(
            commit=_git(path, 'rev-parse', 'HEAD'),
            commit_short=_git(path, 'rev-parse', '--short', 'HEAD'),
            branch=_git(path, 'rev-parse', '--abbrev-ref', 'HEAD'),
            describe=_git(path, 'describe', '--all', '--always'),
        )
    except subprocess.CalledProcessError as e:
        error = e.stderr.strip().partition('\n')[0] or str(e)
    except OSError as e:
        error = str(e)
    return GitData(commit='', commit_short='', branch=_stored_branch(sub), describe='', error=error)


@functools.cache
def get_git_data(sub: str = '') -> GitData:
    """
    Return the git data of the running code: it is read once per process, at the first call

    :param sub: subdirectory with its own repository ('plugins'), empty for the core
    """
    return read_git_data(sub)


# ---------------------------------------------------------------------------------


def build_version(version, *build_parts):
    """
    Append semver build metadata (``+part.part``) to a version

    Characters outside of ``[0-9A-Za-z-]`` (e.g. in branch names like ``feature/x``) are replaced by ``-``;
    empty parts are skipped.
    """
    build = '.'.join(re.sub(r'[^0-9A-Za-z-]', '-', part) for part in build_parts if part)
    return version + '+' + build if build else version


def get_shng_main_version():
    return Version.format(shNG_version)


def get_shng_plugins_version():
    return Version.format(Version.strip_build(get_plugins_version()))


def _version_with_git_data(version: str, git_data: GitData) -> str:
    """Append commit and branch to a version; a release without git data stays as it is"""
    if git_data.error and git_data.branch == 'master':
        return version
    return build_version(version, git_data.commit_short, git_data.branch)


def get_shng_version():
    return _version_with_git_data(get_shng_main_version(), get_git_data())


def get_shng_version_date():
    now = datetime.datetime.now()

    if shNG_branch == 'master':
        return shNG_releasedate
    else:
        return now.strftime('%d. %B %Y')


def get_shng_branch():
    return get_git_data().branch


def get_shng_description():
    return get_git_data().describe


def get_plugins_version():
    try:
        version = plugin_vers.plugin_release()
    except AttributeError:
        version = get_shng_main_version()
    return _version_with_git_data(Version.format(version), get_git_data('plugins'))


def get_plugins_branch():
    return get_git_data('plugins').branch


def get_plugins_description():
    return get_git_data('plugins').describe


def get_shng_docversion():
    version = get_shng_main_version()
    branch = get_shng_branch()
    if branch != 'master':
        version += ' ' + branch
    return version


if __name__ == '__main__':
    print()
    print('get_shng_main_version:', get_shng_main_version())
    print()
    print('get_shng_version     :', get_shng_version())
    print(' - description       :', get_shng_description())
    print()
    print('get_plugins_version  :', get_plugins_version())
    print(' - description       :', get_plugins_description())
    print()
