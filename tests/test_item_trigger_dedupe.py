#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Overlapping ``eval_trigger`` patterns at load time: an item matched by several patterns of the same
``eval_trigger`` / ``watch_item`` is registered on that target once, so one change of the target
triggers it once.

Items and logics are loaded from YAML text; the scheduler is replaced by ``sh.trigger`` running
triggered callables inline and by a recorder for logics.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from tests.test_item_incoming_triggers import _Base
from tests.test_item_magic_eval_wiring import MAGIC_CASES, _MagicBase

SOURCES = 'a:\n    type: foo\n    b:\n        type: num\n    c:\n        type: num\n'


class TestEvalTriggerOverlap(_Base):
    def test_item_matched_by_two_patterns_is_evaluated_once_per_change(self):
        self.load(SOURCES + 'sum:\n    type: num\n    eval: value\n    eval_trigger:\n        - a.b\n        - a.*\n')

        self.items.return_item('a.b')(1)

        self.assertEqual(['items.sum'], self.change_triggers)

    def test_each_target_registers_the_item_once(self):
        self.load(SOURCES + 'sum:\n    type: num\n    eval: value\n    eval_trigger:\n        - a.b\n        - a.*\n')
        sum_item = self.items.return_item('sum')

        for path in ('a.b', 'a.c'):
            self.assertEqual([sum_item], self.items.return_item(path)._items_to_trigger, path)


class TestMagicEvalOverlap(_MagicBase):
    def test_overlapping_patterns_list_each_item_once(self):
        self.load(
            SOURCES
            + 'tot:\n    type: num\n    eval: sum\n    eval_trigger:\n        - a.b\n        - a.*\n        - a.c\n'
        )

        self.assertEqual('sh.a.b() + sh.a.c()', self.tot().property.eval)

    def test_sum_counts_each_item_once(self):
        self.load(SOURCES + 'tot:\n    type: num\n    eval: sum\n    eval_trigger:\n        - a.b\n        - a.*\n')
        self.items.return_item('a.b')(2)
        self.items.return_item('a.c')(3)

        self.assertEqual(5, self.tot()())

    def test_order_of_first_occurrence_is_kept(self):
        self.load(SOURCES + 'tot:\n    type: num\n    eval: sum\n    eval_trigger:\n        - a.c\n        - a.*\n')

        self.assertEqual('sh.a.c() + sh.a.b()', self.tot().property.eval)

    def test_every_keyword_matches_the_expression_without_overlap(self):
        for keyword in MAGIC_CASES:
            with self.subTest(keyword=keyword):
                self.setUp()
                self.load(
                    SOURCES
                    + f'tot:\n    type: num\n    eval: {keyword}\n    eval_trigger:\n        - a.b\n        - a.*\n'
                )
                overlapping = self.tot().property.eval
                self.setUp()
                self.load(SOURCES + f'tot:\n    type: num\n    eval: {keyword}\n    eval_trigger: a.*\n')

                self.assertEqual(self.tot().property.eval, overlapping)


if __name__ == '__main__':
    unittest.main(verbosity=2)
