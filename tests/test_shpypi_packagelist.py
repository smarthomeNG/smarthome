#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for the package list lib/shpypi.py provides to the admin interface.
"""

import socket
from unittest import mock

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
