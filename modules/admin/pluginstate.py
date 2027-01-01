#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
#  Copyright 2026-       SmartHomeNG Contributors    https://smarthomeng.de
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
#  along with SmartHomeNG. If not, see <http://www.gnu.org/licenses/>.
#########################################################################

"""What the admin interface tells about a plugin: installed version, whether it is paused, why to load it again."""

import os
import re
from enum import StrEnum
from typing import TYPE_CHECKING

from .pullimpact import PendingReloads

if TYPE_CHECKING:
    from lib.model.smartplugin import SmartPlugin
    from lib.plugin import Plugins


#: version in the section ``plugin`` of a plugin.yaml
_VERSION = re.compile(r"""^plugin:.*\n(?:[ \t#].*\n|\s*\n)*?[ \t]+version:[ \t]*['"]?([^\s'"#]+)""", re.MULTILINE)


def file_stamp(filename: str) -> tuple[int, ...] | None:
    """
    Return a value that changes when a file is edited or replaced

    :param filename: path of the file
    :return: the value, None if there is no such file
    """
    try:
        stat = os.stat(filename)
    except OSError:
        return None
    return (stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_size)


class InstalledVersions:
    """
    Versions of the plugins on disk, cheap enough to be polled

    Files are only read if they are new or changed, and searched instead of parsed: parsing the definitions of many
    plugins takes seconds on a Raspberry Pi.
    """

    def __init__(self) -> None:
        self._versions: dict[str, tuple[tuple[int, ...], str]] = {}

    def get(self, filename: str) -> str:
        """
        Return the version a plugin.yaml states

        :param filename: path of the plugin.yaml
        :return: the version, empty if the file is missing or has none
        """
        stamp = file_stamp(filename)
        if stamp is None:
            self._versions.pop(filename, None)
            return ''
        known = self._versions.get(filename)
        if known is None or known[0] != stamp:
            try:
                with open(filename, encoding='utf8', errors='replace') as f:
                    match = _VERSION.search(f.read())
            except OSError:
                return ''
            known = self._versions[filename] = (stamp, match.group(1) if match else '')
        return known[1]


class ReloadReason(StrEnum):
    """What changed since a plugin was loaded"""

    CODE = 'code'
    CONFIG = 'config'


def reload_reasons(
    plugins: 'Plugins', pending: PendingReloads, configname: str, section: dict | None
) -> list[ReloadReason]:
    """
    Tell why a plugin should be loaded again

    :param plugins: the plugin loader
    :param pending: plugins whose files were updated by a pull
    :param configname: name of the section in etc/plugin.yaml
    :param section: content of the section, None if it does not exist any more
    :return: code if its files changed, config if its settings changed; empty if the plugin is not loaded
    """
    plugin = plugins.return_plugin(configname)
    if plugin is None:
        return []
    reasons = []
    if configname in pending or plugin.metadata._changed_on_disk():
        reasons.append(ReloadReason.CODE)
    if section is not None and plugins.changed_settings(configname, section):
        reasons.append(ReloadReason.CONFIG)
    return reasons


def running_values(plugins: 'Plugins', configname: str, section: dict) -> dict[str, object]:
    """
    Return the parameters a loaded plugin uses with another value than the configured one

    :param plugins: the plugin loader
    :param configname: name of the section in etc/plugin.yaml
    :param section: content of the section
    :return: values in use by parameter name, None for parameters whose value is not to be shown
    """
    plugin = plugins.return_plugin(configname)
    if plugin is None:
        return {}
    return {
        name: None if plugin._hide_parameters.get(name) else plugin._parameters[name]
        for name in sorted(plugins.changed_settings(configname, section))
        if name in plugin._parameters
    }


def is_paused(plugin: 'SmartPlugin') -> bool:
    """
    Tell whether somebody paused the plugin with its pause item

    Many plugins set the item themselves when they are stopped for any reason, so that does not count.

    :param plugin: loaded plugin
    :return: True if the plugin is not working because of its pause item
    """
    item = plugin._pause_item
    if item is None or not item():
        return False
    if plugin.alive and not getattr(plugin, 'suspended', False):
        return False
    return item.property.last_change_by.split(':')[0] != plugin.get_fullname()
