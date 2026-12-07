#!/usr/bin/env python3
"""Logic cancellation against lib.db: the real scheduler cancel path on a real sqlite database."""

import os
import sqlite3
import tempfile
import threading
import time
import unittest

from . import common  # noqa: F401
import lib.db
from tests.mock.cancellable import CancellableWorker


class TestCancelDuringDatabaseAccess(unittest.TestCase):
    def setUp(self):
        handle, self.path = tempfile.mkstemp(suffix='.db')
        os.close(handle)
        self.db = lib.db.Database('test', sqlite3, {'database': self.path})
        self.db.connect()
        self.db.execute('CREATE TABLE t (v INTEGER)')
        self.db.commit()

    def tearDown(self):
        self.db.close()
        os.remove(self.path)

    def test_cancel_while_waiting_for_the_lock_leaves_it_free(self):
        self.assertTrue(self.db.lock(1))
        worker = CancellableWorker(lambda: self.db.fetchall('SELECT v FROM t'))
        time.sleep(0.2)  # the worker is now blocked on the lock
        worker.cancel()
        self.db.release()
        worker.join()

        self.assertTrue(worker.cancelled)
        self.assertTrue(self.db.lock(1), 'lock leaked by the cancelled thread')
        self.db.release()

    def test_cancel_inside_a_transaction_is_raised_after_the_commit(self):
        inside = threading.Event()
        cancel_requested = threading.Event()

        def work():
            with self.db.transaction() as cur:
                self.db.execute('INSERT INTO t VALUES (1)', cur=cur)
                inside.set()
                cancel_requested.wait(5)
                self.db.execute('INSERT INTO t VALUES (2)', cur=cur)

        worker = CancellableWorker(work)
        self.assertTrue(inside.wait(5))
        worker.cancel()
        cancel_requested.set()
        worker.join()

        self.assertTrue(worker.cancelled)
        self.assertEqual([(1,), (2,)], self.db.fetchall('SELECT v FROM t ORDER BY v', quiet=True))

    def test_transaction_left_by_a_base_exception_is_rolled_back(self):
        with self.assertRaises(SystemExit):
            with self.db.transaction() as cur:
                self.db.execute('INSERT INTO t VALUES (1)', cur=cur)
                raise SystemExit

        self.assertEqual([], self.db.fetchall('SELECT v FROM t', quiet=True))


if __name__ == '__main__':
    unittest.main()
