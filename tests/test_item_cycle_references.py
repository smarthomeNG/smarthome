#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Items whose ``cycle`` is calculated from another item (real scheduler): the cycle follows that item, also after one
of them has been deleted, edited or renamed.
"""

import logging
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from tests.test_item_refused_change import _Base


class TestCycleReferences(_Base):
    def setUp(self):
        super().setUp()
        self.seconds = self.create('seconds', value=5)
        self.ticker = self.create_ticker('ticker')

    def create(self, path, **config):
        return self.items.create_item(path, {'type': 'num', **config}, persist=False)

    def create_ticker(self, path):
        return self.create(path, cycle='sh.seconds() = 1')

    def cycle(self, path='ticker'):
        """Return the cycle time of the scheduler job of the item *path*, None without a job or cycle."""
        job = self.scheduler.get(f'items.{path}')
        return next(iter(job['cycle'])) if job and job['cycle'] else None

    def change_seconds(self, value):
        """Set the referenced item; an error in one of its triggers fails the test."""
        with self.assertNoLogs('lib.item', logging.ERROR):
            self.seconds(value)

    def test_cycle_follows_the_referenced_item(self):
        self.change_seconds(7)
        self.assertEqual(self.cycle(), 7)

    def test_invalid_cycle_time_is_ignored(self):
        self.change_seconds(0)
        self.assertEqual(self.cycle(), 5)
        self.change_seconds(8)
        self.assertEqual(self.cycle(), 8)

    def test_cycling_item_deleted(self):
        self.create_ticker('second')
        self.items.remove_item(self.ticker, persist=False)

        self.change_seconds(7)

        self.assertIsNone(self.cycle())
        self.assertEqual(self.cycle('second'), 7)
        self.items.remove_item(self.items.return_item('second'), persist=False)
        self.assertEqual(self.seconds.get_method_triggers(), [])

    def test_cycle_removed_by_edit(self):
        self.items.edit_item(self.ticker, {'type': 'num'})
        self.change_seconds(7)
        self.assertIsNone(self.cycle())
        self.assertEqual(self.seconds.get_method_triggers(), [])

    def test_referenced_item_deleted_and_created_again(self):
        self.items.remove_item(self.seconds, persist=False)
        self.assertEqual(self.cycle(), 5)
        self.seconds = self.create('seconds', value=6)
        self.items.edit_item(self.ticker, {'type': 'num', 'cycle': 'sh.seconds() = 1'})
        self.change_seconds(9)
        self.assertEqual(self.cycle(), 9)

    def test_both_deleted(self):
        self.items.remove_item(self.seconds, persist=False)
        self.items.remove_item(self.ticker, persist=False)
        self.seconds = self.create('seconds', value=6)
        self.change_seconds(9)
        self.assertEqual(list(self.scheduler), [])

    def test_cycling_item_renamed(self):
        self.items.rename_item(self.ticker, 'renamed')
        self.change_seconds(7)
        self.assertIsNone(self.cycle())
        self.assertEqual(self.cycle('renamed'), 7)

    def test_repeated_edit_registers_once(self):
        for _ in range(3):
            self.items.edit_item(self.ticker, {'type': 'num', 'cycle': 'sh.seconds() = 1'})
        self.assertEqual(len(self.seconds.get_method_triggers()), 1)


if __name__ == '__main__':
    unittest.main()
