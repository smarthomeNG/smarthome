#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
The test and documentation requirements must not contradict the requirements SmartHomeNG runs with.
"""

from pathlib import Path

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from lib.direct_reference import parse_direct_reference

BASE_DIR = Path(__file__).resolve().parent.parent
LIVE_FILES = [BASE_DIR / 'lib' / 'requirements.txt', *sorted(BASE_DIR.glob('modules/*/requirements.txt'))]
TOOL_FILES = [BASE_DIR / 'tests' / 'requirements.txt', BASE_DIR / 'doc' / 'requirements.txt']


def read_requirements(path: Path) -> dict[str, set[str]]:
    """
    Read the version requirements of a requirements file.

    :param path: requirements file
    :return: package name -> its requirements (specifier plus marker), one entry per line of the file
    """
    result: dict[str, set[str]] = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.split('#', 1)[0].strip()
        if line:
            req = Requirement(line)
            result.setdefault(canonicalize_name(req.name), set()).add(f'{req.specifier};{req.marker or ""}')
    return result


@pytest.mark.parametrize('live_file', LIVE_FILES, ids=lambda path: str(path.relative_to(BASE_DIR)))
def test_core_and_modules_require_no_package_by_url(live_file: Path):
    lines = live_file.read_text(encoding='utf-8').splitlines()

    assert [line for line in lines if parse_direct_reference(line)] == []


@pytest.mark.parametrize('tool_file', TOOL_FILES, ids=lambda path: str(path.relative_to(BASE_DIR)))
def test_packages_shared_with_core_have_the_same_requirement(tool_file: Path):
    live: dict[str, set[str]] = {}
    for path in LIVE_FILES:
        for name, requirements in read_requirements(path).items():
            live.setdefault(name, set()).update(requirements)
    tools = read_requirements(tool_file)

    shared = tools.keys() & live.keys()

    assert 'ruamel-yaml' in shared
    assert {name: tools[name] for name in shared} == {name: live[name] for name in shared}
