"""Parse error collection of ``lib.config.parse_itemsdir`` and the attribute normalization shared with ``merge``."""

from collections import OrderedDict
from pathlib import Path

import lib.config
from lib.item._internal._treediff import ItemFileError


def write(directory: Path, name: str, text: str) -> None:
    (directory / name).write_text(text, encoding='utf-8')


def parse(directory: Path, struct_dict: dict | None = None, errors: list[ItemFileError] | None = None) -> OrderedDict:
    """Run ``parse_itemsdir`` the way startup does (trailing separator, filenames added)."""
    return lib.config.parse_itemsdir(
        str(directory) + '/', OrderedDict(), addfilenames=True, struct_dict=struct_dict, errors=errors
    )


class TestNormalizeAttrValue:
    def test_scalars_become_strings(self):
        assert lib.config.normalize_attr_value(True) == 'True'
        assert lib.config.normalize_attr_value(5) == '5'
        assert lib.config.normalize_attr_value(2.5) == '2.5'

    def test_newlines_are_removed(self):
        assert lib.config.normalize_attr_value('a\nb\n') == 'ab'

    def test_lists_are_untouched(self):
        value = [1, 'a\nb', True]
        assert lib.config.normalize_attr_value(value) is value

    def test_merge_stores_normalized_values(self):
        merged = lib.config.merge(OrderedDict(type=True, name='x\ny', size=3, tags=[1, 2]), OrderedDict())
        assert merged == {'type': 'True', 'name': 'xy', 'size': '3', 'tags': [1, 2]}


class TestYamlLoadErrors:
    def test_broken_file_is_reported_and_other_files_still_parse(self, tmp_path):
        write(tmp_path, 'a_good.yaml', 'good:\n    type: bool\n')
        write(tmp_path, 'b_broken.yaml', 'broken:\n    type: bool\n  oops: [\n')
        write(tmp_path, 'c_good.yaml', 'other:\n    type: num\n')
        errors: list[ItemFileError] = []

        conf = parse(tmp_path, errors=errors)

        assert sorted(conf) == ['good', 'other']
        assert [e.filename for e in errors] == ['b_broken.yaml']
        assert errors[0].message
        assert errors[0].path is None

    def test_empty_valid_file_is_no_error(self, tmp_path):
        write(tmp_path, 'empty.yaml', '')
        write(tmp_path, 'comments.yaml', '# nothing here\n')
        errors: list[ItemFileError] = []

        conf = parse(tmp_path, errors=errors)

        assert conf == {}
        assert errors == []


STRUCTS = {'known': OrderedDict(sensor=OrderedDict(type='num'))}


class TestStructErrors:
    def test_unknown_struct_reports_item_path(self, tmp_path):
        write(tmp_path, 'items.yaml', 'room:\n    lamp:\n        struct: nonexistent\n')
        errors: list[ItemFileError] = []

        parse(tmp_path, STRUCTS, errors)

        assert [(e.filename, e.path) for e in errors] == [('items.yaml', 'room.lamp')]
        assert 'nonexistent' in errors[0].message

    def test_missing_sub_item_of_known_struct_reports_item_path(self, tmp_path):
        write(tmp_path, 'items.yaml', 'room:\n    struct: known.nothere\n')
        errors: list[ItemFileError] = []

        parse(tmp_path, STRUCTS, errors)

        assert [(e.filename, e.path) for e in errors] == [('items.yaml', 'room')]
        assert 'nothere' in errors[0].message

    def test_error_names_the_file_containing_the_reference(self, tmp_path):
        write(tmp_path, 'a.yaml', 'one:\n    struct: known\n')
        write(tmp_path, 'b.yaml', 'two:\n    struct: nonexistent\n')
        errors: list[ItemFileError] = []

        parse(tmp_path, STRUCTS, errors)

        assert [(e.filename, e.path) for e in errors] == [('b.yaml', 'two')]

    def test_resolvable_struct_is_no_error(self, tmp_path):
        write(tmp_path, 'items.yaml', 'room:\n    struct: known\n')
        errors: list[ItemFileError] = []

        conf = parse(tmp_path, STRUCTS, errors)

        assert errors == []
        assert conf['room']['sensor']['type'] == 'num'


class TestParseExceptions:
    def test_exception_while_parsing_is_reported_and_other_files_still_parse(self, tmp_path):
        write(tmp_path, 'a_list.yaml', '- not\n- a mapping\n')
        write(tmp_path, 'b_good.yaml', 'good:\n    type: bool\n')
        errors: list[ItemFileError] = []

        conf = parse(tmp_path, errors=errors)

        assert 'good' in conf
        assert [e.filename for e in errors] == ['a_list.yaml']


class TestWithoutErrorCollection:
    def test_broken_files_and_unknown_structs_do_not_raise(self, tmp_path):
        write(tmp_path, 'a_broken.yaml', 'broken:\n    type: bool\n  oops: [\n')
        write(tmp_path, 'b_list.yaml', '- x\n')
        write(tmp_path, 'c.yaml', 'room:\n    struct: nonexistent\ngood:\n    type: num\n')

        conf = parse(tmp_path, STRUCTS)

        assert conf['good']['type'] == 'num'
        assert 'nonexistent' in conf['room']['name']

    def test_collection_does_not_change_the_parsed_tree(self, tmp_path):
        write(tmp_path, 'a_broken.yaml', 'broken:\n    type: bool\n  oops: [\n')
        write(tmp_path, 'c.yaml', 'room:\n    struct: nonexistent\ngood:\n    type: num\n')

        assert parse(tmp_path, STRUCTS, []) == parse(tmp_path, STRUCTS)

    def test_collector_is_scoped_to_the_call(self, tmp_path):
        write(tmp_path, 'c.yaml', 'room:\n    struct: nonexistent\n')
        errors: list[ItemFileError] = []
        parse(tmp_path, STRUCTS, errors)
        collected = len(errors)

        parse(tmp_path, STRUCTS)

        assert len(errors) == collected
