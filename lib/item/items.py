#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
# Copyright 2016-2020   Martin Sinn                         m.sinn@gmx.de
# Copyright 2016        Christian Straßburg           c.strassburg@gmx.de
# Copyright 2012-2013   Marcus Popp                        marcus@popp.mx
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
This library implements items in SmartHomeNG.

The main class ``Items`` implements the handling for all items. This class has a  static method to get a handle to the
instance of the Items class, that is created during initialization of SmartHomeNG. This method implements a way to
access the API for handling items without having to juggle through the object hierarchy of the running SmartHomeNG.

This API enables plugins and logics to access the details of the items initialized in SmartHomeNG.

Each item is represented by an instance of the class ``Item``.

The methods of the class Items implement the API for items.
They can be used the following way: To call eg. **get_toplevel_items()**, use the following syntax:

.. code-block:: python

    from lib.item import Items

    sh_items = Items.get_instance()

    # to access a method (eg. get_toplevel_items()):
    tl_items = sh_items.get_toplevel_items()


:Note: This library is part of the core of SmartHomeNG. Regular plugins should not need to use this API.  It is manily implemented for plugins near to the core like **backend** and the core itself!

"""

import collections
import contextlib
import copy
import functools
import logging
import os
import re
import threading
import types
from collections.abc import Callable, Iterable, Iterator, Mapping

import lib.config
import lib.utils
import lib.shyaml as shyaml

from lib.constants import (
    ITEM_DEFAULTS,
    KEY_EVAL_TRIGGER,
    KEY_INSTANCE,
    KEY_STRUCT,
    KEY_TRIGGER,
    PLUGIN_REMOVE_ITEM,
    PLUGIN_RENAME_ITEM,
)
from lib.item._internal._autotimer import check_crontab
from lib.item._internal._instance import (
    inheriting_descendants,
    refresh_inherited_instance,
    report_unknown_sections,
    report_unread_attributes,
)
from lib.item._internal._lifecycle import (
    _detach_from_other_items_triggers,
    _remove_scheduler_jobs,
    _stop_fading,
    bind_to_plugins,
)
from lib.item._internal._parsing import check_item_name_collision, refresh_magic_eval, wire_incoming_triggers
from lib.item._internal._pathresolution import get_absolutepath, split_destitem_from_value
from lib.item.helpers import cache_write
from lib.item._internal._treediff import (
    AttrValue,
    ItemChangeKind,
    ItemCreateError,
    ItemFileError,
    ItemSyncResult,
    ItemTreeChangedError,
    ItemTreeDiff,
    ItemTreeParseError,
    ParsedItemTree,
    diff_item_tree,
    parsed_items,
)

from .item import Item
from .structs import Structs


_items_instance = None  # Pointer to the initialized instance of the Items class (for use by static methods)

_MISSING = object()  # sentinel for Items.edit_item()'s old/new config diff - None is a legitimate attribute value


class ItemOperationBusyError(RuntimeError):
    """Raised when a structural item operation is refused because another one is still running."""


class _ExclusiveOperationLock:
    """
    Non-blocking, reentrant lock serialising the structural item operations.

    A second operation from another thread is refused (ItemOperationBusyError)
    rather than queued: an operation can run for minutes (plugin stop/run, DB
    log reassignment), and a queued caller would hang until its request times out.
    Nested operations of the owning thread (copy_item -> create_item,
    rename_item -> edit_item, ...) pass through.
    """

    def __init__(self):
        self._lock = threading.RLock()
        self._depth = 0
        self._running = None

    @contextlib.contextmanager
    def hold(self, description):
        """Hold the lock for *description*, or raise ItemOperationBusyError if another thread holds it."""
        if not self._lock.acquire(blocking=False):
            raise ItemOperationBusyError(
                f"Item operation '{self._running}' is still running - retry when it has finished"
            )
        try:
            if self._depth == 0:
                self._running = description
            self._depth += 1
            yield
        finally:
            self._depth -= 1
            if self._depth == 0:
                self._running = None
            self._lock.release()


def _exclusive_item_operation(method):
    """Run an Items method under the instance's exclusive-operation lock; the first argument names the target."""

    @functools.wraps(method)
    def wrapper(self, target, *args, **kwargs):
        target_name = target if isinstance(target, str) else target.property.path
        with self._operation_lock.hold(f'{method.__name__}({target_name})'):
            return method(self, target, *args, **kwargs)

    return wrapper


def _flatten_with_children(item):
    """
    Yield *item* followed by all of its descendants, depth-first.

    Used by ``Items.create_item()`` to find every item that was newly
    created together with the requested one (nested config dicts create
    child items automatically, via Item's own recursive construction).
    """
    yield item
    for child in item.return_children():
        yield from _flatten_with_children(child)


def _to_ordereddict(value):
    """
    Recursively convert a plain dict/list structure into collections.OrderedDict.

    lib.config's struct-expansion machinery (search_for_struct_in_items() /
    merge()) type-checks for collections.OrderedDict specifically and silently
    drops plain dict values instead of recursing into them - this normalizes
    a caller-supplied config dict (as accepted by Items.create_item()) into
    the shape that machinery expects.

    :param value: value to convert (dict, list, or any other value passed through unchanged)
    :return: OrderedDict-converted equivalent of *value*
    """
    if isinstance(value, dict):
        return collections.OrderedDict((k, _to_ordereddict(v)) for k, v in value.items())
    if isinstance(value, list):
        return [_to_ordereddict(v) for v in value]
    return value


def _without_merge_markers(config: Mapping[str, object]) -> dict[str, object]:
    """
    Return the config of an item and its child items without list merge markers, as the item file parser does

    :param config: attribute configuration; not changed
    """
    stripped: dict[str, object] = {}
    for key, value in config.items():
        if isinstance(value, dict):
            value = _without_merge_markers(value)
        elif isinstance(value, list) and value and value[0] in lib.config.LIST_MERGE_MARKERS:
            value = value[1:]
        stripped[key] = value
    return stripped


def _config_has_struct_ref(config):
    """
    Return True if *config*, or any nested child-item dict within it, contains
    a 'struct' attribute.

    :param config: item attribute configuration dict to scan
    :type config: dict
    :rtype: bool
    """
    if not isinstance(config, dict):
        return False
    if 'struct' in config:
        return True
    return any(_config_has_struct_ref(v) for v in config.values() if isinstance(v, dict))


class Items:
    """
    Items loader class. (Item-methods from bin/smarthome.py are moved here.)

    - An instance is created during initialization by bin/smarthome.py
    - There should be only one instance of this class. So: Don't create another instance

    :param smarthome: Instance of the smarthome master-object
    :type smarthome: object
    """

    __items = []  # list with the paths of all items that are defined
    __item_dict = {}  # dict with all the items that are defined in the form: {"<item-path>": "<item-object>", ...}

    _children = []  # List of top level items

    plugin_attributes = {}  # dict with all item attributes, that are defined by plugins
    plugin_attribute_prefixes = {}  # dict with all item attribute-prefixes, that are defined by plugins
    plugin_prefixes_tuple = None  # tuple for finding if an attribute name starts with one of the prefixes

    structs = None

    def __init__(self, smarthome):
        self._sh = smarthome
        self.logger = logging.getLogger(__name__)
        self._operation_lock = _ExclusiveOperationLock()
        self._yaml_batch_files = None
        self._yaml_batch_changed = None

        global _items_instance
        if _items_instance is not None:
            import inspect

            curframe = inspect.currentframe()
            calframe = inspect.getouterframes(curframe, 4)
            self.logger.critical(
                "A second 'items' object has been created. There should only be ONE instance of class 'Items'!!! Called from: {} ({})".format(
                    calframe[1][1], calframe[1][3]
                )
            )

        _items_instance = self
        self.structs = Structs(self._sh)

        self._sh._ignore_item_collision = lib.utils.Utils.to_bool(
            getattr(self._sh, '_ignore_item_collision', False), False
        )

    # -----------------------------------------------------------------------------------------
    #   Following (static) method of the class Items implement the API for Items in SmartHomeNG
    # -----------------------------------------------------------------------------------------

    @staticmethod
    def get_instance():
        """
        Returns the instance of the Items class, to be used to access the items-api

        Use it the following way to access the api:

        .. code-block:: python

            from lib.item import Items

            items = Items.get_instance()

            # to access a method (eg. return_items()):
            items.return_items()


        :return: items instance
        :rtype: object
        """
        return _items_instance

    # -----------------------------------------------------------------------------------------
    #   Following methods handle structs
    # -----------------------------------------------------------------------------------------

    def add_struct_definition(self, plugin_name, struct_name, struct, from_dir='plugins', optional=False):
        self.structs.add_struct_definition(plugin_name, struct_name, struct, from_dir, optional)

    def return_struct_definitions(self, all=True):
        """
        Return all loaded structure template definitions

        :return:
        :rtype: dict
        """
        return self.structs.return_struct_definitions(all)

    def load_itemdefinitions(self, env_dir, items_dir, etc_dir, plugins_dir):
        """
        Load item definitions

        This method is called during initialization of SmartHomeNG to initialize the item tree.
        For that, it loads the item definitions from **../items** directory through calling the function **parse_itemsdir()**
        from **lib.config**

        :param env_dir: path to the directory containing the core's environment item definition files
        :param items_dir: path to the directory containing the user's item definition files
        :param etc_dir: path to the directory containing the user's configuration files (only used for 'struct' support)
        :param plugins_dir: path to the directory containing the plugins (only used for 'struct' support)
        :type env_dir: str
        :type items_dir: str
        :type etc_dir: str
        :type plugins_dir: str
        """

        # --------------------------------------------------------------------
        # Read in all struct definitions before reading item definitions
        #
        # structs are merged into the item tree in lib.config
        #
        # structs are read in from metadata file of plugins while loading plugins
        # and from ../etc/struct.yaml
        #
        # Read in item structs from ../etc/struct.yaml
        self._sh.shng_status['details'] = 'Structs'
        self.structs.load_struct_definitions()

        # --------------------------------------------------------------------
        # Read in item definitions
        #
        self._sh.shng_status['details'] = 'Items'
        parsed = self._parse_item_tree(self.structs._struct_definitions, env_dir, items_dir)

        for attr, value in parsed.conf.items():
            if isinstance(value, dict):
                try:
                    self._construct_and_link(attr, value)
                except Exception as e:
                    self.logger.error('load_itemdefinitions: Item {}: problem creating: {}'.format(attr, e))
        del parsed  # clean up

        # Test if all used attributes are defined in configuread plugins
        # feature moved to lib.metadata
        # for item in self.return_items():
        #    item._test_attribute_existance()

        # --------------------------------------------------------------------
        # prepare loaded items for run phase of SmartHomeNG
        #
        def report_phase(phase):
            self._sh.shng_status = {'code': 14, 'text': 'Starting: Preparing loaded items', 'details': phase}

        self._init_items(self.return_items(), on_phase=report_phase)

        self._sh.shng_status = {'code': 14, 'text': 'Starting: Preparing loaded items'}

    #        self.item_count = len(self.__items)
    #        self._sh.item_count = self.item_count()

    # here goes debug output (if needed) after the initialization of all items
    # import lib.metadata as metadata
    # self.logger.notice(f"metadata.all_itemprefixdefinitions: {metadata.all_itemprefixdefinitions.keys()}")

    def _construct_and_link(self, path, config, parent=None):
        """
        Construct a single item and link it into the tree, without running
        any of the post-construction init phases (_init_prerun/
        _init_start_scheduler/_init_run).

        This is the shared construction path used both by
        load_itemdefinitions() (which batches the init phases across the
        whole tree afterward, to support forward references between items)
        and by create_item() (which runs the init phases immediately, for
        just the newly created subtree).

        :param path: Full path of the item to create
        :param config: Attribute configuration dict for the item (may
                        contain nested dicts for child items, handled by
                        Item's own recursive construction)
        :param parent: Item under which to create this item; None for a
                        top-level item (parent becomes this Items instance)
        :type path: str
        :type config: dict

        :return: The newly created Item
        :rtype: Item
        """
        parent_obj = self if parent is None else parent
        leaf_attr = path.rsplit('.', 1)[-1]

        objects_to_check = [parent_obj] if parent is not None else [parent_obj, self._sh]
        if check_item_name_collision(self._sh, objects_to_check, leaf_attr, path):
            return None

        child = Item(self._sh, parent_obj, path, config, items_instance=self)

        setattr(parent_obj, leaf_attr, child)
        if parent is None:
            setattr(self._sh, leaf_attr, child)
        self.add_item(path, child)
        parent_obj._append_child(child)

        return child

    def _parse_item_tree(
        self, struct_dict: dict, env_dir: str | None = None, items_dir: str | None = None
    ) -> ParsedItemTree:
        """
        Read all item files into one merged item tree, the way startup does.

        Reads *env_dir* (the core's environment items, without ``_filename``) and then *items_dir* (the user's
        items, with ``_filename``); later files win on conflicting attributes. A broken file does not stop the
        read: it is reported in ``ParsedItemTree.errors`` and the other files are still returned.

        :param struct_dict: struct definitions to expand ``struct:`` references in *items_dir* with
        :param env_dir: directory with the environment item files; defaults to the smarthome instance's
        :param items_dir: directory with the user's item files; defaults to the smarthome instance's
        :return: merged item configuration and the errors found while reading it
        """
        errors: list[ItemFileError] = []
        conf = collections.OrderedDict()
        conf = lib.config.parse_itemsdir(env_dir or self._sh._env_dir, conf, errors=errors)
        conf = lib.config.parse_itemsdir(
            items_dir or self._sh._items_dir, conf, addfilenames=True, struct_dict=struct_dict, errors=errors
        )
        return ParsedItemTree(conf=conf, errors=tuple(errors))

    def _init_items(
        self, items: Iterable[Item], on_phase: Callable[[str], None] | None = None
    ) -> list[ItemCreateError]:
        """
        Run the post-construction init phases over a batch of items: prerun (eval and trigger wiring), then
        incoming trigger wiring, then scheduler start, then the initial eval run.

        Each phase completes for the whole batch before the next one starts, so items of the batch can refer to
        each other. Between prerun and scheduler start, items and logics that exist outside the batch get wired to
        the batch items their trigger patterns match (see :meth:`_wire_incoming_triggers`); at startup the batch
        is the whole tree and this wiring finds nothing to do.

        :param items: the items to initialize (the whole tree at startup, a newly created subtree otherwise); read
                      once, so a generator such as :meth:`return_items` is fine
        :param on_phase: called with ``'prerun'``, ``'start scheduler'`` and ``'eval-run'`` before the respective phase
        :return: the errors of items that failed in a phase; they are logged and the other items are initialized
        """

        items = list(items)
        report_unknown_sections(items)
        report_unread_attributes(items)
        errors: list[ItemCreateError] = []

        def run(item: Item, name: str, method_name: str, **kwargs: bool) -> None:
            try:
                getattr(item, method_name)(**kwargs)
            except Exception as e:
                self.logger.error(f"Item {item.property.path}: initialization failed in phase '{name}': {e}")
                errors.append(ItemCreateError(item.property.path, str(e)))

        def run_phase(name: str, method_name: str) -> None:
            if on_phase is not None:
                on_phase(name)
            for item in items:
                run(item, name, method_name)

        run_phase('prerun', '_init_prerun')
        wired = self._wire_incoming_triggers(items)
        run_phase('start scheduler', '_init_start_scheduler')
        run_phase('eval-run', '_init_run')
        for item in wired:
            if item._eval_magic is not None:
                run(item, 'eval-run', '_init_run', ignore_changes=True)
            elif item._initial_eval_pending():
                run(item, 'eval-run', '_init_run')
        return errors

    def _wire_incoming_triggers(self, batch: list[Item]) -> list[Item]:
        """
        Wire trigger patterns of items and logics outside *batch* to the items of *batch*.

        Items outside the batch resolved their ``eval_trigger`` patterns and ``hysteresis_input`` when they were
        initialized, so a pattern matching an item created later was not wired. A logic registered its
        ``watch_item`` patterns the same way. Only the trigger lists of the batch items change.

        :param batch: the items being initialized
        :return: the items outside *batch* whose ``eval_trigger`` patterns matched a batch item. After the batch's own
                 eval run, a magic eval among them is evaluated again (it is a pure function of its trigger items);
                 any other eval runs only if its initial eval has not set a value yet, as it would at a restart
        """
        from lib.logic import Logics

        batch_ids = {id(item) for item in batch}
        wired = [
            item
            for item in self.return_items()
            if id(item) not in batch_ids and wire_incoming_triggers(item, batch, self)
        ]
        logics = Logics.get_instance()
        if logics is not None:
            logics.wire_new_items(batch)
        return wired

    def _parse_and_diff(self) -> tuple[ParsedItemTree, ItemTreeDiff]:
        """Parse the item files with the live struct definitions and diff the result against the live tree."""
        parsed = self._parse_item_tree(self.structs._struct_definitions)
        return parsed, diff_item_tree(parsed, self)

    def plan_item_sync(self) -> ItemTreeDiff:
        """
        Preview a sync of the item files into the live tree: re-read all item files like startup does and diff the
        result against the live items.

        Takes no lock and changes nothing, so it is safe at any time; the result can be stale as soon as it is
        returned. Pass its ``digest`` to :meth:`sync_new_items` to apply exactly what was seen.

        The struct definitions are the live ones; edited struct files are not re-read.

        :return: the differences: ``NEW`` items (what :meth:`sync_new_items` creates), ``CHANGED`` and ``REMOVED``
                 items (only reported), and the parse ``errors`` that make a sync impossible
        """
        return self._parse_and_diff()[1]

    def sync_new_items(self, expected_digest: str | None = None) -> ItemSyncResult:
        """
        Create the items that exist in the item files but not in the live tree, without a restart.

        Under the structural-operation lock the item files are re-read and diffed against the live tree. Every
        ``NEW`` subtree is constructed like at startup (struct-expanded config, ``_filename`` set) and linked below
        its live parent; afterwards the whole batch is initialized once (prerun, incoming trigger wiring,
        scheduler start, initial eval), so new items can refer to each other and existing items and logics whose
        trigger patterns match a new item are wired to it. ``CHANGED`` and ``REMOVED`` items are not touched and
        nothing is written to disk.

        Construction is best-effort, as at startup: a child that fails to construct is dropped and logged, a root
        that fails (exception or name collision) is reported in ``ItemSyncResult.errors`` and the other roots are
        still created. There is no rollback.

        :param expected_digest: ``ItemTreeDiff.digest`` of the plan the caller has seen; the sync is refused if the
                                diff computed under the lock differs. ``None`` applies whatever is found.
        :return: the paths created, the announced paths that are not live afterwards, and the root errors; all sorted
        :raises ItemOperationBusyError: another structural item operation is running
        :raises ItemTreeParseError: the item files contain errors (``errors`` lists them); nothing is created
        :raises ItemTreeChangedError: ``expected_digest`` differs from the current diff; nothing is created
        """
        with self._operation_lock.hold('sync_new_items'):
            parsed, diff = self._parse_and_diff()
            if diff.errors:
                raise ItemTreeParseError(diff.errors)
            if expected_digest is not None and expected_digest != diff.digest:
                raise ItemTreeChangedError(expected_digest, diff.digest)

            nodes = parsed_items(parsed.conf)
            new_changes = diff.of_kind(ItemChangeKind.NEW)
            errors: list[ItemCreateError] = []
            new_items: list[Item] = []
            for change in new_changes:
                root = self._construct_synced_root(change.path, nodes[change.path], errors)
                if root is not None:
                    new_items.extend(_flatten_with_children(root))

            self._init_items(new_items)

            created = tuple(sorted(item.property.path for item in new_items))
            announced = {path for change in new_changes for path in (change.path, *change.descendants)}
            not_created = tuple(sorted(path for path in announced if self.return_item(path) is None))
            self.logger.info(
                f'sync_new_items: created {len(created)} item(s), {len(not_created)} not created, '
                f'{len(diff.of_kind(ItemChangeKind.CHANGED))} changed and '
                f'{len(diff.of_kind(ItemChangeKind.REMOVED))} removed item(s) left untouched'
            )
            return ItemSyncResult(created, not_created, tuple(sorted(errors, key=lambda e: e.path)))

    def _construct_synced_root(
        self, path: str, config: Mapping[str, object], errors: list[ItemCreateError]
    ) -> Item | None:
        """
        Construct the root of a new subtree below its live parent (top level if *path* has no parent).

        :param path: path of the new root
        :param config: parsed config of the root, including its child items
        :param errors: receives an ``ItemCreateError`` if the root cannot be constructed
        :return: the new item, ``None`` if construction failed
        """
        parent_path = path.rpartition('.')[0]
        parent = self.return_item(parent_path) if parent_path else None
        try:
            if parent_path and parent is None:
                raise ValueError(f"parent '{parent_path}' is not a live item")
            item = self._construct_and_link(path, config, parent=parent)
            if item is None:
                raise ValueError('its name collides with an existing attribute')
            return item
        except Exception as e:
            self.logger.error(f'sync_new_items: Item {path}: problem creating: {e}')
            errors.append(ItemCreateError(path, str(e)))
            return None

    @_exclusive_item_operation
    def create_item(self, path, config, parent=None, persist=True, filename=None, create_missing_parents=False):
        """
        Create a single item at runtime and fully initialize it (and any
        nested child items declared in *config*).

        Unlike load_itemdefinitions(), which batches the init phases across
        the whole tree (to support forward references between items being
        loaded together), this runs the init phases immediately, scoped to
        only the newly created item and its descendants. Pre-existing items
        with an ``eval_trigger`` pattern or ``hysteresis_input`` and loaded
        logics with a ``watch_item`` pattern that match a new item are wired
        to it (see _wire_incoming_triggers()).

        If *parent* is not given and *path* has a dotted parent segment,
        that parent is resolved by path. A missing parent raises ValueError
        unless *create_missing_parents* is set, in which case every missing
        ancestor is created first (in order, shallow to deep) as an empty
        item — same as calling create_item() on each of them individually
        with an empty config.

        A 'struct' attribute in *config* (or in any nested child-item dict
        within it) is expanded against the live struct definitions, the
        same as for items loaded from items.yaml at startup. The
        persisted YAML (when *persist* is True) keeps the struct
        reference unexpanded, so it stays in sync if the struct
        definition itself changes before the next restart.

        A failed creation leaves nothing behind: the item and its children
        are removed again and the YAML file, which is written last, is not
        changed. Parents created by *create_missing_parents* stay.

        :param path: Full path of the item to create
        :param config: Attribute configuration dict for the item
        :param parent: Item under which to create this item; None to
                        resolve the parent from *path* (or for a top-level
                        item, if *path* has no dot)
        :param persist: If True (default), also write *config* to a yaml
                         file in items_dir, so the item survives a restart.
                         If False, the item is runtime-only, same as before
                         this parameter existed.
        :param filename: Basename (without extension) of the yaml file to
                          persist to. Only used when persist is True; falls
                          back to ``sh._created_items_file`` if not given.
                          Auto-created missing parents use the same
                          persist/filename as *path* itself.
        :param create_missing_parents: If True, auto-create any missing
                          ancestor of *path* (as an empty item) instead of
                          raising ValueError.
        :type path: str
        :type config: dict
        :type persist: bool
        :type filename: str
        :type create_missing_parents: bool

        :return: The newly created Item, or None if its own name collided
                 with an existing attribute and was dropped — see
                 lib.item._internal._parsing.check_item_name_collision().
                 A collision on an auto-created ancestor instead raises
                 ValueError, since silently dropping just an ancestor would
                 leave the requested item never created but reported as if
                 the failure were about *path* itself.
        :rtype: Item or None
        :raises ValueError: the parent is missing, *config* is invalid, an
                 item fails to initialize or the yaml file cannot hold it
        """
        if parent is None:
            parent_path, sep, _leaf = path.rpartition('.')
            if sep:
                parent = self.return_item(parent_path)
                if parent is None:
                    if not create_missing_parents:
                        raise ValueError(f"Item '{path}' cannot be created: parent '{parent_path}' not found")
                    parent = self.create_item(
                        parent_path, {}, persist=persist, filename=filename, create_missing_parents=True
                    )
                    if parent is None:
                        raise ValueError(
                            f"Could not auto-create missing parent '{parent_path}': "
                            'its name collides with an existing attribute'
                        )

        item_config = config
        if persist:
            filename = shyaml.strip_yaml_extension(filename or self._sh._created_items_file)
            self._check_persistable(filename, path)
            item_config = copy.deepcopy(config)
            # _add_filenames_to_config() sets '_filename' on dict *values* of
            # its argument, recursively - wrap item_config so it (and every
            # nested child config) gets the key too, not just grandchildren.
            lib.config._add_filenames_to_config({'_': item_config}, filename)

        items_before = dict(self.__item_dict)
        try:
            try:
                if _config_has_struct_ref(item_config):
                    item_config = self._expand_struct_refs(path, item_config)
                else:
                    item_config = _without_merge_markers(item_config)
                item = self._construct_and_link(path, item_config, parent=parent)
            except Exception as e:
                raise ValueError(f"Item '{path}' cannot be created: {e}") from e
            if item is None:
                return None

            errors = self._init_items(_flatten_with_children(item))
            if errors:
                raise ValueError('; '.join(f"Item '{error.path}': {error.message}" for error in errors))
            if persist:
                # a plugin may have created child items while parsing the new item
                saved_config = self._preserve_existing_children(filename, path, config, live_only=True)
                self._write_to_yaml_file(filename, path, saved_config)
        except Exception:
            self._discard_new_items(path, items_before)
            raise

        return item

    def _discard_new_items(self, root_path: str, items_before: Mapping[str, Item]) -> None:
        """
        Remove the items a failed creation has added so far; plugins using them are started again

        :param root_path: path of the item that could not be created
        :param items_before: the items by path as they were before the creation
        """
        new_items = {
            path: item
            for path, item in self.__item_dict.items()
            if (path == root_path or path.startswith(root_path + '.')) and items_before.get(path) is not item
        }
        if not new_items:
            return
        running_plugins = [
            p for p in next(iter(new_items.values())).plugins.return_plugins() if getattr(p, 'alive', False)
        ]
        try:
            for path, item in new_items.items():
                if path in items_before:
                    self.__item_dict[path] = items_before[path]
                else:
                    del self.__item_dict[path]
                    self.__items.remove(path)
                item.remove()
        finally:
            self._resume_plugins(running_plugins, 'a failed item creation')
        for item in self.return_items():
            refresh_magic_eval(item, self)

    def _expand_struct_refs(
        self, path: str, config: Mapping[str, object], ancestors: Mapping[str, Mapping[str, object]] | None = None
    ) -> collections.OrderedDict:
        """
        Expand every 'struct' attribute in *config* (including ones nested
        in child-item dicts within it), the same way lib.config does for
        items loaded from items.yaml at startup.

        Resolves against self.structs._struct_definitions - a live dict, so
        a struct registered by a plugin (add_struct_definition()) after
        startup is picked up too, not just structs known at boot time.

        Only called if a struct is involved: the underlying
        lib.config.merge() machinery stringifies
        scalar attribute values as a side effect (matching how normal
        YAML-loaded item configs already behave, since YAML text is
        inherently string-based and Item does its own type-casting from
        the 'type' attribute) - skipping this entirely for the common
        no-struct case keeps create_item() from changing the type of
        values (e.g. a Python bool staying a bool) for callers who never
        asked for struct expansion.

        :param path: Full dotted path of the item *config* is for
        :param config: Attribute configuration dict to expand
        :param ancestors: struct references of the items above *path*, by item path (see _ancestor_struct_refs());
                          what their structs define for *path* is included in the result
        :return: *config* with every 'struct' reference expanded
        """
        ancestors = ancestors or {}
        wrapped: Mapping[str, object] = config
        node_path = path
        while node_path:
            node_path, _sep, name = node_path.rpartition('.')
            wrapped = {**ancestors.get(node_path, {}), name: wrapped}
        result = collections.OrderedDict()
        lib.config.search_for_struct_in_items(
            _to_ordereddict(wrapped), self.structs._struct_definitions, result, source_name='expand_struct_refs'
        )
        lib.config.remove_special_listentries(result)
        # the expanded config is nested under the item's full path, parents included
        expanded = result
        for name in path.split('.'):
            expanded = expanded.get(name, collections.OrderedDict())
        return expanded

    def _ancestor_struct_refs(self, item: Item) -> dict[str, dict[str, object]]:
        """
        Return the struct references of the items above *item*, as their yaml files define them

        :param item: the item
        :return: the ``struct`` attribute, and ``instance`` if set, of each ancestor using a struct, by item path
        """
        refs: dict[str, dict[str, object]] = {}
        path = item.property.path
        while path := path.rpartition('.')[0]:
            ancestor = self.return_item(path)
            if ancestor is None or not ancestor._filename or KEY_STRUCT not in ancestor._source_config:
                continue
            authored = self.current_config_for_edit(ancestor)
            if KEY_STRUCT in authored:
                refs[path] = {key: authored[key] for key in (KEY_STRUCT, KEY_INSTANCE) if key in authored}
        return refs

    def _struct_definition(self, item: Item) -> dict[str, object] | None:
        """
        Return what the structs of the items above define for an item that no yaml file defines

        :param item: the item
        :return: the attributes, without child items; None if *item* is persisted or no struct defines it
        """
        if item._filename:
            return None
        ancestors = self._ancestor_struct_refs(item)
        if not ancestors:
            return None
        expanded = self._expand_struct_refs(item.property.path, {}, ancestors)
        if not expanded:
            return None
        return {key: value for key, value in expanded.items() if not isinstance(value, dict)}

    def _struct_overrides(self, item: Item, config: Mapping[str, object]) -> tuple[str | None, Mapping[str, object]]:
        """
        Return the file an edit of an item is written to, and the config to write

        For an item that only a struct defines, these are the file with the struct reference and the attributes
        that differ from the struct.

        :param item: the item to be edited
        :param config: complete new attribute configuration
        :return: file (basename without extension), None if there is nothing to write; config
        """
        defined = self._struct_definition(item)
        if defined is None:
            return item._filename, config
        overrides = {
            key: value
            for key, value in config.items()
            if key not in defined or lib.config.normalize_attr_value(value) != defined[key]
        }
        if not overrides:
            return None, overrides
        # a file loaded before the one with the struct reference would be overridden by the struct
        filenames = [
            name
            for path in self._ancestor_struct_refs(item)
            for name, node in self._defining_nodes(path, '').items()
            if KEY_STRUCT in node
        ]
        return max(filenames, key=lambda name: name + shyaml.YAML_FILE), overrides

    def _expand_edit_config(self, item: Item, config: Mapping[str, object]) -> Mapping[str, object]:
        """
        Return the attributes an existing item gets from *config* and from the structs that apply to it, as at startup

        :param item: the item *config* is for
        :param config: complete attribute configuration, as written in the yaml file
        :return: the attributes without list merge markers; if a struct applies to the item, expanded and without
                 the child items a struct defines
        """
        is_defined_in_files = item._filename or self._struct_definition(item) is not None
        ancestors = self._ancestor_struct_refs(item) if is_defined_in_files else {}
        if not ancestors and not _config_has_struct_ref(config):
            return _without_merge_markers(config)
        expanded = self._expand_struct_refs(item.property.path, config, ancestors)
        return {key: value for key, value in expanded.items() if not isinstance(value, dict)}

    @staticmethod
    def _load_yaml_file(yf, filename):
        """
        Load *yf* (a shyaml.yamlfile already pointed at *filename*),
        turning a parse failure into a ValueError instead of letting it
        propagate as whatever exception ruamel.yaml happened to raise.

        yamlfile.load() raises on a genuine parse error (e.g. a
        duplicate-key mistake elsewhere in the file) rather than silently
        treating it as an empty file — every caller here goes on to
        modify and save() the result, and saving "empty" over a file that
        merely failed to parse would destroy everything else in it. This
        wraps that into a message callers' own try/except ValueError
        (and the REST layer's) already know how to surface as a 400.

        :param yf: The yamlfile instance to load
        :param filename: Basename (without extension), for the message
        :type yf: shyaml.yamlfile
        :type filename: str
        """
        try:
            yf.load()
        except Exception as e:
            raise ValueError(f"Could not parse '{filename}.yaml': {e}") from e

    def _yaml_file_exists(self, filename):
        """True if ``items_dir/<filename>.yaml`` exists, or is held by the running _yaml_batch()."""
        if self._yaml_batch_files is not None and filename in self._yaml_batch_files:
            return True
        return shyaml.yaml_exists(os.path.join(self._sh._items_dir, filename))

    def _open_yaml(self, filename):
        """
        Return the yamlfile for ``items_dir/<filename>.yaml``, loaded if the file exists and empty otherwise.
        Within a _yaml_batch() every call for the same *filename* returns the same instance.

        :raises ValueError: if the file fails to parse
        """
        batch = self._yaml_batch_files
        if batch is not None and filename in batch:
            return batch[filename]
        target = os.path.join(self._sh._items_dir, filename)
        yf = shyaml.yamlfile(target)
        if shyaml.yaml_exists(target):
            self._load_yaml_file(yf, filename)
        if batch is not None:
            batch[filename] = yf
        return yf

    @contextlib.contextmanager
    def _yaml_batch(self):
        """
        Parse each yaml file once and save each changed one once for the operations run inside: _open_yaml()
        hands out one shared instance per file and _save_yaml_file() only marks it changed. The changed files
        are written when the outermost batch ends, also if it ends with an exception.
        """
        if self._yaml_batch_files is not None:
            yield
            return
        self._yaml_batch_files = {}
        self._yaml_batch_changed = set()
        try:
            yield
        finally:
            files, changed = self._yaml_batch_files, self._yaml_batch_changed
            self._yaml_batch_files = self._yaml_batch_changed = None
            for filename in changed:
                self._write_yaml_file(files[filename], filename)

    def _write_to_yaml_file(self, filename, path, config):
        """
        Write *config* (the original, caller-supplied dict — no internal
        bookkeeping keys like ``_filename``) into ``items_dir/<filename>.yaml``
        at the given dotted *path*, creating intermediate branches as
        needed. Preserves comments/formatting already in the file via
        ruamel.yaml's round-trip loader/dumper.

        :param filename: Basename (without extension) of the target file
        :param path: Full dotted path at which to insert *config*
        :param config: Attribute configuration dict to persist
        :raises ValueError: if the file cannot hold *path*, e.g. an ancestor
                            is defined there as an attribute with a value
        """
        yf = self._open_yaml(filename)
        if not self._set_mapping_in_place(yf, path, config):
            raise ValueError(f"Item '{path}' cannot be persisted to '{filename}.yaml': an ancestor is not an item")
        self._save_yaml_file(yf, filename)

    @staticmethod
    def _set_mapping_in_place(yf, path, config):
        """
        Set the mapping at *path* in the loaded yamlfile *yf* to *config*. An existing mapping is
        edited in place - keys missing from *config* are removed, the others assigned - so the
        remaining keys keep their position, inline comments and following blank lines. Without an
        existing mapping at *path* this is ``yf.setvalue()``.

        :return: False if an ancestor of *path* is not an item, True otherwise
        """
        existing = yf.getnode(path)
        if not isinstance(existing, dict):
            return yf.setvalue(path, config)
        for key in [key for key in existing if key not in config]:
            del existing[key]
        for key, value in config.items():
            existing[key] = value
        return True

    def _rename_target_filename(self, item: Item, new_parent: 'Item | Items', filename: str | None) -> str | None:
        """
        Return the yaml file the definition of a persisted item moves to on rename, None if it stays in its files

        That is *filename* if given, else the file defining the new parent. An item already defined in the
        parent's file stays in its files.

        :param item: the item to be renamed
        :param new_parent: the parent it gets, the Items instance for a top-level item
        :param filename: explicitly requested file (basename without extension)
        """
        if filename:
            return filename
        own_file = item._filename
        if not isinstance(new_parent, Item) or not new_parent._filename or not own_file:
            return None
        parent_nodes = self._defining_nodes(new_parent.property.path, new_parent._filename)
        parent_file = self._main_file(parent_nodes, new_parent._filename)
        nodes = self._defining_nodes(item.property.path, own_file)
        return None if parent_file in self._attribute_files(nodes, own_file) else parent_file

    def _check_persistable(self, filename, path):
        """
        Raise ValueError if ``items_dir/<filename>.yaml`` cannot hold *path*: it fails to parse,
        or an ancestor of *path* is defined there as an attribute with a value instead of an item.
        A missing file or missing ancestors are fine - they get created on write.
        """
        if not self._yaml_file_exists(filename):
            return
        node = self._open_yaml(filename).data
        for key in path.split('.')[:-1]:
            child = node.get(key)
            if child is None:
                return
            if not isinstance(child, dict):
                raise ValueError(
                    f"Item '{path}' cannot be persisted to '{filename}.yaml': '{key}' is not an item there"
                )
            node = child

    def _move_cache_file(self, item):
        """Move the cache file of the renamed *item* (named after its path) to its new name; a missing file is fine."""
        if not item._cache:
            return
        new_cache = os.path.join(self._sh._cache_dir, item.property.path)
        try:
            if os.path.isfile(item._cache):
                os.replace(item._cache, new_cache)
        except OSError as e:
            self.logger.warning(f"Item '{item.property.path}': cache file '{item._cache}' could not be moved: {e}")
            return
        item._cache = new_cache

    def _save_yaml_file(self, yf, filename):
        """Save the loaded yamlfile *yf* (``items_dir/<filename>.yaml``); inside a _yaml_batch() only mark it changed."""
        if self._yaml_batch_files is not None and self._yaml_batch_files.get(filename) is yf:
            self._yaml_batch_changed.add(filename)
        else:
            self._write_yaml_file(yf, filename)

    def _write_yaml_file(self, yf, filename):
        """Write *yf* to ``items_dir/<filename>.yaml``; a live item stored as a null node becomes an empty item first."""
        self._null_item_nodes_to_empty(yf.data, '', filename)
        yf.save()

    def _null_item_nodes_to_empty(self, node, prefix, filename):
        """
        Replace, in the mapping *node* (the item at *prefix*, '' for the file root), every key that is a live
        item but holds null by an empty mapping: the loader reads a null node as no item at all.
        """
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            path = f'{prefix}.{key}' if prefix else str(key)
            if value is None and self.return_item(path) is not None:
                self.logger.warning(f"Item '{path}' was a null node in '{filename}.yaml', saved as an empty item")
                node[key] = type(node)()
            else:
                self._null_item_nodes_to_empty(value, path, filename)

    def _remove_yaml_node(self, yf, filename, path):
        """
        Remove the node at *path* from the loaded yamlfile *yf* (``items_dir/<filename>.yaml``), then the ancestors that
        leaves empty; an ancestor that is an item defined in *filename* itself stays.
        """
        yf.setvalue(path, None)
        parent = path.rpartition('.')[0]
        while parent:
            node = yf.getnode(parent)
            if not isinstance(node, dict) or node:
                return
            owner = self.return_item(parent)
            if owner is not None and owner._filename == filename:
                return
            yf.setvalue(parent, None)
            parent = parent.rpartition('.')[0]

    def _move_item_nodes(self, old_path: str, new_path: str, filename: str, target: str | None) -> set[str]:
        """
        Move the definition of an item with its child items from *old_path* to *new_path* in all yaml files

        :param old_path: path the item had
        :param new_path: path the item has now
        :param filename: the item's own file (basename without extension), '' if it has none
        :param target: file that takes over the nodes of all files defining attributes of the item; files that
            only hold child items keep them. None keeps every node in its file.
        :return: the files whose node went to *target*
        :raises ValueError: a file fails to parse or cannot hold *new_path*
        """
        files: dict[str, shyaml.yamlfile] = {}
        nodes = self._defining_nodes(old_path, filename, files)
        relocated = [name for name in self._attribute_files(nodes, filename) if name in nodes and name != target]
        if target is None:
            relocated = []

        if target is not None and relocated:
            # another file order must not change which definition is effective
            self._drop_overridden_definitions(list(nodes.values()))
            moved = nodes[relocated[0]]
            for name in relocated[1:]:
                self._merge_yaml_nodes(moved, nodes[name])
            target_file = files[target] if target in files else self._open_yaml(target)
            self._set_or_raise(target_file, new_path, moved, target)
            if target not in nodes:
                self._save_yaml_file(target_file, target)

        # the target is written first: a failing write must not have removed the old definition already
        for name in sorted(nodes, key=lambda name: name != target):
            yf = files[name]
            if name not in relocated:
                node = nodes[name]
                existing = yf.getnode(new_path)
                if isinstance(existing, dict):
                    node = self._merge_yaml_nodes(existing, node)
                self._set_or_raise(yf, new_path, node, name)
            self._remove_yaml_node(yf, name, old_path)
            self._save_yaml_file(yf, name)
        return set(relocated)

    @staticmethod
    def _merge_yaml_nodes(base, extra):
        """Deep-merge the mapping *extra* into the mapping *base*, which wins on conflicting leaves; returns *base*."""
        for key, value in extra.items():
            if isinstance(value, dict) and isinstance(base.get(key), dict):
                Items._merge_yaml_nodes(base[key], value)
            elif key not in base:
                base[key] = value
        return base

    @staticmethod
    def _set_or_raise(yf, path, node, filename):
        """Set *node* at *path* in the loaded yamlfile *yf*, raising ValueError if the file cannot hold it; None writes nothing."""
        if node is not None and not yf.setvalue(path, node):
            raise ValueError(f"Item '{path}' cannot be persisted to '{filename}.yaml': an ancestor is not an item")

    def _defining_nodes(
        self, path: str, filename: str, files: dict[str, shyaml.yamlfile] | None = None
    ) -> dict[str, dict]:
        """
        Return the mappings that define the item at *path*, by yaml file (basename without extension).

        An item may be defined in several files. They are listed in the order in which they are loaded at
        startup, so a later one overrides the attributes of an earlier one. Files that hold the item only as
        a container of child items are included. Only files whose text has every segment of *path* as a key are parsed.

        :param path: full path of the item
        :param filename: the item's own file; other files that fail to parse are skipped, as at startup
        :param files: if given, receives the loaded yamlfile of each returned mapping, by the same key
        :raises ValueError: if the item's own file fails to parse
        """
        items_dir = self._sh._items_dir
        batch = self._yaml_batch_files or {}
        filenames = set(batch)
        if os.path.isdir(items_dir):
            filenames.update(
                name.removesuffix(shyaml.YAML_FILE)
                for name in os.listdir(items_dir)
                if name.endswith(shyaml.YAML_FILE) and not name.startswith('.')
            )

        keys = [re.compile(re.escape(segment.encode()) + rb'[\'"]?\s*:') for segment in path.split('.')]
        nodes = {}
        for name in sorted(filenames, key=lambda name: name + shyaml.YAML_FILE):
            try:
                if name != filename and name not in batch:
                    with open(os.path.join(items_dir, name + shyaml.YAML_FILE), 'rb') as fh:
                        text = fh.read()
                    if not all(key.search(text) for key in keys):
                        continue
                yf = self._open_yaml(name)
            except (OSError, ValueError) as e:
                if name == filename:
                    raise
                self.logger.warning(f"Item '{path}': '{name}.yaml' is skipped: {e}")
                continue
            node = yf.getnode(path)
            if isinstance(node, dict):
                nodes[name] = node
                if files is not None:
                    files[name] = yf
        return nodes

    @staticmethod
    def _merge_attributes(nodes: Iterable[Mapping[str, object]]) -> dict[str, object]:
        """
        Merge the attributes of the mappings defining one item, without its child items, like lib.config.merge()

        :param nodes: the mappings, in the order in which their files are loaded
        :return: independent copy of the merged attributes
        """
        nodes = list(nodes)
        children = {key for node in nodes for key, value in node.items() if isinstance(value, dict)}
        merged: dict[str, object] = {}
        for node in nodes:
            for key, value in node.items():
                if key in children:
                    continue
                merged[key] = copy.deepcopy(Items._effective_value(merged.get(key), value))
        return merged

    @staticmethod
    def _effective_value(earlier: object, value: object) -> object:
        """
        Return what *value* gives after a definition *earlier* of the same attribute in a file loaded before

        The last definition wins, but a list starting with one of the LIST_MERGE_MARKERS is joined with an earlier
        list. The result only starts with a marker if *earlier* does, which then still joins it with the list of
        a struct.
        """
        markers = lib.config.LIST_MERGE_MARKERS
        if isinstance(earlier, list) and isinstance(value, list) and value and value[0] in markers:
            joined = lib.config.join_marked_list(earlier, value)
            if earlier and earlier[0] in markers:
                return ['merge_unique*' if 'merge_unique*' in (earlier[0], value[0]) else 'merge*'] + joined
            return joined
        return value

    @staticmethod
    def _drop_overridden_definitions(nodes: list[dict]) -> None:
        """
        Leave only the effective definition of each attribute in the mappings defining one item and its child items

        Afterwards the order in which their files are loaded does not matter any more.

        :param nodes: the mappings, in the order in which their files are loaded; changed in place
        """
        for key in {key for node in nodes for key in node}:
            holders = [node for node in nodes if key in node]
            if len(holders) < 2:
                continue
            children = [node[key] for node in holders if isinstance(node[key], dict)]
            if children:
                for node in holders:
                    if node[key] is None:
                        del node[key]
                Items._drop_overridden_definitions(children)
                continue
            value = holders[0][key]
            for node in holders[1:]:
                value = Items._effective_value(value, node[key])
            for node in holders[:-1]:
                del node[key]
            holders[-1][key] = value

    @staticmethod
    def _attribute_files(nodes: Mapping[str, dict], filename: str) -> list[str]:
        """
        Return the files that define attributes of an item, in load order; the item's own file if there is none

        :param nodes: result of _defining_nodes()
        :param filename: the item's own file (basename without extension)
        """
        attributes = Items._merge_attributes(nodes.values())
        return [name for name, node in nodes.items() if any(key in attributes for key in node)] or [filename]

    @staticmethod
    def _main_file(nodes: Mapping[str, dict], filename: str) -> str:
        """
        Return the file new attributes of an item belong to: the one defining ``type``, else the last one
        defining any attribute, else the item's own file

        :param nodes: result of _defining_nodes()
        :param filename: the item's own file (basename without extension)
        """
        attribute_files = Items._attribute_files(nodes, filename)
        return next((name for name in reversed(attribute_files) if 'type' in nodes.get(name, ())), attribute_files[-1])

    def _persist_edited_config(self, path: str, filename: str, config: Mapping[str, object]) -> None:
        """
        Write the edited attributes of a persisted item to the yaml files that define it

        A changed attribute is written to the file whose definition is effective, a removed one is removed
        from every file. A changed list starting with a merge marker stays in that file only. A new attribute goes to the item's _main_file(). Child items and files without a
        change are left alone.

        :param path: full path of the item
        :param filename: the item's own file (basename without extension)
        :param config: complete new attribute configuration
        :raises ValueError: a file fails to parse or cannot hold the item
        """
        files = {}
        nodes = self._defining_nodes(path, filename, files)
        if not nodes:
            self._write_to_yaml_file(filename, path, config)
            return

        old_config = self._merge_attributes(nodes.values())
        definitions = {key: name for name, node in nodes.items() for key in node if key in old_config}
        main_file = self._main_file(nodes, filename)
        if main_file not in nodes:
            main_file = list(nodes)[-1]

        changed_files = set()
        for name, node in nodes.items():
            for key in [key for key in node if key in old_config and key not in config]:
                if node[key] is None and self.return_item(f'{path}.{key}') is not None:
                    continue
                del node[key]
                changed_files.add(name)
        for key, value in config.items():
            old_value = old_config.get(key, _MISSING)
            if old_value == value and isinstance(old_value, bool) == isinstance(value, bool):
                continue
            name = definitions.get(key, main_file)
            nodes[name][key] = value
            changed_files.add(name)
            if isinstance(value, list) and value and value[0] in lib.config.LIST_MERGE_MARKERS:
                # a marked list would be appended to the definitions it replaces
                for other in [other for other in nodes if other != name and key in nodes[other]]:
                    del nodes[other][key]
                    changed_files.add(other)

        for name in nodes:
            if name in changed_files:
                self._save_yaml_file(files[name], name)

    def _preserve_existing_children(self, filename, path, config, live_only=False):
        """
        Return a copy of *config* with any child-item entries (dict-valued
        keys) from the EXISTING persisted file at *path* merged in.

        edit_item() never touches an item's children (see its docstring) —
        persisting its new attribute config must not either. setvalue()
        replaces the whole dict at *path* wholesale, so without this, an
        edit would silently wipe out any child item's own YAML block.

        :param filename: Basename (without extension) of the target file
        :param path: Full dotted path *config* is about to be written to
        :param config: New attribute configuration dict (no children)
        :param live_only: Skip entries that are no item in the live tree
        :type filename: str
        :type path: str
        :type config: dict

        :return: config, with existing child entries merged in
        :rtype: dict
        """
        if not self._yaml_file_exists(filename):
            return config
        existing = self._open_yaml(filename).getnode(path)
        if not isinstance(existing, dict):
            return config
        merged = dict(config)
        for key, value in existing.items():
            if isinstance(value, dict) and key not in merged:
                if not live_only or self.return_item(f'{path}.{key}') is not None:
                    merged[key] = value
        return merged

    def add_item(self, path, item):
        """
        Function to to add an item to the dictionary of items.
        If the path does not exist, it is created

        :param path: Path of the item
        :param item: The item itself
        :type path: str
        :type item: object
        """

        if path not in self.__item_dict:
            self.__items.append(path)
        self.__item_dict[path] = item

    def _plugins_remove_item(self, item):
        """
        Call plugin.remove_item() of every loaded plugin for *item*; a failing plugin is logged and skipped

        :param item: the item whose plugin bindings are undone
        """
        for plugin in item.plugins.return_plugins():
            if hasattr(plugin, PLUGIN_REMOVE_ITEM):
                try:
                    plugin.remove_item(item)
                except Exception as e:
                    self.logger.warning(
                        f"Plugin '{plugin}' remove_item() failed for edit of item '{item.property.path}': {e}"
                    )

    def _resume_plugins(self, plugins, operation):
        """
        Start those of *plugins* again that an item operation has stopped; a failing plugin is logged and skipped

        :param plugins: the plugins that were running before the operation
        :param operation: description of the operation for the log
        """
        for plugin in plugins:
            if not plugin.alive:
                try:
                    plugin.run()
                except Exception as e:
                    self.logger.warning(f"Plugin '{plugin}' failed to resume after {operation}: {e}")

    def _refresh_inherited_instances(self, item, old_instance, notify_plugins):
        """
        Pass a changed effective ``instance`` of an edited item on to the descendants that inherit it

        The plugin bindings of each affected descendant are redone, because the plugins read their bare
        attributes through the item's ``instance``.

        :param item: the item that was edited
        :param old_instance: effective ``instance`` of *item* before the edit
        :param notify_plugins: False skips the plugin calls, as in edit_item()
        """
        if item.conf.get(KEY_INSTANCE) == old_instance:
            return
        for child in inheriting_descendants(item):
            if notify_plugins:
                self._plugins_remove_item(child)
            refresh_inherited_instance(child)
            if notify_plugins:
                bind_to_plugins(child)

    def _parse_edited_config(self, item: Item, config: Mapping[str, object], filename: str | None) -> dict[str, object]:
        """
        Parse and check the new config of an item without changing the item

        :param item: the item to be edited
        :param config: complete new attribute configuration, with structs expanded
        :param filename: the yaml file the edit is written to (basename without extension), None if it is not written
        :return: the instance attributes of *item* that result from *config*
        :raises ValueError: *config* is invalid or the yaml file cannot hold the item
        """
        path = item.property.path
        try:
            attributes = item._parse_config(config)
            for pattern in attributes['_trigger'] or ():
                self.match_items(pattern)
            check_crontab(attributes['_crontab'], self._sh.shtime.now())
        except Exception as e:
            raise ValueError(f"Item '{path}' cannot be edited: {e}") from e
        if filename:
            self._check_persistable(filename, path)
        return attributes

    def _apply_edit(
        self,
        item,
        attributes: Mapping[str, object],
        config: Mapping[str, object],
        notify_plugins: bool,
        filename: str | None,
    ) -> None:
        """
        Give an item new config attributes, wire it up again and write its yaml file

        :param item: the item, already detached from triggers and scheduler
        :param attributes: result of _parse_edited_config()
        :param config: the config to write to the yaml file, with struct references unexpanded
        :param notify_plugins: see edit_item()
        :param filename: the yaml file to write to (basename without extension), None to write nothing
        """
        if notify_plugins:
            # Undo old plugin bindings before re-parsing
            self._plugins_remove_item(item)

        old_instance = item.conf.get(KEY_INSTANCE)
        was_cached = bool(item._cache)
        old_eval = item._eval
        vars(item).update(attributes)
        item.property.init_dynamic_properties()

        # Re-wire based on the NEW config (eval/trigger/hysteresis_input
        # expansion, registers this item onto its new trigger targets).
        item._init_prerun()
        item._init_start_scheduler()
        item._init_run(ignore_changes=item._eval_magic is not None and item._eval != old_eval)

        if notify_plugins:
            # Rebind to plugins per the NEW config — mirrors the same loop
            # Item.__init__ runs inline for a freshly constructed item.
            bind_to_plugins(item)

        self._refresh_inherited_instances(item, old_instance, notify_plugins)

        # Preserved value may not be valid for a new type
        try:
            item._value = item.cast(item._value)
        except Exception:
            self.logger.warning(
                f'Item {item.property.path}: value {item._value!r} does not match new type '
                f'{item._type} after edit — resetting to default.'
            )
            item._value = ITEM_DEFAULTS[item._type]

        if item._cache and not was_cached:
            cache_write(item._cache, item._value)

        if filename:
            self._persist_edited_config(item.property.path, filename, config)
            item._filename = filename

    def _undo_edit(self, item: Item, previous: Mapping[str, object], notify_plugins: bool) -> None:
        """
        Restore attributes, triggers, plugin bindings and the crontab/cycle job of an item after a failed edit

        :param item: the item
        :param previous: the instance attributes before the edit
        :param notify_plugins: see edit_item()
        """
        _detach_from_other_items_triggers(item)
        _remove_scheduler_jobs(item)
        if notify_plugins:
            self._plugins_remove_item(item)

        failed_instance = item.conf.get(KEY_INSTANCE)
        vars(item).update(previous)
        item._hysteresis_upper_timer_active = False
        item._hysteresis_lower_timer_active = False
        item._hysteresis_active_timer_ends = None
        item.property.init_dynamic_properties()

        item._init_prerun()
        if notify_plugins:
            bind_to_plugins(item)
        self._refresh_inherited_instances(item, failed_instance, notify_plugins)
        item._init_start_scheduler()

    @_exclusive_item_operation
    def edit_item(self, item, config, notify_plugins=True):
        """
        Edit an existing item's attributes at runtime, in place — preserves
        Python object identity (unlike Items.remove_item()+create_item()),
        so other items' incoming trigger/hysteresis_input registrations
        onto *item*, and this item's own value/history/children, all
        survive automatically without any rewiring step. See
        ~/.claude/handoff/shng-edit-item-attributes.md for the full design
        rationale.

        *config* is the COMPLETE new attribute set, same convention as
        create_item() — omitting a key resets it to its default, there is
        no separate partial-patch/delete-sentinel scheme.

        A 'struct' attribute in *config* is expanded as in create_item(),
        and a persisted item below an item using a struct keeps what that
        struct defines for it. The yaml file gets *config* unexpanded; for an
        item that only a struct defines, it gets the attributes that differ
        from the struct. Omitting an attribute the struct defines resets it
        to the value of the struct. Child
        items are left alone: those of a struct that the edit adds or
        removes are created or dropped by the next restart.

        Other items' incoming trigger/hysteresis_input registrations onto
        *item* live on THIS item's own _items_to_trigger list, which an
        edit never resets — they survive an edit untouched, with no
        special-case code needed here.

        An item defined in several yaml files stays spread over them, see
        _persist_edited_config() for the file each attribute is written to.

        *config* is checked before anything is changed, so a refused edit
        leaves the item exactly as it was. If the edit fails later (e.g. the
        yaml file cannot be written), attributes, value, triggers, plugin
        bindings and the crontab/cycle job are restored; running timers and
        a fade have ended by then.

        plugin.remove_item()/plugin.parse_item() (the per-plugin hooks,
        not Items.remove_item()) are called for every loaded plugin
        unconditionally, exactly as before — only the STOP_ON_ITEM_CHANGE
        pause/resume bracket around them is scoped down, to plugins that
        plausibly have a stake in this specific edit (see
        _plugin_is_touched() below). Narrowing the pause bracket instead
        of the calls themselves keeps the remove_item()/parse_item()
        contract untouched, and confines the heuristic's failure mode to
        "an unpaused live plugin briefly sees the item mutate", never to
        "a plugin's binding silently never gets refreshed".

        :param item: The item to edit
        :param config: Complete new attribute configuration dict
        :param notify_plugins: If False, skip plugin.remove_item()/
                                plugin.parse_item() and the pause/resume
                                bracket entirely — pure attribute mutation,
                                no plugin cross-talk. Only safe when the
                                caller knows, from its own domain
                                knowledge, that no plugin cares about this
                                item's config (e.g. a plugin editing its
                                own private bookkeeping items). Logged at
                                NOTICE on every use, since getting this
                                wrong leaves a plugin silently stale
                                rather than erroring loudly.
        :type item: object
        :type config: dict
        :type notify_plugins: bool

        :return: The same item, mutated
        :rtype: Item
        :raises ValueError: *config* is invalid or the yaml file cannot hold it
        """
        filename, config = self._struct_overrides(item, config)
        effective_config = self._expand_edit_config(item, config)
        attributes = self._parse_edited_config(item, effective_config, filename)
        previous = {name: vars(item)[name] for name in (*attributes, '_value') if name in vars(item)}

        # Undo this item's own OUTGOING trigger/hysteresis_input wiring
        _detach_from_other_items_triggers(item)
        _remove_scheduler_jobs(item)
        _stop_fading(item)

        if not notify_plugins:
            self.logger.notice(
                f"edit_item(): notify_plugins=False for item '{item.property.path}' - plugin remove_item()/"
                f'parse_item() and the STOP_ON_ITEM_CHANGE pause/resume bracket are being skipped for this '
                f'edit; any plugin that actually cares about this config change will silently go stale until '
                f'its next update'
            )
            paused_plugins = []
        else:
            old_config = self._expand_edit_config(item, self.current_config_for_edit(item))
            type_changed = old_config.get('type') != effective_config.get('type')
            present_keys = set(old_config) | set(effective_config)
            changed_keys = {
                key for key in present_keys if old_config.get(key, _MISSING) != effective_config.get(key, _MISSING)
            }

            def _plugin_is_touched(plugin_name):
                """
                True if *plugin_name* plausibly has a stake in this edit -
                used only to scope the pause/resume bracket, never to skip
                plugin.remove_item()/plugin.parse_item() themselves (those
                still run for every plugin, unconditionally). Deliberately
                conservative: with no positive evidence a plugin is
                unaffected, it's treated as touched.
                """
                owned_keys = {k for k, v in self.plugin_attributes.items() if v['plugin'] == plugin_name}
                owned_prefixes = tuple(
                    k for k, v in self.plugin_attribute_prefixes.items() if v['plugin'] == plugin_name
                )
                if not owned_keys and not owned_prefixes:
                    # plugin never declared item_attributes/item_attribute_prefixes at
                    # all - no signal either way, don't assume it's unaffected
                    return True

                def _owns(key):
                    return key in owned_keys or key.startswith(owned_prefixes)

                if not any(_owns(key) for key in present_keys):
                    # has declared attributes, but none of them are on this item,
                    # old or new - real evidence this plugin has nothing at stake
                    return False

                if type_changed:
                    # has a stake in this item AND the type is changing - no plugin
                    # is written to expect that, force it into the pause bracket
                    # regardless of which specific key changed
                    return True

                return any(_owns(key) for key in changed_keys)

            paused_plugins = [
                p
                for p in item.plugins.return_plugins()
                if getattr(p, 'STOP_ON_ITEM_CHANGE', False) and p.alive and _plugin_is_touched(p.get_shortname())
            ]
            for plugin in paused_plugins:
                try:
                    plugin.stop()
                except Exception as e:
                    self.logger.warning(
                        f"Plugin '{plugin}' failed to stop for edit of item '{item.property.path}': {e}"
                    )

        try:
            try:
                self._apply_edit(item, attributes, config, notify_plugins, filename)
            except Exception:
                self._undo_edit(item, previous, notify_plugins)
                raise
        finally:
            self._resume_plugins(paused_plugins, f"edit of item '{item.property.path}'")

        affected = [item, *inheriting_descendants(item)]
        report_unknown_sections(affected)
        report_unread_attributes(affected)
        return item

    @_exclusive_item_operation
    def remove_item(self, item, persist=True, recursive=False):
        """
        Function to remove an item from the dictionary of items
        and delete the item object.

        An item with sub-items is left untouched (raises ValueError) unless
        *recursive* is set — sub-items are not necessarily defined in the
        same yaml file as their parent (each item tracks its own
        ``_filename`` independently), so this can't be handled as a side
        effect of removing the parent's own yaml node; every descendant is
        removed individually, deepest first, from every file defining it.

        A plugin that stops itself because it used a removed item is started
        again, once for the whole operation.

        Items with a magic eval (``sum``, ``and``, ...) that was triggered by a removed item are evaluated again.

        :param item: The item to delete
        :param persist: If True (default), also remove the item's entry
                         from the yaml files defining it, if any.
                         Works for any item with a known source file, not
                         only ones created via create_item(persist=True) —
                         deliberately generic. No-op if the item has no
                         known source file. Applies to every removed
                         descendant too.
        :param recursive: If True, also remove every sub-item first
                           (deepest first). If False (default) and *item*
                           has sub-items, raises ValueError instead of
                           removing anything.
        :type item: object
        :type persist: bool
        :type recursive: bool
        """

        if item.property.path not in self.__item_dict:
            return

        children = list(item.return_children())
        if children and not recursive:
            raise ValueError(
                f"Item '{item.property.path}' has {len(children)} sub-item(s) — set recursive to delete them too"
            )

        magic_evals = {
            id(triggered): triggered
            for removed in _flatten_with_children(item)
            for triggered in removed._items_to_trigger
            if triggered._eval_magic is not None
        }
        running_plugins = [p for p in item.plugins.return_plugins() if getattr(p, 'alive', False)]
        path = item.property.path
        from_files = persist and any(descendant._filename for descendant in _flatten_with_children(item))
        filenames = list(self._defining_nodes(path, '')) if from_files else []
        try:
            with self._yaml_batch():
                self._remove_item_tree(item, persist, filenames)
        finally:
            self._resume_plugins(running_plugins, f"removal of item '{path}'")

        for triggered in magic_evals.values():
            if self.return_item(triggered.property.path) is triggered:
                triggered._init_run(ignore_changes=True)

    def _remove_item_tree(self, item: Item, persist: bool, filenames: list[str]) -> None:
        """
        Remove *item* and all its sub-items, deepest first; plugins using them are left stopped

        :param item: the item to remove
        :param persist: also remove the entries from the yaml files, see remove_item()
        :param filenames: the yaml files (basename without extension) that may define any of the items
        """
        for child in list(item.return_children()):
            self._remove_item_tree(child, persist, filenames)

        path = item.property.path
        source_filename = item._filename

        # remove item from Items data
        try:
            del self.__item_dict[path]
            self.__items.remove(path)
        except Exception as e:
            self.logger.warning(f'Error occured while trying to remove item {path}: {e}')

        # remove item bindings in plugins
        if item.remove():
            # delete item
            del item
        else:
            self.logger.warning(f'Item {path} could not be removed due to incompatible plugins.')

        if persist and source_filename:
            self._remove_from_yaml_file(source_filename, path)
            for filename in filenames:
                if filename != source_filename:
                    self._remove_attributes_from_yaml_file(filename, path)

    @_exclusive_item_operation
    def rename_item(self, item, new_path, filename=None):
        """
        Rename an item in place, optionally moving it to a new parent (see
        ~/.claude/handoff/shng-rename-item-design.md). Mutates the item's
        own path (and, for a move, its parent) and re-keys it in
        __item_dict; unlike edit_item(), the item's attribute config is
        untouched, only its identity (path/parent).

        The rename_item() plugin hook runs for every plugin that defines
        one, unconditionally. Only the STOP_ON_ITEM_CHANGE pause/resume
        bracket around it is scoped down, to plugins that plausibly have a
        stake in this specific rename (see _plugin_is_touched() below) -
        same scoping philosophy as edit_item(), adapted for the fact that
        a rename has no old/new attribute config to diff.

        If the item is persisted, its YAML nodes with attributes move to:
        *filename* if given explicitly; otherwise the new parent's file, if
        the new parent is a real (non-top-level) Item with one that does
        not define the item already; otherwise they stay in their files.
        Files that only hold child items of the item always keep them. A
        non-persisted item is never persisted as a side effect of a move.

        :param item: The item to rename/move
        :param new_path: The item's new full path — same parent segment
                          for a plain rename, a different one to move it
        :param filename: Explicit target yaml file (basename, no
                          extension) to override the default above
        :type new_path: str
        :type filename: str

        :return: The same item, mutated
        :rtype: Item
        """
        if filename is not None:
            filename = shyaml.strip_yaml_extension(filename)
        old_path = item.property.path
        if new_path == old_path:
            return item, {'rewritten_references': [], 'failed_references': []}

        new_parent_path, _, _ = new_path.rpartition('.')
        if new_parent_path:
            new_parent_obj = self.return_item(new_parent_path)
            if new_parent_obj is None:
                raise ValueError(
                    f"Item '{old_path}' cannot be renamed to '{new_path}': parent '{new_parent_path}' not found"
                )
            new_is_top_level = False
        else:
            new_parent_obj = self
            new_is_top_level = True

        if new_path.startswith(old_path + '.'):
            raise ValueError(
                f"Item '{old_path}' cannot be renamed to '{new_path}': item cannot become a child of itself"
            )

        leaf_attr = new_path.rsplit('.', 1)[-1]
        objects_to_check = [new_parent_obj, self._sh] if new_is_top_level else [new_parent_obj]
        if check_item_name_collision(self._sh, objects_to_check, leaf_attr, new_path):
            raise ValueError(f"Item '{old_path}' cannot be renamed to '{new_path}': name collision")

        # descendants may be persisted without the item itself
        source_files = {d._filename for d in _flatten_with_children(item) if d._filename}
        target_filename = None
        if source_files:
            for source_file in sorted(source_files):
                self._check_persistable(source_file, old_path)
            if item._filename:
                target_filename = self._rename_target_filename(item, new_parent_obj, filename)
            new_files = set(self._defining_nodes(old_path, item._filename or ''))
            if target_filename is not None:
                new_files.add(target_filename)
            for new_file in sorted(new_files):
                self._check_persistable(new_file, new_path)

        old_is_top_level = item._is_top_of_item_tree()
        old_parent_obj = self if old_is_top_level else item.return_parent()
        old_leaf_attr = old_path.rsplit('.', 1)[-1]
        if new_parent_obj is not old_parent_obj:
            old_parent_obj._remove_child(item)
            item._reassign_parent(new_parent_obj)
            new_parent_obj._append_child(item)

        if getattr(old_parent_obj, old_leaf_attr, None) is item:
            delattr(old_parent_obj, old_leaf_attr)
        if old_is_top_level and getattr(self._sh, old_leaf_attr, None) is item:
            delattr(self._sh, old_leaf_attr)
        setattr(new_parent_obj, leaf_attr, item)
        if new_is_top_level:
            setattr(self._sh, leaf_attr, item)

        subtree = list(_flatten_with_children(item))
        rename_hook_plugins = [p for p in item.plugins.return_plugins() if hasattr(p, PLUGIN_RENAME_ITEM)]

        def _plugin_is_touched(plugin_name):
            """
            True if *plugin_name* plausibly has a stake in this rename -
            used only to scope the pause/resume bracket, never to skip the
            rename_item() hook itself (that still runs for every plugin
            with one, unconditionally). Mirrors edit_item()'s own
            _plugin_is_touched(), adapted for the fact that a rename never
            changes an attribute value - only path/parent - so there is no
            old/new config to diff; the signal instead is whether the
            plugin owns any attribute actually present, unchanged,
            somewhere in the subtree being renamed. Deliberately
            conservative: with no positive evidence a plugin is
            unaffected, it's treated as touched.
            """
            owned_keys = {k for k, v in self.plugin_attributes.items() if v['plugin'] == plugin_name}
            owned_prefixes = tuple(k for k, v in self.plugin_attribute_prefixes.items() if v['plugin'] == plugin_name)
            if not owned_keys and not owned_prefixes:
                # plugin never declared item_attributes/item_attribute_prefixes at
                # all - no signal either way, don't assume it's unaffected
                return True

            def _owns(key):
                return key in owned_keys or key.startswith(owned_prefixes)

            return any(_owns(key) for descendant in subtree for key in descendant.conf)

        # Pause each affected plugin only once for the whole rename
        paused_plugins = [
            p
            for p in rename_hook_plugins
            if getattr(p, 'STOP_ON_ITEM_CHANGE', False) and p.alive and _plugin_is_touched(p.get_shortname())
        ]
        for plugin in paused_plugins:
            try:
                plugin.stop()
            except Exception as e:
                self.logger.warning(f"Plugin '{plugin}' failed to stop for rename of item '{old_path}': {e}")

        try:
            for descendant in subtree:
                descendant_old_path = descendant.property.path
                descendant_new_path = new_path + descendant_old_path[len(old_path) :]

                _remove_scheduler_jobs(descendant)

                descendant._path = descendant_new_path
                del self.__item_dict[descendant_old_path]
                self.__items.remove(descendant_old_path)
                self.add_item(descendant_new_path, descendant)

                descendant._init_start_scheduler()
                self._move_cache_file(descendant)

                for plugin in rename_hook_plugins:
                    try:
                        plugin.rename_item(descendant, descendant_old_path, descendant_new_path)
                    except Exception as e:
                        self.logger.warning(
                            f"Plugin '{plugin}' rename_item() failed for item '{descendant_new_path}': {e}"
                        )
        finally:
            self._resume_plugins(paused_plugins, f"rename of item '{old_path}'")

        if source_files:
            relocated = self._move_item_nodes(old_path, new_path, item._filename or '', target_filename)
            if target_filename is not None:
                relocated.add(item._filename)
                for descendant in _flatten_with_children(item):
                    if descendant._filename in relocated:
                        descendant._filename = target_filename

        report = self._rewrite_references(old_path, new_path)

        return item, report

    @_exclusive_item_operation
    def copy_item(self, item, new_path, filename=None, create_missing_parents=False, include_children=True):
        """
        Copy an item to *new_path* as an independent clone — fresh
        plugin bindings and value history, no shared identity with the
        source (unlike rename_item(), which preserves identity and only
        relocates it). Copies the item's entire subtree by default; set
        *include_children* to False to copy only the item itself.

        Only persisted items can be copied: there is no existing helper
        that reconstructs a full nested (with-children) config dict from
        a live, non-persisted item tree — current_config_for_edit()
        strips child (dict-valued) keys on purpose, since edit_item()
        never touches children. A non-persisted source raises ValueError.

        The copy is written to *filename* if given, otherwise to the
        SOURCE item's own file (the one defining its ``type``, if it is
        defined in several) — deliberately not the new parent's file
        the way rename_item() defaults when moving, since a copy is
        meant to be "the same config, elsewhere," not adopt its new
        neighbourhood's file.

        Self-references inside the copied subtree (eval/on_change/
        on_update/trigger/hysteresis_input/cycle/autotimer/
        hysteresis_upper_threshold/hysteresis_lower_threshold) are
        handled differently depending on whether their target is
        actually part of what's being copied:

        * An absolute (``sh.<path>``/bare-path) reference whose target
          IS part of the copy (old_path itself, or one of its
          descendants when include_children brought it along) is
          rewritten from old_path to new_path, via the same
          boundary-aware prefix replace rename_item() uses for external
          references.
        * An absolute reference whose target is NOT part of the copy (a
          descendant include_children=False left behind, or something
          entirely outside old_path's subtree) is left pointing at the
          original — reported back in ``left_pointing_at_original``
          rather than silently rewritten to a path that won't exist, or
          silently dropped.
        * A relative reference (leading-dot syntax, resolved fresh
          against the item's own position at every load) is NEVER
          rewritten — its target is inherently tied to tree position,
          so "leaving it alone" IS the text staying byte-for-byte the
          same. It's classified instead: silently fine if it still
          resolves inside the copied tree; always reported in
          ``relative_references_flagged`` if its original target was a
          descendant that wasn't copied along (guaranteed broken); and,
          if its target was outside old_path's subtree entirely,
          reported only if re-resolving the same text from the new
          position lands on a different target than before (can't tell
          whether that drift is a bug or intentional, so it's surfaced
          rather than guessed at).

        :param item: The item to copy
        :param new_path: Full path for the copy
        :param filename: Explicit target yaml file (basename, no
                          extension) to override the default (source
                          item's own file)
        :param create_missing_parents: If True, auto-create any missing
                          ancestor of *new_path* instead of raising
                          ValueError — see create_item().
        :param include_children: If False, copy only the item's own
                          attributes — none of its child items.
        :type new_path: str
        :type filename: str
        :type create_missing_parents: bool
        :type include_children: bool

        :return: (copy, report) — copy is the newly created copy, or
                 None if its own name collided with an existing
                 attribute and was dropped (see create_item()); report
                 is {"left_pointing_at_original": [...],
                 "relative_references_flagged": [...]}, each entry a
                 dict with item/attribute/reference (plus a reason and
                 the resolved old/new targets for relative entries) —
                 see _rewrite_subtree_self_references().
        :rtype: tuple(Item or None, dict)
        """
        if filename is not None:
            filename = shyaml.strip_yaml_extension(filename)
        old_path = item.property.path
        if new_path == old_path:
            raise ValueError(f"Item '{old_path}' cannot be copied to itself")

        if not item._filename:
            raise ValueError(f"Item '{old_path}' cannot be copied: only persisted items can be copied")

        nodes = self._defining_nodes(old_path, item._filename)
        if not nodes:
            raise ValueError(f"Item '{old_path}' cannot be copied: no config found at its current path")

        source_filename = self._main_file(nodes, item._filename)
        definitions = copy.deepcopy(list(nodes.values()))
        self._drop_overridden_definitions(definitions)
        config = definitions[0]
        for definition in definitions[1:]:
            self._merge_yaml_nodes(config, definition)
        if not include_children:
            config = {key: value for key, value in config.items() if not isinstance(value, dict)}

        copied_paths = self._collect_copied_paths(config, old_path)
        report = {'left_pointing_at_original': [], 'relative_references_flagged': []}
        config = self._rewrite_subtree_self_references(
            config, old_path, new_path, copied_paths, old_path, new_path, report
        )

        copied_item = self.create_item(
            new_path,
            config,
            persist=True,
            filename=filename or source_filename,
            create_missing_parents=create_missing_parents,
        )
        return copied_item, report

    @staticmethod
    def _collect_copied_paths(config, base_path):
        """
        Return the set of absolute item paths that will exist once
        *config* (already include_children-filtered, as returned by
        copy_item()) is persisted under *base_path* — base_path itself,
        plus one entry per nested (dict-valued) child, recursively.
        Used to tell whether a self-reference's target is actually part
        of the copy.

        :param config: Item subtree config (as returned by copy_item())
        :param base_path: The path *config* itself is rooted at
        :type config: dict
        :type base_path: str

        :return: set of absolute paths included in the copy
        :rtype: set
        """
        paths = {base_path}
        for key, value in config.items():
            if isinstance(value, dict):
                paths |= Items._collect_copied_paths(value, base_path + '.' + key)
        return paths

    def _resolve_self_reference_target(self, old_path, suffix):
        """
        Resolve what a matched ``sh.<old_path><suffix>`` self-reference
        actually refers to — the longest prefix of old_path+suffix that
        is a real item, since *suffix* may continue past a real child
        item into a property accessor or plugin method call (e.g.
        ``.last_change``, ``.db(...)``) that isn't a separate item at
        all. Items nest contiguously (a child's own existence implies
        every ancestor segment is a real item too), so stopping at the
        first non-item segment is sufficient — no need to check every
        possible truncation the way _resolve_references() does for
        unanchored eval text.

        :param old_path: The item path the match was anchored on
        :param suffix: Whatever followed old_path in the match (e.g.
                       '', '.child', '.child.last_change')
        :type old_path: str
        :type suffix: str

        :return: old_path, or the longest real-item extension of it
        :rtype: str
        """
        if not suffix:
            return old_path
        resolved = old_path
        candidate = old_path
        for segment in suffix.lstrip('.').split('.'):
            candidate = candidate + '.' + segment
            if self.return_item(candidate) is None:
                break
            resolved = candidate
        return resolved

    def _classify_relative_reference(
        self, rel, subtree_old_path, copied_paths, current_old_path, current_new_path, attr_name, report
    ):
        """
        Classify (never rewrite) a single relative reference found
        inside a copied item's attribute — see copy_item()'s docstring
        for the three-way rule. Appends to
        report['relative_references_flagged'] when the reference may no
        longer be correct; does nothing when it's still fine as-is.

        :param rel: The relative-path text itself (e.g. '..item' — for
                    a bare trigger/hysteresis_input value, or whatever
                    followed 'sh.' for an embedded eval-style reference)
        :param subtree_old_path: Root path of the subtree being copied
        :param copied_paths: Absolute paths included in the copy
        :param current_old_path: Old absolute path of the item that
                    owns this reference (may be a descendant of
                    subtree_old_path, not subtree_old_path itself)
        :param current_new_path: New absolute path of that same item
        :param attr_name: Attribute the reference came from
        :param report: Report dict, mutated in place
        :type rel: str
        :type subtree_old_path: str
        :type copied_paths: set
        :type current_old_path: str
        :type current_new_path: str
        :type attr_name: str
        :type report: dict
        """
        old_resolved = get_absolutepath(types.SimpleNamespace(_path=current_old_path), rel, attr_name)
        if old_resolved in copied_paths:
            return
        if old_resolved == subtree_old_path or old_resolved.startswith(subtree_old_path + '.'):
            report['relative_references_flagged'].append(
                {
                    'item': current_new_path,
                    'attribute': attr_name,
                    'reference': rel,
                    'resolved_original_target': old_resolved,
                    'reason': 'not_copied',
                }
            )
            return
        new_resolved = get_absolutepath(types.SimpleNamespace(_path=current_new_path), rel, attr_name)
        if new_resolved != old_resolved:
            report['relative_references_flagged'].append(
                {
                    'item': current_new_path,
                    'attribute': attr_name,
                    'reference': rel,
                    'resolved_original_target': old_resolved,
                    'resolved_new_target': new_resolved,
                    'reason': 'target_may_differ',
                }
            )

    def _flag_relative_sh_references(
        self, text, subtree_old_path, copied_paths, current_old_path, current_new_path, attr_name, report
    ):
        """
        Scan sh.-style *text* (eval/on_change/on_update/cycle/
        autotimer/hysteresis_upper_threshold/hysteresis_lower_threshold)
        for embedded relative references and classify each one via
        _classify_relative_reference() — never modifies *text*.

        A relative reference embedded this way is marked by a literal
        ``sh..`` — the mandatory ``sh.`` prefix supplies the first dot,
        so it always has one more dot than the equivalent bare
        trigger/hysteresis_input relative path (``sh...item()`` is the
        embedded form of the bare ``..item``). This reuses the exact
        same begintag/endtag scan
        lib.item._internal._pathresolution.get_stringwithabsolutepathes()
        uses to find and extract these, rather than re-deriving the dot
        count independently and risking an off-by-one.

        :param text: The attribute text to scan (unchanged on return)
        :type text: str
        """
        begintag, endtag = 'sh.', '('
        rest = text
        while rest.find(begintag + '.') != -1:
            rest = rest[rest.find(begintag + '.') + len(begintag) :]
            if endtag == '' or rest.find(endtag) == -1:
                rel = rest
                rest = ''
            else:
                rel = rest[: rest.find(endtag)]
                rest = rest[rest.find(endtag) :]
            self._classify_relative_reference(
                rel, subtree_old_path, copied_paths, current_old_path, current_new_path, attr_name, report
            )

    def _rewrite_or_flag_sh_reference(
        self,
        text,
        subtree_old_path,
        subtree_new_path,
        copied_paths,
        current_old_path,
        current_new_path,
        attr_name,
        report,
    ):
        """
        Rewrite or flag every self-reference inside sh.-style *text*
        (eval/on_change/on_update/cycle/autotimer/
        hysteresis_upper_threshold/hysteresis_lower_threshold) — see
        copy_item()'s docstring for the rule. Absolute references whose
        target is part of the copy are rewritten from subtree_old_path
        to subtree_new_path; ones that aren't are left untouched and
        recorded into report['left_pointing_at_original']. Relative
        references are classified only (never rewritten) via
        _flag_relative_sh_references().

        :param text: The attribute text to rewrite/scan
        :type text: str

        :return: text, with in-scope absolute references rewritten
        :rtype: str
        """
        self._flag_relative_sh_references(
            text, subtree_old_path, copied_paths, current_old_path, current_new_path, attr_name, report
        )

        pattern = re.compile(r'\bsh\.' + re.escape(subtree_old_path) + r'((?:\.[A-Za-z0-9_]+)*)(?![A-Za-z0-9_])')

        def _replace(m):
            suffix = m.group(1)
            resolved = self._resolve_self_reference_target(subtree_old_path, suffix)
            if resolved in copied_paths:
                return 'sh.' + subtree_new_path + suffix
            report['left_pointing_at_original'].append(
                {'item': current_new_path, 'attribute': attr_name, 'reference': resolved}
            )
            return m.group(0)

        return pattern.sub(_replace, text)

    def _rewrite_or_flag_bare_reference(
        self,
        value,
        subtree_old_path,
        subtree_new_path,
        copied_paths,
        current_old_path,
        current_new_path,
        attr_name,
        report,
    ):
        """
        Rewrite or flag a single bare-path self-reference (trigger/
        hysteresis_input) — see copy_item()'s docstring for the rule.
        Unlike sh.-style text, these attributes store a bare item path
        directly (no embedded ``sh.`` prefix, no property/method
        suffix), so a relative value is recognized simply by a leading
        ``.`` and resolved directly, with no prefix-stripping needed.

        :param value: The bare path value to rewrite/classify
        :type value: str

        :return: value, rewritten if it referenced subtree_old_path and
                 the target is part of the copy; unchanged otherwise
        :rtype: str
        """
        if value.startswith('.'):
            self._classify_relative_reference(
                value, subtree_old_path, copied_paths, current_old_path, current_new_path, attr_name, report
            )
            return value

        if value == subtree_old_path or value.startswith(subtree_old_path + '.'):
            if value in copied_paths:
                return subtree_new_path + value[len(subtree_old_path) :]
            report['left_pointing_at_original'].append(
                {'item': current_new_path, 'attribute': attr_name, 'reference': value}
            )
        return value

    _SH_STYLE_ATTRIBUTES = ('eval', 'cycle', 'autotimer', 'hysteresis_upper_threshold', 'hysteresis_lower_threshold')
    _SH_STYLE_LIST_ATTRIBUTES = ('on_change', 'on_update')
    _BARE_PATH_LIST_ATTRIBUTES = ('trigger',)
    _BARE_PATH_ATTRIBUTES = ('hysteresis_input',)

    def _rewrite_subtree_self_references(
        self, config, subtree_old_path, subtree_new_path, copied_paths, current_old_path, current_new_path, report
    ):
        """
        Recursively rewrite or flag self-references inside *config* (a
        nested item subtree config, as returned by
        shyaml.yamlfile.getnode()) — used by copy_item(), see its
        docstring for the full rule. Descends into every dict-valued
        key (a nested child item block), not just the top level,
        tracking each descendant's own old/new path as it goes (needed
        to correctly resolve a descendant's own relative references,
        which are anchored on ITS position, not the subtree root's).

        :param config: Nested item config dict (mutated in place and
                        returned)
        :param subtree_old_path: Root path of the subtree being copied
        :param subtree_new_path: Root path the subtree is copied to
        :param copied_paths: Absolute paths included in the copy (see
                        _collect_copied_paths())
        :param current_old_path: Old absolute path of *config* itself
        :param current_new_path: New absolute path of *config* itself
        :param report: Report dict, mutated in place — see
                        copy_item()'s docstring
        :type config: dict
        :type subtree_old_path: str
        :type subtree_new_path: str
        :type copied_paths: set
        :type current_old_path: str
        :type current_new_path: str
        :type report: dict

        :return: config, with matching absolute references rewritten
        :rtype: dict
        """

        def _rewrite_sh(text, attr_name):
            return self._rewrite_or_flag_sh_reference(
                text,
                subtree_old_path,
                subtree_new_path,
                copied_paths,
                current_old_path,
                current_new_path,
                attr_name,
                report,
            )

        def _rewrite_bare(value, attr_name):
            return self._rewrite_or_flag_bare_reference(
                value,
                subtree_old_path,
                subtree_new_path,
                copied_paths,
                current_old_path,
                current_new_path,
                attr_name,
                report,
            )

        for attr_name in self._SH_STYLE_ATTRIBUTES:
            if isinstance(config.get(attr_name), str):
                config[attr_name] = _rewrite_sh(config[attr_name], attr_name)
        for attr_name in self._SH_STYLE_LIST_ATTRIBUTES:
            if isinstance(config.get(attr_name), list):
                config[attr_name] = [
                    _rewrite_sh(entry, attr_name) if isinstance(entry, str) else entry for entry in config[attr_name]
                ]
        for attr_name in self._BARE_PATH_LIST_ATTRIBUTES:
            if isinstance(config.get(attr_name), list):
                config[attr_name] = [
                    _rewrite_bare(entry, attr_name) if isinstance(entry, str) else entry for entry in config[attr_name]
                ]
        for attr_name in self._BARE_PATH_ATTRIBUTES:
            if isinstance(config.get(attr_name), str):
                config[attr_name] = _rewrite_bare(config[attr_name], attr_name)

        for key, value in config.items():
            if isinstance(value, dict):
                self._rewrite_subtree_self_references(
                    value,
                    subtree_old_path,
                    subtree_new_path,
                    copied_paths,
                    current_old_path + '.' + key,
                    current_new_path + '.' + key,
                    report,
                )

        return config

    def _rewrite_references(self, old_path, new_path):
        """
        Repoint every other item's textual reference to *old_path* (or one
        of its descendants) at *new_path*, via the boundary-aware prefix
        replace in _rewrite_sh_path_reference()/_rewrite_bare_path_reference().

        Unlike remove_references(), every match is rewritten — ambiguous
        or not, that classification doesn't apply here, since nothing is
        being removed, only repointed (see
        ~/.claude/handoff/shng-rename-item-design.md).

        Best-effort per referencing item: a failure on one item doesn't
        abort the others, consistent with edit_item()'s/remove_references()'s
        existing best-effort conventions.

        :param old_path: The path being renamed away from
        :param new_path: The path being renamed to
        :type old_path: str
        :type new_path: str

        :return: {"rewritten_references": [item_path, ...],
                  "failed_references": [(item_path, error), ...]}
        :rtype: dict
        """
        matched_attrs = {}
        for ref_item, attr_name, _value, _unambiguous in self.find_references(old_path):
            matched_attrs.setdefault(ref_item, set()).add(attr_name)

        rewritten = []
        failed = []
        with self._yaml_batch():
            for ref_item, attrs in matched_attrs.items():
                try:
                    config = self.current_config_for_edit(ref_item)
                    for attr_name in attrs:
                        if attr_name == 'trigger':
                            for key in (KEY_EVAL_TRIGGER, KEY_TRIGGER):
                                if key in config:
                                    config[key] = self._map_config_entries(
                                        config[key],
                                        lambda entry: self._rewrite_bare_path_reference(entry, old_path, new_path),
                                    )
                        elif attr_name == 'hysteresis_input':
                            if 'hysteresis_input' in config:
                                config['hysteresis_input'] = self._rewrite_bare_path_reference(
                                    config['hysteresis_input'], old_path, new_path
                                )
                        elif attr_name in (
                            'eval',
                            'cycle',
                            'autotimer',
                            'hysteresis_upper_threshold',
                            'hysteresis_lower_threshold',
                        ):
                            if attr_name in config:
                                config[attr_name] = self._rewrite_sh_path_reference(
                                    config[attr_name], old_path, new_path
                                )
                        elif attr_name in ('on_change', 'on_update'):
                            if attr_name in config:
                                config[attr_name] = self._map_config_entries(
                                    config[attr_name],
                                    lambda entry: self._rewrite_on_xx_entry(entry, old_path, new_path),
                                )
                    self.edit_item(ref_item, config)
                    rewritten.append(ref_item.property.path)
                except Exception as e:
                    failed.append((ref_item.property.path, str(e)))

        return {'rewritten_references': rewritten, 'failed_references': failed}

    def _remove_from_yaml_file(self, filename, path):
        """
        Remove the entry at dotted *path* from ``items_dir/<filename>.yaml``,
        if that file exists. Cleans up now-empty parent branches. Preserves
        comments/formatting of everything else in the file (round-trip
        load/save).

        :param filename: Basename (without extension) of the file to edit
        :param path: Full dotted path of the entry to remove
        """
        if not self._yaml_file_exists(filename):
            return
        yf = self._open_yaml(filename)
        self._remove_yaml_node(yf, filename, path)
        self._save_yaml_file(yf, filename)

    def _remove_attributes_from_yaml_file(self, filename: str, path: str) -> None:
        """
        Remove the attributes of the removed item at *path* from ``items_dir/<filename>.yaml``, and its node
        unless that still holds child items, i.e. items that are not loaded yet

        :param filename: basename (without extension) of the file to edit
        :param path: full path of the removed item
        """
        yf = self._open_yaml(filename)
        node = yf.getnode(path)
        if not isinstance(node, dict):
            return
        for key in [key for key, value in node.items() if not isinstance(value, dict)]:
            del node[key]
        if not node:
            self._remove_yaml_node(yf, filename, path)
        self._save_yaml_file(yf, filename)

    @staticmethod
    def _rewrite_sh_path_reference(text, old_path, new_path):
        """
        Replace every ``sh.<old_path>`` occurrence in *text* with
        ``sh.<new_path>``, leaving any suffix untouched (a property
        accessor, a legacy accessor like ``last_change``, ``()``, a real
        child item segment, or a plugin-attached method like
        ``.db(...)``) — used by rename_item() to repoint other items'
        eval/on_change/on_update text at a renamed item's new path.

        Unlike find_references()'s detection regex, no live-tree
        resolution is needed here: every reference to *old_path* or one
        of its descendants is, by construction, a literal
        ``old_path``-prefixed string, since a descendant's own path is
        always ``old_path + '.' + something`` — replacing just the
        ``old_path`` prefix is correct regardless of what follows. A
        negative lookahead guards against a longer, unrelated identifier
        that merely starts with the same characters (e.g. renaming
        ``item`` must not also rewrite ``itemized``).

        :param text: eval/on_change/on_update text to rewrite
        :param old_path: The path being renamed away from
        :param new_path: The path being renamed to
        :type text: str
        :type old_path: str
        :type new_path: str

        :return: text with every matching reference repointed
        :rtype: str
        """
        pattern = re.compile(r'\bsh\.' + re.escape(old_path) + r'(?![A-Za-z0-9_])')
        return pattern.sub('sh.' + new_path, text)

    @staticmethod
    def _rewrite_bare_path_reference(value, old_path, new_path):
        """
        Replace a ``trigger``/``hysteresis_input``-style bare item path
        with its renamed equivalent, if *value* is *old_path* itself or a
        descendant of it (``old_path + '.' + something``) — same prefix
        rule as _rewrite_sh_path_reference(), without the ``sh.`` prefix
        (these attributes store a bare path directly, never ``sh.``-text).

        :param value: The bare path value to check/rewrite
        :param old_path: The path being renamed away from
        :param new_path: The path being renamed to
        :type value: str
        :type old_path: str
        :type new_path: str

        :return: value, rewritten if it referenced old_path; unchanged otherwise
        :rtype: str
        """
        if value == old_path:
            return new_path
        if value.startswith(old_path + '.'):
            return new_path + value[len(old_path) :]
        return value

    @staticmethod
    def _map_config_entries(value, rewrite):
        """
        Apply *rewrite* to a config attribute that is either a single string
        or a list of strings, returning the same shape (a string stays a
        string, a list stays a list).

        :param value: The attribute value from an item's config
        :param rewrite: Function mapping one entry to its replacement
        :type value: str | list
        :type rewrite: callable

        :return: value with *rewrite* applied to every entry
        :rtype: str | list
        """
        if isinstance(value, str):
            return rewrite(value)
        return [rewrite(entry) for entry in value]

    @staticmethod
    def _rewrite_on_xx_entry(entry, old_path, new_path):
        """
        Repoint one ``on_change``/``on_update`` entry (``[dest =] expr``) at
        a renamed item: the optional destination is a bare item path
        (``sh.`` prefix allowed), the expression holds ``sh.<path>``
        references. Whitespace around the ``=`` is kept.

        :param entry: The config text of one on_change/on_update entry
        :param old_path: The path being renamed away from
        :param new_path: The path being renamed to
        :type entry: str
        :type old_path: str
        :type new_path: str

        :return: entry with destination and expression repointed
        :rtype: str
        """
        dest, _ = split_destitem_from_value(entry)
        if not dest:
            return Items._rewrite_sh_path_reference(entry, old_path, new_path)

        head, separator, tail = entry.partition('=')
        dest = head.strip()
        sh_prefix = 'sh.' if dest.startswith('sh.') else ''
        new_dest = sh_prefix + Items._rewrite_bare_path_reference(dest[len(sh_prefix) :], old_path, new_path)
        return head.replace(dest, new_dest, 1) + separator + Items._rewrite_sh_path_reference(tail, old_path, new_path)

    def find_references(self, path):
        """
        Best-effort search for textual references to item *path* inside
        other items' ``eval``, ``on_change``, ``on_update``, ``trigger``
        and ``hysteresis_input`` attributes.

        This is a review aid, not a safety mechanism: a reference embedded
        in free-form ``eval`` text cannot be tracked structurally (unlike
        ``trigger``/``hysteresis_input``, which already are, via
        ``_items_to_trigger``/``_hysteresis_items_to_trigger`` — those are
        included here too, for a complete picture in one place). There is
        no guarantee of completeness (e.g. a computed/concatenated
        reference won't be found) and no guarantee against false positives
        beyond a word-boundary match. Intended to be called interactively
        before deleting an item, so a human can review the result — it is
        deliberately not wired into remove_item() itself.

        :param path: Path of the item to search for
        :type path: str

        :return: List of (item, attribute_name, attribute_value, unambiguous)
                 tuples, one per match. ``unambiguous`` is True if *path* is
                 the only item the matched text depends on (see
                 _is_unambiguous_reference()) — a hint for which matches
                 might be safe to auto-clean later, not a guarantee.
        :rtype: list
        """
        target = self.return_item(path)
        return [
            (other, *reference)
            for other in self.return_items()
            if other is not target
            for reference in self._references_of(other, path)
        ]

    def _references_of(self, item: Item, path: str) -> list[tuple[str, str, bool]]:
        """
        Return the textual references of *item* to the item *path*, see find_references()

        :param item: the item to search
        :param path: path of the referenced item
        :return: (attribute_name, attribute_value, unambiguous), one per match
        """
        pattern = re.compile(r'\b' + re.escape(path) + r'\b')
        return [
            (attr_name, text, self._is_unambiguous_reference(attr_name, text, path))
            for attr_name, text in self._reference_candidates(item)
            if pattern.search(text)
        ]

    # Item paths only ever contain ASCII letters, digits and underscores
    # (lib/config.py's valid_item_chars) — deliberately not \w, which is
    # Unicode-aware and would also match e.g. German umlauts.
    _SH_REF_RE = re.compile(r'sh\.([A-Za-z0-9_.]+)')

    def _resolve_references(self, text):
        """
        Return the set of distinct item paths referenced via ``sh.<path>``
        in *text*. Resolves against the live item tree (longest valid
        prefix wins), not a hardcoded property-name list — so
        ``sh.a.b.last_change`` correctly resolves to item ``a.b``
        (``last_change`` being the property), not ``a.b.last_change``,
        unless the latter also happens to be a real item path (longest
        match wins regardless — same best-effort character as the rest of
        find_references()).

        :param text: eval/on_change/on_update text to scan
        :type text: str

        :return: set of item paths found
        :rtype: set
        """
        found = set()
        for m in self._SH_REF_RE.finditer(text):
            parts = m.group(1).split('.')
            for end in range(len(parts), 0, -1):
                candidate = '.'.join(parts[:end])
                if self.return_item(candidate) is not None:
                    found.add(candidate)
                    break
        return found

    def _is_unambiguous_reference(self, attr_name, text, target_path):
        """
        True if *target_path* is the only item *text* depends on.

        ``trigger``/``hysteresis_input`` entries are always a single bare
        absolute item path (see _reference_candidates()) — never
        ``sh.``-prefixed eval text, that syntax is only valid inside eval
        expressions — so they are unambiguous by construction whenever
        they matched at all (the word-boundary match in find_references()
        already guarantees there's nothing else in the string).
        ``eval``/``on_change``/``on_update`` are free-form Python and need
        the ``sh.<path>`` resolution in _resolve_references().

        :param attr_name: Attribute the text came from
        :param text: The matched attribute text
        :param target_path: Path being checked for exclusivity
        :type attr_name: str
        :type text: str
        :type target_path: str

        :return: True if target_path is the only dependency
        :rtype: bool
        """
        if attr_name in ('trigger', 'hysteresis_input'):
            return True
        return self._resolve_references(text) == {target_path}

    @staticmethod
    def _reference_candidates(item):
        """
        Yield (attribute_name, text) pairs for *item*'s reference-bearing
        attributes, for use by find_references(). Single-value attributes
        are skipped when unset; list attributes contribute one pair per
        entry. cycle/autotimer/hysteresis_upper_threshold/
        hysteresis_lower_threshold each split into two independently
        sh.-expanded runtime parts (time/value, threshold/timer) — both
        are yielded under the same attribute_name, since the raw config
        value being rewritten is one string either way.

        on_change/on_update contribute both the expressions and the
        ``dest =`` destination paths. Only string values are yielded:
        cycle/autotimer parts set at runtime (``item.autotimer(60, 1)``)
        hold numbers, which cannot contain a reference.
        """
        scalars = (
            ('eval', item._eval),
            ('hysteresis_input', item._hysteresis_input),
            ('cycle', item._cycle_time),
            ('cycle', item._cycle_value),
            ('autotimer', item._autotimer_time),
            ('autotimer', item._autotimer_value),
            ('hysteresis_upper_threshold', item._hysteresis_upper_threshold),
            ('hysteresis_upper_threshold', item._hysteresis_upper_timer),
            ('hysteresis_lower_threshold', item._hysteresis_lower_threshold),
            ('hysteresis_lower_threshold', item._hysteresis_lower_timer),
        )
        lists = (
            ('on_change', item._on_change),
            ('on_change', item._on_change_dest_var),
            ('on_update', item._on_update),
            ('on_update', item._on_update_dest_var),
            ('trigger', item._trigger),
        )
        pairs = list(scalars)
        for attr_name, texts in lists:
            pairs.extend((attr_name, text) for text in texts or [])
        for attr_name, text in pairs:
            if isinstance(text, str) and text:
                yield (attr_name, text)

    def current_config_for_edit(self, item):
        """
        Best-effort reconstruction of *item*'s current complete attribute
        config, suitable as a base for an edit_item() call — there is no
        single source of truth for this on a live Item (core attributes
        like eval/trigger/type live in dedicated fields, not item.conf,
        see Item._apply_config()).

        If *item* is persisted, its on-disk YAML entries ARE that complete
        config: those of all files defining the item are merged as at
        startup, with any child-item blocks (dict-valued keys)
        stripped, since edit_item() handles children separately. An item that
        only the struct of an item above defines has the attributes of that
        struct. Any other item that is not persisted falls back to reading
        the known core fields plus item.conf — accurate for every attribute
        find_references() can
        detect, but may not preserve more obscure attributes that were
        never written to a config dict in the first place.

        Used internally by remove_references()/rename_item() to build a
        referencing item's new config, and exposed cross-module (e.g. via
        modules/admin/itemdata.py's "editable_config" field) so a frontend
        can safely pre-populate an edit-attributes form — item.conf alone
        (the "config" field there) never includes core attributes, only
        generic/plugin ones, so it's unsafe to PATCH back as-is.

        :param item: The item to read the current config for
        :return: Attribute configuration dict
        :rtype: dict
        """
        if item._filename:
            nodes = self._defining_nodes(item.property.path, item._filename)
            if nodes:
                return self._merge_attributes(nodes.values())
        elif self._struct_definition(item) is not None:
            return copy.deepcopy(item._source_config)

        config = dict(item.conf)
        config.pop(KEY_INSTANCE, None)
        if item._own_instance is not None:
            config[KEY_INSTANCE] = list(item._own_instance)
        config['type'] = item._type
        if item._eval:
            config['eval'] = item._eval
        if item._on_change:
            config['on_change'] = list(item._on_change)
        if item._on_update:
            config['on_update'] = list(item._on_update)
        if item._trigger:
            config['trigger'] = list(item._trigger)
        if item._hysteresis_input:
            config['hysteresis_input'] = item._hysteresis_input
        return config

    @_exclusive_item_operation
    def remove_references(self, path):
        """
        Strip dangling unambiguous references to *path* from every other
        item, via find_references()/edit_item() — intended to be called
        right before deleting the item at *path*, so other items aren't
        left pointing at something that no longer exists.

        Ambiguous references (something else the referencing attribute
        also depends on) are left untouched and reported back, not
        treated as an error — there is no safe automatic action for them.
        The same goes for references that are still there after the edit,
        e.g. because the struct of the item contains them.

        ``trigger``/``hysteresis_input`` matches are mechanical (the
        whole matched value IS the bare path) — the trigger list entry is
        filtered out (dropping the key if the list becomes empty), or
        hysteresis_input is cleared. ``eval`` is a single freeform
        expression — the entire attribute is cleared, since a substring
        can't be safely excised from arbitrary Python. ``on_change``/
        ``on_update`` are lists of independent freeform expressions, like
        ``trigger`` structurally — only the matching list entry is
        dropped, the rest of the list survives.

        A referencing item with multiple dangling attributes (e.g. both
        ``eval`` and ``trigger`` pointing at *path*) gets ONE edit_item()
        call with all of its changes combined, not one call per
        attribute.

        :param path: Path of the item whose incoming references should be cleaned up
        :type path: str

        :return: {"removed": [(item_path, [attribute_names])],
                  "skipped_ambiguous": [(item_path, attribute_name, value)]}
        :rtype: dict
        """
        with self._yaml_batch():
            pending = {}
            skipped = []

            for ref_item, attr_name, value, unambiguous in self.find_references(path):
                if not unambiguous:
                    skipped.append((ref_item.property.path, attr_name, value))
                    continue

                entry = pending.setdefault(ref_item, {'config': self.current_config_for_edit(ref_item), 'attrs': set()})
                config = entry['config']

                if attr_name == 'trigger':
                    for key in (KEY_EVAL_TRIGGER, KEY_TRIGGER):
                        if key not in config:
                            continue
                        entries = [config[key]] if isinstance(config[key], str) else config[key]
                        remaining = [entry for entry in entries if get_absolutepath(ref_item, entry, key) != path]
                        if len(remaining) == len(entries):
                            continue
                        if remaining:
                            config[key] = remaining
                        else:
                            config.pop(key)
                elif attr_name == 'hysteresis_input':
                    config.pop('hysteresis_input', None)
                elif attr_name in ('on_change', 'on_update'):
                    entries = config.get(attr_name, [])
                    entries = [entries] if isinstance(entries, str) else entries
                    remaining = [
                        text
                        for text in entries
                        if ref_item.get_stringwithabsolutepathes(
                            split_destitem_from_value(str(text))[1], 'sh.', '(', attr_name
                        )
                        != value
                    ]
                    if remaining:
                        config[attr_name] = remaining
                    else:
                        config.pop(attr_name, None)
                else:
                    config.pop(attr_name, None)

                entry['attrs'].add(attr_name)

            removed = []
            for ref_item, entry in pending.items():
                self.edit_item(ref_item, entry['config'])
                left = [
                    (name, value) for name, value, unambiguous in self._references_of(ref_item, path) if unambiguous
                ]
                skipped.extend((ref_item.property.path, name, value) for name, value in left)
                attrs = entry['attrs'] - {name for name, _value in left}
                if attrs:
                    removed.append((ref_item.property.path, sorted(attrs)))

        return {'removed': removed, 'skipped_ambiguous': skipped}

    def get_toplevel_items(self):
        """
        Returns a list with all items defined at the top level

        :return: items defined at the top level
        :rtype: list
        """
        for child in self._children:
            yield child

    def _remove_child(self, item) -> None:
        """Remove item from _children — used by _lifecycle.py when a top-level item is deleted, and by rename_item() when moving a top-level item to a new parent."""
        try:
            self._children.remove(item)
        except ValueError:
            pass

    def _append_child(self, item) -> None:
        """Append item to _children — used by _construct_and_link() when a top-level item is created, and by rename_item() when moving an item to become top-level."""
        self._children.append(item)

    # aus lib.logic.py
    #    def __iter__(self):
    #        for logic in self._logics:
    #            yield logic

    def return_item(self, string):
        """
        Function to return the item for a given path

        :param string: Path of the item to return
        :type string: str

        :return: Item, None if there is no item with that path
        :rtype: object
        """
        return self.__item_dict.get(string) if isinstance(string, str) else None

    def get_source_config(self, path: str) -> Mapping[str, AttrValue] | None:
        """
        Return the normalized config the item at *path* was built from (``LiveItemView``).

        :param path: item path
        :return: the item's ``_source_config``, ``None`` if there is no item at *path*; do not modify it
        """
        item = self.return_item(path)
        return None if item is None else item._source_config

    def iter_file_items(self) -> Iterator[str]:
        """Yield the paths of the items that originate from an item file, i.e. have a ``_filename`` (``LiveItemView``)."""
        for item in self.return_items():
            if item._filename:
                yield item.property.path

    def return_items(self, ordered=False):
        """
        Function to return a list with all defined items

        :param ordered: return list sorted alphabetically, defaults to False
        :type ordered: bool

        :return: List of all items
        :rtype: list
        """

        if ordered:
            for item in sorted(self.__items):
                yield self.__item_dict[item]
        else:
            for item in self.__items:
                yield self.__item_dict[item]

    def match_items(self, regex):
        """
        Function to match items against a regular expression

        :param regex: Regular expression to match items against
        :type regex: str

        :return: List of matching items
        :rtype: list
        """

        return self._filter_by_pattern(regex, (self.__item_dict[path] for path in self.__items))

    @staticmethod
    def _filter_by_pattern(pattern: str, candidates: Iterable[Item]) -> list[Item]:
        """
        Select the *candidates* whose path matches *pattern*, with the semantics of :meth:`match_items`.

        :param pattern: item path pattern (``*`` wildcard), optionally followed by ``:attr`` or ``:attr[value]``
        :param candidates: the items to select from
        :return: the matching candidates, in the order given
        """
        regex, __, attr = pattern.partition(':')
        regex = regex.replace('.', r'\.').replace('*', '.*') + '$'
        regex = re.compile(regex)
        attr, __, val = attr.partition('[')
        val = val.rstrip(']')
        if attr != '' and val != '':
            return [
                item
                for item in candidates
                if regex.match(item._path)
                and attr in item.conf
                and ((type(item.conf[attr]) in [list, dict] and val in item.conf[attr]) or (val == item.conf[attr]))
            ]
        elif attr != '':
            return [item for item in candidates if regex.match(item._path) and attr in item.conf]
        else:
            return [item for item in candidates if regex.match(item._path)]

    def _attribute_find(self, attr, attr_list):
        """
        Find an attribute in an attribute list

        :param attr:
        :param attr_list:
        :return:

        examples:
            attr_list = ['avm_identifier' , 'avm_data_type@willy_tel', 'avm_wlan_index', 'visu_acl']

            attr                          result
            ---_                          ------
            'willy_tel'                -> False
            '@willy_tel'               -> True
            '@fritz_wz'                -> False

            'avm_data_type@willy_tel'  -> True
            'avm_data_type@fritz_wz'   -> False
            'avm_data_type'            -> False
            'avm_data_type@'           -> True

            'avm_wlan_index'           -> True
            'avm_wlan_index@'          -> True

            'visu_acl'                 -> True
            '@visu_acl'                -> False

        """
        result = False
        if attr.endswith('@'):
            result = any(s for s in attr_list if s.startswith(attr))
            if not result:
                result = attr[:-1] in attr_list
        elif attr.startswith('@'):
            result = any(s for s in attr_list if s.endswith(attr))
        else:
            result = attr in attr_list
        return result

    def find_items(self, conf):
        """
        Function to find items that match the specified configuration

        :param conf: Configuration to look for
        :type conf: str

        :return: list of matching items
        :rtype: list
        """

        for item in self.__items:
            # if conf in self.__item_dict[item].conf:
            #     yield self.__item_dict[item]
            if self._attribute_find(conf, self.return_item(item).property.attributes):
                yield self.__item_dict[item]

    def find_children(self, parent, conf):
        """
        Function to find children with the specified configuration

        :param parent: parent item on which to start the search
        :param conf: Configuration to look for
        :type parent: str
        :type conf: str

        :return: list or matching child-items
        :rtype: list
        """

        children = []
        for item in parent:
            # if conf in item.conf:
            #     children.append(item)
            if self._attribute_find(conf, item.property.attributes):
                children.append(item)
            children += self.find_children(item, conf)
        return children

    def item_count(self):
        """
        Return the number of defined items

        :return: number of items
        :rtype: int
        """
        return len(self.__items)

    def stop(self, signum=None, frame=None):
        """
        Stop what all items are doing

        At the moment, it stops fading of all items
        """
        for item in self.__items:
            self.__item_dict[item]._fading = False
            with self.__item_dict[item]._lock:
                self.__item_dict[item]._lock.notify_all()

    def add_plugin_attribute(self, plugin_name, attribute_name, attribute):
        """
        Add an attribute definition to the dict of plugin specific item-attributes

        :param plugin_name:    Name of the plugin that defines the attribute
        :param attribute_name: Name of the attribute
        :param attribute:      Metadata that defines the attribute
        :return:
        """
        attribute_name = attribute_name.lower()
        if self.plugin_attributes.get(attribute_name, None) is None:
            self.plugin_attributes[attribute_name] = {}
            self.plugin_attributes[attribute_name]['plugin'] = plugin_name
            self.plugin_attributes[attribute_name]['meta'] = dict(attribute)
            self.logger.info('add_plugin_attribute: {} ({}) -> {}'.format(attribute_name, plugin_name, dict(attribute)))
        else:
            if plugin_name != self.plugin_attributes[attribute_name]['plugin']:
                if self.plugin_attributes[attribute_name]['meta']['type'] != attribute['type']:
                    self.logger.error(
                        f"Plugins '{self.plugin_attributes[attribute_name]['plugin']}' and '{plugin_name}' define the same item-attribute '{attribute_name}' with different type definitions {self.plugin_attributes[attribute_name]['meta']['type']}/{attribute['type']}"
                    )
                elif not self.plugin_attributes[attribute_name]['meta'].get('duplicate_use', False):
                    self.logger.warning(
                        f"Plugins '{self.plugin_attributes[attribute_name]['plugin']}' and '{plugin_name}' define the same item-attribute '{attribute_name}'"
                    )
                else:
                    self.logger.info(
                        f"Plugins '{self.plugin_attributes[attribute_name]['plugin']}' and '{plugin_name}' define the same item-attribute '{attribute_name}'"
                    )

    def add_plugin_attribute_prefix(self, plugin_name, prefix_name, prefix):
        """
        Add an attribute-prefix definition to the dict of plugin specific item-attribute prefixes

        :param plugin_name: Name of the plugin that defines the attribute
        :param prefix_name: Name of the attribute-prefix
        :param prefix:      Metadata that defines the attribute-prefix
        :return:
        """
        prefix_name = prefix_name.lower()
        if self.plugin_attribute_prefixes.get(prefix_name, None) is None:
            self.plugin_attribute_prefixes[prefix_name] = {}
            self.plugin_attribute_prefixes[prefix_name]['plugin'] = plugin_name
            self.plugin_attribute_prefixes[prefix_name]['meta'] = dict(prefix)
            self.logger.info(
                'add_plugin_attribute_prefix: {} ({}) -> {}'.format(prefix_name, plugin_name, dict(prefix))
            )
        else:
            if plugin_name != self.plugin_attribute_prefixes[prefix_name]['plugin']:
                self.logger.error(
                    "Plugins '{}' and '{}' define the same item-attribute-prefix '{}'".format(
                        self.plugin_attribute_prefixes[prefix_name]['plugin'], plugin_name, prefix_name
                    )
                )

    def plugin_attribute_exists(self, attribute_name):
        """
        Returns the type of the attribute's value

        :param attribute_name: Name of the attribute
        :return:               Type of the attribute's value or None
        """
        meta = self.plugin_attributes.get(attribute_name.lower(), None)
        if meta is not None:
            return True

        if self.plugin_prefixes_tuple is None:
            # Generate tuple on first call to this method
            self.plugin_prefixes_tuple = tuple(self.plugin_attribute_prefixes.keys())
        if attribute_name.startswith(self.plugin_prefixes_tuple):
            return True

        return False

    def get_plugin_attribute_type(self, attribute_name):
        """
        Returns the type of the attribute's value

        :param attribute_name: Name of the attribute
        :return:               Type of the attribute's value or None
        """
        attribute = self.plugin_attributes.get(attribute_name.lower())
        return None if attribute is None else attribute['meta'].get('type')
