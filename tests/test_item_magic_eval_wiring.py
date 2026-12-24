#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Magic eval keywords (``sum``, ``avg``, ``max``, ``min``, ``and``, ``or``) of existing items include trigger items
created later (``create_item``, item sync), so they evaluate exactly as after a restart.

Every test uses real items from YAML text and real ``create_item`` / ``sync_new_items`` calls. The scheduler is
replaced by ``sh.trigger`` running triggered callables inline.
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from tests.test_item_incoming_triggers import _Base, _reset

ROOM = 'room:\n    type: foo\n'
SOURCES = {name: f'    {name}:\n        type: foo\n        val:\n            type: num\n' for name in 'abc'}

# keyword -> values of a, b, c; the value of c decides the result of the tree with all three items
MAGIC_CASES = {
    'sum': (2, 4, 6),
    'avg': (2, 4, 9),
    'max': (2, 4, 9),
    'min': (5, 4, 1),
    'and': (2, 4, 0),
    'or': (0, 0, 6),
}


def _tot(keyword: str) -> str:
    return f'tot:\n    type: num\n    eval: {keyword}\n    eval_trigger: room.*.val\n'


class _MagicBase(_Base):
    def setUp(self):
        super().setUp()
        env_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(env_tmp.cleanup)
        self.sh._env_dir = env_tmp.name + os.sep
        self.sh._items_dir = self.tmpdir.name + os.sep

    def load_tree(self, keyword: str, *sources: str) -> None:
        """Load ``tot`` (magic *keyword* over ``room.*.val``) and the ``room`` sources named in *sources*."""
        self.load(ROOM + ''.join(SOURCES[name] for name in sources) + _tot(keyword))

    def set_values(self, keyword: str, **only: int) -> None:
        """Set ``room.<name>.val`` to its value of ``MAGIC_CASES[keyword]``; *only* limits it to the names given."""
        values = dict(zip('abc', MAGIC_CASES[keyword]))
        for name, value in values.items():
            if not only or name in only:
                self.items.return_item(f'room.{name}.val')(value)

    def write_file(self, name: str, text: str) -> None:
        """Write an item file ``<name>.yaml`` into the items dir."""
        with open(os.path.join(self.tmpdir.name, name + '.yaml'), 'w') as fh:
            fh.write('%YAML 1.1\n---\n' + text)

    def load_from_files(self) -> None:
        """Build the live tree from the item files currently on disk."""
        with tempfile.TemporaryDirectory() as empty:
            self.items.load_itemdefinitions(self.sh._env_dir, self.sh._items_dir, empty, empty)

    def tot(self):
        return self.items.return_item('tot')

    def restart_result(self, keyword: str) -> tuple[str, int]:
        """Expression and value of ``tot`` in a fresh tree that had all three sources from the start."""
        self.setUp()
        self.load_tree(keyword, 'a', 'b', 'c')
        self.set_values(keyword)
        return self.tot().property.eval, self.tot()()


class TestMagicEvalAfterCreateItem(_MagicBase):
    def test_existing_magic_eval_includes_items_created_later(self):
        for keyword in MAGIC_CASES:
            with self.subTest(keyword=keyword):
                expected = self.restart_result(keyword)

                self.setUp()
                self.load_tree(keyword, 'a', 'b')
                self.create('room.c', type='foo')
                self.create('room.c.val', type='num')
                self.set_values(keyword)

                self.assertEqual(expected, (self.tot().property.eval, self.tot()()))

    def test_each_created_item_extends_the_expression(self):
        self.load_tree('sum', 'a')
        self.create('room.b', type='foo')
        self.create('room.b.val', type='num')
        self.create('room.c', type='foo')
        self.create('room.c.val', type='num')

        self.assertEqual('sh.room.a.val() + sh.room.b.val() + sh.room.c.val()', self.tot().property.eval)

    def test_item_without_new_match_keeps_its_expression(self):
        self.load_tree('sum', 'a', 'b')
        before = self.tot().property.eval

        self.create('other.val', type='num')

        self.assertEqual(before, self.tot().property.eval)

    def test_non_magic_eval_is_left_alone(self):
        self.load(ROOM + SOURCES['a'] + 'tot:\n    type: num\n    eval: value + 1\n    eval_trigger: room.*.val\n')

        self.create('room.b', type='foo')
        self.create('room.b.val', type='num')(4)

        self.assertEqual('value + 1', self.tot().property.eval)
        self.assertEqual(5, self.tot()())

    def test_eval_set_at_runtime_is_not_overwritten(self):
        self.load_tree('sum', 'a')
        self.tot().property.eval = 'value + 100'

        self.create('room.b', type='foo')
        self.create('room.b.val', type='num')

        self.assertEqual('value + 100', self.tot().property.eval)

    def test_wiring_does_not_register_the_item_twice_on_old_sources(self):
        self.load_tree('sum', 'a')
        self.create('room.b', type='foo')
        self.create('room.b.val', type='num')
        self.triggered.clear()

        self.items.return_item('room.a.val')(3)

        self.assertEqual(['items.tot'], self.change_triggers)


class TestInitialEvalOfWiredItems(_MagicBase):
    """Existing items that gain trigger items get the initial eval a restart would give them."""

    def test_magic_eval_is_recomputed_when_a_matching_item_is_created(self):
        self.load_tree('sum', 'a')
        self.items.return_item('room.a.val')(2)

        self.create('room.b', type='foo')
        self.create('room.b.val', type='num', value=5)

        self.assertEqual(7, self.tot()())

    def test_magic_eval_without_sources_at_load_equals_restart(self):
        self.setUp()
        self.load(
            ROOM
            + '    a:\n        type: foo\n        val:\n            type: num\n            value: 4\n'
            + _tot('sum')
        )
        expected = self.tot()()

        self.setUp()
        self.load_tree('sum')
        self.create('room.a', type='foo')
        self.create('room.a.val', type='num', value=4)

        self.assertEqual(4, expected)
        self.assertEqual(expected, self.tot()())

    def test_eval_that_failed_at_load_runs_once_its_trigger_item_exists(self):
        self.load('tot:\n    type: num\n    eval: sh.room.a.val() * 2\n    eval_trigger: room.a.val\n')

        self.create('room.a', type='foo')
        self.create('room.a.val', type='num', value=3)

        self.assertEqual(6, self.tot()())

    def test_accumulating_eval_that_ran_at_load_is_not_run_again(self):
        self.load(ROOM + 'tot:\n    type: num\n    value: 10\n    eval: sh.tot() + 1\n    eval_trigger: room.*.val\n')
        after_load = self.tot()()

        self.create('room.a', type='foo')
        self.create('room.a.val', type='num', value=1)

        self.assertEqual(after_load, self.tot()())


class TestMagicEvalAfterRemoval(_MagicBase):
    """A magic eval that loses a trigger item is evaluated again, as after a restart."""

    CHILDREN = ''.join(
        f'    {name}:\n        type: num\n        value: {value}\n' for name, value in zip('abc', (1, 2, 4))
    )
    TREE = 'tot:\n    type: num\n    eval: sum\n    eval_trigger: [.a, .b, .c]\n' + CHILDREN

    def test_removed_trigger_item(self):
        self.load(self.TREE)
        self.items.return_item('tot.a')(3)
        self.assertEqual(9, self.tot()())

        self.items.remove_item(self.items.return_item('tot.b'), persist=False)

        self.assertEqual(7, self.tot()())

    def test_removed_subtree_with_several_trigger_items(self):
        self.load_tree('sum', 'a', 'b')
        self.set_values('sum', a=True, b=True)
        self.assertEqual(6, self.tot()())

        self.items.remove_item(self.items.return_item('room.a'), persist=False, recursive=True)

        self.assertEqual(4, self.tot()())

    def test_removed_together_with_its_trigger_items(self):
        self.load(self.TREE)
        self.triggered.clear()

        self.items.remove_item(self.tot(), persist=False, recursive=True)

        self.assertEqual([], self.triggered)

    def test_edited_trigger_list(self):
        for cache in (False, True):
            with self.subTest(cache=cache):
                self.setUp()
                self.sh._cache_dir = self.tmpdir.name + os.sep
                self.load(self.TREE.replace('    eval: sum', f'    cache: {cache}\n    eval: sum'))
                self.items.return_item('tot.a')(3)
                self.assertEqual(9, self.tot()())

                self.items.edit_item(
                    self.tot(), {'type': 'num', 'cache': cache, 'eval': 'sum', 'eval_trigger': ['.a', '.c']}
                )

                self.assertEqual(7, self.tot()())

    def test_edit_that_keeps_the_sources_does_not_evaluate_again(self):
        self.load(self.TREE)
        self.items.return_item('tot.a')(3)
        self.triggered.clear()

        self.items.edit_item(
            self.tot(), {'type': 'num', 'eval': 'sum', 'eval_trigger': ['.a', '.b', '.c'], 'remark': 'edited'}
        )

        self.assertEqual([], self.triggered)


class TestMagicEvalAfterSync(_MagicBase):
    def test_sync_adds_new_items_to_the_expression_like_a_restart(self):
        expected = self.restart_result('sum')

        self.setUp()
        self.write_file('a', ROOM + SOURCES['a'] + SOURCES['b'] + _tot('sum'))
        self.load_from_files()
        self.write_file('b', ROOM + SOURCES['c'])

        result = self.items.sync_new_items()
        self.set_values('sum')

        self.assertEqual(('room.c', 'room.c.val'), result.created)
        self.assertEqual(expected, (self.tot().property.eval, self.tot()()))


if __name__ == '__main__':
    unittest.main()
