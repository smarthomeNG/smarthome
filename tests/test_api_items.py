#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for modules/admin/api_items.py's ItemsController.

Calls the controller methods directly (not through the real CherryPy
dispatch/HTTP layer) — first tests for this controller layer, no
existing convention to follow.

Coverage
--------
add():        POST /api/items/<path> - create_item()
delete():     DELETE /api/items/<path> - remove_item()
references(): GET /api/items/<path>/references - find_references()
"""

import json
import os
import sys
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

import cherrypy

import lib.item.item
import lib.item.items
import lib.shyaml as shyaml
from lib.item.items import Items
from modules.admin.api_items import ItemsController
from tests.mock.core import MockSmartHome


def _reset():
    lib.item.items._items_instance = None
    lib.item.item._items_instance = None
    Items._Items__items = []
    Items._Items__item_dict = {}
    Items._children = []
    Items.plugin_attributes = {}
    Items.plugin_attribute_prefixes = {}
    Items.plugin_prefixes_tuple = None


class _Base(unittest.TestCase):
    def setUp(self):
        _reset()
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.sh = MockSmartHome()
        self.sh._items_dir = self.tmpdir.name
        self.sh._created_items_file = 'created'
        module = MagicMock()
        module._sh = self.sh
        self.controller = ItemsController(module)

    def tearDown(self):
        _reset()

    def _post_body(self, data):
        """Patch cherrypy.request.body.read() to return the given dict as JSON bytes."""
        body = MagicMock()
        body.read.return_value = json.dumps(data).encode('utf-8')
        request = MagicMock()
        request.body = body
        return patch.object(cherrypy, 'request', request)


class TestSetValueLogging(_Base):
    def test_value_is_set_but_not_logged(self):
        with self._post_body({'config': {'type': 'str'}}):
            self.controller.add(id='target')

        with self._post_body({'value': 'top-secret'}), self.assertLogs(self.controller.logger, 'DEBUG') as logs:
            self.controller.update(id='target')

        self.assertEqual('top-secret', self.controller.items.return_item('target')())
        self.assertIn('/api/items/target', ' '.join(logs.output))
        self.assertNotIn('top-secret', ' '.join(logs.output))


class TestReadAttributes(_Base):
    def test_read_attributes_includes_type_attribute_with_valid_list(self):
        result = json.loads(self.controller.read(id='attributes'))

        self.assertEqual(result['type']['type'], 'str')
        self.assertEqual(
            result['type']['valid_list'],
            ['bool', 'num', 'str', 'list', 'dict', 'foo', 'scene', 'datetime', 'timestamp'],
        )

    def test_read_attributes_omits_valid_list_when_absent(self):
        result = json.loads(self.controller.read(id='attributes'))

        self.assertNotIn('valid_list', result['autotimer'])

    def test_read_attributes_includes_description(self):
        result = json.loads(self.controller.read(id='attributes'))

        self.assertIn('de', result['autotimer']['description'])
        self.assertIn('en', result['autotimer']['description'])


class TestEditableConfig(_Base):
    def _create(self, config):
        with self._post_body({'config': config}):
            self.controller.add(id='target')

    def test_editable_config_holds_core_and_generic_attributes(self):
        self._create({'type': 'num', 'eval': '1', 'cycle': '30', 'my_custom_attr': 'x'})

        result = json.loads(self.controller.editable_config('target'))

        self.assertEqual(result, {'type': 'num', 'eval': '1', 'cycle': '30', 'my_custom_attr': 'x'})

    def test_editable_config_of_unknown_item_is_404(self):
        with self.assertRaises(cherrypy.HTTPError) as ctx:
            self.controller.editable_config('nope')

        self.assertEqual(ctx.exception.code, 404)

    def test_item_detail_does_not_read_the_item_file(self):
        self._create({'type': 'num', 'eval': '1'})
        item_file = os.path.join(self.tmpdir.name, 'created.yaml')
        with open(item_file, 'w') as f:
            f.write('{ not yaml')

        result = json.loads(self.controller.read(id='target'))[0]

        self.assertNotIn('editable_config', result)


class TestTargetFileOutsideItemsDir(_Base):
    """A file name in the request body must not lead outside the items directory."""

    def setUp(self):
        super().setUp()
        items_dir = os.path.join(self.tmpdir.name, 'items')
        os.makedirs(items_dir)
        setattr(self.sh, '_items_dir', items_dir)
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='source')

    def _assert_refused(self, method, *args, **data):
        request = self._post_body({**data, 'filename': '../evil'})
        with request, self.assertRaises(cherrypy.HTTPError) as raised:
            cherrypy.request.method = 'POST'
            method(*args)

        self.assertEqual(400, raised.exception.status)
        self.assertEqual(['items'], os.listdir(self.tmpdir.name))
        items = Items.get_instance()
        assert items is not None
        self.assertIsNotNone(items.return_item('source'))
        self.assertIsNone(items.return_item('target'))

    def test_add(self):
        self._assert_refused(self.controller.add, 'target', config={'type': 'num'})

    def test_rename(self):
        self._assert_refused(self.controller.rename, 'source', new_path='target')

    def test_copy(self):
        self._assert_refused(self.controller.copy, 'source', new_path='target')


class TestAdd(_Base):
    def test_add_creates_item(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='new')

        self.assertIsNotNone(self.sh.items.return_item('new'))

    def test_add_returns_ok_json(self):
        with self._post_body({'config': {'type': 'num'}}):
            result = self.controller.add(id='new')

        self.assertEqual(json.loads(result), {'result': 'ok'})

    def test_add_with_broken_body_returns_400(self):
        body = MagicMock()
        body.read.return_value = b'not json'
        request = MagicMock()
        request.body = body
        with patch.object(cherrypy, 'request', request):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.add(id='new')

        self.assertEqual(ctx.exception.status, 400)

    def test_add_nested_item_appears_in_parent_children(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='parent')
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='parent.child')

        parent = self.sh.items.return_item('parent')
        child = self.sh.items.return_item('parent.child')
        self.assertIn(child, list(parent.return_children()))

    def test_add_with_missing_parent_returns_400(self):
        with self._post_body({'config': {'type': 'num'}}):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.add(id='does.not.exist')

        self.assertEqual(ctx.exception.status, 400)

    def test_add_persist_false_writes_no_file(self):
        with self._post_body({'config': {'type': 'num'}, 'persist': False}):
            self.controller.add(id='new')

        self.assertFalse(os.path.isfile(os.path.join(self.tmpdir.name, 'created.yaml')))

    def test_add_with_explicit_filename_writes_that_file(self):
        with self._post_body({'config': {'type': 'num'}, 'filename': 'custom'}):
            self.controller.add(id='new')

        self.assertTrue(os.path.isfile(os.path.join(self.tmpdir.name, 'custom.yaml')))
        self.assertFalse(os.path.isfile(os.path.join(self.tmpdir.name, 'created.yaml')))

    def test_add_with_colliding_name_returns_400_not_ok(self):
        with self._post_body({'config': {'type': 'num'}}):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.add(id='scheduler')

        self.assertEqual(ctx.exception.status, 400)
        self.assertIsNone(self.sh.items.return_item('scheduler'))

    def test_add_with_missing_parent_and_create_missing_parents_creates_the_whole_chain(self):
        with self._post_body({'config': {'type': 'num'}, 'create_missing_parents': True}):
            self.controller.add(id='a.b.c')

        self.assertIsNotNone(self.sh.items.return_item('a'))
        self.assertIsNotNone(self.sh.items.return_item('a.b'))
        self.assertIsNotNone(self.sh.items.return_item('a.b.c'))

    def test_add_create_missing_parents_defaults_to_off(self):
        with self._post_body({'config': {'type': 'num'}}):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.add(id='a.b.c')

        self.assertEqual(ctx.exception.status, 400)
        self.assertIsNone(self.sh.items.return_item('a'))

    def test_add_create_missing_parents_collision_returns_400_naming_the_ancestor(self):
        with self._post_body({'config': {'type': 'num'}, 'create_missing_parents': True}):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.add(id='scheduler.b.c')

        self.assertEqual(ctx.exception.status, 400)
        self.assertIn('scheduler', str(ctx.exception))
        self.assertIsNone(self.sh.items.return_item('scheduler.b'))


class TestRename(_Base):
    def _post_body_as_post_method(self, data):
        """Like _post_body(), but also sets request.method = 'POST' —
        needed for rename(), a vpath sub-resource endpoint that isn't
        verb-gated by RESTResource's dispatcher and so checks the method
        itself (same reasoning as remove_references())."""
        body = MagicMock()
        body.read.return_value = json.dumps(data).encode('utf-8')
        request = MagicMock()
        request.method = 'POST'
        request.body = body
        return patch.object(cherrypy, 'request', request)

    def test_rename_updates_item_path(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='old')

        with self._post_body_as_post_method({'new_path': 'new'}):
            self.controller.rename(id='old')

        self.assertIsNone(self.sh.items.return_item('old'))
        self.assertIsNotNone(self.sh.items.return_item('new'))

    def test_rename_returns_ok_json_with_report(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='old')

        with self._post_body_as_post_method({'new_path': 'new'}):
            result = self.controller.rename(id='old')

        self.assertEqual(
            json.loads(result), {'result': 'ok', 'new_path': 'new', 'rewritten_references': [], 'failed_references': []}
        )

    def test_rename_missing_item_returns_404(self):
        with self._post_body_as_post_method({'new_path': 'new'}):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.rename(id='does.not.exist')

        self.assertEqual(ctx.exception.status, 404)

    def test_rename_can_move_to_a_different_existing_parent(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='new_parent')
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='old')

        with self._post_body_as_post_method({'new_path': 'new_parent.old'}):
            self.controller.rename(id='old')

        self.assertIsNone(self.sh.items.return_item('old'))
        self.assertIsNotNone(self.sh.items.return_item('new_parent.old'))

    def test_rename_move_to_nonexistent_parent_returns_400(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='old')

        with self._post_body_as_post_method({'new_path': 'different.parent.new'}):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.rename(id='old')

        self.assertEqual(ctx.exception.status, 400)

    def test_rename_name_collision_returns_400(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='old')

        with self._post_body_as_post_method({'new_path': 'scheduler'}):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.rename(id='old')

        self.assertEqual(ctx.exception.status, 400)

    def test_rename_rejects_get(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='old')

        body = MagicMock()
        body.read.return_value = json.dumps({'new_path': 'new'}).encode('utf-8')
        request = MagicMock()
        request.method = 'GET'
        request.body = body
        with patch.object(cherrypy, 'request', request):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.rename(id='old')

        self.assertEqual(ctx.exception.status, 405)


class TestCopy(_Base):
    def _post_body_as_post_method(self, data):
        """Like _post_body(), but also sets request.method = 'POST' —
        needed for copy(), a vpath sub-resource endpoint that isn't
        verb-gated by RESTResource's dispatcher and so checks the method
        itself (same reasoning as rename()/remove_references())."""
        body = MagicMock()
        body.read.return_value = json.dumps(data).encode('utf-8')
        request = MagicMock()
        request.method = 'POST'
        request.body = body
        return patch.object(cherrypy, 'request', request)

    def test_copy_creates_the_new_item_and_keeps_the_original(self):
        with self._post_body({'config': {'type': 'num', 'eval': '1'}}):
            self.controller.add(id='old')

        with self._post_body_as_post_method({'new_path': 'new'}):
            self.controller.copy(id='old')

        self.assertIsNotNone(self.sh.items.return_item('old'))
        self.assertIsNotNone(self.sh.items.return_item('new'))

    def test_copy_returns_ok_json(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='old')

        with self._post_body_as_post_method({'new_path': 'new'}):
            result = self.controller.copy(id='old')

        self.assertEqual(
            json.loads(result),
            {'result': 'ok', 'new_path': 'new', 'left_pointing_at_original': [], 'relative_references_flagged': []},
        )

    def test_copy_missing_item_returns_404(self):
        with self._post_body_as_post_method({'new_path': 'new'}):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.copy(id='does.not.exist')

        self.assertEqual(ctx.exception.status, 404)

    def test_copy_non_persisted_item_returns_400(self):
        with self._post_body({'config': {'type': 'num'}, 'persist': False}):
            self.controller.add(id='old')

        with self._post_body_as_post_method({'new_path': 'new'}):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.copy(id='old')

        self.assertEqual(ctx.exception.status, 400)

    def test_copy_name_collision_returns_400(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='old')

        with self._post_body_as_post_method({'new_path': 'scheduler'}):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.copy(id='old')

        self.assertEqual(ctx.exception.status, 400)

    def test_copy_rejects_get(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='old')

        body = MagicMock()
        body.read.return_value = json.dumps({'new_path': 'new'}).encode('utf-8')
        request = MagicMock()
        request.method = 'GET'
        request.body = body
        with patch.object(cherrypy, 'request', request):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.copy(id='old')

        self.assertEqual(ctx.exception.status, 405)

    def test_copy_include_children_false_omits_child_items(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='old')
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='old.child')

        with self._post_body_as_post_method({'new_path': 'new', 'include_children': False}):
            self.controller.copy(id='old')

        self.assertIsNotNone(self.sh.items.return_item('new'))
        self.assertIsNone(self.sh.items.return_item('new.child'))
        self.assertIsNotNone(self.sh.items.return_item('old.child'))

    def test_copy_include_children_defaults_to_true(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='old')
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='old.child')

        with self._post_body_as_post_method({'new_path': 'new'}):
            self.controller.copy(id='old')

        self.assertIsNotNone(self.sh.items.return_item('new.child'))


class TestEdit(_Base):
    def test_edit_updates_item_config(self):
        with self._post_body({'config': {'type': 'num', 'eval': '1'}}):
            self.controller.add(id='target')

        with self._post_body({'config': {'type': 'num', 'eval': '2'}}):
            self.controller.edit(id='target')

        self.assertEqual(self.sh.items.return_item('target')._eval, '2')

    def test_edit_returns_ok_json(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='target')

        with self._post_body({'config': {'type': 'num', 'remark': 'x'}}):
            result = self.controller.edit(id='target')

        self.assertEqual(json.loads(result), {'result': 'ok'})

    def test_edit_missing_item_returns_404(self):
        with self._post_body({'config': {'type': 'num'}}):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.edit(id='does.not.exist')

        self.assertEqual(ctx.exception.status, 404)

    def test_edit_with_incoming_trigger_reference_succeeds(self):
        with self._post_body({'config': {'type': 'num', 'eval': '1'}}):
            self.controller.add(id='target')
        with self._post_body({'config': {'type': 'num', 'eval': 'sh.target()', 'eval_trigger': 'target'}}):
            self.controller.add(id='source')

        with self._post_body({'config': {'type': 'num', 'eval': '2'}}):
            result = self.controller.edit(id='target')

        self.assertEqual(json.loads(result), {'result': 'ok'})
        self.assertEqual(self.sh.items.return_item('target')._eval, '2')

    def test_edit_with_broken_body_returns_400(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='target')

        body = MagicMock()
        body.read.return_value = b'not json'
        request = MagicMock()
        request.body = body
        with patch.object(cherrypy, 'request', request):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.edit(id='target')

        self.assertEqual(ctx.exception.status, 400)


class TestSetValue(_Base):
    def _put(self, item_type, text):
        with self._post_body({'config': {'type': item_type}}):
            self.controller.add(id='target')
        with self._post_body({'value': text}):
            self.controller.update(id='target')
        return self.sh.items.return_item('target')()

    def test_foo_dict_text_sets_a_dict(self):
        self.assertEqual({'index': 0, 'name': 'MP3'}, self._put('foo', "{'index': 0, 'name': 'MP3'}"))

    def test_foo_list_text_sets_a_list(self):
        self.assertEqual([1, 'a'], self._put('foo', "[1, 'a']"))

    def test_foo_literal_text_sets_that_value(self):
        for text, expected in (('0', 0), ('-1', -1), ('1.5', 1.5), ('True', True), (' 7 ', 7)):
            with self.subTest(text=text):
                value = self._put('foo', text)
                self.assertEqual(expected, value)
                self.assertIs(type(expected), type(value))
                _reset()
                self.setUp()

    def test_foo_quoted_text_sets_that_string(self):
        self.assertEqual('0', self._put('foo', "'0'"))

    def test_foo_other_text_stays_a_string(self):
        for text in ('hello', 'off', 'None', '{unbalanced', '[1, 2', '1,2', '(1, 2)', ''):
            with self.subTest(text=text):
                self.assertEqual(text, self._put('foo', text))
                _reset()
                self.setUp()

    def test_foo_detail_text_can_be_set_again(self):
        original = {'index': 0, 'name': 'MP3 stereo', 'language': ''}

        self.assertEqual(original, self._put('foo', str(original)))

    def test_str_item_keeps_container_looking_text(self):
        self.assertEqual("{'a': 1}", self._put('str', "{'a': 1}"))

    def test_num_text_with_comma_decimal_sets_a_float(self):
        self.assertEqual(1.5, self._put('num', '1,5'))

    def test_value_of_the_wrong_type_returns_422_and_keeps_the_value(self):
        with self.assertRaises(cherrypy.HTTPError) as ctx:
            self._put('list', 'not a list')

        self.assertEqual(422, ctx.exception.status)
        self.assertIn('does not match type list', ctx.exception._message)
        self.assertEqual([], self.sh.items.return_item('target')())

    def test_num_text_that_is_no_number_returns_422_and_keeps_the_value(self):
        with self.assertRaises(cherrypy.HTTPError) as ctx:
            self._put('num', 'abc')

        self.assertEqual(422, ctx.exception.status)
        self.assertEqual(0, self.sh.items.return_item('target')())


class TestDelete(_Base):
    def test_delete_removes_item(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='new')

        self.controller.delete(id='new')

        self.assertIsNone(self.sh.items.return_item('new'))

    def test_delete_returns_ok_json(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='new')

        result = self.controller.delete(id='new')

        self.assertEqual(json.loads(result), {'result': 'ok'})

    def test_delete_missing_item_returns_404(self):
        with self.assertRaises(cherrypy.HTTPError) as ctx:
            self.controller.delete(id='does.not.exist')

        self.assertEqual(ctx.exception.status, 404)

    def test_delete_persist_false_query_param_keeps_file_entry(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='new')

        self.controller.delete(id='new', persist='false')

        self.assertIsNone(self.sh.items.return_item('new'))
        yf = shyaml.yamlfile(os.path.join(self.tmpdir.name, 'created'))
        yf.load()
        self.assertIsNotNone(yf.getnode('new'))

    def test_delete_without_persist_param_defaults_to_true(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='new')

        self.controller.delete(id='new')

        # 'new' was the only entry in 'created.yaml' - it's now empty and
        # gets deleted rather than left behind as a redundant '{}' doc.
        self.assertFalse(os.path.isfile(os.path.join(self.tmpdir.name, 'created.yaml')))

    def test_delete_invalid_persist_param_returns_400(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='new')

        with self.assertRaises(cherrypy.HTTPError) as ctx:
            self.controller.delete(id='new', persist='not-a-bool')

        self.assertEqual(ctx.exception.status, 400)

    def test_delete_item_with_children_without_recursive_returns_400(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='parent')
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='parent.child')

        with self.assertRaises(cherrypy.HTTPError) as ctx:
            self.controller.delete(id='parent')

        self.assertEqual(ctx.exception.status, 400)
        self.assertIsNotNone(self.sh.items.return_item('parent'))
        self.assertIsNotNone(self.sh.items.return_item('parent.child'))

    def test_delete_item_with_children_and_recursive_true_removes_both(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='parent')
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='parent.child')

        self.controller.delete(id='parent', recursive='true')

        self.assertIsNone(self.sh.items.return_item('parent'))
        self.assertIsNone(self.sh.items.return_item('parent.child'))

    def test_delete_invalid_recursive_param_returns_400(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='new')

        with self.assertRaises(cherrypy.HTTPError) as ctx:
            self.controller.delete(id='new', recursive='not-a-bool')

        self.assertEqual(ctx.exception.status, 400)


class TestReferences(_Base):
    def test_references_finds_eval_reference(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='target')
        with self._post_body({'config': {'type': 'num', 'eval': 'sh.target()'}}):
            self.controller.add(id='source')

        result = json.loads(self.controller.references(id='target'))

        self.assertEqual(result, [{'item': 'source', 'attribute': 'eval', 'value': 'sh.target()', 'unambiguous': True}])

    def test_references_no_match_returns_empty_list(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='alone')

        result = json.loads(self.controller.references(id='alone'))

        self.assertEqual(result, [])

    def test_references_missing_item_returns_404(self):
        with self.assertRaises(cherrypy.HTTPError) as ctx:
            self.controller.references(id='does.not.exist')

        self.assertEqual(ctx.exception.status, 404)


class TestRemoveReferences(_Base):
    def _post_request(self):
        request = MagicMock()
        request.method = 'POST'
        return patch.object(cherrypy, 'request', request)

    def test_remove_references_strips_dangling_reference_and_returns_result(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='target')
        with self._post_body({'config': {'type': 'num', 'trigger': ['target']}}):
            self.controller.add(id='source')

        with self._post_request():
            result = json.loads(self.controller.remove_references(id='target'))

        self.assertEqual(result, {'removed': [['source', ['trigger']]], 'skipped_ambiguous': []})
        self.assertIsNone(self.sh.items.return_item('source')._trigger)

    def test_remove_references_missing_item_returns_404(self):
        with self._post_request():
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.remove_references(id='does.not.exist')

        self.assertEqual(ctx.exception.status, 404)

    def test_remove_references_rejects_get(self):
        with self._post_body({'config': {'type': 'num'}}):
            self.controller.add(id='target')

        request = MagicMock()
        request.method = 'GET'
        with patch.object(cherrypy, 'request', request):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                self.controller.remove_references(id='target')

        self.assertEqual(ctx.exception.status, 405)


class TestItemDetails(_Base):
    def _details(self, config):
        self.sh.items.create_item('target', dict({'type': 'num'}, **config), persist=False)
        return json.loads(self.controller.item_detail_json_html('target'))[0]

    def test_details_include_description_and_remark(self):
        details = self._details({'description': 'Kitchen window', 'remark': 'check battery'})

        self.assertEqual(details['description'], 'Kitchen window')
        self.assertEqual(details['remark'], 'check battery')

    def test_details_have_empty_remark_if_unset(self):
        details = self._details({})

        self.assertEqual(details['remark'], '')


class TestItemOperationBusy(_Base):
    """While another item operation holds the Items lock, every mutating endpoint answers 409 with the running operation named."""

    def setUp(self):
        super().setUp()
        for name in ('target', 'other'):
            with self._post_body({'config': {'type': 'num'}}):
                self.controller.add(id=name)
        self._held = threading.Event()
        self._release = threading.Event()
        holder = threading.Thread(target=self._hold_lock)
        holder.start()
        self.addCleanup(holder.join)
        self.addCleanup(self._release.set)
        self.assertTrue(self._held.wait(timeout=10))

    def _hold_lock(self):
        with self.sh.items._operation_lock.hold('rename_item(busy.item)'):
            self._held.set()
            self._release.wait(timeout=10)

    def _request(self, data=None):
        body = MagicMock()
        body.read.return_value = json.dumps(data or {}).encode('utf-8')
        request = MagicMock()
        request.method = 'POST'
        request.body = body
        return patch.object(cherrypy, 'request', request)

    def _assert_conflict(self, call, data):
        with self._request(data):
            with self.assertRaises(cherrypy.HTTPError) as ctx:
                call()

        self.assertEqual(ctx.exception.status, 409)
        self.assertIn('rename_item(busy.item)', ctx.exception.args[1])

    def test_add_returns_409(self):
        self._assert_conflict(lambda: self.controller.add(id='fresh'), {'config': {'type': 'num'}})

    def test_edit_returns_409(self):
        self._assert_conflict(lambda: self.controller.edit(id='target'), {'config': {'type': 'num', 'name': 'x'}})

    def test_delete_returns_409(self):
        self._assert_conflict(lambda: self.controller.delete(id='target'), {})

    def test_rename_returns_409(self):
        self._assert_conflict(lambda: self.controller.rename(id='target'), {'new_path': 'renamed'})

    def test_copy_returns_409(self):
        self._assert_conflict(lambda: self.controller.copy(id='target'), {'new_path': 'copied'})

    def test_remove_references_returns_409(self):
        self._assert_conflict(lambda: self.controller.remove_references(id='target'), {})


if __name__ == '__main__':
    unittest.main(verbosity=2)
