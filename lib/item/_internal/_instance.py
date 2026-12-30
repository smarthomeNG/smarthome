#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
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

"""
The item attribute ``instance``: normalization and inheritance by child items.

An item's own ``instance`` is a section name of ``plugin.yaml`` or a list of them. The value that applies
to the item (its own, or the nearest ancestor's) is stored in ``item.conf['instance']`` as a list of
strings, where ``''`` stands for the default (unnamed) plugin instance. SmartPlugin reads it when it
resolves plugin attributes.
"""

import functools
import logging
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field

from lib.constants import INSTANCE_DEFAULT, KEY_INSTANCE
from lib.model.smartplugin import SmartPlugin
from lib.plugin import Plugins, PluginSection

logger = logging.getLogger(__name__)

MAX_REPORTED_ITEMS = 20
"""Number of items listed per category in the message about an unknown section"""


def normalize_instances(value) -> list[str]:
    """
    Convert the configured value of ``instance`` to a list of section names

    :param value: a section name, a list of section names, or None
    :return: list of names; ``''`` for an empty value or the keyword ``default``
    """
    entries = value if isinstance(value, (list, tuple)) else [value]
    names = (str(entry).strip() if entry is not None else '' for entry in entries)
    return ['' if name == INSTANCE_DEFAULT else name for name in names]


def apply_effective_instance(item, config: Collection[str]) -> None:
    """
    Record the item's own ``instance`` and store the effective value in ``item.conf``

    An item without an own ``instance`` takes the effective value of its parent. Nothing is stored if
    no item in the chain sets one, or if ``legacy_instances`` is set: ``instance`` then only names the
    instance of a struct.

    :param item: ``Item`` instance whose ``conf`` has been built from *config*
    :param config: attribute configuration the item is built from
    """
    item._own_instance = None
    if getattr(item._sh, '_legacy_instances', False):
        return
    own = normalize_instances(config[KEY_INSTANCE]) if KEY_INSTANCE in config else None
    item._own_instance = own
    effective = own if own is not None else _inherited_instances(item)
    if effective is not None:
        item.conf[KEY_INSTANCE] = list(effective)


@dataclass
class _UnknownSection:
    """Where items refer to a name that is no section of the plugin configuration"""

    section: PluginSection | None
    """The section as remembered from an earlier plugin configuration, None if there never was one"""
    in_instance: bool = False
    """The name is used in the item attribute ``instance``, not only in ``attr@<name>``"""
    set_by: list[str] = field(default_factory=list)
    """Paths of the items whose own ``instance`` contains the name"""
    unread: dict[str, list[str]] = field(default_factory=dict)
    """Attributes that no plugin instance reads because of the name, by item path"""
    plugins: set[str] = field(default_factory=set)
    """Names of the loaded plugins these attributes belong to"""

    def add_unread(self, path: str, attribute: str, plugins: Collection[str]) -> None:
        """Add an attribute of the item *path* that belongs to *plugins*"""
        self.unread.setdefault(path, []).append(attribute)
        self.plugins.update(plugins)

    def message(self, name: str) -> str:
        """Return the text to log for the section *name*"""
        parts = [f"'{name}' is not a section of the plugin configuration, but items refer to it."]
        if self.section is not None:
            parts.append(f"It used to be a section of the plugin '{self.section.plugin}'.")
        if self.set_by:
            parts.append(f"Items with this 'instance': {_shortened(self.set_by)}.")
        if self.unread:
            plugins = f' of {", ".join(sorted(self.plugins))}' if self.plugins else ''
            parts.append(f'Attributes{plugins} without a plugin instance: {_shortened(_item_attributes(self.unread))}.')
        if self.section is not None:
            parts.append("To switch a section off without this message, set 'plugin_enabled: false' in it.")
        elif self.in_instance:
            parts.append('The default instances of all plugins leave out the attributes without @ of these items.')
        return ' '.join(parts)


def _shortened(entries: list[str]) -> str:
    """
    Join *entries* for a log message; entries after the first MAX_REPORTED_ITEMS are only counted

    :param entries: texts to join
    """
    text = ', '.join(entries[:MAX_REPORTED_ITEMS])
    more = len(entries) - MAX_REPORTED_ITEMS
    return f'{text} and {more} more' if more > 0 else text


def report_unknown_sections(items: Iterable) -> None:
    """
    Log one message for every name used in *items* that is no section of the plugin configuration

    A name in the item attribute ``instance`` that never was a section is an error, because it takes the attributes
    without ``@`` of all plugins away from the default instances. A name used in ``attr@<name>`` only, or a section that
    was removed from the configuration, concerns a single plugin and is a warning.

    :param items: ``Item`` instances
    """
    plugins = Plugins.get_instance()
    if plugins is None:
        return
    instances_of = functools.cache(functools.partial(_instances_by_plugin, plugins))
    unknown: dict[str, _UnknownSection] = {}

    def unknown_names(names: Iterable[str]) -> list[str]:
        """
        Return the *names* that are no configured section and prepare their entries in ``unknown``

        A removed section is returned as it was spelled in the configuration, whatever its spelling in the item.
        """
        found: dict[str, None] = {}
        for name in filter(None, names):
            section = plugins.find_section(name)
            if section is None or not section.configured:
                name = name if section is None else section.name
                unknown.setdefault(name, _UnknownSection(section))
                found[name] = None
        return list(found)

    for item in items:
        if getattr(item._sh, '_legacy_instances', False):
            continue
        for name in unknown_names(item._own_instance or ()):
            unknown[name].set_by.append(item._path)
        effective = unknown_names(item.conf.get(KEY_INSTANCE, ()))
        for name in effective:
            unknown[name].in_instance = True
        for key in item.conf:
            attribute, at, suffix = key.partition('@')
            if at:
                for name in unknown_names([suffix] if suffix not in ('*', INSTANCE_DEFAULT) else ()):
                    unknown[name].add_unread(item._path, key, instances_of(attribute))
            elif effective:
                unread = [
                    plugin
                    for plugin, instances in instances_of(attribute).items()
                    if not any(instance.has_iattr(item.conf, attribute) for instance in instances)
                ]
                for name in effective:
                    section = unknown[name].section
                    concerned = [plugin for plugin in unread if section is None or section.plugin == plugin]
                    if concerned:
                        unknown[name].add_unread(item._path, key, concerned)
    for name, entry in unknown.items():
        is_error = entry.in_instance and entry.section is None
        logger.log(logging.ERROR if is_error else logging.WARNING, entry.message(name))


def report_unread_attributes(items: Iterable) -> None:
    """
    Log a warning for every plugin with several instances, none of them the default one, if *items* have attributes
    without ``@`` that no instance reads

    Not reported are items whose ``instance`` names a section of the plugin or no section at all (see
    :func:`report_unknown_sections`), and items that have another attribute of the plugin that is read: a plugin may use
    the attributes without ``@`` as an addition to it.

    :param items: ``Item`` instances
    """
    plugins = Plugins.get_instance()
    if plugins is None:
        return
    if not any(isinstance(plugin, SmartPlugin) and plugin.get_instance_name() for plugin in plugins.return_plugins()):
        return
    sections = plugins.plugins_without_default_instance()
    if not sections:
        return
    instances_of = functools.cache(functools.partial(_instances_by_plugin, plugins))
    unread: dict[str, dict[str, list[str]]] = {}
    for item in items:
        if getattr(item._sh, '_legacy_instances', False):
            continue
        named = [plugins.find_section(name) for name in item.conf.get(KEY_INSTANCE, ()) if name]
        if None in named:
            continue
        skipped = {section.plugin for section in named if section is not None}
        candidates: dict[str, list[str]] = {}
        for key in item.conf:
            attribute, at, _ = key.partition('@')
            readers = {
                plugin
                for plugin, instances in instances_of(attribute).items()
                if any(instance.has_iattr(item.conf, attribute) for instance in instances)
            }
            skipped |= readers
            if not at and not readers:
                for plugin in instances_of(attribute):
                    candidates.setdefault(plugin, []).append(key)
        for plugin, attributes in candidates.items():
            if plugin in sections and plugin not in skipped:
                unread.setdefault(plugin, {})[item._path] = attributes
    for plugin, attributes in unread.items():
        # items of the core would otherwise push those of the user out of the shortened list
        attributes = dict(sorted(attributes.items(), key=lambda entry: entry[0].startswith('env.')))
        logger.warning(
            f"Plugin '{plugin}' is used by the sections {', '.join(sections[plugin])}, none of them is the default "
            f'instance. So no instance reads these attributes without @: {_shortened(_item_attributes(attributes))}. '
            f"Name the section in the items, or set 'default_instance: true' in one of the sections."
        )


def _item_attributes(attributes: Mapping[str, list[str]]) -> list[str]:
    """
    Return one text per item for a log message

    :param attributes: attribute names by item path
    """
    return [f'{path} ({", ".join(names)})' for path, names in attributes.items()]


def _instances_by_plugin(plugins: Plugins, attribute: str) -> dict[str, list]:
    """
    Return the loaded instances of the plugins that define an item attribute, by plugin name

    :param plugins: the plugin registry
    :param attribute: attribute name without ``@<instance>``
    """
    found: dict[str, list] = {}
    for plugin in plugins.return_plugins():
        metadata = getattr(plugin, 'metadata', None)
        if metadata is None:
            continue
        section = plugins.find_section(plugin.get_configname())
        if section is None:
            continue
        prefixes = tuple(metadata.itemprefixdefinitions or ())
        if attribute in (metadata.itemdefinitions or ()) or attribute.startswith(prefixes):
            found.setdefault(section.plugin, []).append(plugin)
    return found


def _inherited_instances(item) -> list[str] | None:
    """
    Return the effective ``instance`` of the item's parent, or None if there is none

    :param item: ``Item`` instance
    """
    return getattr(item._parent, 'conf', {}).get(KEY_INSTANCE)


def inheriting_descendants(item) -> list:
    """
    Return the descendants whose effective ``instance`` comes from *item* or its ancestors

    The walk does not enter the subtree of a descendant that sets its own ``instance``. A parent is
    listed before its children.

    :param item: ``Item`` instance to start at
    :return: list of ``Item`` instances
    """
    found = []
    for child in item.return_children():
        if child._own_instance is None:
            found.append(child)
            found.extend(inheriting_descendants(child))
    return found


def refresh_inherited_instance(item) -> None:
    """
    Take over the effective ``instance`` of the parent into the ``conf`` of an item without its own

    :param item: ``Item`` instance that sets no ``instance`` itself
    """
    inherited = _inherited_instances(item)
    if inherited is None:
        item.conf.pop(KEY_INSTANCE, None)
    else:
        item.conf[KEY_INSTANCE] = list(inherited)
