#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for the version bounds lib/shpypi.py applies to installed packages.
"""

import pytest

import tests.common as common

common.register_shng_log_levels()

from lib.shpypi import Shpypi


@pytest.fixture
def requirements_met(tmp_path, monkeypatch):
    """Return a function checking an installed version of 'pkg' against a version specifier."""
    monkeypatch.setattr('lib.shpypi._shpypi_instance', None)
    shpypi = Shpypi(base=str(tmp_path), version='0.0.0', for_tests=True)

    def check(specifier: str, installed: str) -> bool:
        req_file = tmp_path / 'requirements.txt'
        req_file.write_text(f'pkg{specifier}\n', encoding='utf-8')
        monkeypatch.setattr(shpypi, 'get_installed_packages', lambda: {'pkg': installed})
        return shpypi.test_requirements(str(req_file))

    return check


@pytest.mark.parametrize(
    'specifier, installed, expected',
    [
        ('>=0.16.7,<0.20', '0.19.1', True),
        ('>=0.16.7,<0.20', '0.20.0', False),
        ('>=0.16.7,<0.20', '0.21', False),
        ('<1.0', '0.99.3', True),
        ('<1.0', '1.0', False),
        ('>0.20', '0.20', False),
        ('>0.20', '0.21', True),
        ('<2025.1', '2025.0.9', True),
        ('<2025.1', '2025.1', False),
        ('<13.0', '12.9', True),
        ('<13.0', '13.0', False),
    ],
)
def test_exclusive_bounds(requirements_met, specifier, installed, expected):
    assert requirements_met(specifier, installed) is expected


def test_requirement_for_another_python_version_is_not_required(tmp_path, monkeypatch):
    monkeypatch.setattr('lib.shpypi._shpypi_instance', None)
    shpypi = Shpypi(base=str(tmp_path), version='0.0.0', for_tests=True)
    req_file = tmp_path / 'requirements.txt'
    req_file.write_text('shng-no-such-package>=2.0;python_version<"3.0"\n', encoding='utf-8')

    assert shpypi.test_requirements(str(req_file)) is True
