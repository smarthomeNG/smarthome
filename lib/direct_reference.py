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
#  along with SmartHomeNG. If not, see <http://www.gnu.org/licenses/>.
#########################################################################
"""
PEP 508 direct references (``name @ url``) in requirements files, and whether they are installed.

Uses the standard library only: it runs before the requirements of SmartHomeNG are installed.
"""

import importlib.metadata
import json
import os
import re
import site
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlsplit, urlunsplit

_LINE = re.compile(
    r'(?P<name>[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)\s*(?:\[[^\]]*\])?\s*@\s*'
    r'(?P<url>[A-Za-z][A-Za-z0-9+.-]*://\S+)(?:\s+;\s*(?P<marker>.+))?'
)
_NAME = re.compile(r'\s*([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)')
_COMMENT = re.compile(r'(^|\s)#.*')
_PYTHON_MARKER = re.compile(r'python_version\s*(==|!=|<=|>=|<|>)\s*[\'"](\d+(?:\.\d+)*)[\'"]')
_VCS = ('git', 'hg', 'svn', 'bzr')


def canonical_name(name: str) -> str:
    """
    Return the PEP 503 normalized form of a package name.

    :param name: package name as written
    :return: lower case name with runs of ``-``, ``_`` and ``.`` replaced by ``-``
    """
    return re.sub(r'[-_.]+', '-', name).lower()


def requirement_name(line: str) -> str | None:
    """
    Return the canonical package name a requirements line is about.

    :param line: line of a requirements file
    :return: package name, or None for empty lines, comments and options
    """
    match = _NAME.match(line)
    return canonical_name(match[1]) if match else None


@dataclass(frozen=True)
class DirectReference:
    """A ``name @ url`` requirement."""

    name: str
    """canonical package name"""
    url: str
    """URL as written, including VCS prefix, ref and fragment"""
    requirement: str
    """the whole requirement without comment, as passed to pip"""
    marker: str = ''
    """environment marker, empty if there is none"""

    @property
    def vcs(self) -> str | None:
        """Version control system of the URL, None for an archive URL."""
        prefix = self.url.split('+', 1)[0].lower()
        return prefix if prefix in _VCS else None

    def _split(self) -> tuple[str, str | None]:
        parts = urlsplit(self.url)
        scheme, path, ref = parts.scheme, parts.path, None
        if self.vcs:
            scheme = scheme.split('+', 1)[-1]
            if '@' in path:
                path, ref = path.rsplit('@', 1)
        return urlunsplit((scheme, parts.netloc, path, parts.query, '')), ref

    @property
    def base_url(self) -> str:
        """URL without VCS prefix, ref and fragment."""
        return self._split()[0]

    @property
    def ref(self) -> str | None:
        """Tag, commit or branch of a VCS URL, None if it names none."""
        return self._split()[1]

    @property
    def subdirectory(self) -> str | None:
        """Directory of the project inside the repository or archive."""
        return parse_qs(urlsplit(self.url).fragment).get('subdirectory', [None])[0]

    @property
    def target(self) -> tuple[str, str | None, str | None]:
        """What gets installed: two references with different targets exclude each other."""
        return _without_userinfo(self.base_url), self.ref, self.subdirectory


@dataclass(frozen=True)
class InstalledOrigin:
    """Where an installed distribution came from (PEP 610 ``direct_url.json``)."""

    url: str
    vcs: str | None = None
    requested_revision: str | None = None
    commit_id: str | None = None
    subdirectory: str | None = None


@dataclass(frozen=True)
class InstalledDistribution:
    """An installed package."""

    version: str
    origin: InstalledOrigin | None
    """None if it was not installed from a URL"""


def marker_applies(marker: str) -> bool:
    """
    Tell whether an environment marker is true for the running interpreter.

    :param marker: marker without the leading ``;``
    :return: result of a ``python_version`` comparison; True for any other marker, which pip evaluates
    """
    match = _PYTHON_MARKER.fullmatch(marker.strip())
    if not match:
        return True
    operator, version = match.groups()
    wanted = tuple(int(part) for part in version.split('.'))
    wanted += (0,) * (2 - len(wanted))
    running = sys.version_info[:2]
    return {
        '==': running == wanted,
        '!=': running != wanted,
        '<=': running <= wanted,
        '>=': running >= wanted,
        '<': running < wanted,
        '>': running > wanted,
    }[operator]


def strip_comment(line: str) -> str:
    """
    Remove a comment the way pip does: ``#`` at the start of the line or after whitespace.

    :param line: line of a requirements file
    :return: the line without comment and surrounding whitespace
    """
    return _COMMENT.sub('', line).strip()


def parse_direct_reference(line: str) -> DirectReference | None:
    """
    Parse a line of a requirements file.

    :param line: line of a requirements file
    :return: the direct reference, None if the line is something else
    """
    requirement = strip_comment(line)
    match = _LINE.fullmatch(requirement)
    if not match:
        return None
    return DirectReference(canonical_name(match['name']), match['url'], requirement, match['marker'] or '')


def url_requirement(line: str) -> str | None:
    """
    Return the requirement of a line which installs from a URL, in whatever form it is written.

    :param line: line of a requirements file
    :return: the requirement without comment; None for other lines, including index options
    """
    requirement = strip_comment(line)
    if '://' not in requirement:
        return None
    if requirement.startswith('-') and not requirement.startswith(('-e', '--editable')):
        return None
    return requirement


def read_direct_references(path: str | os.PathLike) -> list[DirectReference]:
    """
    Read the direct references of a requirements file which apply to the running interpreter.

    :param path: requirements file
    :return: references in file order; empty if the file does not exist
    """
    try:
        lines = Path(path).read_text(encoding='utf-8').splitlines()
    except FileNotFoundError:
        return []
    references = (parse_direct_reference(line) for line in lines)
    return [reference for reference in references if reference and marker_applies(reference.marker)]


def unmet_url_requirements(path: str | os.PathLike) -> list[str]:
    """
    Return the URL requirements of a requirements file which keep its plugin from being loaded.

    :param path: requirements file
    :return: lines which are not of the form ``name @ url``, and direct references which are not installed;
             empty if the file does not exist
    """
    try:
        lines = Path(path).read_text(encoding='utf-8').splitlines()
    except FileNotFoundError:
        return []
    invalid = [url for line in lines if (url := url_requirement(line)) and not parse_direct_reference(line)]
    return invalid + [reference.requirement for reference in unmet_references(path)]


def installed_distributions() -> Iterator[importlib.metadata.Distribution]:
    """
    Iterate over the installed distributions, the one an import would find first.

    Includes the user site directory, which is not on ``sys.path`` if ``pip install --user``
    created it after the interpreter started.

    :return: distributions
    """
    path = list(sys.path)
    if site.ENABLE_USER_SITE and site.getusersitepackages() not in path:
        path.append(site.getusersitepackages())
    yield from importlib.metadata.distributions(path=path)


def _read_origin(distribution: importlib.metadata.Distribution) -> InstalledOrigin | None:
    text = distribution.read_text('direct_url.json')
    if not text:
        return None
    data = json.loads(text)
    vcs_info = data.get('vcs_info', {})
    return InstalledOrigin(
        url=data['url'],
        vcs=vcs_info.get('vcs'),
        requested_revision=vcs_info.get('requested_revision'),
        commit_id=vcs_info.get('commit_id'),
        subdirectory=data.get('subdirectory'),
    )


def installed_distribution(name: str) -> InstalledDistribution | None:
    """
    Look up an installed package.

    :param name: package name in any spelling
    :return: the package, None if it is not installed
    """
    wanted = canonical_name(name)
    for distribution in installed_distributions():
        if canonical_name(distribution.metadata['Name'] or '') == wanted:
            return InstalledDistribution(distribution.version, _read_origin(distribution))
    return None


def _without_userinfo(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit(parts._replace(netloc=parts.netloc.rsplit('@', 1)[-1]))


def is_satisfied(reference: DirectReference, origin: InstalledOrigin | None) -> bool:
    """
    Tell whether an installed package is what a reference asks for.

    Compares URL, ref and subdirectory; credentials in the URL are ignored.

    :param reference: required reference
    :param origin: origin of the installed package
    :return: True if the package was installed from this reference
    """
    if origin is None:
        return False
    installed = (_without_userinfo(origin.url), origin.requested_revision, origin.subdirectory)
    return origin.vcs == reference.vcs and installed == reference.target


def unmet_references(path: str | os.PathLike) -> list[DirectReference]:
    """
    Return the direct references of a requirements file which are not installed.

    :param path: requirements file
    :return: unmet references; empty if the file does not exist
    """
    unmet = []
    for reference in read_direct_references(path):
        distribution = installed_distribution(reference.name)
        if distribution is None or not is_satisfied(reference, distribution.origin):
            unmet.append(reference)
    return unmet
