#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
# Copyright 2016-2025   Martin Sinn                         m.sinn@gmx.de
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
Attribute-parsing helpers extracted from lib/item/item.py: parse_eval_attribute,
parse_eval_trigger_list_attribute, parse_hysteresis_input_attribute,
parse_hysteresis_xx_threshold_attribute, parse_on_xx_list_attribute,
parse_cycle_attribute, parse_autotimer_attribute, build_trigger_condition_eval.

Path resolution goes through Item's existing public/delegate API
(get_absolutepath, get_stringwithabsolutepathes, _split_destitem_from_value)
- no extra proxies needed.

parse_cycle_attribute/parse_autotimer_attribute take compat_default as an
argument (supplied by the item.py delegate, which reads the module-level
ATTRIB_COMPAT_DEFAULT) rather than importing it directly, to avoid a
circular import. The compat value split_duration_value_string returns is
intentionally discarded by both - unused further in parsing.
"""

import inspect
import logging

from lib.constants import (
    ATTRIBUTE_SEPARATOR,
    KEY_HYSTERESIS_UPPER_THRESHOLD,
    KEY_HYSTERESIS_LOWER_THRESHOLD,
    KEY_ON_CHANGE,
    KEY_CONDITION,
    REF_BASE_KEYS,
)

from ..helpers import split_duration_value_string
from lib.model.smartplugin import SmartPlugin

logger = logging.getLogger('lib.item')

# Names reserved by convention even when they aren't (yet) a real attribute
# on the object they'd collide with — e.g. 'get' is only dynamically bound
# for dict-type items (see DictHandler), so hasattr() can't reliably detect
# it at item-construction time, before the item's type has been resolved.
RESERVED_ITEM_NAMES = {'get'}

_MISSING = object()


def check_item_name_collision(sh, objects_to_check, leaf_attr, path):
    """
    Check whether creating an item named *leaf_attr* (full path *path*)
    would collide with an existing attribute on any of *objects_to_check*
    — e.g. an existing sibling item, an Item class member/property, or,
    for top-level items, an attribute of the smarthome object itself
    (both get the item set as an attribute on construction, see
    Items._construct_and_link()) — or with RESERVED_ITEM_NAMES.

    An item shadowing a plugin available as ``sh.<section>`` (e.g.
    ``sh.arduino`` for the plugin section ``arduino``) is not treated as a
    collision: that access is only a deprecated alias
    (see lib/pluginalias.py), not because anything depends on the
    item tree staying clear of those names, so flagging it would block
    item names a user could otherwise reasonably choose.

    Behavior is gated by ``sh._ignore_item_collision``: if it is True,
    logs a warning and returns False (construction/move proceeds
    anyway); if False (the default), logs a warning and returns True
    (the caller must not construct the item, and must drop the item's
    whole subtree along with it, since none of its own children get
    constructed either if the item itself is never created).

    :param sh: The smarthome object (for the ``_ignore_item_collision`` flag)
    :param objects_to_check: Objects the new item would be set as an attribute on
    :param leaf_attr: The item's own (last path segment) name
    :param path: Full path of the item, for the log message
    :type objects_to_check: list
    :type leaf_attr: str
    :type path: str

    :return: True if the item must NOT be constructed/moved
    :rtype: bool
    """

    def _is_real_collision(obj):
        if obj is not sh:
            return hasattr(obj, leaf_attr)
        # static lookup, hasattr() would resolve the deprecated plugin alias and log a warning
        attr = inspect.getattr_static(sh, leaf_attr, _MISSING)
        return attr is not _MISSING and not isinstance(attr, SmartPlugin)

    collision = leaf_attr in RESERVED_ITEM_NAMES or any(_is_real_collision(obj) for obj in objects_to_check)
    if not collision:
        return False

    if sh._ignore_item_collision:
        logger.warning(f"Name of item '{path}' collides with an existing attribute. Unexpected behaviour might occur.")
        return False

    logger.warning(
        f"Name of item '{path}' collides with an existing attribute — item was NOT created. "
        f'Set sh._ignore_item_collision to True to create it anyway.'
    )
    return True


# ---------------------------------------------------------------------------
# Eval attribute
# ---------------------------------------------------------------------------


def parse_eval_attribute(item, attribute_name, value):
    """
    Parse and store the ``eval`` attribute on *item*.

    If *value* is an empty string the eval expression is cleared.
    Otherwise relative ``sh.`` paths are expanded to absolute item paths.

    :param item:           ``Item`` instance.
    :param attribute_name: Attribute key (used for logging in path resolution).
    :param value:          Raw attribute value from item configuration.
    """
    item._eval_magic = None
    if value == '':
        item._eval_unexpanded = ''
        item._eval = None
    else:
        item._eval_unexpanded = value
        value = item.get_stringwithabsolutepathes(value, 'sh.', '(', attribute_name)
        item._eval = value


# ---------------------------------------------------------------------------
# Eval trigger list attribute
# ---------------------------------------------------------------------------


def parse_eval_trigger_list_attribute(item, attribute_name, value):
    """
    Parse and store the ``eval_trigger`` attribute on *item*.

    A bare string is wrapped in a list; each path is expanded from
    relative to absolute.

    :param item:           ``Item`` instance.
    :param attribute_name: Attribute key.
    :param value:          Raw attribute value (string or list of strings).
    """
    if isinstance(value, str):
        value = [value]
    item._trigger_unexpanded = value
    expanded = []
    for path in value:
        expanded.append(item.get_absolutepath(path, attribute_name))
    item._trigger = expanded


# ---------------------------------------------------------------------------
# Hysteresis input attribute
# ---------------------------------------------------------------------------


def parse_hysteresis_input_attribute(item, attribute_name, value):
    """
    Parse and store the ``hysteresis_input`` attribute on *item*.

    The value (an item path, possibly relative) is expanded to an
    absolute path.

    :param item:           ``Item`` instance.
    :param attribute_name: Attribute key.
    :param value:          Raw attribute value.
    """
    item._hysteresis_input_unexpanded = value
    item._hysteresis_input = item.get_absolutepath(value, attribute_name)


# ---------------------------------------------------------------------------
# Hysteresis upper / lower threshold attribute
# ---------------------------------------------------------------------------


def parse_hysteresis_xx_threshold_attribute(item, attr, value):
    """
    Parse and store the upper or lower hysteresis threshold attribute.

    The *value* may optionally contain a timer separated by
    ``ATTRIBUTE_SEPARATOR``.  Both the threshold expression and the
    optional timer expression are expanded for relative ``sh.`` paths.

    :param item:  ``Item`` instance.
    :param attr:  Either ``KEY_HYSTERESIS_UPPER_THRESHOLD`` or
                  ``KEY_HYSTERESIS_LOWER_THRESHOLD``.
    :param value: Raw attribute value; a number is taken as the threshold alone.
    """
    if not isinstance(value, str) or value.find(ATTRIBUTE_SEPARATOR) == -1:
        threshold = item.get_stringwithabsolutepathes(value, 'sh.', '(', attr)
        timer = None
    else:
        threshold_unex, __, timer_unex = value.rpartition(ATTRIBUTE_SEPARATOR)
        threshold = item.get_stringwithabsolutepathes(threshold_unex.strip(), 'sh.', '(', attr)
        timer = item.get_stringwithabsolutepathes(timer_unex.strip(), 'sh.', '(', attr)

    if attr == KEY_HYSTERESIS_UPPER_THRESHOLD:
        item._hysteresis_upper_threshold = threshold
        item._hysteresis_upper_timer = timer
    elif attr == KEY_HYSTERESIS_LOWER_THRESHOLD:
        item._hysteresis_lower_threshold = threshold
        item._hysteresis_lower_timer = timer


# ---------------------------------------------------------------------------
# on_change / on_update list attribute
# ---------------------------------------------------------------------------


def parse_on_xx_list_attribute(item, attr, value):
    """
    Parse and store an ``on_change`` or ``on_update`` attribute.

    Each entry is optionally prefixed by a destination item path
    (``dest_item = eval_expression`` syntax).  Both paths and expressions
    are expanded from relative to absolute.

    :param item:  ``Item`` instance.
    :param attr:  Attribute name (``'on_change'`` or ``'on_update'``).
    :param value: Raw attribute value (string or list of strings).
    """
    if isinstance(value, str):
        value = [value]
    val_list = []
    val_list_unexpanded = []
    dest_var_list = []
    dest_var_list_unexp = []

    for val in value:
        # Separate destination item (if present: ``dest = expr`` syntax).
        dest_item, val = item._split_destitem_from_value(val)
        dest_item = dest_item.strip()
        if dest_item.startswith('sh.'):
            dest_item = dest_item[3:]
        dest_var_list_unexp.append(dest_item.strip())

        # Expand relative destination path.
        dest_item = item.get_absolutepath(dest_item.strip()).strip()

        val_list_unexpanded.append(val)
        val = item.get_stringwithabsolutepathes(val, 'sh.', '(', KEY_ON_CHANGE)
        val_list.append(val)
        dest_var_list.append(dest_item)

    setattr(item, '_' + attr + '_unexpanded', val_list_unexpanded)
    setattr(item, '_' + attr, val_list)
    setattr(item, '_' + attr + '_dest_var', dest_var_list)
    setattr(item, '_' + attr + '_dest_var_unexp', dest_var_list_unexp)


# ---------------------------------------------------------------------------
# Cycle attribute
# ---------------------------------------------------------------------------


def parse_cycle_attribute(item, attr, value, compat_default=''):
    """
    Parse and store the ``cycle`` attribute on *item*.

    The raw *value* is split into a time component and an optional value
    component; both are expanded for relative ``sh.`` references and
    stored as ``item._cycle_time`` / ``item._cycle_value``.

    The *compat_default* is forwarded to ``split_duration_value_string``
    and the returned ``compat`` token is discarded — it is not used in
    parsing.

    :param item:          ``Item`` instance.
    :param attr:          Attribute key (used for path resolution logs).
    :param value:         Raw attribute string.
    :param compat_default: Current ``ATTRIB_COMPAT_DEFAULT`` from ``item.py``
                           (passed by the delegate to avoid circular import).
    """
    cycle_time, cycle_value, _compat = split_duration_value_string(value, compat_default)
    item._cycle_time = item.get_stringwithabsolutepathes(cycle_time, 'sh.', '(', attr)
    item._cycle_value = item.get_stringwithabsolutepathes(cycle_value, 'sh.', '(', attr)


# ---------------------------------------------------------------------------
# Autotimer attribute
# ---------------------------------------------------------------------------


def parse_autotimer_attribute(item, attr, value, compat_default=''):
    """
    Parse and store the ``autotimer`` attribute on *item*.

    Analogous to :func:`parse_cycle_attribute` but populates
    ``item._autotimer_time`` / ``item._autotimer_value``.

    :param item:          ``Item`` instance.
    :param attr:          Attribute key.
    :param value:         Raw attribute string.
    :param compat_default: Current ``ATTRIB_COMPAT_DEFAULT`` from ``item.py``.
    """
    auto_time, auto_value, _compat = split_duration_value_string(value, compat_default)
    item._autotimer_time = item.get_stringwithabsolutepathes(auto_time, 'sh.', '(', attr)
    item._autotimer_value = item.get_stringwithabsolutepathes(auto_value, 'sh.', '(', attr)


# ---------------------------------------------------------------------------
# Trigger condition eval builder
# ---------------------------------------------------------------------------


def build_trigger_condition_eval(item, trigger_condition):
    """
    Build a Python boolean expression from the ``trigger_condition``
    attribute list.

    Each entry in *trigger_condition* is an OR-clause dict whose values
    are lists of AND conditions.  The function:

    * skips the special ``'value'`` key (handled elsewhere at eval time),
    * rewrites bare ``=`` to ``==`` (but not ``==``, ``<=``, ``>=``,
      ``=>``, ``=<``),
    * normalises ``true``/``false`` (case-insensitive) to Python
      ``True``/``False``,
    * expands relative ``sh.`` item references to absolute paths,
    * joins AND conditions with ``') and ('`` and OR clauses with
      ``') or ('``.

    :param item:              ``Item`` instance.
    :param trigger_condition: List of OR-clause dicts from item config.
    :return:                  Python boolean expression string.
    :rtype:                   str
    """
    wrk_eval = []
    for or_cond in trigger_condition:
        for ckey in or_cond:
            if ckey.lower() == 'value':
                # 'value' is handled separately at eval time — skip.
                pass
            else:
                and_cond = []
                for cond in or_cond[ckey]:
                    wrk = cond

                    # Rewrite bare ``=`` to ``==``, but guard compound
                    # operators (``==``, ``<=``, ``>=``, ``=>``, ``=<``).
                    if (
                        (wrk.find('=') != -1)
                        and (wrk.find('==') == -1)
                        and (wrk.find('<=') == -1)
                        and (wrk.find('>=') == -1)
                        and (wrk.find('=<') == -1)
                        and (wrk.find('=>') == -1)
                    ):
                        wrk = wrk.replace('=', '==')

                    # Normalise ``true`` / ``false`` → Python booleans.
                    p = wrk.lower().find('true')
                    if p != -1:
                        wrk = wrk[:p] + 'True' + wrk[p + 4 :]
                    p = wrk.lower().find('false')
                    if p != -1:
                        wrk = wrk[:p] + 'False' + wrk[p + 5 :]

                    # Expand relative item paths.
                    wrk = item.get_stringwithabsolutepathes(wrk, 'sh.', '(', KEY_CONDITION)

                    and_cond.append(wrk)

                wrk = ') and ('.join(and_cond)
                if len(or_cond[ckey]) > 1:
                    wrk = '(' + wrk + ')'
                wrk_eval.append(wrk)

                result = ') or ('.join(wrk_eval)

    if len(trigger_condition) > 1:
        result = '(' + result + ')'

    return result


# ---------------------------------------------------------------------------
# get_attribute_value
# ---------------------------------------------------------------------------


def parse_attribute_ref(attr_ref: str, current_attr: str):
    """
    Split an attribute reference of the form ``<levels>:<attr>`` into ancestor level and attribute name.

    ``<levels>`` is a run of dots: one dot = current item, two = parent, etc.
    An empty or ``.`` attribute part refers to *current_attr*.

    :param attr_ref:      Raw attribute value, e.g. ``..:foo`` or ``..:.``
    :param current_attr:  Attribute currently being processed
    :return:              ``(level, attr)`` or ``None`` if *attr_ref* is not a reference
    :rtype:               tuple | None
    """
    parts = attr_ref.strip().split(':')
    if len(parts) < 2:
        return None
    fromitem, fromattr = parts[0], parts[1]
    if not fromitem or not all(x == '.' for x in fromitem):
        return None
    if fromattr in ['', '.']:
        fromattr = current_attr
    return len(fromitem) - 1, fromattr


class PlaceholderChain:
    """
    The references whose values are being expanded while ``{<levels>:<attr>}`` placeholders of a text are replaced
    from left to right. A placeholder inside the value of one of them that names it again is a cycle.

    A position is given as the number of characters following it, which stays valid while the text before it changes.
    """

    def __init__(self, item, attr: str) -> None:
        """
        :param item: ``Item`` instance the text belongs to
        :param attr: name of the attribute holding the text
        """
        self._item = item
        self._attr = attr
        self._open: list[tuple[tuple[int, str], int]] = [((0, attr), 0)]

    def enter(self, ref: tuple[int, str], chars_after: int) -> bool:
        """
        Register that a placeholder is about to be replaced by its value.

        :param ref: the reference as returned by :func:`parse_attribute_ref`
        :param chars_after: number of characters following the placeholder
        :return: ``False`` if the placeholder is part of its own value; this is logged
        """
        self._open = [entry for entry in self._open if entry[1] <= chars_after]
        if any(open_ref == ref for open_ref, _ in self._open):
            logger.error(
                f"Item {self._item._path}, attribute {self._attr}: reference '{'.' * (ref[0] + 1)}:{ref[1]}' "
                'refers to itself, using an empty text instead'
            )
            return False
        self._open.append((ref, chars_after))
        return True


def expand_placeholders(item, attr: str, text: str) -> str:
    """
    Replace the ``{<levels>:<attr>}`` placeholders of a plugin-specific attribute by the referenced values.

    Placeholders in a referenced value are replaced too. One that leads back to itself becomes an empty text.

    :param item: ``Item`` instance the attribute belongs to
    :param attr: attribute name, including the trailing underscore
    :param text: attribute value
    :return: the value without placeholders
    """
    chain = PlaceholderChain(item, attr)
    while '{' in text:
        head, _, rest = text.partition('{')
        varname, closed, _ = rest.partition('{')[0].partition('}')
        if not closed:
            logger.warning(f"Item {item._path}, attribute {attr}: Invalid var definition - '}}' is missing")
            break
        tail = rest[len(varname) + 1 :]
        ref = parse_attribute_ref(varname, attr)
        if ref is None:
            value = varname
        elif chain.enter(ref, len(tail)):
            value = find_referenced_value(item, *ref)
        else:
            value = ''
        text = f'{head}{value}{tail}'
    return text


def find_base_text(item, attr: str, level: int):
    """
    Return the configured value of base text attribute *attr* on the ancestor *level* steps above *item*.

    :param item:   ``Item`` instance the walk starts at.
    :param attr:   One of ``REF_BASE_KEYS``.
    :param level:  Number of parent steps (0 = *item* itself).
    :return:       The configured value, or ``None`` if the ancestor does not exist or has none configured.
    """
    current = item
    for _ in range(level):
        if current._is_top_of_item_tree():
            return None
        current = current.return_parent()
    return current._base_text.get(attr)


def find_referenced_value(item, level: int, attr: str, default=''):
    """
    Return the value of *attr* on the ancestor *level* steps above *item* (0 = *item* itself).

    Base text attributes (``REF_BASE_KEYS``) are read from the configured base text, all other attributes
    from the plugin-specific attributes (``conf``).

    :param item:     ``Item`` instance the lookup starts at.
    :param level:    Number of parent steps.
    :param attr:     Attribute name.
    :param default:  Value returned if the ancestor does not exist or has no such attribute.
    :return:         Attribute value or *default*.
    """
    if attr in REF_BASE_KEYS:
        value = find_base_text(item, attr, level)
        return default if value is None else value
    return item.find_attribute(attr, default, level=level, strict=True)


def apply_base_text(item, config: dict) -> None:
    """
    Resolve attribute references and placeholders for the base text attributes (``REF_BASE_KEYS``) of *item*.

    A base text attribute is either a plain value, a reference (``..:attr``, ``.:attr``) or, written with a
    trailing underscore (``name_``), a text with ``{<levels>:<attr>}`` placeholders. References between the
    attributes of the same item are followed; a cycle or a reference to an unset attribute leaves the target
    unset. Unset attributes get their defaults (``name`` = item path, others ``None``). A dict value is a
    child item of that name, not the attribute.

    Reads the underscore forms from ``item.conf`` (and removes them there), so it has to run after the
    attribute loop of ``Item._apply_config``. Sets ``item._name``, ``item._description``, ``item._remark``
    and ``item._base_text``.

    :param item:    ``Item`` instance being configured.
    :param config:  Attribute configuration dict of *item*.
    """
    raw = {}
    for attr in REF_BASE_KEYS:
        template = item.conf.pop(attr + '_', None)
        if template is not None:
            raw[attr] = (str(template), True)
        elif attr in config and not isinstance(config[attr], dict):
            raw[attr] = (config[attr], False)

    done = {}
    active = set()

    def lookup(ref):
        level, fromattr = ref
        if level == 0:
            return resolve(fromattr) if fromattr in REF_BASE_KEYS else item.conf.get(fromattr)
        return find_referenced_value(item, level, fromattr, default=None)

    def expand(attr, text):
        chain = PlaceholderChain(item, attr + '_')
        while '{' in text:
            head, _, rest = text.partition('{')
            varname, closed, tail = rest.partition('}')
            if not closed:
                logger.warning(f"Item {item._path}, attribute {attr}_: Invalid var definition - '}}' is missing")
                break
            ref = parse_attribute_ref(varname, attr)
            if ref is None:
                value = varname
            else:
                value = lookup(ref) if chain.enter(ref, len(tail)) else None
            text = head + ('' if value is None else str(value)) + tail
        return text

    def resolve(attr):
        if attr in done:
            return done[attr]
        if attr in active or attr not in raw:
            return None
        active.add(attr)
        value, is_template = raw[attr]
        if is_template:
            value = expand(attr, value)
        elif isinstance(value, str):
            ref = parse_attribute_ref(value, attr)
            if ref is not None:
                value = lookup(ref)
        active.discard(attr)
        done[attr] = value
        return value

    for attr in REF_BASE_KEYS:
        value = resolve(attr)
        if value is not None:
            item._base_text[attr] = value
    item._name = item._base_text.get('name', item._path)
    item._description = item._base_text.get('description')
    item._remark = item._base_text.get('remark')


def get_attribute_value(
    item, attr_ref: str, current_attr: str, default: str = '', ignore_current_item: bool = False
) -> str:
    """
    Resolve a relative attribute reference to its value.

    If *attr_ref* contains a colon (``item:attr`` syntax) the referenced
    attribute is looked up on an ancestor item.  A leading run of dots in the
    item-part selects the ancestor level (one dot = current item, two dots =
    parent, etc.).

    When *ignore_current_item* is ``True`` and the item part resolves to the
    current item, the raw *attr_ref* is returned unchanged — used to break
    infinite loops during attribute expansion.

    :param item:               ``Item`` instance.
    :param attr_ref:           Raw attribute reference string.
    :param current_attr:       Name of the attribute currently being processed
                               (used as fallback attr name when the colon
                               syntax omits the attribute part).
    :param default:            Value returned when the attribute is not found.
    :param ignore_current_item: Skip resolution for the current item.
    :return:                   Resolved value string (or *attr_ref* unchanged).
    :rtype:                    str
    """
    ref = parse_attribute_ref(attr_ref, current_attr)
    if ref is None:
        return attr_ref
    level, fromattr = ref
    if level == 0 and ignore_current_item:
        return attr_ref
    return find_referenced_value(item, level, fromattr, default)


# ---------------------------------------------------------------------------
# build_on_xx_list
# ---------------------------------------------------------------------------


def build_on_xx_list(on_dest_list, on_eval_list):
    """
    Reconstruct an ``on_change``/``on_update`` attribute list from its
    split destination and eval components.

    Each entry is either plain ``eval`` (when *on_dest* is empty) or
    ``dest = eval``.  Both scalar and list inputs are supported.

    Called from ``lib/item/property.py`` to reconstruct the human-readable
    attribute value from the parsed internal representation.

    :param on_dest_list: Destination item path(s) — string or list of strings.
    :param on_eval_list: Eval expression(s) — string or list of strings.
    :return:             List of formatted ``on_xx`` strings.
    :rtype:              list
    """
    on_list = []
    if on_dest_list is not None:
        if isinstance(on_dest_list, list):
            for on_dest, on_eval in zip(on_dest_list, on_eval_list):
                if on_dest != '':
                    on_list.append(on_dest.strip() + ' = ' + on_eval)
                else:
                    on_list.append(on_eval)
        else:
            if on_dest_list != '':
                on_list.append(on_dest_list + ' = ' + on_eval_list)
            else:
                on_list.append(on_eval_list)
    return on_list


# ---------------------------------------------------------------------------
# init_prerun
# ---------------------------------------------------------------------------


MAGIC_EVAL_KEYWORDS = ('and', 'or', 'sum', 'avg', 'max', 'min')


def _match_trigger_items(item, items_instance, warn=False):
    """
    Return the live items matched by the ``eval_trigger`` patterns of *item*, pattern by pattern in order.

    An item matched by several patterns is listed once, at its first occurrence.

    :param item: ``Item`` instance with ``_trigger`` set.
    :param items_instance: the ``Items`` singleton, which provides the pattern matching.
    :param warn: log a warning for every pattern that matches no item while *item* has an eval.
    :return: the matched items without duplicates.
    """
    matched = []
    for trigger in item._trigger:
        found = items_instance.match_items(trigger)
        if warn and not found and item._eval:
            logger.warning(f"item '{item._path}': trigger item '{trigger}' not found for function '{item._eval}'")
        for candidate in found:
            _append_once(matched, candidate)
    return matched


def build_magic_eval(keyword, trigger_items):
    """
    Build the Python expression a magic eval keyword stands for.

    :param keyword: one of :data:`MAGIC_EVAL_KEYWORDS`.
    :param trigger_items: the ``Item`` objects the expression combines, in order.
    :return: the expression over ``sh.<id>()`` calls of *trigger_items*.
    """
    items_expr = ['sh.' + str(x.id()) + '()' for x in trigger_items]
    if keyword == 'and':
        return ' and '.join(items_expr)
    if keyword == 'or':
        return ' or '.join(items_expr)
    if keyword == 'sum':
        return ' + '.join(items_expr)
    if keyword == 'avg':
        return '({0})/{1}'.format(' + '.join(items_expr), len(items_expr))
    if keyword == 'max':
        return 'max({0})'.format(','.join(items_expr))
    if keyword == 'min':
        return 'min({0})'.format(','.join(items_expr))
    raise ValueError(f'not a magic eval keyword: {keyword!r}')


def init_prerun(item):
    """
    Wire up eval triggers and hysteresis triggers before the first item run.

    Called from ``Items.load_itemdefinitions`` after all items are loaded
    so that cross-item references (``eval_trigger``, ``hysteresis_input``)
    can be resolved.

    For each trigger path in ``item._trigger``:
    - Matches live Item objects via the Items singleton.
    - Warns if no match is found.
    - Appends *item* to each match's ``_items_to_trigger`` list (excluding
      self-references).
    - Rewrites the magic eval keywords ``and``, ``or``, ``sum``, ``avg``,
      ``max``, ``min`` into proper Python expressions over the trigger items
      (:func:`build_magic_eval`) and remembers the keyword in ``item._eval_magic``.

    For ``hysteresis_input``:
    - Looks up the triggering item.
    - Appends *item* to ``_hysteresis_items_to_trigger`` on that item.

    :param item: ``Item`` instance.
    """
    from lib.item.items import Items

    items_instance = Items.get_instance()

    if item._trigger:
        _items = _match_trigger_items(item, items_instance, warn=True)
        for triggered in _items:
            if triggered != item:
                triggered._items_to_trigger.append(item)
        if item._eval in MAGIC_EVAL_KEYWORDS:
            item._eval_magic = item._eval
            item._eval = build_magic_eval(item._eval_magic, _items)

    if item._hysteresis_input:
        triggering_item = items_instance.return_item(item._hysteresis_input)
        if triggering_item is None:
            logger.error(
                f"item '{item._path}': trigger item '{item._hysteresis_input}' not found for function 'hysteresis'"
            )
        else:
            if triggering_item != item:
                if item._hysteresis_log:
                    logger.notice(f'_init_prerun: Adding to triggering_item {item}')
                triggering_item._hysteresis_items_to_trigger.append(item)


def wire_incoming_triggers(item, new_items, items_instance):
    """
    Wire the triggers of *item* to those *new_items* its patterns match.

    *item* is initialized already and is not part of *new_items*. Its ``eval_trigger`` patterns (same matching
    as in :func:`init_prerun`) and its ``hysteresis_input`` are resolved against *new_items* only; each matched
    new item gets *item* appended to its trigger list unless it is listed there already.

    :param item: ``Item`` instance outside *new_items*.
    :param new_items: the items created after *item* was initialized.
    :param items_instance: the ``Items`` singleton, which provides the pattern matching.
    :return: True if an ``eval_trigger`` pattern of *item* matched one of *new_items*.
    """
    gained_match = False
    for trigger in item._trigger or ():
        for triggering in items_instance._filter_by_pattern(trigger, new_items):
            _append_once(triggering._items_to_trigger, item)
            gained_match = True
    if gained_match:
        refresh_magic_eval(item, items_instance)

    if item._hysteresis_input:
        for triggering in new_items:
            if triggering._path == item._hysteresis_input:
                _append_once(triggering._hysteresis_items_to_trigger, item)
    return gained_match


def refresh_magic_eval(item, items_instance) -> None:
    """
    Build the eval of an item with a magic eval keyword from the items its trigger patterns match now.

    :param item: ``Item`` instance; nothing is done if its eval is no magic eval keyword.
    :param items_instance: the ``Items`` singleton, which provides the pattern matching.
    """
    if item._eval_magic and item._trigger:
        item._eval = build_magic_eval(item._eval_magic, _match_trigger_items(item, items_instance))


def _append_once(targets, item):
    """Append *item* to the list *targets* unless that very item is in it already."""
    if not any(target is item for target in targets):
        targets.append(item)
