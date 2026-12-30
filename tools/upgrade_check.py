#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Finds (and with ``--fix`` repairs) configuration that does not work with SmartHomeNG 2.0.

The checks look at the user configuration of one installation (``etc/plugin.yaml``, the item, struct, logic,
function and scene files). Without ``--fix`` nothing is changed. With ``--fix`` every changed file is first
copied to ``etc/upgrade_check_backup/<timestamp>/``.

Checks:

``instances``
    Plugin instance names: since 2.0 the name of a ``plugin.yaml`` section is the instance name of a plugin
    that is used by several sections. A section without ``instance:`` gets ``instance: default`` so that it
    keeps the empty instance; item attributes ``attr@old`` are renamed to the new instance name. Skipped when
    ``etc/smarthome.yaml`` sets ``legacy_instances``: then the instance names do not change with the upgrade.
``item-instance``
    The item attribute ``instance`` (a ``plugin.yaml`` section name or a list of them) is inherited by the child
    items and binds the attributes of the plugin whose section it names; before, only structs used it. A plugin
    attribute without ``@<instance>`` under an ``instance`` that names a section other than the unnamed instance of
    its plugin gets ``@<section of the unnamed instance>``, so that it keeps its binding. An ``instance`` that holds
    the instance name of 1.x is renamed to the section name, one that names no section is reported. Skipped when ``etc/smarthome.yaml`` sets
    ``legacy_instances``.
``plugin-alias``
    ``sh.<section>`` accesses to plugins become ``sh.plugins.<section>``.
``plugin-class``
    ``class_name`` / ``class_path`` in ``plugin.yaml`` become ``plugin_name`` (and ``plugin_version``).
``removed-api``
    Methods of the ``sh`` object that are removed (``sh.return_item()``, ``sh.now()``, ``sh.base_dir``, ...).
``scenes``
    Scene definitions in the old ``.conf`` format become ``.yaml`` files.
``conf-files``
    Item and ``etc`` configuration files in the old ``.conf`` format, which are no longer read.
``module-params``
    Parameters in ``etc/module.yaml`` that modules no longer have.
``multiline``
    Values in item and struct files that span several lines (plain, quoted or folded): SmartHomeNG 2.0 joins
    their lines with a space, as YAML defines it; before, they were joined without one.
``password-hash``
    Unsalted SHA-512 password hashes (http module, cli plugin) become salted hashes of the old hash
    (``pbkdf2_sha256_sha512$...``); the passwords stay the same.
``yaml-1.1``
    Configuration files that start with ``%YAML 1.1``: the directive is dropped, so that the file is read as YAML 1.2
    like files without directive. Values that YAML 1.2 reads differently are reported: ``yes``/``no``/``on``/``off``
    become ``true``/``false``, strings that YAML 1.2 would read as numbers (``0049123``, ``08``) are quoted. A file with
    a value or key whose meaning has to be decided (``12:30`` is 750 in YAML 1.1, ``010`` is 8, ``N`` is false, a key
    ``on`` is the boolean true) is not changed.
"""

import argparse
import ast
import csv
import dataclasses
import functools
import io
import json
import re
import shutil
import sys
import time
import tokenize
import warnings
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Protocol

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import lib.shyaml as shyaml  # noqa: E402
from lib.utils import Utils  # noqa: E402
from ruamel import yaml as ruamel_yaml  # noqa: E402
from ruamel.yaml.nodes import MappingNode, ScalarNode, SequenceNode  # noqa: E402
from ruamel.yaml.scalarstring import DoubleQuotedScalarString  # noqa: E402

BACKUP_DIR = 'upgrade_check_backup'

#: removed ``sh`` methods and the sub-object that replaces them
SH_METHOD_HOMES: dict[str, str] = {
    **dict.fromkeys(('add_item', 'return_item', 'return_items', 'match_items', 'find_items', 'find_children'), 'items'),
    **dict.fromkeys(('return_modules', 'get_module'), 'modules'),
    'return_plugins': 'plugins',
    **dict.fromkeys(('reload_logics', 'return_logic', 'return_logics'), 'logics'),
    **dict.fromkeys(('now', 'tzinfo', 'utcnow', 'utcinfo', 'runtime'), 'shtime'),
}


#: top level items that the core itself creates (``lib/env/*.yaml``)
CORE_TOP_LEVEL_ITEMS = frozenset({'env'})


@functools.lru_cache(maxsize=1)
def smarthome_attribute_names() -> frozenset[str]:
    """Names of the class members and instance attributes of ``SmartHome``, read from ``lib/smarthome.py``."""
    tree = ast.parse((Path(__file__).resolve().parent.parent / 'lib' / 'smarthome.py').read_text(encoding='utf-8'))
    smarthome = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'SmartHome')
    names = set()
    for node in smarthome.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names |= {t.id for t in node.targets if isinstance(t, ast.Name)}
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    for node in ast.walk(smarthome):
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
            if isinstance(node.value, ast.Name) and node.value.id == 'self':
                names.add(node.attr)
    return frozenset(n for n in names if not n.startswith('__'))


def reserved_sh_names() -> frozenset[str]:
    """Names a plugin section cannot claim on ``sh``: members of ``SmartHome``, removed methods, core items."""
    return smarthome_attribute_names() | SH_METHOD_HOMES.keys() | CORE_TOP_LEVEL_ITEMS


#: removed ``sh.tools`` functions that have no automatic replacement, with the hint what to use
SH_TOOLS_HINTS: dict[str, str] = {
    'ping': "Network.ping(host) from 'lib.network'",
    'dewpoint': "Utils.dewpoint(t, rf) from 'lib.utils'",
    'rel2abs': "Utils.rel2abs(t, rf) from 'lib.utils'",
    'abs2rel': "Utils.abs2rel(t, ah) from 'lib.utils'",
    'fetch_url': "Http().get_binary(url, require_ok=True) from 'lib.network'",
    'dt2ts': 'dt.timestamp()',
    'dt2js': 'dt.timestamp() * 1000',
}


#: removed ``sh.tools`` functions that have an equal replacement of the same name: function -> class
SH_TOOLS_REPLACEMENTS: dict[str, str] = {'ping': 'Network', 'dewpoint': 'Utils', 'rel2abs': 'Utils', 'abs2rel': 'Utils'}

#: module providing the classes of ``SH_TOOLS_REPLACEMENTS``
SH_TOOLS_MODULES: dict[str, str] = {'Network': 'lib.network', 'Utils': 'lib.utils'}


def sh_tools_message(function: str) -> str:
    """Finding message for a removed ``sh.tools.<function>`` that is not replaced automatically."""
    return f'sh.tools.{function}: use {SH_TOOLS_HINTS.get(function, "lib.utils / lib.network")}'


#: parameters removed from modules, by module name, with what replaces them
REMOVED_MODULE_PARAMS: dict[str, dict[str, str]] = {
    'admin': {
        'websocket_host': 'no longer used: the admin interface gets its live data from /api/stream; remove it',
        'websocket_port': 'no longer used: the admin interface gets its live data from /api/stream; remove it',
        'pypi_timeout': 'no longer used; remove it',
    }
}

#: password hash parameters: (configuration file, name key, module/plugin name, parameter)
PASSWORD_HASH_PARAMS: tuple[tuple[str, str, str, str], ...] = (
    ('module.yaml', 'module_name', 'http', 'hashed_password'),
    ('module.yaml', 'module_name', 'http', 'service_hashed_password'),
    ('plugin.yaml', 'plugin_name', 'cli', 'hashed_password'),
)


@dataclass(frozen=True)
class Finding:
    """One problem found in the configuration."""

    checker: str
    path: Path
    message: str
    line: int | None = None
    #: the change can be made by ``--fix``
    fixable: bool = True
    #: the change has been made
    fixed: bool = False

    def as_dict(self, base: Path) -> dict:
        """The finding as a JSON serializable dict, with the path relative to *base*."""
        try:
            path = str(self.path.relative_to(base))
        except ValueError:
            path = str(self.path)
        return {
            'checker': self.checker,
            'path': path,
            'line': self.line,
            'message': self.message,
            'fixable': self.fixable,
            'fixed': self.fixed,
        }


class Project:
    """
    The configuration of one SmartHomeNG installation

    :param base: base directory of the installation
    """

    def __init__(self, base: Path):
        self.base = base
        self.etc = base / 'etc'
        self.plugins_dir = base / 'plugins'
        self._stamp = time.strftime('%Y%m%d-%H%M%S')
        self._backed_up: set[Path] = set()

    @property
    def plugin_yaml(self) -> Path:
        """Path of the plugin configuration."""
        return self.etc / 'plugin.yaml'

    @property
    def smarthome_yaml(self) -> Path:
        """Path of the core configuration."""
        return self.etc / 'smarthome.yaml'

    @property
    def module_yaml(self) -> Path:
        """Path of the module configuration."""
        return self.etc / 'module.yaml'

    def config_dir(self, name: str) -> Path:
        """The directory below ``etc`` if it exists, else the legacy directory in the base directory."""
        below_etc = self.etc / name
        return below_etc if below_etc.is_dir() else self.base / name

    def files(self, directory: str, pattern: str) -> list[Path]:
        """The files matching *pattern* in a configuration directory, sorted."""
        return sorted(self.config_dir(directory).glob(pattern))

    def item_files(self) -> list[Path]:
        """Item and struct definition files."""
        return self.files('items', '*.yaml') + self.files('structs', '*.yaml')

    def code_files(self) -> list[Path]:
        """Python files of logics and user functions."""
        return self.files('logics', '*.py') + self.files('functions', '*.py')

    def backup(self, path: Path) -> None:
        """Copy *path* to the backup directory, once per run."""
        if path in self._backed_up or not path.exists():
            return
        self._backed_up.add(path)
        try:
            relative = path.relative_to(self.base)
        except ValueError:
            relative = Path(path.name)
        target = self.etc / BACKUP_DIR / self._stamp / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)

    def write_text(self, path: Path, text: str) -> None:
        """Write *text* to *path* after backing up the old content."""
        self.backup(path)
        path.write_text(text, encoding='utf-8', errors='surrogateescape')

    def remove(self, path: Path) -> None:
        """Delete *path* after backing it up."""
        self.backup(path)
        path.unlink()

    def save_sections(self, path: Path, sections: Mapping) -> None:
        """Write configuration sections loaded with :func:`load_sections` back to *path* after backing it up."""
        self.backup(path)
        shyaml.yaml_save_roundtrip(str(path), sections, create_backup=False)


class Checker(Protocol):
    """A check of the configuration; checkers register themselves with :func:`register`."""

    name: ClassVar[str]
    description: ClassVar[str]

    def run(self, project: Project, fix: bool) -> list[Finding]:
        """Find the problems; with *fix* also repair them and report them as fixed."""
        ...


CHECKERS: dict[str, Checker] = {}


def register(cls: type) -> type:
    """Class decorator adding an instance of a checker class to :data:`CHECKERS`."""
    CHECKERS[cls.name] = cls()
    return cls


#: YAML 1.1 (files starting with '%YAML 1.1') and YAML 1.2 (files without directive)
YAML_VERSIONS = ((1, 1), None)

_SCALAR_READERS: dict = {}

#: a '%YAML 1.1' directive line
YAML_11_DIRECTIVE = re.compile(r'^%YAML[ \t]+1\.1[ \t]*(#.*)?\r?\n', re.MULTILINE)


def read_scalar(token: str, version: tuple[int, int] | None):
    """
    What a plain (unquoted) scalar reads as in the given YAML version

    :param version: ``(1, 1)`` for YAML 1.1, None for YAML 1.2
    :return: the value; the token itself if it cannot be read alone
    """
    reader = _SCALAR_READERS.get(version)
    if reader is None:
        reader = ruamel_yaml.YAML(typ='safe')
        if version is not None:
            reader.version = version
        _SCALAR_READERS[version] = reader
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            return reader.load(token)
    except Exception:
        return token


def read_text(path: Path) -> str:
    """The text of a file."""
    return path.read_text(encoding='utf-8', errors='surrogateescape')


def load_sections(path: Path) -> dict[str, dict] | None:
    """The sections of a configuration file (round trip), or None if it does not exist or is not readable."""
    if not path.is_file():
        return None
    try:
        return shyaml.yaml_load_roundtrip(str(path), raise_on_error=True)
    except Exception:
        return None


def load_plugin_sections(project: Project) -> dict[str, dict] | None:
    """The sections of ``plugin.yaml``, or None if the file does not exist or is not readable."""
    return load_sections(project.plugin_yaml)


def is_enabled(section: Mapping) -> bool:
    """False if the section is switched off with ``plugin_enabled: false``."""
    return str(section.get('plugin_enabled', True)).strip().lower() not in ('false', '0', 'no', 'off')


def enabled_sections(sections: Mapping) -> dict[str, Mapping]:
    """The enabled plugin sections by name; entries that are not mappings are skipped."""
    return {name: s for name, s in sections.items() if isinstance(s, Mapping) and is_enabled(s)}


def plugin_name_of(section: Mapping) -> str:
    """The lowercase plugin name of a section."""
    return str(section.get('plugin_name') or '').strip().lower()


def code_tokens(text: str) -> list[tokenize.TokenInfo]:
    """The Python tokens of *text*, without whitespace and comments."""
    ignored = {tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.COMMENT, tokenize.ENDMARKER}
    return [t for t in tokenize.generate_tokens(io.StringIO(text).readline) if t.type not in ignored]


def sh_accesses(tokens: list[tokenize.TokenInfo]) -> Iterator[tuple[int, list[tokenize.TokenInfo]]]:
    """Yield the index of every ``sh`` name token (not preceded by a dot) with the tokens of its attribute chain."""
    for i, token in enumerate(tokens):
        if token.type != tokenize.NAME or token.string != 'sh':
            continue
        if i > 0 and tokens[i - 1].string == '.':
            continue
        chain = []
        j = i + 1
        while j + 1 < len(tokens) and tokens[j].string == '.' and tokens[j + 1].type == tokenize.NAME:
            chain.append(tokens[j + 1])
            j += 2
        if chain:
            yield i, chain


def apply_edits(text: str, edits: Iterable[tuple[int, int, int, str]]) -> str:
    """
    Apply replacements to *text*

    :param edits: ``(row, start column, end column, replacement)``; rows count from 1
    """
    lines = text.splitlines(keepends=True)
    for row, start, end, replacement in sorted(edits, reverse=True):
        line = lines[row - 1]
        lines[row - 1] = line[:start] + replacement + line[end:]
    return ''.join(lines)


def parse_python(text: str) -> ast.Module | None:
    """The syntax tree of Python code, or None if it does not parse."""
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        try:
            return ast.parse(text)
        except (SyntaxError, ValueError):
            return None


def import_line(tree: ast.Module) -> int:
    """Index of the line before which new top level imports go: after the docstring and ``__future__`` imports."""
    body, last, i = tree.body, 0, 0
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        if isinstance(body[0].value.value, str):
            last, i = body[0].end_lineno or 0, 1
    while i < len(body) and isinstance(body[i], ast.ImportFrom) and body[i].module == '__future__':
        last, i = body[i].end_lineno or 0, i + 1
    if last or not body:
        return last
    first = body[0]
    decorators = getattr(first, 'decorator_list', [])
    return min([first.lineno] + [d.lineno for d in decorators]) - 1


def add_imports(text: str, tree: ast.Module, classes: Iterable[str]) -> str:
    """
    Add ``from <module> import <class>`` for the classes of ``SH_TOOLS_MODULES`` that the code does not import yet

    :param tree: syntax tree of *text*
    """
    imported = {a.asname or a.name for n in tree.body if isinstance(n, ast.ImportFrom) for a in n.names}
    lines = text.splitlines(keepends=True)
    newline = '\r\n' if lines and lines[0].endswith('\r\n') else '\n'
    new = [f'from {SH_TOOLS_MODULES[c]} import {c}{newline}' for c in sorted(set(classes) - imported)]
    at = import_line(tree)
    if new and at and not lines[at - 1].endswith('\n'):
        lines[at - 1] += newline
    return ''.join(lines[:at] + new + lines[at:])


def rewrite_code(
    text: str,
    plan: Callable[
        [tokenize.TokenInfo, list[tokenize.TokenInfo]],
        list[tuple[tokenize.TokenInfo | tuple[tokenize.TokenInfo, tokenize.TokenInfo], str | None, str]],
    ],
):
    """
    Plan and apply token replacements in Python code

    :param plan: gets the ``sh`` token and the tokens of its attribute chain and returns ``(token, replacement,
        message)`` triples; *token* may be a ``(first, last)`` pair of tokens in one line that are replaced together
    :return: the new text and the planned ``(row, message)`` pairs; tokenizing errors yield no changes
    """
    try:
        tokens = code_tokens(text)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return text, []
    edits, notes = [], []
    for i, chain in sh_accesses(tokens):
        for token, replacement, message in plan(tokens[i], chain):
            first, last = (token, token) if isinstance(token, tokenize.TokenInfo) else token
            notes.append((first.start[0], message))
            if replacement is not None:
                edits.append((first.start[0], first.start[1], last.end[1], replacement))
    return apply_edits(text, edits), notes


def rewrite_text(text: str, pattern: re.Pattern, replacement: str) -> tuple[str, list[tuple[int, str]]]:
    """Regex replacement over a text file; returns the new text and the ``(line, matched text)`` pairs."""
    notes = [(text.count('\n', 0, m.start()) + 1, m.group(0)) for m in pattern.finditer(text)]
    return pattern.sub(replacement, text), notes


@register
class InstancesChecker:
    """Instance names of plugins that are used by several ``plugin.yaml`` sections."""

    name = 'instances'
    description = 'plugin instance names (section names instead of instance:)'

    ITEM_KEY = re.compile(r'^(?P<head>\s*(?:-\s+)?)(?P<attr>[A-Za-z0-9_.\-]+)@(?P<inst>[^\s:]+)(?P<tail>\s*:)')

    @staticmethod
    def legacy_instance(section: Mapping) -> str:
        """Instance name as determined until 1.12: the value of ``instance:``, ``default`` meaning none."""
        instance = str(section.get('instance', '')).strip()
        return '' if instance == 'default' else instance.lower()

    @staticmethod
    def is_default(section: Mapping) -> bool:
        """True if the section is marked as the default instance."""
        value = section.get('default_instance', True)
        switch = value is None or str(value).strip().lower() not in ('false', '0', 'no', 'n', 'f', 'off', '')
        return section.get('instance') == 'default' or ('default_instance' in section and switch)

    @classmethod
    def new_instance(
        cls, name: str, section: Mapping, enabled: Sequence[Mapping], configured: Sequence[Mapping]
    ) -> str:
        """
        Instance name of a section as determined by SmartHomeNG

        :param name: name of the section
        :param section: the section
        :param enabled: enabled sections of the same plugin
        :param configured: all sections of the same plugin
        """
        lone = len(enabled) == 1 and not any(cls.is_default(other) for other in configured)
        if cls.is_default(section) or lone:
            return ''
        return name.lower()

    def plugin_attributes(self, project: Project, plugin: str) -> tuple[set[str], tuple[str, ...]]:
        """Item attribute names and name prefixes that a plugin defines."""
        meta = project.plugins_dir / plugin / 'plugin.yaml'
        try:
            data = ruamel_yaml.YAML(typ='safe').load(meta.read_text(encoding='utf-8')) or {}
        except Exception:
            return set(), ()
        if not isinstance(data, dict):
            return set(), ()

        def names(key: str) -> list[str]:
            """Keys of a metadata section; a section without definitions is ``NONE``, not a mapping."""
            section = data.get(key)
            return list(section) if isinstance(section, dict) else []

        return set(names('item_attributes')), tuple(names('item_attribute_prefixes'))

    @staticmethod
    def legacy_instances_set(project: Project) -> bool:
        """True if ``etc/smarthome.yaml`` sets ``legacy_instances`` (to either value)."""
        config = load_sections(project.smarthome_yaml)
        return isinstance(config, Mapping) and 'legacy_instances' in config

    def run(self, project: Project, fix: bool) -> list[Finding]:
        sections = load_plugin_sections(project)
        if sections is None or self.legacy_instances_set(project):
            return []
        enabled = enabled_sections(sections)
        by_plugin: dict[str, list[str]] = {}
        for name, section in enabled.items():
            if plugin_name_of(section):
                by_plugin.setdefault(plugin_name_of(section), []).append(name)

        findings: list[Finding] = []
        set_default: list[str] = []
        renames: dict[str, dict[str, str]] = {}
        for plugin, names in by_plugin.items():
            configured = [s for s in sections.values() if isinstance(s, Mapping) and plugin_name_of(s) == plugin]
            by_legacy: dict[str, list[str]] = {}
            for name in names:
                by_legacy.setdefault(self.legacy_instance(enabled[name]), []).append(name)
            for legacy, shared in by_legacy.items():
                if len(shared) > 1:
                    instance = f"the instance '{legacy}'" if legacy else 'the unnamed instance'
                    sections_list = ', '.join(f"'{n}'" for n in shared)
                    findings.append(
                        Finding(
                            self.name,
                            project.plugin_yaml,
                            f"sections {sections_list} of plugin '{plugin}' use {instance}",
                            fixable=False,
                        )
                    )
            for name in names:
                section = enabled[name]
                legacy = self.legacy_instance(section)
                new = self.new_instance(name, section, [enabled[n] for n in names], configured)
                if legacy == new or len(by_legacy[legacy]) > 1:
                    continue
                if legacy == '':
                    set_default.append(name)
                    findings.append(
                        Finding(
                            self.name,
                            project.plugin_yaml,
                            f"section '{name}' of plugin '{plugin}' would become instance '{new}'; "
                            "it gets 'instance: default' to keep the unnamed instance",
                            None,
                            True,
                            fix,
                        )
                    )
                else:
                    renames.setdefault(plugin, {})[legacy] = new
        findings += self.item_findings(project, renames, fix)
        if fix and set_default:
            self.set_default_instance(project, sections, set_default)
        return findings

    def item_findings(self, project: Project, renames: dict[str, dict[str, str]], fix: bool) -> list[Finding]:
        """Find (and with *fix* rename) item attribute keys that carry an instance whose name changes."""
        if not renames:
            return []
        attribute_owner: dict[str, str] = {}
        prefix_owner: list[tuple[str, str]] = []
        for plugin in renames:
            attributes, prefixes = self.plugin_attributes(project, plugin)
            attribute_owner.update(dict.fromkeys(attributes, plugin))
            prefix_owner += [(p, plugin) for p in prefixes]

        def owner(attribute: str) -> str | None:
            if attribute in attribute_owner:
                return attribute_owner[attribute]
            return next((plugin for prefix, plugin in prefix_owner if attribute.startswith(prefix)), None)

        findings = []
        for path in project.item_files():
            text = read_text(path)
            changed = []
            for number, line in enumerate(text.splitlines(keepends=True), 1):
                match = self.ITEM_KEY.match(line)
                plugin = owner(match['attr']) if match else None
                new = renames.get(plugin, {}).get(match['inst'].lower()) if plugin else None
                if new is None:
                    changed.append(line)
                    continue
                suffix = f'@{new}' if new else ''
                changed.append(f'{match["head"]}{match["attr"]}{suffix}{match["tail"]}{line[match.end() :]}')
                what = f'@{match["inst"]} -> {suffix or "(none)"}'
                findings.append(
                    Finding(self.name, path, f"item attribute '{match['attr']}': {what}", number, True, fix)
                )
            if fix and ''.join(changed) != text:
                project.write_text(path, ''.join(changed))
        return findings

    def set_default_instance(self, project: Project, sections: Mapping, names: list[str]) -> None:
        """Add ``instance: default`` to the sections and save ``plugin.yaml``."""
        for name in names:
            section = sections[name]
            if 'plugin_name' in section:
                section.insert(list(section.keys()).index('plugin_name') + 1, 'instance', 'default')
            else:
                section['instance'] = 'default'
        project.save_sections(project.plugin_yaml, sections)


@register
class ItemInstanceChecker:
    """Plugin attributes of items whose binding changes with the inherited item attribute ``instance``."""

    name = 'item-instance'
    description = "item attribute 'instance' (inherited, binds attributes without @instance)"

    @dataclass
    class Index:
        """The ``plugin.yaml`` sections and which plugin owns which item attribute."""

        sections: Mapping[str, Mapping]
        attributes: dict[str, str]
        prefixes: list[tuple[str, str]]

        def plugin_of(self, section: str) -> str:
            """Plugin name of a section."""
            return plugin_name_of(self.sections[section])

        def owner(self, attribute: str) -> str | None:
            """Name of the plugin that defines the item attribute, if there is one."""
            if attribute in self.attributes:
                return self.attributes[attribute]
            return next((plugin for prefix, plugin in self.prefixes if attribute.startswith(prefix)), None)

        def resolve(self, value: str) -> list[str]:
            """Sections that *value* names: a section name, or else an instance name of 1.x."""
            if value in self.sections:
                return [value]
            legacy = value.strip().lower()
            spelled = [n for n in self.sections if n.lower() == legacy]
            if len(spelled) == 1:
                return spelled
            named = [n for n, s in self.sections.items() if legacy and InstancesChecker.legacy_instance(s) == legacy]
            return [n for n in named if is_enabled(self.sections[n])] or named

        def unnamed(self, plugin: str) -> list[str]:
            """Enabled sections of the plugin that have the unnamed instance (the carriers of bare attributes)."""
            return [
                n
                for n, s in enabled_sections(self.sections).items()
                if plugin_name_of(s) == plugin and InstancesChecker.legacy_instance(s) == ''
            ]

    def index(self, project: Project, sections: Mapping) -> Index:
        """Build the :class:`Index` of the sections; attributes belong to the plugins of enabled sections only."""
        enabled = enabled_sections(sections)
        index = self.Index({n: s for n, s in sections.items() if isinstance(s, Mapping)}, {}, [])
        helper = InstancesChecker()
        for plugin in {plugin_name_of(s) for s in enabled.values()} - {''}:
            attributes, prefixes = helper.plugin_attributes(project, plugin)
            index.attributes.update(dict.fromkeys(attributes, plugin))
            index.prefixes += [(prefix, plugin) for prefix in prefixes]
        return index

    def run(self, project: Project, fix: bool) -> list[Finding]:
        sections = load_plugin_sections(project)
        if sections is None or InstancesChecker.legacy_instances_set(project):
            return []
        index = self.index(project, sections)
        findings: list[Finding] = []
        for path in project.item_files():
            findings += self.check_file(project, path, index, fix)
        return findings

    def check_file(self, project: Project, path: Path, index: Index, fix: bool) -> list[Finding]:
        """Find (and with *fix* repair) the attributes in one item file."""
        root = load_sections(path)
        if not isinstance(root, Mapping):
            return []
        lines = read_text(path).splitlines(keepends=True)
        edits: list[tuple[int, int, str, str]] = []
        findings: list[Finding] = []

        def report(line: int, message: str, edit: tuple[int, int, str, str] | None) -> None:
            fixable = edit is not None and lines[edit[0]][edit[1] : edit[1] + len(edit[2])] == edit[2]
            if fixable:
                edits.append(edit)
            findings.append(Finding(self.name, path, message, line + 1, fixable, fixable and fix))

        def walk(mapping: Mapping, entries: list[str]) -> None:
            if 'instance' in mapping:
                entries = self.own_entries(mapping, index, lines, report)
            if entries and 'struct' in mapping:
                self.check_struct(mapping, entries, index, report)
            for key, value in mapping.items():
                if isinstance(value, Mapping):
                    walk(value, entries)
                elif entries and key != 'instance' and '@' not in str(key):
                    self.check_attribute(mapping, str(key), entries, index, report)

        for value in root.values():
            if isinstance(value, Mapping):
                walk(value, [])
        if fix and edits:
            for number, column, old, new in sorted(edits, reverse=True):
                line = lines[number]
                lines[number] = line[:column] + new + line[column + len(old) :]
            project.write_text(path, ''.join(lines))
        return findings

    def own_entries(self, mapping: Mapping, index: Index, lines: list[str], report: Callable) -> list[str]:
        """Sections named by the ``instance`` of an item; an instance name of 1.x is renamed to its section."""
        value = mapping['instance']
        names = [str(v) for v in value] if isinstance(value, list) else [str(value)]
        entries: list[str] = []
        line, column = mapping.lc.value('instance') if hasattr(mapping, 'lc') else (0, 0)
        for name in names:
            resolved = index.resolve(name)
            if len(resolved) > 1:
                report(line, f"instance '{name}' names the sections {', '.join(resolved)}", None)
            elif not resolved and name.strip().lower() not in ('', 'default', 'none'):
                message = (
                    f"instance '{name}' names no section of etc/plugin.yaml; no plugin reads the attributes without "
                    f'@instance of this item and its children any more. Correct or remove it'
                )
                report(line, message, None)
            elif resolved and resolved[0].lower() != name.strip().lower():
                edit = None
                if not isinstance(value, list):
                    quote = lines[line][column] if lines[line][column : column + 1] in ('"', "'") else ''
                    edit = (line, column, f'{quote}{name}{quote}', f'{quote}{resolved[0]}{quote}')
                report(line, f"instance '{name}' is the instance name of section '{resolved[0]}'", edit)
            entries += resolved
        return entries

    def check_struct(self, mapping: Mapping, entries: list[str], index: Index, report: Callable) -> None:
        """Report a user struct used under an ``instance`` that names a section other than the unnamed one."""
        plugins = {index.plugin_of(name) for name in index.sections}
        affected = [e for e in entries if e not in index.unnamed(index.plugin_of(e))]
        if not affected:
            return
        value = mapping['struct']
        refs = [str(v) for v in value] if isinstance(value, list) else [str(value)]
        line = mapping.lc.key('struct')[0]
        for ref in refs:
            if ref.split('.')[0].split('@')[0] not in plugins:
                message = (
                    f"struct '{ref}' is used with instance '{affected[0]}'; its attributes without @instance "
                    f"of that plugin now belong to '{affected[0]}'"
                )
                report(line, message, None)

    def check_attribute(self, mapping: Mapping, key: str, entries: list[str], index: Index, report: Callable) -> None:
        """Report an attribute without ``@instance`` that an ``instance`` entry takes away from the unnamed instance."""
        plugin = index.owner(key)
        if plugin is None:
            return
        unnamed = index.unnamed(plugin)
        named = [e for e in entries if index.plugin_of(e) == plugin and e not in unnamed]
        if not named:
            return
        line, column = mapping.lc.key(key)
        if len(unnamed) != 1:
            why = 'it has had no effect so far' if not unnamed else 'it is read by several sections so far'
            report(line, f"attribute '{key}' of plugin '{plugin}' now belongs to section '{named[0]}'; {why}", None)
        elif f'{key}@{unnamed[0]}' in mapping:
            report(line, f"attribute '{key}' would move to section '{named[0]}'; '{key}@{unnamed[0]}' exists", None)
        else:
            message = f"attribute '{key}' would move to section '{named[0]}'; it gets @{unnamed[0]}"
            report(line, message, (line, column, key, f'{key}@{unnamed[0]}'))


@register
class PluginAliasChecker:
    """``sh.<section>`` plugin accesses."""

    name = 'plugin-alias'
    description = 'sh.<plugin> accesses become sh.plugins.<plugin>'

    def top_level_items(self, project: Project) -> set[str]:
        """Names of the top level items; they win over a plugin of the same name."""
        names: set[str] = set()
        for path in project.files('items', '*.yaml'):
            try:
                data = ruamel_yaml.YAML(typ='safe').load(read_text(path))
            except Exception:
                continue
            if isinstance(data, dict):
                names |= {str(k) for k, v in data.items() if isinstance(v, dict)}
        return names

    def run(self, project: Project, fix: bool) -> list[Finding]:
        sections = load_plugin_sections(project)
        if sections is None:
            return []
        # sh.<name> of an item or a SmartHome attribute never was the plugin, so there is nothing to rewrite
        names = set(enabled_sections(sections)) - reserved_sh_names() - self.top_level_items(project)
        if not names:
            return []
        findings: list[Finding] = []

        def plan(sh, chain):
            first = chain[0]
            if first.string in names:
                return [(first, f'plugins.{first.string}', f'sh.{first.string} -> sh.plugins.{first.string}')]
            return []

        pattern = re.compile(r'(?<![\w.])sh\.(' + '|'.join(sorted(map(re.escape, names))) + r')\b')
        for path in project.code_files():
            text = read_text(path)
            new, notes = rewrite_code(text, plan)
            findings += [Finding(self.name, path, message, row, True, fix) for row, message in notes]
            if fix and new != text:
                project.write_text(path, new)
        for path in project.item_files():
            text = read_text(path)
            new, notes = rewrite_text(text, pattern, r'sh.plugins.\1')
            findings += [
                Finding(self.name, path, f'{match} -> sh.plugins.{match[3:]}', row, True, fix) for row, match in notes
            ]
            if fix and new != text:
                project.write_text(path, new)
        return findings


@register
class PluginClassChecker:
    """``class_name`` / ``class_path`` of plugin sections."""

    name = 'plugin-class'
    description = 'class_name/class_path become plugin_name (+ plugin_version)'

    CLASS_PATH = re.compile(r'^plugins\.(?P<plugin>[A-Za-z0-9_]+)(?:\._pv_(?P<version>[0-9_]+))?$')

    def run(self, project: Project, fix: bool) -> list[Finding]:
        sections = load_plugin_sections(project)
        if sections is None:
            return []
        findings: list[Finding] = []
        changed = False
        for name, section in sections.items():
            if not isinstance(section, Mapping) or not ({'class_name', 'class_path'} & set(section)):
                continue
            class_path = str(section.get('class_path') or '')
            match = self.CLASS_PATH.match(class_path)
            if not section.get('plugin_name') and not match:
                findings.append(
                    Finding(
                        self.name,
                        project.plugin_yaml,
                        f"section '{name}': class_path '{class_path}' is not a plugin below 'plugins'; "
                        "move the plugin to the plugins directory (for example as 'priv_<name>') and use plugin_name",
                        fixable=False,
                    )
                )
                continue
            if not section.get('plugin_name'):
                plugin = match['plugin']
                version = match['version'].replace('_', '.') if match['version'] else None
                if not (project.plugins_dir / plugin).is_dir():
                    findings.append(
                        Finding(
                            self.name,
                            project.plugin_yaml,
                            f"section '{name}': plugin '{plugin}' not found",
                            fixable=False,
                        )
                    )
                    continue
                message = f"section '{name}': class_path '{class_path}' -> plugin_name '{plugin}'"
                message += f" and plugin_version '{version}'" if version else ''
                if fix:
                    section.insert(0, 'plugin_name', plugin)
                    if version and 'plugin_version' not in section:
                        section.insert(1, 'plugin_version', version)
            else:
                message = f"section '{name}': class_name/class_path are ignored since 2.0 and removed"
            if fix:
                for key in ('class_name', 'class_path'):
                    section.pop(key, None)
                changed = True
            findings.append(Finding(self.name, project.plugin_yaml, message, None, True, fix))
        if fix and changed:
            project.save_sections(project.plugin_yaml, sections)
        return findings


@register
class RemovedApiChecker:
    """Removed methods of the ``sh`` object."""

    name = 'removed-api'
    description = 'removed sh.* methods (sh.return_item, sh.now, sh.base_dir, sh.tools, ...)'

    PATTERN = re.compile(r'(?<![\w.])sh\.(' + '|'.join(sorted(SH_METHOD_HOMES, key=len, reverse=True)) + r')\b')
    TOOLS_RUNTIME = re.compile(r'(?<![\w.])sh\.tools\.runtime\b')
    TOOLS_REPLACED = re.compile(r'(?<![\w.])sh\.tools\.(' + '|'.join(SH_TOOLS_REPLACEMENTS) + r')\b')
    TOOLS_FUNCTION = re.compile(r'(?<![\w.])sh\.tools\.(\w+)')
    LIB_TOOLS = re.compile(r'^[^#\n]*\b(?:from\s+lib\.tools\s+import|import\s+lib\.tools\b|lib\.tools\.)', re.M)

    @staticmethod
    def plan(
        sh: tokenize.TokenInfo, chain: list[tokenize.TokenInfo], replace_tools: bool = True
    ) -> list[tuple[tokenize.TokenInfo | tuple[tokenize.TokenInfo, tokenize.TokenInfo], str | None, str]]:
        """
        Replacements for the tokens of one ``sh`` attribute chain

        :param replace_tools: replace the ``sh.tools`` functions of ``SH_TOOLS_REPLACEMENTS``, which needs an import
        """
        first = chain[0]
        if first.string in SH_METHOD_HOMES:
            home = SH_METHOD_HOMES[first.string]
            return [(first, f'{home}.{first.string}', f'sh.{first.string} -> sh.{home}.{first.string}')]
        if first.string == 'getBaseDir':
            return [(first, 'get_basedir', 'sh.getBaseDir -> sh.get_basedir')]
        if first.string == 'base_dir':
            return [(first, 'get_basedir()', 'sh.base_dir -> sh.get_basedir()')]
        if first.string == 'string2bool':
            return [(first, None, "sh.string2bool: use Utils.to_bool(value) from 'lib.utils'")]
        if first.string == 'tools' and len(chain) > 1:
            function = chain[1].string
            if function == 'runtime':
                return [(first, 'shtime', 'sh.tools.runtime -> sh.shtime.runtime')]
            if replace_tools and function in SH_TOOLS_REPLACEMENTS and sh.start[0] == chain[1].end[0]:
                new = f'{SH_TOOLS_REPLACEMENTS[function]}.{function}'
                return [((sh, chain[1]), new, f'sh.tools.{function} -> {new}')]
            return [(first, None, sh_tools_message(function))]
        return []

    def run(self, project: Project, fix: bool) -> list[Finding]:
        findings: list[Finding] = []
        for path in project.code_files():
            text = read_text(path)
            tree = parse_python(text)
            classes: set[str] = set()

            def plan(sh, chain, tree=tree, classes=classes):
                edits = self.plan(sh, chain, replace_tools=tree is not None)
                classes.update(r.partition('.')[0] for _, r, _ in edits if r)
                return edits

            new, notes = rewrite_code(text, plan)
            if tree is not None:
                new = add_imports(new, tree, classes & SH_TOOLS_MODULES.keys())
            for row, message in notes:
                automatic = '->' in message
                findings.append(Finding(self.name, path, message, row, automatic, automatic and fix))
            for match in self.LIB_TOOLS.finditer(text):
                row = text.count('\n', 0, match.start()) + 1
                message = "lib.tools is removed: use Utils from 'lib.utils', Network/Http from 'lib.network'"
                findings.append(Finding(self.name, path, message, row, False))
            if fix and new != text:
                project.write_text(path, new)
        for path in project.item_files():
            text = read_text(path)
            new, notes = rewrite_text(text, self.PATTERN, lambda m: f'sh.{SH_METHOD_HOMES[m.group(1)]}.{m.group(1)}')
            findings += [
                Finding(self.name, path, f'{match} -> sh.{SH_METHOD_HOMES[match[3:]]}.{match[3:]}', row, True, fix)
                for row, match in notes
            ]
            new, notes = rewrite_text(new, self.TOOLS_RUNTIME, 'sh.shtime.runtime')
            findings += [
                Finding(self.name, path, f'{match} -> sh.shtime.runtime', row, True, fix) for row, match in notes
            ]
            new, notes = rewrite_text(
                new, self.TOOLS_REPLACED, lambda m: f'{SH_TOOLS_REPLACEMENTS[m.group(1)]}.{m.group(1)}'
            )
            findings += [
                Finding(self.name, path, f'{match} -> {SH_TOOLS_REPLACEMENTS[match[9:]]}.{match[9:]}', row, True, fix)
                for row, match in notes
            ]
            for match in self.TOOLS_FUNCTION.finditer(new):
                row = new.count('\n', 0, match.start()) + 1
                findings.append(Finding(self.name, path, sh_tools_message(match.group(1)), row, False))
            if fix and new != text:
                project.write_text(path, new)
        return findings


@register
class ScenesChecker:
    """Scene definitions in the old ``.conf`` format."""

    name = 'scenes'
    description = 'scenes/*.conf become scenes/*.yaml'

    @classmethod
    def value(cls, token: str) -> int | float | str:
        """The token as number if it reads back unchanged, else as string that YAML reads back as string."""
        for convert in (int, float):
            try:
                if str(convert(token)) == token:
                    return convert(token)
            except ValueError:
                pass
        # unquoted only if YAML 1.1 and 1.2 both read it as this string ('on' is a boolean in 1.1, '0049' a number in 1.2)
        plain = all(read_scalar(token, version) == token for version in YAML_VERSIONS)
        return token if plain else DoubleQuotedScalarString(token)

    def convert(self, text: str) -> tuple[dict[int, dict], list[tuple[int, str]]]:
        """
        Convert the content of a ``.conf`` scene file

        :return: the scene as ``{state: {'actions': [...]}}`` and ``(line number, problem)`` pairs for skipped lines
        """
        scene: dict[int, dict] = {}
        problems: list[tuple[int, str]] = []
        for number, row in enumerate(csv.reader(io.StringIO(text), delimiter=' '), 1):
            if not row or row[0].startswith('#'):
                continue
            if len(row) < 3 or not row[0].strip().isdigit():
                problems.append((number, f'line is not "<state> <item> <value>": {" ".join(row)}'))
                continue
            action = {'item': row[1], 'value': self.value(row[2])}
            scene.setdefault(int(row[0]), {'actions': []})['actions'].append(action)
        return scene, problems

    def run(self, project: Project, fix: bool) -> list[Finding]:
        findings: list[Finding] = []
        for path in project.files('scenes', '*.conf'):
            target = path.with_suffix('.yaml')
            scene, problems = self.convert(read_text(path))
            findings += [Finding(self.name, path, message, number, False) for number, message in problems]
            if target.exists():
                findings.append(
                    Finding(self.name, path, f'{target.name} exists already; the .conf file is ignored', None, False)
                )
                continue
            findings.append(
                Finding(self.name, path, f'converted to {target.name}', None, bool(scene), fix and bool(scene))
            )
            if fix and scene:
                yaml = ruamel_yaml.YAML()
                yaml.indent(mapping=4, sequence=4, offset=2)
                buffer = io.StringIO()
                yaml.dump(scene, buffer)
                project.write_text(target, buffer.getvalue())
                project.remove(path)
        return findings


@register
class ConfFilesChecker:
    """Configuration files in the old ``.conf`` format, which SmartHomeNG no longer reads."""

    name = 'conf-files'
    description = 'items/*.conf and etc/*.conf are no longer read'

    def run(self, project: Project, fix: bool) -> list[Finding]:
        findings: list[Finding] = []
        for path in sorted(project.etc.glob('*.conf')) + project.files('items', '*.conf'):
            if path.with_suffix('.yaml').exists():
                message = f'{path.with_suffix(".yaml").name} is used instead; remove the .conf file'
            else:
                message = 'no longer read: convert it with tools/conf_to_yaml_converter.py'
            findings.append(Finding(self.name, path, message, None, False))
        return findings


@register
class ModuleParamsChecker:
    """Parameters in ``etc/module.yaml`` that the modules no longer have."""

    name = 'module-params'
    description = 'parameters removed from modules (admin: websocket_host, websocket_port, pypi_timeout)'

    def run(self, project: Project, fix: bool) -> list[Finding]:
        sections = load_sections(project.module_yaml)
        if not sections:
            return []
        findings: list[Finding] = []
        for section_name, section in sections.items():
            if not isinstance(section, Mapping):
                continue
            removed = REMOVED_MODULE_PARAMS.get(str(section.get('module_name', section_name)).lower(), {})
            for param in [p for p in section if p in removed]:
                message = f'{section_name}: {param} - {removed[param]}'
                findings.append(Finding(self.name, project.module_yaml, message, None, True, fix))
                if fix:
                    del section[param]
        if fix and findings:
            project.save_sections(project.module_yaml, sections)
        return findings


@register
class PasswordHashChecker:
    """Unsalted SHA-512 password hashes."""

    name = 'password-hash'
    description = 'unsalted sha512 password hashes (http module, cli plugin) become salted hashes'

    def run(self, project: Project, fix: bool) -> list[Finding]:
        findings: list[Finding] = []
        for filename in dict.fromkeys(entry[0] for entry in PASSWORD_HASH_PARAMS):
            path = project.etc / filename
            sections = load_sections(path) or {}
            changed = False
            for _, name_key, owner, param in (e for e in PASSWORD_HASH_PARAMS if e[0] == filename):
                for section_name, section in sections.items():
                    if not isinstance(section, Mapping) or str(section.get(name_key, '')).lower() != owner:
                        continue
                    legacy = str(section.get(param, ''))
                    if not Utils.is_legacy_password_hash(legacy):
                        continue
                    message = f'{section_name}: {param} is an unsalted sha512 hash -> salted hash of it, same password'
                    findings.append(Finding(self.name, path, message, None, True, fix))
                    if fix:
                        section[param] = Utils.wrap_legacy_password_hash(legacy)
                        changed = True
            if changed:
                project.save_sections(path, sections)
        return findings


@register
class MultilineChecker:
    """Multi-line values in item and struct files, whose lines SmartHomeNG 2.0 joins with a space."""

    name = 'multiline'
    description = 'multi-line values in items/structs: lines are joined with a space now (before: without)'

    #: block scalar style whose line breaks SmartHomeNG removes from item values either way
    LITERAL = '|'

    def run(self, project: Project, fix: bool) -> list[Finding]:
        findings: list[Finding] = []
        for path in project.item_files():
            try:
                root = shyaml.yaml_compose_fromstring(read_text(path))
            except Exception:
                continue
            for key, node in self._scalars(root):
                if node.style != self.LITERAL and node.end_mark.line > node.start_mark.line:
                    message = f"'{key}' spans several lines; check that joining them with a space is right"
                    findings.append(Finding(self.name, path, message, node.start_mark.line + 1, False))
        return findings

    def _scalars(self, node, key=''):
        """(key, scalar node) of every mapping value below *node*."""
        if isinstance(node, MappingNode):
            for key_node, value_node in node.value:
                yield from self._scalars(value_node, str(key_node.value))
        elif isinstance(node, SequenceNode):
            for value_node in node.value:
                yield from self._scalars(value_node, key)
        elif isinstance(node, ScalarNode):
            yield key, node


@register
class Yaml11Checker:
    """Files that start with '%YAML 1.1'; SmartHomeNG recommends YAML 1.2, the version of files without directive."""

    name = 'yaml-1.1'
    description = "files with '%YAML 1.1': drop the directive, values that YAML 1.2 reads differently"

    #: booleans of YAML 1.1 that are strings in YAML 1.2 and are meant as booleans; single letters (y, N, ...) are
    #: mostly meant as text (e.g. parity N), so they are reported for a decision
    BOOLEAN_WORDS = re.compile(r'^(yes|Yes|YES|no|No|NO|on|On|ON|off|Off|OFF)$')

    def files(self, project: Project) -> list[Path]:
        """The configuration files below etc, the item, struct and scene files."""
        return sorted(project.etc.glob('*.yaml')) + project.item_files() + project.files('scenes', '*.yaml')

    def run(self, project: Project, fix: bool) -> list[Finding]:
        findings: list[Finding] = []
        for path in self.files(project):
            text = read_text(path)
            if not YAML_11_DIRECTIVE.search(text.split('\n---', 1)[0] + '\n'):
                continue
            try:
                root = shyaml.yaml_compose_fromstring(text)
            except Exception:
                continue
            file_findings, edits = self._differences(path, root)
            if not file_findings:
                file_findings.append(Finding(self.name, path, "'%YAML 1.1' can be dropped, nothing reads differently"))
            if all(f.fixable for f in file_findings):
                if fix:
                    project.write_text(path, YAML_11_DIRECTIVE.sub('', apply_edits(text, edits), count=1))
                    file_findings = [dataclasses.replace(f, fixed=True) for f in file_findings]
            findings += file_findings
        return findings

    def _differences(self, path: Path, root) -> tuple[list[Finding], list[tuple[int, int, int, str]]]:
        """Findings and edits for the plain scalars of *root* that YAML 1.1 and 1.2 read differently."""
        findings, edits = [], []
        for node, is_key in self._plain_scalars(root):
            token = node.value
            old, new = read_scalar(token, (1, 1)), read_scalar(token, None)
            if type(old) is type(new) and old == new:
                continue
            row = node.start_mark.line + 1
            replacement = None
            if node.end_mark.line == node.start_mark.line and not is_key:
                if isinstance(old, bool) and self.BOOLEAN_WORDS.match(token):
                    replacement = 'true' if old else 'false'
                elif isinstance(old, str):
                    replacement = f"'{token}'" if "'" not in token else json.dumps(token)
            message = f"'{token}' is {old!r} in YAML 1.1 and {new!r} in YAML 1.2"
            if replacement is None:
                message += '; decide which one is meant and write it unambiguously (e.g. quoted)'
            else:
                message += f'; becomes {replacement}'
                edits.append((row, node.start_mark.column, node.end_mark.column, replacement))
            findings.append(Finding(self.name, path, message, row, replacement is not None))
        return findings, edits

    def _plain_scalars(self, node, is_key=False):
        """(node, is_key) of the unquoted scalars (keys and values) below *node*."""
        if isinstance(node, MappingNode):
            for key_node, value_node in node.value:
                yield from self._plain_scalars(key_node, True)
                yield from self._plain_scalars(value_node)
        elif isinstance(node, SequenceNode):
            for value_node in node.value:
                yield from self._plain_scalars(value_node)
        elif isinstance(node, ScalarNode) and node.style is None:
            yield node, is_key


def run_checks(project: Project, names: Iterable[str], fix: bool) -> list[Finding]:
    """Run the named checkers and collect their findings."""
    findings: list[Finding] = []
    for name in names:
        findings += CHECKERS[name].run(project, fix)
    return findings


def format_report(findings: list[Finding], base: Path, fix: bool) -> str:
    """The findings as text, grouped by checker."""
    if not findings:
        return 'Nothing found.'
    lines = []
    for name in CHECKERS:
        group = [f for f in findings if f.checker == name]
        if not group:
            continue
        lines.append(f'{name}: {CHECKERS[name].description}')
        for f in group:
            try:
                path = f.path.relative_to(base)
            except ValueError:
                path = f.path
            where = f'{path}:{f.line}' if f.line else str(path)
            state = 'fixed' if f.fixed else ('fixable' if f.fixable else 'manual')
            lines.append(f'  [{state}] {where}: {f.message}')
    open_ = [f for f in findings if not f.fixed]
    lines.append('')
    if fix:
        lines.append(f'{len(findings) - len(open_)} fixed, {len(open_)} need manual changes or were not changed.')
    else:
        fixable = sum(1 for f in findings if f.fixable)
        lines.append(f'{len(findings)} findings, {fixable} can be fixed with --fix.')
    return '\n'.join(lines)


def main(argv: list[str] | None = None) -> int:
    """Command line entry point; returns 0 if nothing is left to do, 1 if findings remain."""
    parser = argparse.ArgumentParser(description='Check the configuration for changes needed by SmartHomeNG 2.0')
    parser.add_argument(
        '--base', type=Path, default=Path(__file__).resolve().parent.parent, help='SmartHomeNG directory'
    )
    parser.add_argument(
        '--fix', action='store_true', help='repair what can be repaired (backups go to etc/%s)' % BACKUP_DIR
    )
    parser.add_argument('--only', action='append', choices=sorted(CHECKERS), help='run only this check (repeatable)')
    parser.add_argument('--list', action='store_true', help='list the checks')
    parser.add_argument('--json', action='store_true', help='print the findings as JSON')
    args = parser.parse_args(argv)

    if args.list:
        for name, checker in CHECKERS.items():
            print(f'{name:14} {checker.description}')
        return 0
    project = Project(args.base.resolve())
    findings = run_checks(project, args.only or list(CHECKERS), args.fix)
    if args.json:
        print(json.dumps([f.as_dict(project.base) for f in findings], indent=2))
    else:
        print(format_report(findings, project.base, args.fix))
    return 1 if any(not f.fixed for f in findings) else 0


if __name__ == '__main__':
    sys.exit(main())
