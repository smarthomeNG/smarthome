#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
# Copyright 2017-       Martin Sinn                         m.sinn@gmx.de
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
#  along with SmartHomeNG If not, see <http://www.gnu.org/licenses/>.
#########################################################################

from . import common
import unittest
import logging
from typing import Any

from lib.metadata import Metadata

from tests.mock.core import MockSmartHome


logger = logging.getLogger(__name__)


class LibMetadataTest(unittest.TestCase):
    #    def setUp(self):
    #        self.sh = MockSmartHome()
    #        self.modules = self.sh.with_modules_from(common.BASE + "/tests/resources/module")

    #    def test_check_parameters(self):

    def test_meta_is_registered(self):
        logger.warning('')
        logger.warning('=== Begin Metadata Tests:')

        self.sh = MockSmartHome()
        self.meta = Metadata(self.sh, 'test_resources', 'module', 'tests.resources.test_metadata')
        print()
        print('self.meta: {}'.format(self.meta))
        print()

        args = {}
        # (processed_args, allparams_ok) = self.meta.check_parameters(args)
        (processed_args, allparams_ok, hide_params) = self.meta.check_parameters(args)

        # Test default values for datatypes
        self.assertIsNone(processed_args.get('notype_nodefault', None))
        self.assertEqual(False, processed_args['bool_nodefault'])
        self.assertEqual(0, processed_args['int_nodefault'])
        self.assertEqual(2, processed_args['int_validmin_nodefault'])
        self.assertEqual(-42, processed_args['int_validmax_nodefault'])
        self.assertEqual(0, processed_args['pint_nodefault'])
        self.assertEqual(0, processed_args['float_nodefault'])
        self.assertEqual(0, processed_args['pfloat_nodefault'])
        self.assertEqual('', processed_args['str_nodefault'])
        self.assertEqual('', processed_args['str_validlist_nodefault'])
        self.assertEqual([], processed_args['list_nodefault'])
        self.assertEqual({}, processed_args['dict_nodefault'])
        self.assertEqual('0.0.0.0', processed_args['ip_nodefault'])
        self.assertEqual('00:00:00:00:00:00', processed_args['mac_nodefault'])
        self.assertIsNone(processed_args['foo_nodefault'])

        # Test set default values for parameters
        self.assertEqual(42, processed_args['notype_default1'])
        self.assertEqual('42', processed_args['notype_default2'])
        self.assertEqual(True, processed_args['bool_default'])
        self.assertEqual(42, processed_args['int_default'])
        self.assertEqual(42, processed_args['pint_default'])
        self.assertEqual(4.2, processed_args['float_default'])
        self.assertEqual(4.2, processed_args['pfloat_default'])
        self.assertEqual('42', processed_args['str_default'])
        self.assertEqual('string2', processed_args['str_validlist_default'])
        self.assertEqual('string1', processed_args['str_validlist_invalid_default'])
        self.assertEqual([4, 2], processed_args['list_default'])
        self.assertEqual({'answer': 42}, processed_args['dict_default'])
        self.assertEqual('127.0.0.1', processed_args['ip_default'])
        self.assertEqual('01:23:45:67:89:ab', processed_args['mac_default'])
        self.assertEqual(42, processed_args['foo_default'])

        args = {
            'notype_nodefault': True,
            'bool_nodefault': '42',
            'int_nodefault': -24,
            'pint_nodefault': 24,
            'float_nodefault': -24.2,
            'pfloat_nodefault': 24.3,
            'str_nodefault': 'answer',
            'str_validlist_nodefault': 'string2',
            'str_validlist_default': 'x',
            'str_validlist_invalid_default': 'string2',
            'list_nodefault': [24, 42],
            'dict_nodefault': {'question': 24, 'answer': '42'},
            'ip_nodefault': '1.2.3.4',
            'mac_nodefault': 'aa:ab:ac:ad:ae:af',
            'foo_nodefault': [4, 2],
            'notype_default1': '24',
            'notype_default2': 24,
            'bool_default': True,
            'int_default': '-x',
            'pint_default': -24,
            'float_default': '-x',
            'pfloat_default': -24.2,
            'str_default': 25,
            'list_default': "[24,'42', 4.2, '4.2']",
            'dict_default': {24, '42'},
            'ip_default': '1.2.3.256',
            'mac_default': 'aa:ab:ac:ad:ae:ag',
            'foo_default': ['4', 2, [4, '2']],
        }
        # (processed_args, allparams_ok) = self.meta.check_parameters(args)
        (processed_args, allparams_ok, hide_params) = self.meta.check_parameters(args)
        logger.warning('\n=== processed_args: {}'.format(processed_args))
        logger.warning('\n=== allparams_ok: {}'.format(allparams_ok))
        logger.warning('\n=== hide_params: {}\n'.format(hide_params))

        # Test valid parameter configurations
        # self.assertEqual(True, processed_args.get('notype_nodefault', None))
        self.assertEqual(False, processed_args['bool_nodefault'])
        self.assertEqual(-24, processed_args['int_nodefault'])
        self.assertEqual(24, processed_args['pint_nodefault'])
        self.assertEqual(-24.2, processed_args['float_nodefault'])
        self.assertEqual(24.3, processed_args['pfloat_nodefault'])
        self.assertEqual('answer', processed_args['str_nodefault'])
        self.assertEqual('string2', processed_args['str_validlist_nodefault'])
        self.assertEqual([24, 42], processed_args['list_nodefault'])
        self.assertEqual({'question': 24, 'answer': '42'}, processed_args['dict_nodefault'])
        self.assertEqual('1.2.3.4', processed_args['ip_nodefault'])
        self.assertEqual('aa:ab:ac:ad:ae:af', processed_args['mac_nodefault'])
        self.assertEqual([4, 2], processed_args['foo_nodefault'])

        # Test invalid parameter configurations
        self.assertEqual('24', processed_args['notype_default1'])
        self.assertEqual(24, processed_args['notype_default2'])
        self.assertTrue(processed_args['bool_default'])
        self.assertEqual(42, processed_args['int_default'])  # default value taken (42 instead of '-x')
        self.assertEqual(
            0, processed_args['pint_default']
        )  # valid_min value taken, not default value (0 instead of -24)
        self.assertEqual(4.2, processed_args['float_default'])  # default value taken (42 instead of '-x')
        self.assertEqual(
            0, processed_args['pfloat_default']
        )  # valid_min value taken, not default value (0 instead of -24)
        self.assertEqual(
            '25', processed_args['str_default']
        )  # default value not taken, because 25 can be converted to '25'
        self.assertEqual(
            'string1', processed_args['str_validlist_default']
        )  # default value taken ('string1' instead of 'x')
        self.assertEqual('string2', processed_args['str_validlist_invalid_default'])
        self.assertEqual([24, '42', 4.2, '4.2'], processed_args['list_default'])  # Test list with mixed datatypes
        self.assertEqual(
            {'answer': 42}, processed_args['dict_default']
        )  # default value taken ({'answer': 42} instead of invalid dict {24, '42'})
        self.assertEqual(
            '127.0.0.1', processed_args['ip_default']
        )  # default value taken ('127.0.0.1' instead of invalid ip '1.2.3.256')
        self.assertEqual(
            '01:23:45:67:89:ab', processed_args['mac_default']
        )  # default value taken (instead of invalid mac 'aa:ab:ac:ad:ae:ag')
        self.assertEqual(
            ['4', 2, [4, '2']], processed_args['foo_default']
        )  # accepts any data (no default is taken, if a value is specified)

        logger.warning('=== End metadata Tests')


class GetItemdefinitionTest(unittest.TestCase):
    def setUp(self):
        self.sh = MockSmartHome()
        self.meta = Metadata(self.sh, 'test_resources', 'plugin', 'tests.resources.test_metadata')

    def test_returns_valid_list_when_present(self):
        self.assertEqual(self.meta.get_itemdefinition('with_validlist', 'valid_list'), ['foo', 'bar'])

    def test_returns_none_when_key_absent(self):
        self.assertIsNone(self.meta.get_itemdefinition('without_validlist', 'valid_list'))

    def test_returns_none_for_unknown_attribute(self):
        self.assertIsNone(self.meta.get_itemdefinition('does_not_exist', 'valid_list'))

    def test_returns_description_for_any_key_not_just_valid_list(self):
        description = self.meta.get_itemdefinition('with_validlist', 'description')
        self.assertIn('de', description)
        self.assertIn('en', description)


class DescriptionNewlineTest(unittest.TestCase):
    """
    Single-quoted YAML keeps '\\n' as two literal characters; descriptions
    are normalized to real line breaks when the metadata is loaded.
    """

    def setUp(self):
        self.sh = MockSmartHome()
        self.meta = Metadata(self.sh, 'test_resources', 'plugin', 'tests.resources.test_metadata')

    def test_mlstring_has_real_newlines(self):
        self.sh.set_defaultlanguage('en')
        self.assertEqual(self.meta.get_mlstring('description_long'), 'First line\nsecond line\nthird line')

    def test_raw_meta_description_has_real_newlines(self):
        self.assertEqual(self.meta.meta['plugin']['description_long']['en'], 'First line\nsecond line\nthird line')

    def test_itemdefinition_description_has_real_newlines(self):
        description = self.meta.get_itemdefinition('with_escaped_newline', 'description')
        self.assertEqual(description['en'], 'one\ntwo')

    def test_non_description_values_are_untouched(self):
        self.assertEqual(self.meta.get_itemdefinition('with_escaped_newline', 'default'), 'a\\nb')


class TimestampTypeTest(unittest.TestCase):
    """
    META_DATA_TYPES/ITEM_TYPES declare 'timestamp' as a valid type;
    _convert_valuetotype() and _test_valuetype() must handle it the same as
    'float'/'num', matching META_DATA_DEFAULTS['timestamp'] == 0.0 in
    lib/constants.py.
    """

    def setUp(self):
        self.sh = MockSmartHome()
        self.meta = Metadata(self.sh, 'test_resources', 'plugin', 'tests.resources.test_metadata')

    def test_convert_valuetotype_does_not_raise(self):
        self.assertEqual(self.meta._convert_valuetotype('timestamp', '1234.5'), 1234.5)

    def test_test_valuetype_accepts_numeric_value(self):
        self.assertTrue(self.meta._test_valuetype('timestamp', '', '1234.5'))

    def test_test_valuetype_rejects_non_numeric_value(self):
        self.assertFalse(self.meta._test_valuetype('timestamp', '', 'not-a-number'))


class ListlenTest(unittest.TestCase):
    """
    _get_definition_listlen() must index definitions[definition] (the
    single definition), not definitions itself (the whole name->definition
    dict) - matching its sibling _get_definition_subtype()'s existing
    pattern.

    get_parameter_listlen()/get_itemdefinition_listlen() must call the
    real, underscore-prefixed _get_definition_listlen().
    """

    def setUp(self):
        self.sh = MockSmartHome()
        self.meta = Metadata(self.sh, 'test_resources', 'plugin', 'tests.resources.test_metadata')

    def test_get_definition_listlen_reads_correct_dict(self):
        definitions = {'mylist': {'type': 'list', 'listlen': 3}, 'other': {'type': 'str'}}
        self.assertEqual(self.meta._get_definition_listlen('mylist', definitions), 3)

    def test_get_definition_listlen_non_list_type_returns_zero(self):
        definitions = {'mylist': {'type': 'str'}}
        self.assertEqual(self.meta._get_definition_listlen('mylist', definitions), 0)

    def test_get_parameter_listlen_does_not_raise(self):
        self.meta.parameters = {'mylist': {'type': 'list', 'listlen': 5}}
        self.assertEqual(self.meta.get_parameter_listlen('mylist'), 5)

    def test_get_itemdefinition_listlen_does_not_raise(self):
        self.meta.itemdefinitions = {'mylist': {'type': 'list', 'listlen': 2}}
        self.assertEqual(self.meta.get_itemdefinition_listlen('mylist'), 2)


class FixedLengthListTest(unittest.TestCase):
    """Values for the type ``list(<len>)`` with a wrong number of elements are handled like other invalid values."""

    def setUp(self):
        self.sh = MockSmartHome()
        self.meta = Metadata(self.sh, 'listlen', 'plugin', 'tests/resources/test_metadata_listlen')

    def check(self, **args):
        return self.meta.check_parameters({'required': ['a', 'b'], **args})[:2]

    def test_list_of_the_defined_length_is_used(self):
        params, ok = self.check(with_default=[7, 8, 9])

        self.assertTrue(ok)
        self.assertEqual([7, 8, 9], params['with_default'])

    def test_wrong_length_is_reported_and_replaced_by_the_default(self):
        for value, length in (([7, 8], 2), ([6, 7, 8, 9], 4), ('7', 1), ('', 1)):
            with self.subTest(value=value), self.assertLogs('lib.metadata', 'ERROR') as logs:
                params, ok = self.check(with_default=value)

                self.assertTrue(ok)
                self.assertEqual([1, 2, 3], params['with_default'])
                message = next(line for line in logs.output if "'with_default'" in line)
                self.assertIn(f'list has {length} elements instead of 3', message)

    def test_wrong_length_of_a_mandatory_parameter_is_an_error(self):
        with self.assertLogs('lib.metadata', 'ERROR') as logs:
            _, ok = self.check(required=['a'])

        self.assertFalse(ok)
        message = next(line for line in logs.output if "'required'" in line)
        self.assertIn('list has 1 elements instead of 2', message)

    def test_parameter_without_default_is_empty_if_not_configured(self):
        with self.assertNoLogs('lib.metadata', 'ERROR'):
            self.assertEqual([], self.meta.get_parameter_defaultvalue('without_default'))

    def test_default_of_wrong_length_is_reported(self):
        with self.assertLogs('lib.metadata', 'ERROR') as logs:
            self.assertEqual([], self.meta.get_parameter_defaultvalue('invalid_default'))

        self.assertIn("'invalid_default'", logs.output[0])
        self.assertIn('list has 1 elements instead of 3', logs.output[0])

    def test_item_attribute_of_wrong_length_is_reported(self):
        items: Any = self.sh.items
        item = items.create_item('listlen', {'type': 'num'}, persist=False)

        self.assertEqual([1, 2], self.meta.check_itemattribute(item, 'listlen_attribute', [1, 2]))
        with self.assertLogs('lib.metadata', 'WARNING') as logs:
            self.assertEqual('', self.meta.check_itemattribute(item, 'listlen_attribute', [1]))

        self.assertIn("'listlen_attribute'", logs.output[0])
        self.assertIn('list has 1 elements instead of 2', logs.output[0])


if __name__ == '__main__':
    unittest.main(verbosity=2)
