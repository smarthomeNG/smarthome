#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Tuple expressions in command params: the written value is data, never code."""

import builtins
import unittest

setattr(builtins, 'SDP_standalone', False)

import tests.common as common  # noqa: E402

common.register_shng_log_levels()

from lib.model.sdp.command import SDPCommandJSON, SDPCommandViessmann  # noqa: E402
from lib.model.sdp.datatypes import DT_raw  # noqa: E402

PAYLOAD = "__import__('os').getpid()"


def _json(expression, value):
    command = SDPCommandJSON('cmd', DT_raw, cmd={'params': {'p': (expression,)}})
    return command.get_send_data(value)['data']['p']


def _viessmann(expression, value):
    command = SDPCommandViessmann('cmd', DT_raw, cmd={'params': {'p': (expression,)}})
    command._DT.get_send_data = lambda data, **kwargs: data
    return command.get_send_data(value)['data']['p']


class TestEvalParam(unittest.TestCase):
    def test_value_is_not_executed(self):
        for build, placeholder in ((_json, '{VALUE}'), (_viessmann, 'VAL')):
            with self.subTest(placeholder):
                self.assertEqual(PAYLOAD, build(placeholder, PAYLOAD))

    def test_value_cannot_leave_a_string_literal(self):
        value = '" + str(1 + 1) + "'

        for build, placeholder in ((_json, '{VALUE}'), (_viessmann, 'VAL')):
            with self.subTest(placeholder):
                self.assertEqual(f'<{value}>', build(f'"<{placeholder}>"', value))

    def test_results_of_expressions(self):
        cases = [
            ('{VALUE} * 10', 2, 20),
            ('{VALUE} * 10', 2.5, 25.0),
            ('{VALUE} + 1', '5', 6),
            ('not {VALUE}', 'False', True),
            ('not {VALUE}', True, False),
            ('len({VALUE})', [1, 2], 2),
            ('"{VALUE}" + "%"', 7, '7%'),
            ('False if "{VALUE}"=="off" else True', 'off', False),
            ('[x + {VALUE} for x in (1, 2)]', 1, [2, 3]),
            ('f"{VALUE}!"', 'a', 'a!'),
        ]
        for expression, value, expected in cases:
            with self.subTest(expression=expression, value=value):
                self.assertEqual(expected, _json(expression, value))

    def test_invalid_expression_raises_value_error(self):
        with self.assertRaises(ValueError):
            _json('{VALUE} +', 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
