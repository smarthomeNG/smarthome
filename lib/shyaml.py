#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
# Copyright 2016-2017   Martin Sinn                         m.sinn@gmx.de
#########################################################################
#  This file is part of SmartHomeNG
#  https://github.com/smarthomeNG/smarthome
#  http://knx-user-forum.de/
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
This library does the handling of the configuration files of SmartHomeNG in yaml format.
All file i/o from and to these configuration files goes through the functions which
are implemented in this library.


:Warning: This library is part of the core of SmartHomeNG. It **should not be called directly** from plugins!

"""

import errno
import io
import logging
import os
import re
import secrets
import shutil
import stat

from collections import OrderedDict

from lib.constants import YAML_FILE


logger = logging.getLogger(__name__)

try:
    from ruamel.yaml import YAML
    from ruamel.yaml.comments import CommentedMap, CommentedSeq
    from ruamel.yaml.constructor import RoundTripConstructor, SafeConstructor
    from ruamel.yaml.nodes import MappingNode, ScalarNode, SequenceNode
    from ruamel.yaml.representer import RoundTripRepresenter, SafeRepresenter

    EDITING_ENABLED = True
except ImportError:
    EDITING_ENABLED = False
    logger.critical('shyaml: ruamel.yaml is not installed')
    exit(1)

#: indentation of mappings and sequences in files written by SmartHomeNG
_INDENT = 4
#: line width up to which the round trip dumper does not wrap scalars
_ROUNDTRIP_WIDTH = 12288
#: attribute of round trip loaded data: YAML version of the file ((1, 1) for '%YAML 1.1', None without directive)
_VERSION_ATTR = '_shng_yaml_version'
#: attribute of round trip loaded data: the file's directives section up to '---' (ruamel drops its comments)
_HEADER_ATTR = '_shng_yaml_header'
_HEADER = re.compile(r'\A((?:[ \t]*\n)*%[^\n]*\n(?:[%#][^\n]*\n|[ \t]*\n)*---)(?=[ \n])')


def editing_is_enabled():
    return EDITING_ENABLED


# ==================================================================================
#   Routines to handle yaml files
#


MERGE_TAG = 'tag:yaml.org,2002:merge'
STR_TAG = 'tag:yaml.org,2002:str'
#: tag of a name in round trip loaded data that YAML would read as another type than string
_NAME_TAG = '!shng-name'


class _Name(str):
    """Key of round trip loaded data that is a string in Python and is written back without quotes."""


def _tag_names(node, tag):
    """
    Give the names in an item tree a string tag, so that ``y``, ``on`` or ``null`` load as written.

    Names are the keys of all mappings reached through mappings only. Mappings in a list belong to an
    attribute value (e.g. ``log_mapping``) and keep their typed keys.

    :param node: root node of the document
    :param tag: tag for the keys YAML would read as another type than string
    """
    pending = [node]
    seen = set()
    while pending:
        mapping = pending.pop()
        if not isinstance(mapping, MappingNode) or id(mapping) in seen:
            continue
        seen.add(id(mapping))
        for key_node, value_node in mapping.value:
            if key_node.tag == MERGE_TAG:
                pending.extend(value_node.value if isinstance(value_node, SequenceNode) else [value_node])
                continue
            if isinstance(key_node, ScalarNode) and key_node.value and key_node.tag != STR_TAG:
                key_node.tag = tag
            pending.append(value_node)


class _NameConstructor(SafeConstructor):
    """Safe constructor that loads the names in an item tree as strings."""

    def construct_document(self, node):
        _tag_names(node, STR_TAG)
        return super().construct_document(node)


class _RoundtripNameConstructor(RoundTripConstructor):
    """Round trip constructor that loads the names in an item tree as strings."""

    def construct_document(self, node):
        _tag_names(node, _NAME_TAG)
        return super().construct_document(node)


_RoundtripNameConstructor.add_constructor(_NAME_TAG, lambda constructor, node: _Name(node.value))


class _RoundtripRepresenter(RoundTripRepresenter):
    """Round trip representer that writes a ``_Name`` as it was read."""

    def represent_name(self, data):
        """Represent a name with the tag its unquoted text resolves to, which the emitter writes plain."""
        text = str(data)
        return self.represent_scalar(self.dumper.resolver.resolve(ScalarNode, text, (True, False)), text)


_RoundtripRepresenter.add_representer(_Name, _RoundtripRepresenter.represent_name)


def _ordered_constructor(source, base=SafeConstructor):
    """
    Build a safe constructor class that loads mappings as OrderedDict and logs a warning for every key
    defined twice in one mapping (the last definition wins).

    :param source: file name (or other label) shown in the warning
    :type source: str
    :param base: safe constructor class to extend
    :return: constructor class
    """

    class OrderedConstructor(base):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._checked_mappings = set()

        def flatten_mapping(self, node):
            if id(node) not in self._checked_mappings:
                self._checked_mappings.add(id(node))
                self._warn_duplicate_keys(node)
            return super().flatten_mapping(node)

        def _warn_duplicate_keys(self, node):
            first_lines = {}
            for key_node, _value_node in node.value:
                if key_node.tag == MERGE_TAG:
                    continue
                key = (key_node.tag, key_node.value)
                line = key_node.start_mark.line + 1
                if key not in first_lines:
                    first_lines[key] = line
                else:
                    logger.warning(
                        f'{source}: duplicate key "{key_node.value}" in line {line}, first defined in line '
                        f'{first_lines[key]} - the last definition replaces the earlier ones'
                    )

    def construct_ordered_mapping(constructor, node):
        constructor.flatten_mapping(node)
        return OrderedDict(constructor.construct_pairs(node))

    OrderedConstructor.add_constructor('tag:yaml.org,2002:map', construct_ordered_mapping)
    return OrderedConstructor


def _safe_yaml(ordered, source, text_names=False):
    """
    Return a safe loader: plain dicts that reject duplicate keys, or (ordered) OrderedDicts that warn about them.

    :param ordered: load mappings as OrderedDict
    :param source: file name (or other label) shown in duplicate key warnings
    :param text_names: load the names in an item tree as strings
    """
    yaml = YAML(typ='safe', pure=True)
    base = _NameConstructor if text_names else SafeConstructor
    yaml.Constructor = base
    if ordered:
        yaml.Constructor = _ordered_constructor(source, base)
        yaml.allow_duplicate_keys = True
    return yaml


def _explain_load_error(estr):
    """Add a hint to the parser messages for the two most common mistakes (TABs, missing space after a colon)."""
    if "found character '\\t'" in estr:
        estr = estr[estr.find('line') :]
        estr = 'TABs are not allowed in YAML files, use spaces for indentation instead!\nError in ' + estr
    if ('while scanning a simple key' in estr) and ("could not find expected ':'" in estr):
        estr = estr[estr.find('column') : estr.find('could not')]
        estr = 'The colon (:) following a key has to be followed by a space. The space is missing!\nError in ' + estr
    return estr


def yaml_load(filename, ordered=False, ignore_notfound=False, text_names=False):
    """
    Load contents of a configuration file into an dict/OrderedDict structure. The configuration file has to be a valid yaml file

    :param filename: name of the yaml file to load
    :type filename: str
    :param ordered: load to an OrderedDict? Default=False
    :type ordered: bool
    :param text_names: for item and struct files: load item and attribute names as strings, also those YAML
        reads as another type (``y``, ``on``, ``null``); mappings in lists keep their typed keys
    :type text_names: bool

    :return: configuration data loaded from the file (or None if an error occured)
    :rtype: Dict | OrderedDict | None
    """
    return yaml_load_with_error(filename, ordered, ignore_notfound, text_names)[0]


def yaml_load_with_error(filename, ordered=False, ignore_notfound=False, text_names=False):
    """
    Load a yaml file like yaml_load() and also return the load error

    A file without content loads as None with an empty error string; a file that cannot be read or parsed
    loads as None with the error text (which is logged as well).

    :param filename: name of the yaml file to load
    :type filename: str
    :param ordered: load to an OrderedDict? Default=False
    :type ordered: bool
    :param ignore_notfound: do not log a missing file
    :type ignore_notfound: bool
    :param text_names: for item and struct files: load item and attribute names as strings, also those YAML
        reads as another type (``y``, ``on``, ``null``); mappings in lists keep their typed keys
    :type text_names: bool

    :return: configuration data loaded from the file (or None) and the error string ('' if there was none)
    :rtype: Dict | OrderedDict | None, str
    """

    dict_type = 'dict'
    if ordered:
        dict_type = 'OrderedDict'
    logger.info("Loading '{}' to '{}'".format(filename, dict_type))
    y = None
    estr = ''

    try:
        with open(filename, 'r', encoding='utf-8-sig') as stream:
            sdata = stream.read()
        y = _safe_yaml(ordered, filename, text_names).load(sdata)
    except Exception as e:
        estr = _explain_load_error(str(e))
        if '(line: ' in estr:
            estr += '\nNOTE: Look for the error at the expected <block end>, near the second specified line number'
        if '[Errno 2]' in estr:
            if not ignore_notfound:
                logger.warning(f"yaml_load: YAML-file '{filename}' not found")
        else:
            logger.error('YAML-file load error in {}:  \n{}'.format(filename, estr))

    return y, estr


def yaml_load_fromstring(string, ordered=False):
    """
    Load contents of a string into an dict/OrderedDict structure. The string has to be valid yaml

    :param string: name of the yaml file to load
    :type string: str
    :param ordered: load to an OrderedDict? Default=False
    :type ordered: bool

    :return: configuration data loaded from the file (or None if an error occured) and error string
    :rtype: Dict|OrderedDict|None, str
    """

    dict_type = 'dict'
    if ordered:
        dict_type = 'OrderedDict'
    logger.info(f"Loading a string of {len(string)} characters to '{dict_type}'")
    y = None

    estr = ''
    try:
        y = _safe_yaml(ordered, '<string>').load(string)
    except Exception as e:
        estr = _explain_load_error(str(e))

    return y, estr


def yaml_compose_fromstring(string):
    """
    Return the node tree of a YAML string, without constructing Python objects

    Scalar nodes keep the text as written (``value``) and the quoting (``style``: None if unquoted), which the
    loaded data loses (an unquoted ``3.10`` loads as the float 3.1).

    :param string: YAML text
    :type string: str

    :return: root node, None for an empty document
    :raises ruamel.yaml.YAMLError: if the string is not valid YAML
    """
    yaml = YAML(typ='rt')
    if hasattr(yaml, 'compose'):  # YAML.compose() exists from ruamel.yaml 0.17 on
        return yaml.compose(string)
    yaml.get_constructor_parser(string)
    return yaml.composer.get_single_node()


class _OrderedSafeRepresenter(SafeRepresenter):
    """Safe representer that writes an OrderedDict as a plain mapping."""


_OrderedSafeRepresenter.add_representer(
    OrderedDict, lambda representer, data: representer.represent_mapping('tag:yaml.org,2002:map', data.items())
)


# errors of a directory or mount that does not permit replacing a file which may still be writable
_NO_REPLACE_ERRNOS = (errno.EACCES, errno.EPERM, errno.EROFS, errno.EBUSY, errno.EXDEV)


def _write_file(filename, text):
    """
    Replace the content of a file, so that it holds either the old or the new content at any time.

    The text is written to a temporary file next to the target, which then replaces the target. Symlinks
    are followed; mode and, where permitted, owner and group of an existing file are kept. A file is
    overwritten in place if its directory or mount does not permit replacing it.

    :param filename: name of the file to write
    :param text: new content
    :raises OSError: the file cannot be written
    """
    target = os.path.realpath(filename)
    try:
        current = os.stat(target)
    except FileNotFoundError:
        current = None
    # replacing needs no write permission on the file, so a write protected one is left to open()
    if current is None or os.access(target, os.W_OK):
        temp = os.path.join(os.path.dirname(target), f'.{os.path.basename(target)}.{secrets.token_hex(4)}.tmp')
        try:
            _write_and_replace(temp, target, text, current)
            return
        except OSError as e:
            if e.errno not in _NO_REPLACE_ERRNOS:
                raise
        finally:
            if os.path.exists(temp):
                os.remove(temp)

    with open(target, 'w', encoding='utf8') as outfile:
        outfile.write(text)
        outfile.flush()
        os.fsync(outfile.fileno())


def _write_and_replace(temp, target, text, current):
    """
    Write ``text`` to the new file ``temp`` and replace ``target`` with it.

    :param temp: temporary file in the directory of the target
    :param target: file to replace
    :param text: new content
    :param current: stat result of the target, None if it does not exist
    """
    # a new file gets the mode given by the umask, a replacement is private until it has the old mode
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666 if current is None else 0o600)
    with open(fd, 'w', encoding='utf8') as outfile:
        outfile.write(text)
        outfile.flush()
        if current is not None:
            _copy_ownership(temp, current)
            os.chmod(temp, stat.S_IMODE(current.st_mode))
        os.fsync(outfile.fileno())
    os.replace(temp, target)


def _copy_ownership(filename, current):
    """
    Give a file the owner and group of ``current``, as far as the process is permitted to.

    :param filename: file to change
    :param current: stat result to take owner and group from
    """
    if not hasattr(os, 'chown'):
        return
    for uid in (current.st_uid, -1):
        try:
            os.chown(filename, uid, current.st_gid)
            return
        except OSError:
            pass


def yaml_save(filename, data):
    """
    Save contents of an OrderedDict structure to a yaml file

    :param filename: name of the yaml file to save to
    :type filename: str
    :param data: configuration data to to save
    :type filename: str
    :type data: OrderedDict, dict

    :returns: Nothing
    """

    dict_type = 'OrderedDict' if isinstance(data, OrderedDict) else 'dict'
    logger.info("Saving '{}' to '{}'".format(dict_type, filename))
    yaml = YAML(typ='safe', pure=True)
    yaml.Representer = _OrderedSafeRepresenter
    yaml.default_flow_style = False
    yaml.indent(mapping=_INDENT, sequence=_INDENT, offset=0)
    yaml.width = 768
    yaml.allow_unicode = True
    stream = io.StringIO()
    yaml.dump(data, stream)
    sdata = _format_yaml_dump(stream.getvalue())
    _write_file(filename, sdata)


# ==================================================================================


def _format_yaml_dump(data):
    """
    Format yaml-dump to make file more readable
    (yaml structure must be dumped to a stream before using this function)
    | Currently does the following:
    | - Add an empty line before a new item

    :param data: string to format

    :return: formatted string
    """

    data = data.replace('\n\n', '\n')
    ldata = data.split('\n')
    rdata = []
    for index, line in enumerate(ldata):
        if line[-1:] == ':':
            # no empty line before list attributes
            if ldata[index + 1].strip()[0] != '-':
                rdata.append('')
            rdata.append(line)
        else:
            rdata.append(line)
    fdata = '\n'.join(rdata)
    return fdata


# ==================================================================================
#   Routines to handle editing of yaml files
#


def strip_yaml_extension(filename):
    """
    Strip a trailing .yaml or .yml (case-insensitive) from *filename*, if
    present. Callers are not always consistent about whether they pass a
    bare basename or one that already includes an extension - shng only
    ever reads/writes the .yaml form on disk, so this normalizes either
    input to the same basename.

    :param filename: Basename of a yaml file, with or without extension
    :type filename: str

    :return: filename with any trailing .yaml/.yml removed
    :rtype: str
    """
    lower = filename.lower()
    if lower.endswith('.yaml'):
        return filename[:-5]
    if lower.endswith('.yml'):
        return filename[:-4]
    return filename


def yaml_exists(filename):
    """
    Check whether the yaml file for *filename* exists on disk, regardless
    of whether *filename* already includes a .yaml/.yml extension or not.

    A bare ``os.path.isfile(filename + YAML_FILE)`` would silently return
    False (making callers wrongly conclude "doesn't exist yet") when
    *filename* already ends in an extension, since it would then look for
    a nonexistent ``...yaml.yaml`` path.

    :param filename: Basename of the yaml file, with or without extension
    :type filename: str

    :return: True if the file exists
    :rtype: bool
    """
    return os.path.isfile(strip_yaml_extension(filename) + YAML_FILE)


def _roundtrip_yaml(version=None, text_names=False):
    """
    Return a round trip loader/dumper: comments, key order, quotes and the YAML version of a file are kept;
    indentation is SmartHomeNG's (4 spaces, dashes below their key).

    :param version: YAML version to write ((1, 1) adds a '%YAML 1.1' directive), None for none
    :param text_names: load the names in an item tree as strings
    """
    yaml = YAML(typ='rt')
    yaml.Representer = _RoundtripRepresenter
    if text_names:
        yaml.Constructor = _RoundtripNameConstructor
    yaml.indent(mapping=_INDENT, sequence=_INDENT, offset=0)
    yaml.width = _ROUNDTRIP_WIDTH
    yaml.allow_unicode = True
    yaml.preserve_quotes = True
    if version is not None:
        yaml.version = version
    return yaml


def yaml_load_roundtrip(filename, raise_on_error=False, text_names=False):
    """
    Load contents of a yaml file into an dict structure for editing (using Roundtrip Loader)

    The YAML version of the file is kept with the returned data, so yaml_save_roundtrip() writes the
    file back in the same version; values would change their meaning otherwise (``yes`` is a boolean
    in YAML 1.1 and a string in 1.2, ``010`` is 8 in 1.1 and 10 in 1.2).

    :param filename: name of the yaml file to load
    :param raise_on_error: if True, re-raise a load/parse failure instead
                            of swallowing it into an empty dict. Callers
                            that go on to MODIFY and SAVE the result must
                            set this — treating a parse error the same as
                            "file is legitimately empty" makes the
                            following save() silently truncate the file
                            to just the one change being made, destroying
                            everything else in it. A file that does not
                            exist yields an empty mapping in both cases.
    :type raise_on_error: bool
    :param text_names: for item and struct files: load item and attribute names as strings, also those YAML
        reads as another type (``y``, ``on``, ``null``); mappings in lists keep their typed keys
    :type text_names: bool

    :return: data structure loaded from file
    """

    if not EDITING_ENABLED:
        return None

    y = None
    filename = strip_yaml_extension(filename) + YAML_FILE
    try:
        with open(filename, 'r', encoding='utf-8-sig') as stream:
            sdata = stream.read()
        yaml = _roundtrip_yaml(text_names=text_names)
        y = yaml.load(sdata)
        if isinstance(y, (CommentedMap, CommentedSeq)):
            setattr(y, _VERSION_ATTR, yaml.version)
            header = _HEADER.match(sdata)
            setattr(y, _HEADER_ATTR, header.group(1) if header else None)
    except FileNotFoundError as e:
        logger.error("yaml_load_roundtrip: YAML-file load error in %s: '%s'" % (filename, e))
        y = CommentedMap()
    except Exception as e:
        message = str(e)
        logger.error("yaml_load_roundtrip: YAML-file load error in %s: '%s'" % (filename, message))
        if raise_on_error:
            raise ValueError(message) from e
        y = {}
    return y


def get_emptynode():
    """
    Return an empty node
    """
    return CommentedMap([])


def get_commentedseq(lst):
    """
    Convert a list to a commented sequence
    """
    return CommentedSeq(lst)


def yaml_dump_roundtrip(data):
    """
    Dump yaml to a string using the round trip dumper

    Data loaded by yaml_load_roundtrip() is written in the YAML version of its file, with the file's own
    directives section (including comments in it); other data without a version directive (YAML 1.2).
    Indentation is always SmartHomeNG's (4 spaces, dashes below their key).

    :param data: data structure to save
    """

    stream = io.StringIO()
    _roundtrip_yaml(getattr(data, _VERSION_ATTR, None)).dump(data, stream)
    sdata = stream.getvalue()
    header = getattr(data, _HEADER_ATTR, None)
    if header:
        sdata = _HEADER.sub(lambda _match: header, sdata, count=1)
    return sdata


def yaml_save_roundtrip(filename, data, create_backup=False):
    """
    Dump yaml using the round trip dumper (see yaml_dump_roundtrip())

    :param filename: name of the yaml file to save to
    :param data: data structure to save
    """

    if not EDITING_ENABLED:
        return
    sdata = yaml_dump_roundtrip(data)

    filename = strip_yaml_extension(filename) + YAML_FILE
    if create_backup:
        if os.path.isfile(filename):
            shutil.copy2(filename, filename + '.bak')

    _write_file(filename, sdata)


# ==================================================================================
#   support functions for class yamlfile
#


# Set a given data in a dictionary with position provided as a list
def setInDict(dataDict, path, value):
    mapList = path.split('.')
    try:
        for k in mapList[:-1]:
            dataDict = dataDict[k]
        dataDict[mapList[-1]] = value
    except (KeyError, TypeError):
        return False
    return True


# Get parent to a path
def get_parent(path):
    pathlist = path.split('.')
    parent = '.'.join(pathlist[0 : len(pathlist) - 1])
    return parent


# Get key without parent
def get_key(path):
    pathlist = path.split('.')
    key = pathlist[len(pathlist) - 1]
    return key


# ==================================================================================
#   function for changing a single item-attribute in a yaml file
#


def writeBackToFile(filename, itempath, itemattr, value):
    """
    write the value of an item's attribute back to the yaml-file

    :param filename: name of the yaml-file (without the .yaml extension!)
    :param itempath: path of the item to modify
    :param itemattr: name of the item's attribute to modify
    :param value: new value for the attribute

    :return: formatted string
    """

    itemyamlfile = yamlfile(filename)
    if yaml_exists(filename):
        itemyamlfile.load()
    itemyamlfile.setleafvalue(itempath, itemattr, value)
    itemyamlfile.save()


# ==================================================================================
#   class yamlfile (for editing multiple entries at a time)
#


class yamlfile:
    data = None
    filename = ''

    def __init__(self, filename, filename_write='', create_bak=False):
        """
        initialize class for handling a yaml-file (read/write)
        | It initializes an empty data-structure, which can be filled by the load() method
        | This class is to be used for editing of yaml-files, not for loading SmartHomeNG structures

        :param filename: name of the yaml-file (without the .yaml extension!)
        :param filename_write: name of the file to write the resluts to (if different from filename)
        :param create_bak: True, if a backup-file of the original file shall be created

        :return: formatted string
        """
        self.filename = strip_yaml_extension(filename)
        if filename_write == '':
            self.filename_write = self.filename
        else:
            self.filename_write = strip_yaml_extension(filename_write)
        self.filename_bak = self.filename_write + '.bak' + YAML_FILE
        self._create_bak = create_bak
        self.data = CommentedMap([])

    def load(self):
        """
        load the contents of the yaml-file to the data-structure

        A file whose root is literally ``null`` (e.g. after setvalue()
        removed its last top-level key) loads as ``None`` - normalize that
        to an empty CommentedMap, matching __init__'s default, so setvalue()
        doesn't silently no-op on every subsequent call (None[key] = ...
        raises TypeError, which setInDict() swallows and turns into a
        no-op).

        Raises on a genuine parse failure (e.g. a duplicate-key error
        elsewhere in the file) rather than treating it the same as an
        empty file - this class is used to load, modify ONE value, and
        save the whole file back; silently continuing with empty data
        would make save() overwrite the rest of the file's contents with
        nothing.
        """
        self.data = yaml_load_roundtrip(self.filename, raise_on_error=True, text_names=True)
        if self.data is None:
            self.data = CommentedMap([])

    def save(self):
        """
        save the contents of the data-structure to the yaml-file

        If the data-structure is now empty (e.g. the last item defined in
        this file was removed), delete the file instead of writing a
        redundant ``{}`` document - an empty file and a "file with an
        empty mapping" are equivalent for every reader in this codebase,
        so there's nothing worth keeping.
        """
        if self._create_bak and os.path.isfile(self.filename_write + YAML_FILE):
            shutil.copy2(self.filename_write + YAML_FILE, self.filename_bak)
        if not self.data:
            filepath = self.filename_write + YAML_FILE
            if os.path.isfile(filepath):
                os.remove(filepath)
                logger.info("Deleted now-empty yaml file '{}'".format(filepath))
            return
        yaml_save_roundtrip(self.filename_write, self.data)

    def getnode(self, path):
        """
        get the contents of a node (branch or leaf)

        :param path: path of the node to return

        :return: content of the node
        """
        returned, ret_nodetype = self._getFromDict(path)
        return returned

    def getvalue(self, path):
        """
        get the value of a leaf-node

        :param path: path of the node to return

        :return: value of the leaf (or None, if the node is no leaf-node)
        """
        returned, ret_nodetype = self._getFromDict(path)
        if ret_nodetype == 'leaf':
            return returned
        else:
            return None

    def getnodetype(self, path):
        """
        get the type of a node

        :param path: path of the node to return

        :return: node type ('branch', 'leaf' or 'none')
        """
        returned, ret_nodetype = self._getFromDict(path)
        return ret_nodetype

    def getvaluetype(self, path):
        """
        get the valuetype of a node

        :param path: path of the node to return

        :return: node valuetype
        """
        returned, ret_nodetype = self._getFromDict(path)
        result = str(type(returned))
        if result[0:8] == "<class '":
            result = result[8:-2]
        if result == 'ruamel.yaml.comments.CommentedSeq':
            result = 'list'
        return result

    # Add/set a leaf to an empty node, the branch node must exist
    def setvalue(self, path, value):
        """
        set the value of a leaf, specified by leaf-path

        :param path: path of the leaf-node to modify
        :param value: new value of the leaf-node
        """
        if value is None:
            parent_path = get_parent(path)
            # get_parent() returns '' for a top-level path; getnode('') does
            # not resolve to self.data, it's a lookup miss - special-case it.
            parent_node = self.data if parent_path == '' else self.getnode(parent_path)
            try:
                parent_node.pop(get_key(path), None)
            except AttributeError:
                pass
            if parent_path != '' and self.getnode(parent_path) == CommentedMap():
                node = self.getnode(get_parent(parent_path))
                root = node is None
                if root:
                    self.data[get_key(parent_path)] = CommentedMap()
                else:
                    node[get_key(parent_path)] = CommentedMap()
            return
        else:
            return self._add_node_and_leaf(path, value)

    # Add/set a leaf with value, the branch is created if it does not exist
    def setleafvalue(self, branch, leaf, value):
        """
        set the value of a leaf, specified by branch-path and attribute name

        :param branch: path of the branch-node which contains th attribute
        :param attr: name of the attribute to modify
        :param value: new value of the attribute
        """
        try:
            self._ensurebranch(branch)
        except Exception as e:
            logger.error("shyaml.setleafvalue: Exception '{}'".format(str(e)))
        else:
            if value is not None:
                self.setvalue(branch + '.' + leaf, value)

    # ----------------------------------------------------------

    # Add an empty branch
    def _ensurebranch(self, path):
        if self.getnodetype(path) == 'leaf':
            raise KeyError("Node-ERROR: Unable to set branch '" + path + "', it exists already as a leaf")
        elif self.getnodetype(path) == 'branch':
            pass
        else:
            if not self._addnode(path):
                raise KeyError("Node-ERROR: Unable to set branch '" + path + "' in item structure")

    # Add an empty branch
    def _addbranch(self, path):
        if self.getnodetype(path) == 'leaf':
            raise KeyError("Node-ERROR: Unable to set branch '" + path + "', it exists already as a leaf")
        elif self.getnodetype(path) == 'branch':
            raise KeyError("Node-ERROR: Unable to set branch '" + path + "', it exists already as a branch")
        else:
            if not self._addnode(path):
                raise KeyError("Node-ERROR: Unable to set branch '" + path + "' in item structure")

    # Add an empty node (internal for recursion)
    def _addnode(self, path):
        if self.getnodetype(path) != 'none':
            return False
        result = self._add_node_and_leaf(path, None)
        if not result:
            pathlist = path.split('.')
            parent = '.'.join(pathlist[0 : len(pathlist) - 1])
            if self._addnode(parent):
                result = self._add_node_and_leaf(path, None)
        return result

    # Add a leaf to an empty node
    def _add_node_and_leaf(self, path, value):
        """
        Set ``value`` at ``path``, creating missing ancestors as branches

        :return: False if an ancestor is a leaf holding a value, True otherwise
        """
        node = self.data
        for key in path.split('.')[:-1]:
            if node.get(key) is None:
                node[key] = CommentedMap()
            node = node[key]
            if not isinstance(node, dict):
                return False
        return setInDict(self.data, path, value)

    # Get a given data from a dictionary with position provided as a list
    def _getFromDict(self, path):
        dataDict = self.data
        nodetype = '-'
        mapList = path.split('.')
        try:
            for k in mapList:
                dataDict = dataDict[k]
        except (KeyError, TypeError):
            nodetype = 'none'
            dataDict = None
        else:
            if isinstance(dataDict, CommentedMap):
                nodetype = 'branch'
            else:
                nodetype = 'leaf'
        return dataDict, nodetype
