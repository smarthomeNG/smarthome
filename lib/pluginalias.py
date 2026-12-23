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

"""Deprecated access to plugins as ``sh.<section>``; ``sh.plugins.<section>`` replaces it. To be removed in 3.0."""

import logging
import sys
from types import FrameType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from lib.model.smartplugin import SmartPlugin

logger = logging.getLogger(__name__)


def _describe_caller(frame: FrameType) -> str:
    """
    Describe the code executed in a frame

    :param frame: frame of the calling code
    :return: path of the item for an expression of an item, otherwise file name and line number
    """
    if frame.f_code.co_filename == '<string>':
        item = frame.f_globals.get('item')
        if item is not None:
            return f"an expression of item '{item}'"
    return f'{frame.f_code.co_filename}, line {frame.f_lineno}'


def add_plugin_alias(smarthome: 'PluginAliasMixin', name: str, plugin: 'SmartPlugin') -> None:
    """
    Make a plugin available as ``sh.<name>``, unless the name is already in use

    :param smarthome: the ``sh`` object
    :param name: name of the plugin's section in etc/plugin.yaml
    :param plugin: the plugin instance
    """
    aliases = vars(smarthome).setdefault('_plugin_aliases', {})
    if name not in aliases and not hasattr(smarthome, name):
        aliases[name] = plugin


def remove_plugin_alias(smarthome: 'PluginAliasMixin', name: str, plugin: 'SmartPlugin') -> None:
    """
    Remove the alias of a plugin, an alias of another plugin is kept

    :param smarthome: the ``sh`` object
    :param name: name of the plugin's section in etc/plugin.yaml
    :param plugin: the plugin instance
    """
    aliases = vars(smarthome).get('_plugin_aliases', {})
    if aliases.get(name) is plugin:
        del aliases[name]


class PluginAliasMixin:
    """
    Resolves ``sh.<section>`` to the plugin of that section and logs a warning, once for each place using it.

    Items and attributes of the ``sh`` object take precedence over a plugin of the same name.
    """

    # hidden from type checkers, which would accept every misspelled attribute of sh otherwise
    if not TYPE_CHECKING:

        def __getattr__(self, name: str) -> 'SmartPlugin':
            """
            Return the plugin of section ``name``; Python calls this only if there is no attribute of that name

            :param name: name of the missing attribute
            :return: the plugin instance
            """
            try:
                plugin = self.__dict__['_plugin_aliases'][name]
            except KeyError:
                raise AttributeError(
                    f"'{type(self).__name__}' object has no attribute '{name}'", name=name, obj=self
                ) from None

            caller = _describe_caller(sys._getframe(1))
            reported = self.__dict__.setdefault('_plugin_alias_callers', set())
            if (name, caller) not in reported:
                reported.add((name, caller))
                logger.warning(
                    f"DEPRECATED: 'sh.{name}' is used to access a plugin in {caller}. This will be removed in "
                    f"SmartHomeNG 3.0, use 'sh.plugins.{name}' instead (tools/upgrade_check.py --only plugin-alias)"
                )
            return plugin
