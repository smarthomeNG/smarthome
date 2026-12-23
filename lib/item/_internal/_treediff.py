#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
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

"""
Types for syncing the item files on disk into the live item tree.

A sync re-parses all item files, diffs the result against the live tree (``ItemTreeDiff``) and creates the
items that are new (``ItemSyncResult``). Changed and removed items are only reported.
"""

import hashlib
import json
from collections import OrderedDict
from collections.abc import Collection, Iterator, Mapping
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Protocol, TypeAlias

from lib.config import normalize_attr_value

AttrValue: TypeAlias = str | list[object]
"""Normalized attribute value: scalars are ``str``, lists are kept as parsed."""


class ItemChangeKind(StrEnum):
    """How an item differs between the item files and the live tree."""

    NEW = 'new'
    CHANGED = 'changed'
    REMOVED = 'removed'


@dataclass(frozen=True)
class AttributeDelta:
    """
    Difference of one attribute of a changed item.

    ``None`` means the attribute is absent; normalized values are never ``None``.
    """

    name: str
    old: AttrValue | None
    new: AttrValue | None


@dataclass(frozen=True)
class ItemChange:
    """
    One difference between the item files and the live tree.

    ``attributes`` is filled for ``CHANGED`` only; ``descendants`` for ``NEW`` and ``REMOVED``, which are
    reported at the root of the affected subtree and list the paths below it.
    """

    path: str
    kind: ItemChangeKind
    attributes: tuple[AttributeDelta, ...] = ()
    descendants: tuple[str, ...] = ()


@dataclass(frozen=True)
class ItemFileError:
    """A problem found while parsing the item files: the file, what is wrong and the item path, if known."""

    filename: str
    message: str
    path: str | None = None


@dataclass(frozen=True)
class ParsedItemTree:
    """Item tree merged from all item files, with the errors found while parsing them."""

    conf: OrderedDict
    errors: tuple[ItemFileError, ...]


@dataclass(frozen=True)
class ItemTreeDiff:
    """
    Differences between the parsed item files and the live tree.

    ``digest`` is the sha256 over the canonical JSON of ``changes`` and ``errors``; it identifies the diff
    a user has seen.
    """

    changes: tuple[ItemChange, ...]
    errors: tuple[ItemFileError, ...]
    digest: str

    def of_kind(self, kind: ItemChangeKind) -> tuple[ItemChange, ...]:
        """Return the changes of the given kind, in their original order."""
        return tuple(change for change in self.changes if change.kind == kind)


@dataclass(frozen=True)
class ItemCreateError:
    """An item that could not be constructed or initialized."""

    path: str
    message: str


@dataclass(frozen=True)
class ItemSyncResult:
    """
    Outcome of applying a sync.

    ``not_created`` lists the paths the diff announced that did not come into existence.
    """

    created: tuple[str, ...]
    not_created: tuple[str, ...]
    errors: tuple[ItemCreateError, ...]


class ItemTreeChangedError(Exception):
    """
    The diff to apply differs from the one the caller has seen.

    ``expected`` is the digest the caller passed, ``actual`` the digest of the diff computed under the lock.
    """

    def __init__(self, expected: str, actual: str):
        super().__init__(f'Item files changed since the sync was planned (expected digest {expected}, found {actual})')
        self.expected = expected
        self.actual = actual


class ItemTreeParseError(Exception):
    """The item files contain errors, so no sync is possible; ``errors`` lists them."""

    def __init__(self, errors: tuple[ItemFileError, ...]):
        super().__init__(
            f'Item files contain {len(errors)} error(s): ' + '; '.join(f'{e.filename}: {e.message}' for e in errors)
        )
        self.errors = errors


class LiveItemView(Protocol):
    """What ``diff_item_tree()`` needs to know about the live item tree."""

    def get_source_config(self, path: str) -> Mapping[str, AttrValue] | None:
        """Return the normalized config the live item at *path* was built from, ``None`` if there is no such item."""
        ...

    def iter_file_items(self) -> Iterator[str]:
        """Yield the paths of the live items that originate from an item file (not runtime or plugin items)."""
        ...


def _parent_path(path: str) -> str:
    """Return the path of the parent item, ``''`` for a top-level item."""
    return path.rpartition('.')[0]


def parsed_items(conf: Mapping[str, object]) -> dict[str, Mapping[str, object]]:
    """Return ``{path: node}`` for every item of a parsed tree, parents before their children."""
    found: dict[str, Mapping[str, object]] = {}

    def walk(prefix: str, node: Mapping[str, object]) -> None:
        for name, value in node.items():
            if isinstance(value, Mapping):
                path = f'{prefix}.{name}' if prefix else name
                found[path] = value
                walk(path, value)

    walk('', conf)
    return found


def _new_changes(parsed_paths: Collection[str], live: LiveItemView) -> list[ItemChange]:
    """Return a ``NEW`` change for each topmost parsed item that is not live, listing the parsed paths below it."""
    new_paths = {path for path in parsed_paths if live.get_source_config(path) is None}
    return [
        ItemChange(
            path, ItemChangeKind.NEW, descendants=tuple(sorted(p for p in new_paths if p.startswith(path + '.')))
        )
        for path in new_paths
        if _parent_path(path) not in new_paths
    ]


def _removed_changes(parsed_paths: Collection[str], live: LiveItemView) -> list[ItemChange]:
    """Return a ``REMOVED`` change for each topmost live file item that is not parsed, listing those below it."""
    removed = {path for path in live.iter_file_items() if path not in parsed_paths}
    below: dict[str, list[str]] = {}
    for path in removed:
        parts = path.split('.')
        ancestors = ('.'.join(parts[:depth]) for depth in range(1, len(parts) + 1))
        root = next(candidate for candidate in ancestors if candidate in removed)
        below.setdefault(root, [])
        if root != path:
            below[root].append(path)
    return [ItemChange(root, ItemChangeKind.REMOVED, descendants=tuple(sorted(paths))) for root, paths in below.items()]


def _parsed_attributes(node: Mapping[str, object]) -> dict[str, AttrValue]:
    """Return the normalized attributes of a parsed item: its values without child items and ``_filename``."""
    return {
        name: normalize_attr_value(value)
        for name, value in node.items()
        if name != '_filename' and not isinstance(value, Mapping)
    }


def _changed_items(items: Mapping[str, Mapping[str, object]], live: LiveItemView) -> list[ItemChange]:
    """Return a ``CHANGED`` change, with attribute deltas, for each parsed item whose live source config differs."""
    changes = []
    for path, node in items.items():
        old = live.get_source_config(path)
        if old is None:
            continue
        new = _parsed_attributes(node)
        deltas = tuple(
            AttributeDelta(str(name), old.get(name), new.get(name))
            for name in sorted(old.keys() | new.keys(), key=str)
            if old.get(name) != new.get(name)
        )
        if deltas:
            changes.append(ItemChange(path, ItemChangeKind.CHANGED, attributes=deltas))
    return changes


def _canonical_digest(changes: tuple[ItemChange, ...], errors: tuple[ItemFileError, ...]) -> str:
    """Return the sha256 hex digest over the canonical JSON of *changes* and *errors*."""
    payload = {'changes': [asdict(c) for c in changes], 'errors': [asdict(e) for e in errors]}
    text = json.dumps(payload, sort_keys=True, separators=(',', ':'), default=str)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def diff_item_tree(parsed: ParsedItemTree, live: LiveItemView) -> ItemTreeDiff:
    """
    Diff a parsed item tree against the live item tree.

    - ``NEW``: parsed item that is not live; only the topmost one of a new subtree, with the parsed paths below it.
    - ``CHANGED``: item on both sides whose parsed attributes differ from the live item's source config.
    - ``REMOVED``: live file item that is not parsed; only the topmost one of a vanished subtree, with the
      removed file items below it. Live items that do not originate from an item file are never removed.

    Parsed attributes are the non-child values of an item except ``_filename``, normalized like the live
    snapshot. Unchanged items are not listed. Changes are ordered by path, so equal trees give equal digests.

    :param parsed: item files parsed by ``Items._parse_item_tree()``; its errors are copied to the result
    :param live: the live item tree
    :return: the differences with a digest identifying them
    """
    items = parsed_items(parsed.conf)
    changes = _new_changes(items.keys(), live) + _changed_items(items, live) + _removed_changes(items.keys(), live)
    ordered = tuple(sorted(changes, key=lambda c: (c.path, c.kind.value)))
    return ItemTreeDiff(ordered, parsed.errors, _canonical_digest(ordered, parsed.errors))
