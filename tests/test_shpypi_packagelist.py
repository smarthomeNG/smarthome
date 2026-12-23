#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for the package list lib/shpypi.py provides to the admin interface.
"""

import json
import socket
from unittest import mock

import pytest

import tests.common as common

common.register_shng_log_levels()

from lib.scheduler import Scheduler
from lib.shpypi import Shpypi


def test_packages_of_tests_requirements_are_listed_for_the_testsuite(tmp_path, monkeypatch):
    (tmp_path / 'requirements').mkdir()
    (tmp_path / 'requirements' / 'base.txt').write_text('corepkg>=1.0\n', encoding='utf-8')
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'requirements.txt').write_text('corepkg>=1.0\ntestpkg>=2.0\n', encoding='utf-8')
    monkeypatch.setattr('lib.shpypi._shpypi_instance', None)
    monkeypatch.setattr(socket, 'socket', mock.Mock(side_effect=OSError))
    monkeypatch.setattr(Scheduler, 'get_instance', staticmethod(mock.Mock()))
    shpypi = Shpypi(base=str(tmp_path), version='0.0.0', for_tests=True)

    packages = {package['name']: package for package in shpypi.get_packagelist()}

    assert packages['testpkg']['is_required_for_testsuite'] is True
    assert packages['testpkg']['vers_req_min'] == '2.0'
    assert packages['corepkg']['is_required'] is True
    assert packages['corepkg']['is_required_for_testsuite'] is False


@pytest.mark.parametrize('revision, vers_ok', [('v1', True), ('v0', False)])
def test_packages_required_by_url_are_not_looked_up_on_pypi(tmp_path, monkeypatch, revision, vers_ok):
    info = tmp_path / 'site' / 'shng_fake_pkg-1.0.dist-info'
    info.mkdir(parents=True)
    (info / 'METADATA').write_text('Metadata-Version: 2.1\nName: shng_fake_pkg\nVersion: 1.0\n', encoding='utf-8')
    origin = {'url': 'https://example.org/repo.git', 'vcs_info': {'vcs': 'git', 'requested_revision': revision}}
    (info / 'direct_url.json').write_text(json.dumps(origin), encoding='utf-8')
    monkeypatch.syspath_prepend(str(tmp_path / 'site'))
    (tmp_path / 'requirements').mkdir()
    (tmp_path / 'requirements' / 'all.txt').write_text(
        'shng-fake-pkg @ git+https://example.org/repo.git@v1\n', encoding='utf-8'
    )
    monkeypatch.setattr('lib.shpypi._shpypi_instance', None)
    monkeypatch.setattr(socket, 'socket', mock.Mock(side_effect=OSError))
    monkeypatch.setattr(Scheduler, 'get_instance', staticmethod(mock.Mock()))
    shpypi = Shpypi(base=str(tmp_path), version='0.0.0', for_tests=True)
    queried = []
    monkeypatch.setattr(shpypi, 'get_releasedata_frompypi', lambda name: queried.append(name) or [{'title': '9.0'}])

    shpypi.get_packagelist()
    shpypi.lookup_pypi_releasedata()
    package = next(package for package in shpypi.package_list if package['name'] == 'shng_fake_pkg')

    assert 'shng_fake_pkg' not in queried
    assert package['is_required_for_plugins'] is True
    assert package['vers_installed'] == '1.0'
    assert package['vers_ok'] is vers_ok
    assert package['pypi_version'] == ''
    assert package['pypi_version_not_available_msg'] == 'direct reference'
