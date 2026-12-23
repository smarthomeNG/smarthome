#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
#  Copyright 2018-      Martin Sinn                         m.sinn@gmx.de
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


import ast
import dataclasses
import os
import logging
import json
import cherrypy

import lib.shyaml as shyaml
from lib.item import Items
from lib.item.errors import ItemWriteRejected
from lib.item._internal._treediff import ItemChange, ItemChangeKind, ItemTreeChangedError, ItemTreeParseError
from lib.item.items import ItemOperationBusyError
from lib.utils import Utils

import jwt
from .rest import ApiDoc, ApiParam, RESTResource, contained_path
from .itemdata import ItemData


class ItemsController(RESTResource, ItemData):
    # PATCH isn't in RESTResource's REST_defaults (DELETE/GET/POST/PUT/OPTIONS
    # only) — add it here rather than there, since this is the only
    # controller in the admin module that needs it so far.
    REST_map = {'PATCH': 'edit'}

    def __init__(self, module):
        self._sh = module._sh
        self.module = module
        self.base_dir = self._sh.get_basedir()
        self.logger = logging.getLogger(
            __name__.split('.')[0] + '.' + __name__.split('.')[1] + '.' + __name__.split('.')[2][4:]
        )

        ItemData.__init__(self)

        return

    # ======================================================================
    #  GET /api/items
    #  GET /api/items/structs
    #  GET /api/items/tree
    #  GET /api/items/{item_path}
    #
    def read(self, id=None):
        """
        Handle GET requests
        """

        if self.items is None:
            self.items = Items.get_instance()

        if id == 'structs':
            # /api/items/structs
            self.logger.info(f'ItemsController GET /api/items/{id}')
            result = self.items.return_struct_definitions(all=False)
            return json.dumps(result)

        if id == 'tree':
            # /api/items/tree  — returns [count, tree_data] matching the legacy items_json() format
            self.logger.info('ItemsController GET /api/items/tree')
            return self.items_json('tree')

        if id == 'attributes':
            # /api/items/attributes  — core item attribute catalog (modules/core/items.yaml)
            self.logger.info('ItemsController GET /api/items/attributes')
            return json.dumps(self._core_item_attributes())

        if id is not None:
            # /api/items/{item_path}  — returns item detail array (same format as legacy endpoint)
            self.logger.info(f'ItemsController GET /api/items/{id}')
            result = self.item_detail_json_html(id)
            if result is None:
                raise cherrypy.HTTPError(404, f"Item '{id}' not found")
            return result

        return None

    read.expose_resource = True
    read.authentication_needed = True
    read.api_doc = [
        ApiDoc(summary='Item struct templates (etc/struct.yaml)', method='get', path='/items/structs', tags=['items']),
        ApiDoc(summary='Item tree structure', method='get', path='/items/tree', tags=['items']),
        ApiDoc(
            summary='Core item-attribute catalog (drives item-edit-dialog form fields)',
            method='get',
            path='/items/attributes',
            tags=['items'],
        ),
        ApiDoc(
            summary='Full detail for one item',
            method='get',
            path='/items/{itemPath}',
            tags=['items'],
            params=[ApiParam(name='itemPath', location='path', required=True)],
        ),
    ]

    def _target_filename(self, data: dict) -> str | None:
        """
        Return the optional ``filename`` of a request body: the item file, without extension, to write to.

        :raises cherrypy.HTTPError: 400 if it leads outside the items directory
        """
        filename = data.get('filename')
        if filename:
            contained_path(self._sh._items_dir, filename)
        return filename

    def _core_item_attributes(self):
        """
        Read the core item-attribute catalog (modules/core/items.yaml's
        ``item_attributes:`` section) and shape it for the admin frontend:
        ``{<name>: {"type": ..., "valid_list": [...], "valid_min": ..., "valid_max": ...}}``
        — each of ``valid_list``/``valid_min``/``valid_max``/``description`` is
        omitted (not null) for attributes that don't define it, matching the
        shape api_plugins.py uses for plugin item attributes.

        :return: dict of attribute name -> {"type": ..., ["valid_list": ...], ["valid_min": ...], ["valid_max": ...]}
        :rtype: dict
        """
        filename = os.path.join(self._sh.get_basedir(), 'modules', 'core', 'items.yaml')
        data = shyaml.yaml_load(filename, ordered=True) or {}
        item_attributes = data.get('item_attributes', {}) or {}

        result = {}
        for name, definition in item_attributes.items():
            entry = {'type': definition.get('type')}
            valid_list = definition.get('valid_list')
            if valid_list is not None:
                entry['valid_list'] = valid_list
            valid_min = definition.get('valid_min')
            if valid_min is not None:
                entry['valid_min'] = valid_min
            valid_max = definition.get('valid_max')
            if valid_max is not None:
                entry['valid_max'] = valid_max
            description = definition.get('description')
            if description is not None:
                entry['description'] = description
            result[name] = entry
        return result

    # ======================================================================
    #  PUT /api/items/{item_path}
    #
    def update(self, id=None):
        """
        Handle PUT requests — set an item value.

        Request body: JSON object with a "value" key. A num item accepts text with a decimal comma.

        :raises cherrypy.HTTPError: 400 for a broken body, 404 for a missing item, 422 for a value the item
            does not accept (wrong type, item fading)
        """
        if id is None:
            raise cherrypy.HTTPError(400, 'Item path required')

        if self.items is None:
            self.items = Items.get_instance()

        body = cherrypy.request.body.read()
        try:
            data = json.loads(body)
            value = data.get('value')
        except (json.JSONDecodeError, AttributeError, TypeError):
            raise cherrypy.HTTPError(400, 'Invalid JSON body — expected {"value": ...}')

        item = self.items.return_item(id)
        if item is None:
            raise cherrypy.HTTPError(404, f"Item '{id}' not found")

        self.logger.info(f'ItemsController PUT /api/items/{id}: value={value!r}')

        if item.type() and 'num' in item.type() and isinstance(value, str):
            value = value.replace(',', '.')

        if item.type() == 'foo' and isinstance(value, str):
            value = self._foo_value_from_text(value)

        try:
            item(value, caller='admin', strict=True)
        except ItemWriteRejected as e:
            raise cherrypy.HTTPError(422, str(e))
        return json.dumps({'result': 'ok'})

    @staticmethod
    def _foo_value_from_text(text):
        """
        Value of a ``foo`` item from the text entered in the admin UI.

        Text that is a literal int, float, bool, list or dict (as the item detail shows it) becomes that
        value, a quoted string literal becomes the string inside the quotes. Any other text stays a string;
        ``None`` is not accepted as a literal, as setting an item to None only reads it.

        :param text: entered text
        :type text: str
        :return: parsed value or the unchanged text
        """
        try:
            parsed = ast.literal_eval(text.strip())
        except (ValueError, SyntaxError, MemoryError, RecursionError):
            return text
        if isinstance(parsed, (int, float, str, list, dict)):
            return parsed
        return text

    update.expose_resource = True
    update.authentication_needed = True
    update.api_doc = [
        ApiDoc(
            summary="Live-set an item's value",
            method='put',
            path='/items/{itemPath}',
            tags=['items'],
            params=[ApiParam(name='itemPath', location='path', required=True)],
            request_body='application/json',
            request_example='{"value": "<new value>"}',
        )
    ]

    # ======================================================================
    #  POST /api/items/{item_path}
    #
    def add(self, id=None):
        """
        Handle POST requests — create a new item at runtime.

        Request body: JSON object with a "config" key (item attribute dict,
        same shape as a static item definition), and optionally "persist"
        (bool, default True), "filename" (str, default None — falls back to
        Items.create_item()'s own default resolution), and
        "create_missing_parents" (bool, default False).

        If id contains a dot, the part before the last dot is resolved as
        the parent item. By default it must already exist, or this is a
        400 — not a silent top-level fallback. Set create_missing_parents
        to auto-create the whole missing ancestor chain instead (each as an
        empty item, same persist/filename as the requested item).
        """
        if id is None:
            raise cherrypy.HTTPError(400, 'Item path required')

        if self.items is None:
            self.items = Items.get_instance()

        body = cherrypy.request.body.read()
        try:
            data = json.loads(body)
            config = data.get('config')
            persist = data.get('persist', True)
            filename = self._target_filename(data)
            create_missing_parents = data.get('create_missing_parents', False)
        except (json.JSONDecodeError, AttributeError, TypeError):
            raise cherrypy.HTTPError(400, 'Invalid JSON body — expected {"config": ...}')

        self.logger.info(f'ItemsController POST /api/items/{id}')

        try:
            item = self.items.create_item(
                id, config, persist=persist, filename=filename, create_missing_parents=create_missing_parents
            )
        except ValueError as e:
            raise cherrypy.HTTPError(400, str(e))
        except ItemOperationBusyError as e:
            raise cherrypy.HTTPError(409, str(e))
        if item is None:
            raise cherrypy.HTTPError(400, f"Item '{id}' was not created — its name collides with an existing attribute")
        return json.dumps({'result': 'ok'})

    add.expose_resource = True
    add.authentication_needed = True
    add.api_doc = [
        ApiDoc(
            summary='Create a new item',
            method='post',
            path='/items/{itemPath}',
            tags=['items'],
            params=[ApiParam(name='itemPath', location='path', required=True)],
            request_body='application/json',
            request_example=(
                '{"config": {}, "persist": true, "filename": "<optional>", "create_missing_parents": false}'
            ),
            description='create_missing_parents auto-creates the whole missing ancestor chain as empty items.',
        )
    ]

    # ======================================================================
    #  PATCH /api/items/{item_path}
    #
    def edit(self, id=None):
        """
        Handle PATCH requests — edit an existing item's attributes in place.

        Request body: JSON object with a "config" key — the COMPLETE new
        attribute set (same convention as add()/POST — omitting a key
        resets it to its default, there is no partial-patch/delete-sentinel
        scheme). No "persist"/"filename" — editing never moves an item to a
        different file; it always persists to whatever file it was already
        defined in.

        Editing an item that other items structurally depend on (via
        ``trigger:``/``hysteresis_input:``) is allowed — those incoming
        registrations live on the edited item's own object and survive
        the edit untouched, since edit_item() mutates in place rather than
        replacing the object.
        """
        if id is None:
            raise cherrypy.HTTPError(400, 'Item path required')

        if self.items is None:
            self.items = Items.get_instance()

        item = self.items.return_item(id)
        if item is None:
            raise cherrypy.HTTPError(404, f"Item '{id}' not found")

        body = cherrypy.request.body.read()
        try:
            data = json.loads(body)
            config = data.get('config')
        except (json.JSONDecodeError, AttributeError, TypeError):
            raise cherrypy.HTTPError(400, 'Invalid JSON body — expected {"config": ...}')

        self.logger.info(f'ItemsController PATCH /api/items/{id}')

        try:
            self.items.edit_item(item, config)
        except ValueError as e:
            raise cherrypy.HTTPError(400, str(e))
        except ItemOperationBusyError as e:
            raise cherrypy.HTTPError(409, str(e))
        return json.dumps({'result': 'ok'})

    edit.expose_resource = True
    edit.authentication_needed = True
    edit.api_doc = [
        ApiDoc(
            summary='Edit item config - full replace, not a partial patch despite the verb',
            method='patch',
            path='/items/{itemPath}',
            tags=['items'],
            params=[ApiParam(name='itemPath', location='path', required=True)],
            request_body='application/json',
            request_example='{"config": {}}',
        )
    ]

    # ======================================================================
    #  DELETE /api/items/{item_path}
    #
    def delete(self, id=None, persist=None, recursive=None):
        """
        Handle DELETE requests — remove an item at runtime.

        :param persist: Optional query parameter ('true'/'false', default
                         True if omitted) — whether to also remove the
                         item's entry from its source yaml file.
        :param recursive: Optional query parameter ('true'/'false', default
                         False if omitted) — an item with sub-items is
                         rejected with a 400 unless this is set, in which
                         case every sub-item is removed too.

        Deliberately a query parameter, not a JSON request body: DELETE
        isn't in cherrypy's default `methods_with_bodies`
        ('POST', 'PUT', 'PATCH'), so cherrypy never runs its normal body
        wrapping/processing for it — request.body.fp ends up as the raw
        cheroot KnownLengthRFile, whose read() doesn't accept the
        (size, fp_out) signature cherrypy's own Entity.read() calls it
        with, crashing with a TypeError on every DELETE. The query string
        is parsed unconditionally regardless of method, so it doesn't hit
        this.
        """
        if id is None:
            raise cherrypy.HTTPError(400, 'Item path required')

        if self.items is None:
            self.items = Items.get_instance()

        item = self.items.return_item(id)
        if item is None:
            raise cherrypy.HTTPError(404, f"Item '{id}' not found")

        persist_value = True
        if persist is not None:
            try:
                persist_value = Utils.to_bool(persist)
            except Exception:
                raise cherrypy.HTTPError(400, "Invalid 'persist' parameter — expected true/false")

        recursive_value = False
        if recursive is not None:
            try:
                recursive_value = Utils.to_bool(recursive)
            except Exception:
                raise cherrypy.HTTPError(400, "Invalid 'recursive' parameter — expected true/false")

        self.logger.info(
            f'ItemsController DELETE /api/items/{id}: persist={persist_value!r} recursive={recursive_value!r}'
        )

        try:
            self.items.remove_item(item, persist=persist_value, recursive=recursive_value)
        except ValueError as e:
            raise cherrypy.HTTPError(400, str(e))
        except ItemOperationBusyError as e:
            raise cherrypy.HTTPError(409, str(e))
        return json.dumps({'result': 'ok'})

    delete.expose_resource = True
    delete.authentication_needed = True
    delete.api_doc = [
        ApiDoc(
            summary=(
                'Delete item. persist/recursive are query params, not a body - CherryPy does not body-process DELETE.'
            ),
            method='delete',
            path='/items/{itemPath}',
            tags=['items'],
            params=[
                ApiParam(name='itemPath', location='path', required=True),
                ApiParam(name='persist', type='boolean', default=True),
                ApiParam(name='recursive', type='boolean', default=False),
            ],
        )
    ]

    # ======================================================================
    #  GET /api/items/{item_path}/references
    #
    def references(self, id, *vpath, **params):
        """
        Handle GET requests for the /references sub-resource — best-effort
        list of other items that textually reference this item's path
        (see Items.find_references()).
        """
        if self.items is None:
            self.items = Items.get_instance()

        item = self.items.return_item(id)
        if item is None:
            raise cherrypy.HTTPError(404, f"Item '{id}' not found")

        self.logger.info(f'ItemsController GET /api/items/{id}/references')

        refs = self.items.find_references(id)
        result = [
            {'item': ref_item.property.path, 'attribute': attr, 'value': value, 'unambiguous': unambiguous}
            for ref_item, attr, value, unambiguous in refs
        ]
        return json.dumps(result)

    references.expose_resource = True
    references.authentication_needed = True
    references.api_doc = [
        ApiDoc(
            summary='List what references this item (used to warn before delete)',
            method='get',
            path='/items/{itemPath}/references',
            tags=['items'],
            params=[ApiParam(name='itemPath', location='path', required=True)],
        )
    ]

    # GET /api/items/{item_path}/editable_config
    def editable_config(self, id, *vpath, **params):
        """
        Handle GET requests for the /editable_config sub-resource.

        Returns the item's complete attribute set (core + generic), safe to send back as "config" of
        PATCH /api/items/{item_path}. Reads and parses the item's definition file.

        :raises cherrypy.HTTPError: 404 if there is no such item
        """
        if self.items is None:
            self.items = Items.get_instance()

        item = self.items.return_item(id)
        if item is None:
            raise cherrypy.HTTPError(404, f"Item '{id}' not found")

        self.logger.info(f'ItemsController GET /api/items/{id}/editable_config')
        return json.dumps(self.items.current_config_for_edit(item))

    editable_config.expose_resource = True
    editable_config.authentication_needed = True
    editable_config.api_doc = [
        ApiDoc(
            summary='Complete attribute set of an item, to prefill the edit dialog',
            method='get',
            path='/items/{itemPath}/editable_config',
            tags=['items'],
            params=[ApiParam(name='itemPath', location='path', required=True)],
        )
    ]

    # ======================================================================
    #  POST /api/items/{item_path}/remove_references
    #
    def remove_references(self, id, *vpath, **params):
        """
        Handle POST requests for the /remove_references sub-resource —
        strip dangling unambiguous references to this item from every
        other item (see Items.remove_references()). Intended to be
        called right before deleting this item.

        Sub-resource methods reached via vpath (like this one and
        references()) aren't verb-gated by RESTResource's dispatcher —
        only the top-level REST_map/REST_defaults methods are. Since this
        one is destructive (unlike references(), which is read-only),
        the method check is enforced explicitly here.
        """
        if cherrypy.request.method != 'POST':
            raise cherrypy.HTTPError(405, 'Method not allowed')

        if self.items is None:
            self.items = Items.get_instance()

        item = self.items.return_item(id)
        if item is None:
            raise cherrypy.HTTPError(404, f"Item '{id}' not found")

        self.logger.info(f'ItemsController POST /api/items/{id}/remove_references')

        try:
            result = self.items.remove_references(id)
        except ItemOperationBusyError as e:
            raise cherrypy.HTTPError(409, str(e))
        return json.dumps(result)

    remove_references.expose_resource = True
    remove_references.authentication_needed = True
    remove_references.api_doc = [
        ApiDoc(
            summary="Strip other items'/plugins' references to this item, pre-delete",
            method='post',
            path='/items/{itemPath}/remove_references',
            tags=['items'],
            params=[ApiParam(name='itemPath', location='path', required=True)],
        )
    ]

    # ======================================================================
    #  POST /api/items/{item_path}/rename
    #
    def rename(self, id, *vpath, **params):
        """
        Handle POST requests for the /rename sub-resource — rename an
        item in place, optionally moving it to a new parent (see
        ~/.claude/handoff/shng-rename-item-design.md).

        Request body: JSON object with a "new_path" key — the COMPLETE
        new path, not just a leaf name, since a different parent segment
        triggers a move rather than a plain rename — and an optional
        "filename" key, an explicit override for which yaml file the
        moved item's node lands in (only meaningful when persisted).

        Sub-resource methods reached via vpath aren't verb-gated by
        RESTResource's dispatcher — checked explicitly here, same
        reasoning as remove_references().
        """
        if cherrypy.request.method != 'POST':
            raise cherrypy.HTTPError(405, 'Method not allowed')

        if self.items is None:
            self.items = Items.get_instance()

        item = self.items.return_item(id)
        if item is None:
            raise cherrypy.HTTPError(404, f"Item '{id}' not found")

        body = cherrypy.request.body.read()
        try:
            data = json.loads(body)
            new_path = data.get('new_path')
            filename = self._target_filename(data)
        except (json.JSONDecodeError, AttributeError, TypeError):
            raise cherrypy.HTTPError(400, 'Invalid JSON body — expected {"new_path": ...}')

        self.logger.info(f'ItemsController POST /api/items/{id}/rename: new_path={new_path!r}')

        try:
            _renamed_item, report = self.items.rename_item(item, new_path, filename=filename)
        except ValueError as e:
            raise cherrypy.HTTPError(400, str(e))
        except ItemOperationBusyError as e:
            raise cherrypy.HTTPError(409, str(e))

        return json.dumps({'result': 'ok', 'new_path': new_path, **report})

    rename.expose_resource = True
    rename.authentication_needed = True
    rename.api_doc = [
        ApiDoc(
            summary=(
                'Rename or move an item. A new_path whose parent segment differs from the '
                'current one triggers a move - same endpoint, no separate move route.'
            ),
            method='post',
            path='/items/{itemPath}/rename',
            tags=['items'],
            params=[ApiParam(name='itemPath', location='path', required=True)],
            request_body='application/json',
            request_example='{"new_path": "<path>", "filename": "<optional>"}',
        )
    ]

    # ======================================================================
    #  POST /api/items/{item_path}/copy
    #
    def copy(self, id, *vpath, **params):
        """
        Handle POST requests for the /copy sub-resource — copy an
        item's entire subtree to a new path as an independent clone
        (fresh plugin bindings/value history, no shared identity with
        the source — see Items.copy_item()).

        Request body: JSON object with a "new_path" key — the COMPLETE
        new path for the copy — and optional "filename" (target yaml
        file override, defaults to the source item's own file),
        "create_missing_parents" (bool, default False), and
        "include_children" (bool, default True — set False to copy only
        the item's own attributes, none of its child items).

        Only persisted items can be copied — see Items.copy_item()'s
        docstring for why.

        Sub-resource methods reached via vpath aren't verb-gated by
        RESTResource's dispatcher — checked explicitly here, same
        reasoning as rename()/remove_references().
        """
        if cherrypy.request.method != 'POST':
            raise cherrypy.HTTPError(405, 'Method not allowed')

        if self.items is None:
            self.items = Items.get_instance()

        item = self.items.return_item(id)
        if item is None:
            raise cherrypy.HTTPError(404, f"Item '{id}' not found")

        body = cherrypy.request.body.read()
        try:
            data = json.loads(body)
            new_path = data.get('new_path')
            filename = self._target_filename(data)
            create_missing_parents = data.get('create_missing_parents', False)
            include_children = data.get('include_children', True)
        except (json.JSONDecodeError, AttributeError, TypeError):
            raise cherrypy.HTTPError(400, 'Invalid JSON body — expected {"new_path": ...}')

        self.logger.info(f'ItemsController POST /api/items/{id}/copy: new_path={new_path!r}')

        try:
            copied_item, report = self.items.copy_item(
                item,
                new_path,
                filename=filename,
                create_missing_parents=create_missing_parents,
                include_children=include_children,
            )
        except ValueError as e:
            raise cherrypy.HTTPError(400, str(e))
        except ItemOperationBusyError as e:
            raise cherrypy.HTTPError(409, str(e))
        if copied_item is None:
            raise cherrypy.HTTPError(
                400, f"Item '{new_path}' was not created — its name collides with an existing attribute"
            )

        return json.dumps({'result': 'ok', 'new_path': new_path, **report})

    copy.expose_resource = True
    copy.authentication_needed = True
    copy.api_doc = [
        ApiDoc(
            summary=(
                'Copy an item (and its subtree by default). Only persisted items are '
                "copyable; the copy is written to the source item's own file by default."
            ),
            method='post',
            path='/items/{itemPath}/copy',
            tags=['items'],
            params=[ApiParam(name='itemPath', location='path', required=True)],
            request_body='application/json',
            request_example='{"new_path": "<path>", "filename": "<optional>", "include_children": true}',
        )
    ]


class ItemsListController(RESTResource):
    def __init__(self, module):
        self._sh = module._sh
        self.module = module
        self.base_dir = self._sh.get_basedir()
        self.logger = logging.getLogger(__name__)

        self.items = Items.get_instance()

        return

    # ======================================================================
    #  GET /api/items/list
    #
    def read(self, id=None):
        """
        Handle GET requests
        """

        if self.items is None:
            self.items = Items.get_instance()

        items_sorted = sorted(self.items.return_items(), key=lambda k: str.lower(k['_path']), reverse=False)

        item_list = []
        for item in items_sorted:
            item_list.append(item._path)
        return json.dumps(item_list)

    read.expose_resource = True
    read.authentication_needed = True
    read.api_doc = [ApiDoc(summary='Flat list of all items', method='get', path='/items/list', tags=['items'])]


class ItemsSyncController(RESTResource):
    """
    ``/api/items/sync``: bring items that are new in the item files into the live tree without a restart.

    GET answers what a sync would do (``Items.plan_item_sync()``), POST applies it
    (``Items.sync_new_items()``) if the files still match the plan the client saw.
    """

    def __init__(self, module):
        self._sh = module._sh
        self.module = module
        self.base_dir = self._sh.get_basedir()
        self.logger = logging.getLogger(__name__)

        self.items = Items.get_instance()

        return

    @staticmethod
    def _error_body(status: int, code: str, message: str, **details: object) -> bytes:
        """
        Set the response status and build a JSON error body the client can tell apart by ``error``.

        The body has the fields of the module's error pages (``error``, ``status``) with ``error`` a
        machine-readable code, plus ``message`` and the given details.

        :param status: HTTP status of the response
        :param code: value of ``error``
        :param message: human-readable reason
        :param details: further fields of the body
        :return: JSON error body, as bytes: CherryPy's encode tool encodes only ``text/*`` bodies
        """
        cherrypy.response.status = status
        cherrypy.response.headers['Content-Type'] = 'application/json'
        return json.dumps({'error': code, 'status': str(status), 'message': message, **details}).encode('utf-8')

    @staticmethod
    def _change_json(change: ItemChange) -> dict[str, object]:
        """
        JSON-ready dict of a change without its kind (the response groups changes by kind).

        :param change: change to serialize
        :return: ``{"path", "attributes": [{"name", "old", "new"}], "descendants"}``
        """
        return {key: value for key, value in dataclasses.asdict(change).items() if key != 'kind'}

    #  GET /api/items/sync
    def read(self, id=None):
        """
        Handle GET requests - preview of a sync, no side effects.

        :return: JSON ``{"digest", "errors", "new", "changed", "removed"}``, changes grouped by kind
        """
        if self.items is None:
            self.items = Items.get_instance()

        diff = self.items.plan_item_sync()
        body = {'digest': diff.digest, 'errors': [dataclasses.asdict(error) for error in diff.errors]}
        for kind in ItemChangeKind:
            body[kind.value] = [self._change_json(change) for change in diff.of_kind(kind)]
        return json.dumps(body)

    read.expose_resource = True
    read.authentication_needed = True
    read.api_doc = [
        ApiDoc(
            summary='Preview of "Sync new items from disk": new, changed and removed items',
            method='get',
            path='/items/sync',
            tags=['items'],
        )
    ]

    #  POST /api/items/sync
    def add(self, id=None):
        """
        Handle POST requests - create the items that are new in the item files.

        Request body: JSON object ``{"digest": "<digest of the GET response the user confirmed>"}``. Nothing
        is created unless the files still produce that digest.

        :return: JSON ``{"created": [path], "not_created": [path], "errors": [{"path", "message"}]}``
        """
        if self.items is None:
            self.items = Items.get_instance()

        body = cherrypy.request.body.read()
        try:
            digest = json.loads(body)['digest']
        except (json.JSONDecodeError, KeyError, TypeError):
            digest = None
        if not isinstance(digest, str):
            raise cherrypy.HTTPError(400, 'Invalid JSON body — expected {"digest": "<digest from GET /items/sync>"}')

        try:
            result = self.items.sync_new_items(digest)
        except ItemTreeChangedError as e:
            return self._error_body(409, 'tree_changed', str(e), expected=e.expected, actual=e.actual)
        except ItemOperationBusyError as e:
            return self._error_body(409, 'busy', str(e))
        except ItemTreeParseError as e:
            return self._error_body(
                422, 'parse_errors', str(e), errors=[dataclasses.asdict(error) for error in e.errors]
            )
        return json.dumps(dataclasses.asdict(result))

    add.expose_resource = True
    add.authentication_needed = True
    add.api_doc = [
        ApiDoc(
            summary='Create the items that are new in the item files (digest from GET /items/sync)',
            method='post',
            path='/items/sync',
            tags=['items'],
            request_body='application/json',
            request_example='{"digest": "<digest from GET /items/sync>"}',
        )
    ]
