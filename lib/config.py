#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
# Copyright 2013 Marcus Popp                               marcus@popp.mx
# Copyright 2016 The SmartHomeNG team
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

"""
This library does the handling and parsing of the configuration of SmartHomeNG.


:Warning: This library is part of the core of SmartHomeNG. It **should not be called directly** from plugins!
"""

import copy
import logging
import collections
import keyword
import os
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING

from lib.utils import Utils
import lib.shyaml as shyaml
from lib.constants import INSTANCE_DEFAULT, YAML_FILE

if TYPE_CHECKING:
    from lib.item._internal._treediff import AttrValue, ItemFileError

logger = logging.getLogger(__name__)

valid_item_chars = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_'
valid_attr_chars = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_@*'
digits = '0123456789'
reserved = ['set', 'get', 'property']

REMOVE_ATTR = 'attr'
REMOVE_PATH = 'path'


@dataclass
class _ItemFileErrorCollector:
    """Collects the errors of one ``parse_itemsdir()`` run; ``filename`` is the item file being parsed."""

    errors: 'list[ItemFileError]'
    filename: str = ''


_item_file_errors: ContextVar[_ItemFileErrorCollector | None] = ContextVar('item_file_errors', default=None)


def _report_item_file_error(message: str, path: str | None = None) -> None:
    """Record an error of the item file being parsed; does nothing outside of a collecting ``parse_itemsdir()``."""
    collector = _item_file_errors.get()
    if collector is not None:
        from lib.item._internal._treediff import ItemFileError  # lib.item imports lib.config at import time

        collector.errors.append(ItemFileError(collector.filename, message, path))


def parse_basename(basename, configtype=''):
    """
    Load and parse a single configuration and merge it to the configuration tree
    The configuration is only specified by the basename.
    The configuration is read from the .yaml file.

    :param basename: Name of the configuration
    :param configtype: Optional string with config type (only used for log output)
    :type basename: str
    :type configtype: str

    :return: The resulting merged OrderedDict tree
    :rtype: OrderedDict
    """
    config = parse(basename + YAML_FILE)
    if config == {}:
        if configtype == 'module':
            logger.warning(f"No valid file '{basename}{YAML_FILE}' found with {configtype} configuration")
        elif configtype == 'plugin':
            logger.warning(
                f"No plugins configured: no valid file '{basename}{YAML_FILE}' found with plugin configuration"
            )
        elif configtype != 'logics':
            logger.error(f"No valid file '{basename}.*' found with {configtype} configuration")
    return config


def parse_itemsdir(
    itemsdir,
    item_conf,
    addfilenames=False,
    struct_dict: dict | None = None,
    errors: 'list[ItemFileError] | None' = None,
):
    """
    Load and parse item configurations and merge it to the configuration tree
    The configuration is only specified by the name of the directory.
    All .yaml files in the directory are read.

    :param itemsdir:      Name of folder containing the configuration files
    :param item_conf:     Optional OrderedDict tree, into which the configuration should be merged
    :param addfilenames:
    :param struct_dict:   dict with all defined structs (from /etc/structs.yaml and from loaded plugins)
    :param errors:        if given, receives an ItemFileError for every YAML load error, parse exception and
                          unresolvable struct reference; the affected files are still parsed as far as possible
    :type itemsdir:       str
    :type item_conf:      OrderedDict
    :type addfilenames:
    :type struct_dict:    dict / OrderedDict
    :type errors:         list[ItemFileError] | None

    :return: The resulting merged OrderedDict tree
    :rtype: OrderedDict
    """
    if struct_dict is None:
        struct_dict = {}
    logger.info(f'parse_itemsdir: Beginning to parse items directory {itemsdir}')
    collector = None if errors is None else _ItemFileErrorCollector(errors)
    token = _item_file_errors.set(collector)
    try:
        for item_file in sorted(os.listdir(itemsdir)):
            if not item_file.startswith('.'):
                if item_file.endswith(YAML_FILE):
                    if item_file == 'logic' + YAML_FILE and itemsdir.find(os.path.join('lib', 'env')) > -1:
                        logger.info(f'parse_itemsdir: skipping logic definition file = {itemsdir + item_file}')
                    else:
                        if collector is not None:
                            collector.filename = item_file
                        try:
                            item_conf = parse(
                                itemsdir + item_file, item_conf, addfilenames, parseitems=True, struct_dict=struct_dict
                            )
                        except Exception as e:
                            logger.exception(f'Problem reading {item_file}: {e}')
                            _report_item_file_error(f'{type(e).__name__}: {e}')
                            continue
    finally:
        _item_file_errors.reset(token)
    logger.info(f'parse_itemsdir: Finished parsing items directory {itemsdir}')
    return item_conf


def parse(filename, config=None, addfilenames=False, parseitems=False, struct_dict: dict | None = None):
    """
    Load and parse a configuration file and merge it to the configuration tree
    Depending on the extension of the filename, the apropriate parser is called

    :param filename: Name of the configuration file
    :param config: Optional OrderedDict tree, into which the configuration should be merged

    :param struct_dict:   dict with all defined structs (from /etc/structs.yaml and from loaded plugins)
    :type filename: str
    :type config: OrderedDict

    :return: The resulting merged OrderedDict tree
    :rtype: OrderedDict
    """
    if struct_dict is None:
        struct_dict = {}
    if filename.startswith('.'):
        return {}
    if filename.endswith(YAML_FILE) and os.path.isfile(filename):
        return parse_yaml(filename, config, addfilenames, parseitems, struct_dict)
    return {}


# --------------------------------------------------------------------------------------


def remove_keys(ydata, func, remove: list | None = None, level=0, msg=None, key_prefix=''):
    """
    Removes given keys from a dict or OrderedDict structure

    :param ydata: configuration (sub)tree to work on
    :param func: the function to call to check for removal (Example: lambda k: k.startswith('comment'))
    :param level: optional subtree level (used for recursion)
    :type ydata: OrderedDict
    :type func: function
    :type level: int
    """
    if remove is None:
        remove = [REMOVE_ATTR]
    try:
        level_keys = list(ydata.keys())
        for key in level_keys:
            key_str = str(key)
            key_is_dict = type(ydata[key]).__name__ in ['dict', 'OrderedDict']
            if key_is_dict:
                key_remove = REMOVE_PATH in remove and func(key_str)
            else:
                key_remove = REMOVE_ATTR in remove and func(key_str)
            if key_remove:
                if msg:
                    logger.warning(msg.format(key_prefix + key_str))
                ydata.pop(key)
            elif key_is_dict:
                remove_keys(ydata[key], func, remove, level + 1, msg, key_prefix + key_str + '.')
    except Exception as e:
        logger.error(f"Problem removing key from '{str(ydata)}', probably invalid YAML file: {e}")


def remove_comments(ydata, filename=''):
    """
    Removes comments from a dict or OrderedDict structure

    :param ydata: configuration (sub)tree to work on
    :type ydata: OrderedDict
    """
    remove_keys(ydata, lambda k: k.startswith('comment'), [REMOVE_ATTR])


def remove_digits(ydata, filename=''):
    """
    Removes keys starting with digits from a dict or OrderedDict structure

    :param ydata: configuration (sub)tree to work on
    :type ydata: OrderedDict
    """
    remove_keys(
        ydata,
        lambda k: k[0] in digits,
        [REMOVE_ATTR, REMOVE_PATH],
        msg="Problem parsing '{}' in file '" + filename + "': item starts with digits",
    )


def remove_reserved(ydata, filename=''):
    """
    Removes keys that are reserved keywords from a dict or OrderedDict structure

    :param ydata: configuration (sub)tree to work on
    :type ydata: OrderedDict
    """
    remove_keys(
        ydata,
        lambda k: k in reserved,
        [REMOVE_PATH],
        msg="Problem parsing '{}' in file '" + filename + "': item using reserved word set/get",
    )


def remove_keyword(ydata, filename=''):
    """
    Removes keys that are reserved Python keywords from a dict or OrderedDict structure

    :param ydata: configuration (sub)tree to work on
    :type ydata: OrderedDict
    """
    remove_keys(
        ydata,
        lambda k: keyword.iskeyword(k),
        [REMOVE_PATH],
        msg="Problem parsing '{}' in file '" + filename + "': item using reserved Python keyword",
    )


def remove_invalid(ydata, filename=''):
    """
    Removes invalid chars in item from a dict or OrderedDict structure

    :param ydata: configuration (sub)tree to work on
    :type ydata: OrderedDict
    """
    valid_chars = valid_item_chars + valid_attr_chars
    remove_keys(
        ydata,
        lambda k: not all(k[i] in valid_chars for i in range(len(k))),
        [REMOVE_ATTR, REMOVE_PATH],
        msg="Problem parsing '{}' in file '"
        + filename
        + "': Invalid character. Valid characters are: "
        + str(valid_chars),
    )


def sanitize_items(ydata, filename=''):
    """
    Remove all invalid entries from OrderedDict structure

    :param ydata: configuration (sub)tree to work on
    :type ydata: OrderedDict
    """
    remove_comments(ydata, filename)
    remove_digits(ydata, filename)
    remove_reserved(ydata, filename)
    remove_keyword(ydata, filename)
    remove_invalid(ydata, filename)


LIST_MERGE_MARKERS = ('merge*', 'merge_unique*')

struct_merging_active = False
struct_merge_lists = True
special_listentry_found = False


def join_marked_list(earlier: list, value: list) -> list:
    """
    Append the marked list *value* to the list *earlier*, without duplicates if the marker is ``merge_unique*``

    :param earlier: list defined before, with or without a marker
    :param value: list starting with one of the LIST_MERGE_MARKERS
    :return: new list without a marker
    """
    joined = (earlier[1:] if earlier and earlier[0] in LIST_MERGE_MARKERS else earlier) + value[1:]
    if value[0] == 'merge_unique*':
        return [entry for index, entry in enumerate(joined) if entry not in joined[:index]]
    return joined


def merge_structlists(l1, l2, key=''):
    """
    Return the value of a list attribute that is defined twice

    While a struct is merged, both values are joined. Otherwise *l2* wins, unless it starts with one of the
    LIST_MERGE_MARKERS: then it is joined with the list *l1*. The result keeps the marker, as nested items are
    merged once per level: two lists with the same marker are taken as already joined. Neither argument is changed.

    :param l1: value already in the item tree
    :param l2: value to be merged into the item tree
    :param key: name of the attribute
    """
    if not struct_merging_active:
        if isinstance(l1, list) and isinstance(l2, list) and l2 and l2[0] in LIST_MERGE_MARKERS:
            marker = l2[0]
            logger.debug(f"merge_structlists: l2 contains '{marker}' - l1={l1}, l2={l2}, key={key}")
            already_joined = bool(l1) and l1[0] == marker
            return [marker] + join_marked_list(l1, l2[:1] if already_joined else l2)
        return l2  # Last wins

    if not struct_merge_lists:
        # logger.warning(f"merge_structlists: Not merging lists, key '{key}' value '{l2}' is ignored'")
        return l1  # First wins
    else:
        if not isinstance(l1, list):
            l1 = [l1]
        if not isinstance(l2, list):
            l2 = [l2]
        return l1 + l2


def normalize_attr_value(value: object) -> 'AttrValue':
    """
    Return the form in which an attribute value is stored in the merged item tree.

    Lists are kept as parsed; every other value becomes a string without newlines (multiline attributes).
    """
    if isinstance(value, list):
        return value
    return str(value).replace('\n', '')


def merge(source, destination, source_name='', dest_name='', filename='', add=None, top=False):
    """
    Merges an OrderedDict Tree into another one

    :param source: source tree to merge into another one
    :param destination: destination tree to merge into
    :param add: Data to insert into every node
    :param top: don't add <add> if at top of tree
    :type source: OrderedDict
    :type destination: OrderedDict
    :type add: OrderedDict|None
    :type top: bool

    :return: Merged configuration tree
    :rtype: OrderedDict

    :Example: Run me with nosetests --with-doctest file.py

    .. code-block:: python

        >>> a = { 'first' : { 'all_rows' : { 'pass' : 'dog', 'number' : '1' } } }
        >>> b = { 'first' : { 'all_rows' : { 'fail' : 'cat', 'number' : '5' } } }
        >>> merge(b, a) == { 'first' : { 'all_rows' : { 'pass' : 'dog', 'fail' : 'cat', 'number' : '5' } } }
        True
    """

    global special_listentry_found

    if source.get('_filename', '') == 'test_struct':
        logger.info(
            f'merge {source.get("_filename", "")}: source={dict(source)}, destination={dict(destination)}, source_name={source_name}, dest_name={dest_name}'
        )
        ext_logging = True
    else:
        ext_logging = False
    for key, value in source.items():
        try:
            if isinstance(value, collections.OrderedDict):
                # get node or create one
                node = destination.setdefault(key, collections.OrderedDict())
                if node == 'None':
                    destination[key] = value
                else:
                    merge(value, node, source_name, dest_name, add=add)
            else:
                if isinstance(value, list) or isinstance(destination.get(key, None), list):
                    if isinstance(value, list) and value and value[0] in LIST_MERGE_MARKERS:
                        special_listentry_found = True
                    if destination.get(key, None) is None:
                        destination[key] = value
                    else:
                        if ext_logging:
                            logger.info(
                                f'merge: call merge_structlists - key={key}, value={value}, destination.get(key, None)={destination.get(key, None)}'
                            )
                        destination[key] = merge_structlists(destination[key], value, key)
                elif value in (None, 'None') and isinstance(destination.get(key), collections.OrderedDict):
                    pass  # a null node never replaces the subtree another file defined
                else:
                    destination[key] = normalize_attr_value(value)
            # if "add" dict is supplied, insert into every node, overwriting existing values
            if add and not top:
                destination.update(add)
        except Exception as e:
            logger.error(
                f"Problem merging subtrees (key={key}), probably invalid YAML file '{source_name}' with entry '{destination}'. Error: {e}"
            )

    return destination


# -------------------------------------------------------------------------------------
# Handling of structs while loading item tree from yaml files
#


def nested_get(input_dict, path):
    internal_dict_value = input_dict
    nested_key = path.split('.')
    for k in nested_key:
        internal_dict_value = internal_dict_value.get(k, None)
        if internal_dict_value is None:
            return None
    return internal_dict_value


def _resolve_partial_struct(struct_name, struct_dict):
    """
    Attempt to resolve *struct_name* as a dotted sub-path into a registered struct.

    This enables partial struct inclusion: instead of importing an entire struct,
    only a named sub-tree of that struct is inserted into the item tree.

    Example
    -------
    If the struct ``kodi.master`` is defined and contains sub-items ``foo``, ``bar``
    and ``baz``, a user can write::

        myitem:
            struct: kodi.master.bar

    which inserts only the ``bar`` sub-tree of ``kodi.master`` rather than the
    whole struct.  Deeper paths (e.g. ``kodi.master.bar.child1``) are equally
    supported.

    Disambiguation
    --------------
    The algorithm tries the **longest possible registered prefix first**.  A struct
    literally named ``kodi.master.bar`` (if such a thing were ever registered) takes
    precedence over the partial-path interpretation of the same string, because the
    direct ``struct_dict.get()`` call in the caller is attempted before this helper
    is invoked.

    Return value
    ------------
    Returns a 3-tuple ``(result, matched_struct_name, sub_path)`` where:

    * ``(sub_tree, name, path)``  — the sub-path was found and points to a dict node.
    * ``(None, name, path)``      — a registered struct prefix was found, but the
      sub-path is absent or leads to a scalar value (not a dict).
    * ``(None, None, None)``      — no registered struct matches any prefix at all.

    :param struct_name:  Dotted name to resolve (e.g. ``'kodi.master.bar'``)
    :param struct_dict:  Dict of all registered structs keyed by their full name
    :type struct_name:   str
    :type struct_dict:   dict
    :return:             3-tuple (sub_tree_or_None, matched_name_or_None, sub_path_or_None)
    :rtype:              tuple
    """
    parts = struct_name.split('.')
    # Iterate from longest possible prefix down to shortest (greedy, longest wins)
    for i in range(len(parts) - 1, 0, -1):
        candidate_name = '.'.join(parts[:i])
        candidate = struct_dict.get(candidate_name, None)
        if candidate is None:
            continue
        # A registered struct was found — navigate the remaining sub-path key by key
        sub_path = '.'.join(parts[i:])
        sub_tree = candidate
        for part in parts[i:]:
            if not isinstance(sub_tree, dict):
                sub_tree = None  # arrived at a scalar before exhausting the path
                break
            sub_tree = sub_tree.get(part, None)
            if sub_tree is None:
                break  # key not present at this level
        # Return hit information regardless of sub-path outcome so the caller can
        # emit a precise error message even when navigation fails
        return (sub_tree if isinstance(sub_tree, dict) else None, candidate_name, sub_path)
    return None, None, None


def nested_put(output_dict, path, value, add=None):
    """

    :param output_dict: dict structure to write to
    :param path: path to write to
    :param value: value to write to the nested key
    :param add: data to insert into every node
    :param top: at top of tree, don't add <add> here
    :return:
    """
    internal_dict_value = output_dict
    if isinstance(path, int):
        path = str(path)
    nested_key = path.split('.')
    internal_last_dict_value = None
    # if struct_merging_active:
    #     logger.warning(f"nested_put: path = {path}, value = {value}  -  nested_key = {nested_key}")
    #     logger.warning(f"nested_put: - output_dict = {dict(output_dict)}")
    for k in nested_key:
        if internal_dict_value.get(k, None) is None:
            if isinstance(output_dict, collections.OrderedDict):
                internal_dict_value[k] = collections.OrderedDict()
            else:
                internal_dict_value[k] = {}
        internal_last_dict_value = internal_dict_value
        internal_dict_value = internal_dict_value.get(k, None)

    if internal_last_dict_value is not None:
        # if struct_merging_active:
        #     logger.warning(f"nested_put: - dest subtree = {dict(internal_last_dict_value[nested_key[len(nested_key)-1]])}")
        #     logger.warning(f"nested_put: - merge struct = {dict(value)}")

        # internal_last_dict_value[nested_key[len(nested_key)-1]] = value
        merge(
            value,
            internal_last_dict_value[nested_key[len(nested_key) - 1]],
            'struct-tree',
            'sub-tree',
            add=add,
            top=True,
        )

        # if struct_merging_active:
        #     logger.warning(f"nested_put: - dest result  = {dict(internal_last_dict_value[nested_key[len(nested_key)-1]])}")

    # if struct_merging_active:
    #     logger.warning(f"nested_put: - internal_last_dict_value = {internal_last_dict_value}")
    return


def search_for_struct_in_items(items, struct_dict, config, source_name='', parent='', level=0):
    """
    Test if the loaded file contains items with 'struct' attribute.

    This function is (recursively) called before merging the loaded file into the item tree

    :param items:        tree content of a single items.yaml file (or part of it during recursion)
    :param struct_dict:  dict with all defined structs (from /etc/structs.yaml and from loaded plugins)
    :param config:       tree, into which the configuration should be merged
    :param parent:
    :type items:         OrderedDict
    :type config:        OrderedDict
    :return: True, if a struct attribute was expanded
    """

    def first(s):
        """return first item of iterable"""
        return next(iter(s), None)

    if source_name.startswith('test_struct'):
        logger.info(
            f'search_for_struct_in_items: items.keys()={list(dict(items).keys())}, source_name={source_name}, parent={parent}'
        )

    for key in items:
        value = items[key]
        if source_name.startswith('test_struct'):
            if isinstance(value, collections.OrderedDict):
                logger.info(f'search_for_struct_in_items: - items[{key}]={dict(value)}')
            else:
                logger.info(f'search_for_struct_in_items: - items[{key}]={value}')

        if key == 'struct':
            # item is a struct

            struct_attr_list = []

            if isinstance(value, list) and any(isinstance(x, dict) for x in value):
                # we have a list of dicts
                struct_attr_list = copy.deepcopy(value)
                s = []
                # do a thorough conversion if we have a mix of strs and dicts
                for entry in value:
                    if isinstance(entry, dict):
                        s = s + list(entry.keys())
                    elif isinstance(entry, str):
                        s.append(entry)
                    else:
                        logger.warning(
                            f'while processing {key} of {items}, list element {entry} could not be processed'
                        )
                struct_names = s  # [k for k,v in value.items()]
            elif isinstance(value, dict):
                # we have a single dict
                struct_attr_list = [copy.deepcopy(value)]
                logger.warning(f'found struct attrs as dict in {parent}, tell developer')
                struct_names = list(value.keys())
            else:
                struct_names = value
            # ensure, struct_names is a list
            if isinstance(struct_names, str):
                struct_names = [struct_names]

            instance = items.get('instance', '')
            template = collections.OrderedDict()

            # we need a joined OrderedDict()...
            struct_attrs = collections.OrderedDict()
            for item in struct_attr_list:
                if not isinstance(item, collections.OrderedDict):
                    continue
                try:
                    s_name = first(item)
                    struct_attrs.setdefault(s_name, collections.OrderedDict())
                    for subitem in item[s_name]:
                        struct_attrs[s_name].update(subitem)
                except (ValueError, IndexError, KeyError) as e:
                    # this shouldn't happen, just log something on debug.
                    logger.debug(f'Problem joining struct attr data from {struct_attr_list} for {item}: {e}')

            global struct_merging_active
            struct_merging_active = True
            for struct_name in struct_names:
                wrk = struct_name.find('@')
                if wrk > -1:
                    add_struct_to_item_template(
                        parent,
                        struct_name[:wrk],
                        template,
                        struct_dict,
                        struct_name[wrk + 1 :],
                        struct_attrs=struct_attrs.get(struct_name),
                    )
                else:
                    add_struct_to_item_template(
                        parent, struct_name, template, struct_dict, instance, struct_attrs=struct_attrs.get(struct_name)
                    )
            if template != {}:
                config = merge(template, config, source_name, 'Item-Tree')
            struct_merging_active = False

        else:
            # item is no struct
            if isinstance(value, collections.OrderedDict):
                # treat value as node
                if parent == '':
                    path = key
                else:
                    path = parent + '.' + key
                # test if a aub-item is a struct
                search_for_struct_in_items(value, struct_dict, config, source_name, parent=path, level=level + 1)
                template = collections.OrderedDict()
                nested_put(template, path, value)
                config = merge(template, config, source_name, 'Item-Tree')

    return


def remove_special_listentries(config, filename=''):
    """Remove the LIST_MERGE_MARKERS from all lists of the item tree *config*."""
    for k, v in config.items():
        if isinstance(v, dict):
            remove_special_listentries(v, filename)
        else:
            if isinstance(v, list):
                if len(v) > 0 and v[0] in LIST_MERGE_MARKERS:
                    # logger.warning(f"remove_special_listentries: a list={k} -> {v} - {filename}")
                    del v[0]


def set_attr_for_subtree(subtree, attr, value, indent=0):
    """

    :param subtree: dict (subtree) to operate on
    :param attr: Attribute to set for every item
    :param value: Value to set the attribute to
    :param indent: indent level (only for debug-logging)

    :return:
    """
    for k, v in subtree.items():
        if isinstance(v, dict):
            v[attr] = value
            spc = ' ' * 2 * indent
            logger.debug(f'set_attr_for_subtree:{spc} node: {k} => {v}')
            set_attr_for_subtree(v, attr, value, indent + 1)
    return


def add_struct_to_item_template(path, struct_name, template, struct_dict, instance, struct_attrs=None):
    """
    Add the referenced struct to the items_template subtree.

    Supports both full struct names and partial sub-path references:

    * ``struct: kodi.master``       — imports the whole ``kodi.master`` struct (existing behaviour)
    * ``struct: kodi.master.bar``   — imports only the ``bar`` sub-tree of ``kodi.master``
    * ``struct: kodi.master.bar.child1`` — imports a deeper sub-tree

    When a partial path is used, the algorithm first checks whether a struct with
    the exact name exists (direct lookup).  Only if that fails, it tries to find the
    longest registered struct name that is a prefix of the given name, then navigates
    into the struct tree along the remaining path components.  This means that a
    struct literally named ``kodi.master.bar`` is never shadowed by the partial-path
    mechanism.

    Errors are reported with context-specific messages:

    * *struct not found* — no registered struct name matches any prefix of the given name.
    * *sub-item not found* — a registered struct was found but the sub-path does not exist.
    * *not a sub-item tree* — the sub-path resolves to a scalar attribute, not an item tree.

    :param path:         Path of the item which references a struct (template)
    :param struct_name:  Name (or partial path) of the struct to use for the item
    :param template:     Template dict to be merged into the item tree
    :param struct_dict:  Dict with all defined structs (from etc/structs/ and loaded plugins)
    :param instance:     For multi-instance plugins: instance the items belong to
    :param struct_attrs: OrderedDict with attributes to propagate to every item in the struct
    :type path:          str
    :type struct_name:   str
    :type template:      OrderedDict
    :type struct_dict:   dict
    :type instance:      str
    :type struct_attrs:  OrderedDict | None
    """
    logger.info(
        f'add_struct_to_item_template: path (parent)={path}, struct_name={struct_name}, template={dict(template)}'
    )
    struct = struct_dict.get(struct_name, None)

    if struct is None:
        # Try to resolve as a partial sub-path of a registered struct
        sub_tree, matched_name, sub_path = _resolve_partial_struct(struct_name, struct_dict)
        if sub_tree is not None:
            logger.info(
                f"add_struct_to_item_template: '{struct_name}' resolved as "
                f"sub-path '{sub_path}' of struct '{matched_name}'"
            )
            struct = sub_tree
        elif matched_name is not None:
            # A registered struct was found but the sub-path is missing or scalar
            raw = nested_get(struct_dict.get(matched_name, {}), sub_path)
            if raw is None:
                err = f"struct '{matched_name}' found but sub-item '{sub_path}' does not exist within it"
            else:
                err = (
                    f"struct '{matched_name}' found but '{sub_path}' is a scalar "
                    f'value ({repr(raw)}), not a sub-item tree'
                )
            nf = collections.OrderedDict()
            nf['name'] = f'ERROR: {err}'
            nested_put(template, path, nf)
            logger.error(f"add_struct_to_item_template: {err} (referenced in item '{path}')")
            _report_item_file_error(err, path)
            logger.info(f'- add_struct_to_item_template: - after add - template={dict(template)}')
            return
        else:
            # No registered struct matches any prefix — original "not found" error
            nf = collections.OrderedDict()
            nf['name'] = "ERROR: struct '" + struct_name + "' not found!"
            nested_put(template, path, nf)
            logger.error(
                f"add_struct_to_item_template: Struct definition for '{struct_name}' not found (referenced in item '{path}')"
            )
            _report_item_file_error(f"struct '{struct_name}' not found", path)
            logger.info(f'- add_struct_to_item_template: - after add - template={dict(template)}')
            return

    # --- struct resolved (either direct or via partial sub-path) ---
    # add struct/template to temporary item(template) tree
    # logger.debug("- add_struct_to_item_template: struct_dict = {}".format(dict(struct_dict)))
    # logger.debug("- add_struct_to_item_template: struct '{}' to item '{}'".format(struct_name, path))
    tmp_struct = copy.deepcopy(struct)
    if '__struct_is_optional' in tmp_struct:
        del tmp_struct['__struct_is_optional']
    if 'name' in tmp_struct and isinstance(tmp_struct.get('name'), str):
        from lib.smarthome import SmartHome

        _sh = SmartHome.get_instance()
        if Utils.to_bool(getattr(_sh, '_struct_strip_name', False)):
            del tmp_struct['name']
            logger.debug(f'removed "name" attribute from struct {struct_name}')
    nested_put(template, path, tmp_struct, add=struct_attrs)

    if instance != '' or True:
        # add instance to items added by template struct
        subtree = nested_get(template, path)
        # logger.info(f"add_struct_to_item_template: Adding 'instance: {instance}' to template for subtree '{path}'")
        # add instance name to attributes which carry '@instance'
        logger.debug(f'- add_struct_to_item_template: Add instance={instance} to subtree={subtree}')
        replace_struct_instance(path, subtree, instance)

    logger.info(f'- add_struct_to_item_template: - after add - template={dict(template)}')
    return


def replace_struct_instance(path, subtree, instance):
    """
    Replace the constant string '@instance' in attribute names with the real instance

    The constant string is removed instead if the instance is empty, ``default`` or a list: the attribute
    then is bound through the ``instance`` the item inherits.

    :param path:
    :param subtree:
    :param instance: instance name, or a list of instance names
    :return:
    """
    keys = list(subtree.keys())
    # logger.info(f"replace_struct_instance: Setting  instance to {instance} for subtree {subtree}")
    for key in keys:
        # replace recursively
        if Utils.get_type(subtree[key]) == 'collections.OrderedDict':
            replace_struct_instance(path, subtree[key], instance)
        if key.endswith('@instance'):
            if not isinstance(instance, str) or instance in ('', INSTANCE_DEFAULT):
                newkey = key[:-9]
            else:
                newkey = key[:-9] + '@' + instance
            # logger.debug(f"replace_struct_instance: - path {path}: key '{key}' --> newkey '{newkey}'")
            subtree[newkey] = subtree.pop(key)
    # logger.info(f"replace_struct_instance: Done set instance to {instance} for subtree {subtree}")
    return


def parse_yaml(filename, config=None, addfilenames=False, parseitems=False, struct_dict: dict | None = None):
    """
    Load and parse a yaml configuration file and merge it to the configuration tree

    :param filename: Name of the configuration file
    :param config: Optional OrderedDict tree, into which the configuration should be merged
    :param addfilenames: x
    :param parseitems: x
    :param struct_dict: dictionary with stuct definitions (templates) for reading item tree
    :type filename: str
    :type config: bool
    :type addfilenames: bool
    :type parseitems: bool
    :type struct_dict: dict

    :return: The resulting merged OrderedDict tree
    :rtype: OrderedDict


    The config file should stick to the following setup:

    .. code-block:: yaml

       firstlevel:
           attribute1: xyz
           attribute2: foo
           attribute3: bar

           secondlevel:
               attribute1: abc
               attribute2: bar
               attribute3: foo

               thirdlevel:
                   attribute1: def
                   attribute2: barfoo
                   attribute3: foobar

           anothersecondlevel:
               attribute1: and so on

    where firstlevel, secondlevel, thirdlevel and anothersecondlevel are defined as items and attribute are their respective attribute - value pairs

    Valid characters for the items are a-z and A-Z plus any digit and underscore as second or further characters.
    Valid characters for the attributes are the same as for an item plus @ and *
    """
    if struct_dict is None:
        struct_dict = {}
    if os.path.basename(filename).startswith('test_'):
        logger.info(f'parse_yaml: Parsing file {os.path.basename(filename)}')
    if config is None:
        config = collections.OrderedDict()

    items, load_error = shyaml.yaml_load_with_error(filename, ordered=True, text_names=True)
    if load_error:
        _report_item_file_error(load_error)
    if items is not None:
        sanitize_items(items, filename)

        if addfilenames:
            # logger.debug(f"parse_yaml: Add filename = {os.path.basename(filename)} to items")
            _add_filenames_to_config(items, os.path.basename(filename))

        if parseitems:
            # test if file contains 'struct' attribute and merge all items into config
            # logger.debug(f"parse_yaml: Checking if file {os.path.basename(filename)} contains 'struct' attribute")

            search_for_struct_in_items(items, struct_dict, config, os.path.basename(filename))

            global special_listentry_found
            if special_listentry_found:
                remove_special_listentries(config, os.path.basename(filename))
            special_listentry_found = False

        if not parseitems:
            # if not parsing items
            config = merge(items, config, os.path.basename(filename), 'Config-Tree')
    return config


def _add_filenames_to_config(items, filename, level=0):
    """
    Adds the name of the config file to the config items

    This routine is used to add the source filename to:
    - be able to display the file an item is defined in (backend page items)
    - to enable editing and storing back of item definitions

    This function calls itself recurselively
    """
    if filename.endswith(YAML_FILE):
        filename = filename[: -len(YAML_FILE)]
    for attr, value in items.items():
        if isinstance(value, dict):
            child_path = dict(value)
            if filename != '':
                value['_filename'] = filename
            _add_filenames_to_config(child_path, filename, level + 1)
    return


# --------------------------------------------------------------------------------------


def strip_quotes(string):
    """
    Strip single-quotes or double-quotes from string beggining and end

    :param string: String to strip the quotes from
    :type string: str

    :return: Stripped string
    :rtype: str
    """
    string = string.strip()
    if len(string) > 0:
        if string[0] in ['"', "'"]:  # check if string starts with ' or "
            if string[0] == string[-1]:  # and end with it
                if string.count(string[0]) == 2:  # if they are the only one
                    string = string[1:-1]  # remove them
    return string
