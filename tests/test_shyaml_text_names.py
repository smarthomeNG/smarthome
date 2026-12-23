#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Item and attribute names that YAML reads as another type than string (``y``, ``on``, ``null``): they load as
written from item and struct files and survive editing the file.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

import lib.config
import lib.item.item
import lib.item.items
import lib.shyaml as shyaml
from lib.item.items import Items
from lib.item.structs import Structs
from tests.mock.core import MockSmartHome

HEADERS = pytest.mark.parametrize('header', ['%YAML 1.1\n---\n', ''], ids=['yaml-1.1', 'yaml-1.2'])

ITEMS = """\
lamp:
    type: num
    y: 1
    n: 2
    null: 3
    log_mapping:
    -   true: An
    -   false: Aus
    on:
        type: bool
        enforce_updates: true
"""


@pytest.fixture
def items_file(tmp_path):
    """Return a function writing an item file and returning its path."""

    def write(text):
        path = tmp_path / 'lamps.yaml'
        path.write_text(text, encoding='utf-8')
        return str(path)

    return write


@pytest.fixture
def smarthome():
    """MockSmartHome with an empty item tree before and after the test."""

    def reset():
        lib.item.items._items_instance = None
        lib.item.item._items_instance = None
        Items._Items__items = []
        Items._Items__item_dict = {}
        Items._children = []

    reset()
    yield MockSmartHome()
    reset()


@HEADERS
def test_items_are_created_with_the_names_as_written(items_file, smarthome, header):
    tree = lib.config.parse_yaml(items_file(header + ITEMS))
    items = smarthome.items
    items._construct_and_link('lamp', tree['lamp'])

    lamp = items.return_item('lamp')
    assert {name: lamp.conf[name] for name in ('y', 'n', 'null')} == {'y': '1', 'n': '2', 'null': '3'}
    assert items.return_item('lamp.on').type() == 'bool'
    assert lamp._log_mapping == {True: 'An', False: 'Aus'}


def test_names_with_the_same_boolean_meaning_are_distinct(items_file, caplog):
    tree = lib.config.parse_yaml(items_file('%YAML 1.1\n---\na:\n    y: 1\n    on: 2\n    yes: 3\n'))
    assert dict(tree['a']) == {'y': '1', 'on': '2', 'yes': '3'}
    assert 'duplicate key' not in caplog.text


def test_names_in_merged_mappings(items_file):
    text = '%YAML 1.1\n---\na: &a\n    y: 1\nb: &b\n    n: 2\nc:\n    <<: [*a, *b]\n    on: 3\n'
    tree = shyaml.yaml_load(items_file(text), ordered=True, text_names=True)
    assert dict(tree['c']) == {'y': 1, 'n': 2, 'on': 3}


def test_struct_file(tmp_path, monkeypatch):
    monkeypatch.setattr(Structs, '_struct_definitions', {})
    (tmp_path / 'struct.yaml').write_text('%YAML 1.1\n---\nswitch:\n    y: 1\n    off:\n        type: bool\n')
    structs = Structs(MockSmartHome())
    structs.load_struct_definitions_from_file(str(tmp_path), 'struct.yaml', '')
    assert {'y', 'off'} <= set(structs._struct_definitions['switch'])


def test_other_files_keep_typed_keys(items_file):
    path = items_file('%YAML 1.1\n---\non: 1\n')
    assert shyaml.yaml_load(path) == {True: 1}
    assert shyaml.yaml_load(path, ordered=True) == {True: 1}
    assert shyaml.yaml_load_roundtrip(path) == {True: 1}


@HEADERS
def test_editing_an_item_leaves_the_names_as_written(items_file, header):
    path = items_file(header + ITEMS)
    yf = shyaml.yamlfile(path)
    yf.load()
    assert yf.getvalue('lamp.y') == 1
    assert yf.getnodetype('lamp.on') == 'branch'
    yf.setvalue('lamp.type', 'str')
    yf.save()
    with open(path, encoding='utf-8') as fh:
        assert fh.read() == header + ITEMS.replace('type: num', 'type: str')


def test_name_moved_to_a_file_of_the_other_yaml_version(items_file, tmp_path):
    source = shyaml.yamlfile(items_file('%YAML 1.1\n---\na:\n    on: 1\n'))
    source.load()
    target = shyaml.yamlfile(str(tmp_path / 'target'))
    target.setvalue('a', source.getnode('a'))
    target.save()
    assert (tmp_path / 'target.yaml').read_text() == 'a:\n    on: 1\n'
