#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
# Copyright 2018-2023   Martin Sinn                         m.sinn@gmx.de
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

import logging
import collections
import os
import copy
from collections.abc import Iterator
from typing import NamedTuple

import lib.shyaml as shyaml
from lib.config import sanitize_items
from lib.constants import YAML_FILE, BASE_STRUCT, DIR_STRUCTS, DIR_ETC

logger = logging.getLogger(__name__)

# -----------------------------------------------------------------------------------------
#   Following methods handle structs
# -----------------------------------------------------------------------------------------

struct_merge_lists = True


class StructReference(NamedTuple):
    """A single ``struct`` reference inside a struct definition."""

    struct_name: str
    """name of the struct definition holding the reference"""
    path: tuple[str, ...]
    """path of the item holding the reference inside that definition, empty for its top level"""
    substruct_name: str
    """the reference as written in the definition"""
    target_name: str
    """name of the referenced struct definition"""
    target_path: tuple[str, ...]
    """path of the referenced item inside that definition, empty for the whole struct"""

    def includes(self, other: 'StructReference') -> bool:
        """True if *other* is part of what this reference inserts."""
        return other.struct_name == self.target_name and other.path[: len(self.target_path)] == self.target_path

    def includes_in_child(self, other: 'StructReference') -> bool:
        """True if *other* is part of what this reference inserts and sits in a child item there."""
        return self.includes(other) and other.path != self.target_path


class Structs:
    struct_merge_lists = True

    _struct_definitions = collections.OrderedDict()  # definitions of item structures
    _finalized_structs = []  # struct names are appended to this list, if they do not
    # contain any 'struct' attributes any more

    def __init__(self, smarthome):
        self.logger = logging.getLogger(__name__)
        self._sh = smarthome
        self.save_joined_structs = False
        self.etc_dir = self._sh.get_config_dir(DIR_ETC)
        self.structs_dir = self._sh.get_config_dir(DIR_STRUCTS)

    def return_struct_definitions(self, all=True):
        """
        Return all loaded structure template definitions

        :return:
        :rtype: dict
        """
        result = {}
        for struct in self._struct_definitions:
            try:
                _, struct_name = struct.split('.')
            except ValueError:
                struct_name = struct
            if struct_name.startswith('_'):
                self.logger.info(f'return_struct_definitions: Internal struct {struct}')
                if all:
                    result[struct] = self._struct_definitions[struct]
            else:
                result[struct] = self._struct_definitions[struct]

        return result

    # ==========================================================================
    # The following methods are used to read the struct definitions at startup

    def load_definitions_from_etc(self):
        """
        Read in all struct definitions from ../etc directory

        - structs are read in from ../etc/struct.yaml by this procedure
        - further structs are read in from ../etc/struct_<prefix>.yaml by this procedure
        """
        self.load_struct_definitions_from_file(self._sh.get_config_dir(DIR_ETC), BASE_STRUCT + YAML_FILE, '')

        # look for further struct files
        file_list = os.listdir(self.etc_dir)
        for filename in file_list:
            if filename.startswith(BASE_STRUCT + '_') and filename.endswith(YAML_FILE):
                key_prefix = 'my.' + filename[len(BASE_STRUCT) : -len(YAML_FILE)]
                self.load_struct_definitions_from_file(self.etc_dir, filename, key_prefix)
        return

    def migrate_one_file(self, filename: str, dest_fn: str):
        """

        :param filename: source filename
        :param dest_fn: destination filename
        """
        import shutil

        if os.path.isfile(os.path.join(self.structs_dir, dest_fn)):
            self.logger.warning(
                f'Cannot migrate structs definition file `{filename}` to structs directory. {dest_fn} already exists.'
            )
        else:
            self.logger.notice(f'Migrating struct definition file from etc/{filename} to structs/{dest_fn}')
            shutil.move(os.path.join(self.etc_dir, filename), os.path.join(self.structs_dir, dest_fn))

    def migrate_to_structs_dir(self):
        """
        Migrate structs definition files from ../etc directory to ../structs directory
        """
        fl = os.listdir(self.etc_dir)
        for filename in fl:
            if filename.startswith(BASE_STRUCT + '_') and filename.endswith(YAML_FILE):
                dest_fn = filename[len(BASE_STRUCT) :]
                self.migrate_one_file(filename, dest_fn)

        filename = BASE_STRUCT + YAML_FILE
        if os.path.isfile(os.path.join(self.etc_dir, filename)):
            dest_fn = 'global_structs.yaml'
            self.migrate_one_file(filename, dest_fn)

        return

    def load_definitions_from_structs(self):
        """
        Read in all struct definitions from ../structs directory

        - structs are read in from ../structs/<name>.yaml by this procedure
        """
        self.load_struct_definitions_from_file(self._sh.get_config_dir(DIR_ETC), BASE_STRUCT + YAML_FILE, '')
        if os.path.isdir(self.structs_dir):
            # look for struct files
            file_list = os.listdir(self.structs_dir)
            for filename in file_list:
                if not (filename.startswith('.')) and filename.endswith(YAML_FILE):
                    if filename == 'global_structs.yaml':
                        key_prefix = ''
                    else:
                        key_prefix = 'my.' + filename[: -len(YAML_FILE)]
                    self.load_struct_definitions_from_file(self.structs_dir, filename, key_prefix)
        else:
            self.logger.notice('../' + DIR_STRUCTS + ' does not exist')
        return

    def load_struct_definitions(self):
        """
        Read in all struct definitions from ../etc directory before reading item definitions

        structs are merged into the item tree in lib.config

        - plugin-structs are read in from metadata file of plugins while loading plugins
        - other structs are read in from ../etc/struct.yaml by this procedure
        - further structs are read in from ../etc/struct_<prefix>.yaml by this procedure
        """
        import time

        totalstart = time.perf_counter()
        start = time.perf_counter()

        self.migrate_to_structs_dir()

        self.load_definitions_from_structs()
        self.load_definitions_from_etc()

        end = time.perf_counter()
        duration = end - start
        self.logger.dbghigh(f'load_struct_definitions: time load_struct_definitions_from_file(): Duration={duration}')

        # Now that all structs have been loaded,
        # resolve struct references in structs and fill in the content of the struct

        self._qualify_relative_references()

        do_resolve = True
        run = 0
        while do_resolve:
            do_resolve = False
            run += 1
            self.logger.dbghigh(f'load_struct_definitions: {run}. run of struct resolve')

            import time

            start = time.perf_counter()
            self._drop_circular_references()
            for struct_name in self._in_order_of_inclusion():
                # self.logger.dbghigh(f"- processing struct '{struct_name}'")

                if self.traverse_struct(struct_name):
                    do_resolve = True
                else:
                    self._finalized_structs.append(struct_name)
                    self.logger.dbghigh(f"load_struct_definitions: Finalized struct '{struct_name}'")

            end = time.perf_counter()
            duration = end - start
            self.logger.dbghigh(f'load_struct_definitions: time traverse all structs: Duration={duration}')

        # for Testing: Save structure of joined item structs
        import time

        if self.save_joined_structs:
            start = time.perf_counter()
            self.logger.info(
                f'load_itemdefinitions(): For testing the joined item structs are saved to {os.path.join(self.etc_dir, "structs_joined.yaml")}'
            )
            shyaml.yaml_save(os.path.join(self.etc_dir, 'structs_joined.yaml'), self._struct_definitions)
            end = time.perf_counter()
            duration = end - start
            self.logger.dbghigh(f'load_struct_definitions: time yaml_save(): Duration={duration}')

        totalend = time.perf_counter()
        duration = totalend - totalstart
        self.logger.dbghigh(f'load_struct_definitions: time Total duration={duration}')

        return

    def load_struct_definitions_from_file(self, source_dir, filename, key_prefix):
        """
        Loads struct definitions from a file

        :param source_dir: path to etc directory of SmartHomeNG
        :param filename: filename to load struct definition(s) from
        :param key_prefix: prefix to be used when adding struct(s) to loaded definitions
        """
        if key_prefix == '':
            self.logger.info(f"Loading struct file '{filename}' without key-prefix")
        else:
            self.logger.info(f"Loading struct file '{filename}' with key-prefix '{key_prefix}'")

        # Read in item structs from ../source_dir/<filename>.yaml
        struct_definitions = shyaml.yaml_load(
            os.path.join(source_dir, filename), ordered=True, ignore_notfound=True, text_names=True
        )

        # if valid struct definition file etc/<filename>.yaml ist found
        if struct_definitions is not None:
            if isinstance(struct_definitions, collections.OrderedDict):
                for key in struct_definitions:
                    if key_prefix == '':
                        struct_name = key
                    else:
                        struct_name = key_prefix + '.' + key

                    # cleanup struct data
                    struct = struct_definitions[key]
                    sanitize_items(struct, os.path.join(source_dir, filename))

                    self.add_struct_definition('', struct_name, struct, source_dir)
            else:
                self.logger.error(
                    f"load_itemdefinitions(): Invalid content in {filename}: struct_definitions = '{struct_definitions}'"
                )

        return

    def add_struct_definition(self, plugin_name, struct_name, struct, from_dir='', optional=False):
        """
        Add a single struct definition

        called from load_struct_definitions_from_file when reading in item structs from ../etc/<filename>>.yaml,
        ../structs/<filename>>.yaml or from lib.plugin when reading in plugin-metadata which contains structs

        :param plugin_name: Name of the plugin if called from lib.plugin else an empty string
        :param struct_name: Name of the struct to add
        :param struct: definition of the struct to add
        :param optional: only add if not yet present
        :return:
        """
        if plugin_name == '':
            name = struct_name
        else:
            name = plugin_name + '.' + struct_name

        # self.logger.debug(f"add_struct_definition: struct '{name}' = {dict(struct)}")
        if self._struct_definitions.get(name, None) is None:
            self._struct_definitions[name] = struct
            self._struct_definitions[name]['__struct_is_optional'] = optional
        elif self._struct_definitions[name].get('__struct_is_optional', False) and not optional:
            # overwrite optional structs if current struct is not optional
            self._struct_definitions[name] = struct
            self._struct_definitions[name]['__struct_is_optional'] = optional
            self.logger.info(f'overwriting optional struct {name}')
        else:
            if from_dir != 'plugins':
                self.logger.error(
                    f"add_struct_definition: struct '{name}' already loaded - ignoring definition from {from_dir}"
                )
        return

    #   ==========================================================================
    #   The following methods are used to resolve nested struct definitions
    #   after loading all struct definitions from file(s)

    @staticmethod
    def _key_prefix(struct_name: str) -> str:
        """
        Return the prefix that references starting with '.' get inside the struct *struct_name*

        :param struct_name: full name of the struct
        :return: 'my.<file>' for a user struct, the plugin name for the struct of a plugin
        """
        prefixes = struct_name.split('.')
        return '.'.join(prefixes[:2]) if prefixes[0] == 'my' else prefixes[0]

    def _qualify_relative_references(self) -> None:
        """
        Give the references starting with '.' their full name in all struct definitions

        They are relative to the struct they are written in, which is not known any more after merging.
        """

        def _qualify(node: dict, key_prefix: str) -> None:
            for key, value in node.items():
                if isinstance(value, dict):
                    _qualify(value, key_prefix)
                elif key == 'struct':
                    if isinstance(value, list):
                        node[key] = [_full_name(name, key_prefix) for name in value]
                    else:
                        node[key] = _full_name(value, key_prefix)

        def _full_name(name: object, key_prefix: str) -> object:
            return key_prefix + name if isinstance(name, str) and name.startswith('.') else name

        for struct_name, struct in self._struct_definitions.items():
            _qualify(struct, self._key_prefix(struct_name))

    def _struct_references(self, struct_name: str, node: dict, path: tuple[str, ...] = ()) -> Iterator[StructReference]:
        """
        Yield the references to known structs in *node* and its child items

        The referenced item inside the target struct may be missing, see _is_resolvable().

        :param struct_name: name of the struct definition *node* belongs to
        :param node: the struct definition or a part of it
        :param path: path of *node* inside the definition
        """
        for key, value in node.items():
            if isinstance(value, dict):
                yield from self._struct_references(struct_name, value, (*path, key))
            elif key == 'struct':
                for name in value if isinstance(value, list) else [value]:
                    if not isinstance(name, str):
                        continue
                    if name in self._struct_definitions:
                        yield StructReference(struct_name, path, name, name, ())
                        continue
                    _, target_name, target_path = self._resolve_partial_struct_def(name)
                    if target_name and target_path:
                        yield StructReference(struct_name, path, name, target_name, tuple(target_path.split('.')))

    def _is_resolvable(self, reference: StructReference) -> bool:
        """True if the item *reference* names exists in the target struct as it is defined now."""
        node = self._struct_definitions[reference.target_name]
        for key in reference.target_path:
            node = node.get(key) if isinstance(node, dict) else None
        return isinstance(node, dict)

    def _in_order_of_inclusion(self) -> list[str]:
        """
        Return the names of the structs that are not finalized, each one after the structs it depends on

        Merging an item drops the references the item itself holds, so the struct defining it has to be expanded
        before. The same applies if the item does not exist yet, because a nested struct may provide it. Of
        structs that depend on each other in a circle, the one reached first comes last.
        """
        references = {
            name: list(self._struct_references(name, struct))
            for name, struct in self._struct_definitions.items()
            if name not in self._finalized_structs
        }
        holders = {(reference.struct_name, reference.path) for refs in references.values() for reference in refs}
        ordered: list[str] = []
        seen = set(self._finalized_structs)

        def _visit(struct_name: str) -> None:
            if struct_name in seen:
                return
            seen.add(struct_name)
            for reference in references[struct_name]:
                if (reference.target_name, reference.target_path) in holders or not self._is_resolvable(reference):
                    _visit(reference.target_name)
            ordered.append(struct_name)

        for struct_name in self._struct_definitions:
            _visit(struct_name)
        return ordered

    @staticmethod
    def _find_circular_reference(references: list[StructReference]) -> StructReference | None:
        """
        Return a reference whose expansion inserts the reference itself again in a child item

        Structs that include each other on top level only are not reported: a ``struct`` attribute is not merged
        into an existing one, so their expansion ends.

        :param references: the references of all struct definitions
        :return: the reference in the child item, None if every expansion ends
        """
        by_struct: dict[str, list[StructReference]] = {}
        for reference in dict.fromkeys(references):
            by_struct.setdefault(reference.struct_name, []).append(reference)
        inserted = {
            reference: [other for other in by_struct.get(reference.target_name, ()) if reference.includes(other)]
            for reference in dict.fromkeys(references)
        }
        for reference, others in inserted.items():
            for nested in others:
                if not reference.includes_in_child(nested):
                    continue
                reachable = {nested}
                pending = [nested]
                while pending:
                    new = set(inserted[pending.pop()]) - reachable
                    reachable |= new
                    pending.extend(new)
                if reference in reachable:
                    return nested
        return None

    def _drop_circular_references(self) -> None:
        """
        Remove the references by which a struct contains itself from the struct definitions and log them
        """
        while True:
            references = [
                reference
                for struct_name, struct in self._struct_definitions.items()
                if struct_name not in self._finalized_structs
                for reference in self._struct_references(struct_name, struct)
                if self._is_resolvable(reference)
            ]
            circular = self._find_circular_reference(references)
            if circular is None:
                return

            self.logger.error(
                f"struct '{circular.struct_name}': the reference to struct '{circular.substruct_name}' in item "
                f"'{'.'.join(circular.path)}' is ignored, because the struct contains itself by it"
            )
            node = self._struct_definitions[circular.struct_name]
            for key in circular.path:
                node = node[key]
            names = node['struct']
            remaining = [name for name in names if name != circular.substruct_name] if isinstance(names, list) else []
            if remaining:
                node['struct'] = remaining
            else:
                del node['struct']

    def traverse_struct(self, struct_name):
        """
        Traverses through a struct to find struct-attributes and replace them with the references struct(s)

        :param struct_name: Name of the struct to traverse

        :return: True, if the struct has been modified (references have been replaces)
        """
        struct = self._struct_definitions.get(struct_name, None)
        if struct is None:
            self.logger.warning(f'traverse_struct: struct {struct_name} not found')
            return

        key_prefix = self._key_prefix(struct_name)
        self.logger.dbghigh(f'traverse_struct: struct={struct_name}, key_prefix={key_prefix}')
        new_struct = self.process_struct_node(struct, struct_name, key_prefix=key_prefix)
        if new_struct is not None:
            self.logger.dbghigh(f"traverse_struct: struct '{struct_name}' was updated")
            self.logger.dbghigh(f'traverse_struct: new_struct {new_struct}')
            self._struct_definitions[struct_name] = new_struct
            return True

        return False

    def process_struct_node(self, node, node_name='?', key_prefix='', level=0):

        spaces = ' ' * level
        structs_expanded = False
        for element in dict(node):
            if isinstance(node[element], dict):
                # self.logger.dbghigh(f"process_struct_node: {spaces}node {element}:")
                newnode = self.process_struct_node(
                    node[element], node_name=element, key_prefix=key_prefix, level=level + 4
                )
                if newnode is not None:
                    node[element] = newnode
                    structs_expanded = True
            elif element == 'struct':
                self.logger.dbghigh(
                    f"process_struct_node: {spaces}{node_name}: 'struct' attribute found: {node[element]}"
                )
                # self.logger.dbghigh(f"process_struct_node: {spaces}node   = {dict(node)}")
                substruct_names = node[element]
                if isinstance(substruct_names, str):
                    substruct_names = [substruct_names]
                node = self.resolve_structs(node, node_name, substruct_names, key_prefix)
                structs_expanded = True
                # self.logger.dbghigh(f"process_struct_node: {spaces}node   = {dict(node)}")
                del node['struct']
                self.logger.dbghigh(f"process_struct_node: Done, removed 'struct' attribute from struct '{node_name}'")
            else:
                pass
                # self.logger.dbghigh(f"process_struct_node: {spaces}leaf {element}={node[element]}")

        if structs_expanded:
            return node

    def resolve_structs(self, struct, struct_name, substruct_names, key_prefix):
        """
        Resolve a struct reference within a struct

        if the struct definition that is to be inserted contains a struct reference, it is resolved first

        :param struct:          struct that contains a struct reference
        :param struct_name:     name of the struct that contains a struct reference
        :param substruct_name:  name of the sub-struct definition that shall be inserted
        """

        self.logger.info(f"resolve_structs: struct_name='{struct_name}', substruct_names='{substruct_names}'")

        new_struct = collections.OrderedDict()
        structentry_list = list(struct.keys())
        for structentry in structentry_list:
            # copy all existing attributes and sub-entrys of the struct
            if new_struct.get(structentry, None) is None:
                self.logger.dbgmed(
                    f"resolve_structs: - copy attribute structentry='{structentry}', value='{struct[structentry]}'"
                )
                new_struct[structentry] = copy.deepcopy(struct[structentry])
            else:
                self.logger.dbghigh(f"resolve_structs: - key='{structentry}', value is ignored'")
            if structentry == 'struct':
                for substruct_name in substruct_names:
                    # for every substruct
                    self.merge_substruct_to_struct(new_struct, substruct_name, struct_name, key_prefix)

        return new_struct

    def _resolve_partial_struct_def(self, substruct_name):
        """
        Attempt to resolve *substruct_name* as a dotted sub-path into a registered
        struct definition (used during struct-within-struct expansion at startup).

        This is the struct-definition-time counterpart of ``_resolve_partial_struct``
        in ``lib/config.py``.  Both implement the same greedy-prefix algorithm; this
        version operates on ``self._struct_definitions`` rather than the item-loading
        ``struct_dict``.

        Returns a 3-tuple ``(result, matched_name, sub_path)``:

        * ``(sub_tree, name, path)``  — sub-path found and points to a dict node.
        * ``(None, name, path)``      — a registered prefix was found but the sub-path
          is absent or leads to a scalar value.
        * ``(None, None, None)``      — no registered struct matches any prefix.

        :param substruct_name: Dotted name to resolve (e.g. ``'kodi.master.bar'``)
        :type substruct_name:  str
        :return:               3-tuple (sub_tree_or_None, matched_name_or_None, sub_path_or_None)
        :rtype:                tuple
        """
        parts = substruct_name.split('.')
        for i in range(len(parts) - 1, 0, -1):
            candidate_name = '.'.join(parts[:i])
            candidate = self._struct_definitions.get(candidate_name, None)
            if candidate is None:
                continue
            sub_path = '.'.join(parts[i:])
            sub_tree = candidate
            for part in parts[i:]:
                if not isinstance(sub_tree, dict):
                    sub_tree = None
                    break
                sub_tree = sub_tree.get(part, None)
                if sub_tree is None:
                    break
            return (sub_tree if isinstance(sub_tree, dict) else None, candidate_name, sub_path)
        return None, None, None

    def merge_substruct_to_struct(self, main_struct, substruct_name, main_struct_name='?', key_prefix=''):
        """
        Merge a referenced struct (or a partial sub-path of a struct) into *main_struct*.

        Supports partial sub-path references in addition to full struct names, allowing
        a struct definition to embed only part of another struct:

        .. code-block:: yaml

            # etc/structs/mydevice.yaml
            mydevice:
                struct: kodi.master.bar   # only the 'bar' sub-tree of kodi.master

        Resolution order:

        1. Exact match — ``substruct_name`` is looked up directly in ``_struct_definitions``.
        2. Partial match — the longest registered struct name that is a prefix of
           ``substruct_name`` is found, then the remaining path is navigated within
           that struct's tree.

        Errors are reported with context-specific messages:

        * *struct not found* — no prefix matches any registered struct name.
        * *sub-item not found* — a registered prefix was found but the sub-path is absent.
        * *not a sub-item tree* — the sub-path resolves to a scalar, not a dict node.

        :param main_struct:       Struct being built (modified in place)
        :param substruct_name:    Name (or partial path) of the struct to merge in
        :param main_struct_name:  Name of *main_struct* (for error messages)
        :param key_prefix:        Prefix for relative struct references starting with '.'
        :type main_struct:        OrderedDict
        :type substruct_name:     str
        :type main_struct_name:   str
        :type key_prefix:         str
        """
        self.logger.dbgmed(
            f"merge_substruct_to_struct: substruct_name='{substruct_name}' -> main_struct='{main_struct_name}'"
        )
        if substruct_name.startswith('.'):
            # referencing a struct from the same definition file
            substruct_name = key_prefix + substruct_name

        substruct = self._struct_definitions.get(substruct_name, None)

        if substruct is None:
            # Try partial sub-path resolution
            sub_tree, matched_name, sub_path = self._resolve_partial_struct_def(substruct_name)
            if sub_tree is not None:
                self.logger.info(
                    f"merge_substruct_to_struct: '{substruct_name}' resolved as "
                    f"sub-path '{sub_path}' of struct '{matched_name}'"
                )
                substruct = sub_tree
            elif matched_name is not None:
                # Struct found but sub-path missing or scalar
                raw = self._struct_definitions.get(matched_name, {})
                # navigate manually to get the raw value for the error message
                for part in sub_path.split('.'):
                    if isinstance(raw, dict):
                        raw = raw.get(part, None)
                    else:
                        raw = None
                        break
                if raw is None:
                    self.logger.error(
                        f"struct '{matched_name}' found but sub-item '{sub_path}' does not exist "
                        f"(used in struct '{main_struct_name}') - key_prefix={key_prefix}"
                    )
                else:
                    self.logger.error(
                        f"struct '{matched_name}' found but '{sub_path}' is a scalar value "
                        f'({repr(raw)}), not a sub-item tree '
                        f"(used in struct '{main_struct_name}') - key_prefix={key_prefix}"
                    )
                return
            else:
                self.logger.error(
                    f"struct '{substruct_name}' not found in struct definitions "
                    f"(used in struct '{main_struct_name}') - key_prefix={key_prefix}"
                )
                return

        # merge the sub-struct into the main struct key by key
        for key in substruct:
            if key == '__struct_is_optional':
                continue
            if main_struct.get(key, None) is None:
                self.logger.dbglow(f" - add key='{key}', value='{substruct[key]}' -> new_struct='{dict(main_struct)}'")
                main_struct[key] = copy.deepcopy(substruct[key])
            elif isinstance(main_struct.get(key, None), dict):
                self.logger.dbglow(
                    f" - merge key='{key}', value='{substruct[key]}' -> new_struct='{dict(main_struct)}'"
                )
                self.merge(substruct[key], main_struct[key], substruct_name + '.' + key, main_struct_name + '.' + key)
            elif isinstance(main_struct.get(key, None), list) or isinstance(substruct.get(key, None), list):
                self.logger.dbglow(
                    f" - merge list(s) key='{key}', value='{substruct[key]}' -> new_struct='{dict(main_struct)}'"
                )
                main_struct[key] = self.merge_structlists(main_struct[key], substruct[key], key)
            else:
                self.logger.dbglow(f" - key='{key}', value '{substruct[key]}' is ignored'")

        return

    def merge_structlists(self, l1, l2, key=''):
        # if not self.struct_merge_lists:
        #     self.logger.warning(f"merge_structlists: Not merging lists, key '{key}' value '{l2}' is ignored'")
        #     return l1       # First wins
        # else:
        if not isinstance(l1, list):
            l1 = [l1]
        if not isinstance(l2, list):
            l2 = [l2]
        return l1 + l2

    def merge(self, source, destination, source_name='', dest_name=''):
        """
        Merges an OrderedDict Tree into another one

        :param source: source tree to merge into another one
        :param destination: destination tree to merge into
        :type source: OrderedDict
        :type destination: OrderedDict

        :return: Merged configuration tree
        :rtype: OrderedDict

        :Example: Run me with nosetests --with-doctest file.py

        .. code-block:: python

            >>> a = { 'first' : { 'all_rows' : { 'pass' : 'dog', 'number' : '1' } } }
            >>> b = { 'first' : { 'all_rows' : { 'fail' : 'cat', 'number' : '5' } } }
            >>> merge(b, a) == { 'first' : { 'all_rows' : { 'pass' : 'dog', 'fail' : 'cat', 'number' : '5' } } }
            True

        """
        # self.logger.warning("merge: source_name='{}', dest_name='{}'".format(source_name, dest_name))
        for key, value in source.items():
            if key == '__struct_is_optional':
                continue
            if isinstance(value, collections.OrderedDict):
                # get node or create one
                node = destination.setdefault(key, collections.OrderedDict())
                if node == 'None':
                    destination[key] = value
                else:
                    self.merge(value, node, source_name, dest_name)
            else:
                if isinstance(value, list) or isinstance(destination.get(key, None), list):
                    if destination.get(key, None) is None:
                        destination[key] = value
                    else:
                        destination[key] = self.merge_structlists(destination[key], value, key)
                else:
                    # convert to string and remove newlines from multiline attributes
                    if destination.get(key, None) is None:
                        destination[key] = str(value).replace('\n', '')
        return destination
