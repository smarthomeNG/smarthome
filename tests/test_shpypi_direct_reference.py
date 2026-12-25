#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
PEP 508 direct references in lib/shpypi.py: real pip installs into a temporary virtual environment
from a local git repository, without network.
"""

import logging
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path
from types import SimpleNamespace

import pytest

import tests.common as common

common.register_shng_log_levels()

import lib.vardir
from lib.direct_reference import installed_distribution
from lib.shpypi import Shpypi

pytestmark = pytest.mark.skipif(os.name == 'nt' or shutil.which('git') is None, reason='needs git and posix')

PACKAGE = 'shng-demo-pkg'

BUILD_BACKEND = """
import os, zipfile

def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    version = open('VERSION').read().strip()
    info = f'shng_demo_pkg-{version}.dist-info'
    name = f'shng_demo_pkg-{version}-py3-none-any.whl'
    with zipfile.ZipFile(os.path.join(wheel_directory, name), 'w') as wheel:
        wheel.writestr('shng_demo_pkg.py', open('shng_demo_pkg.py').read())
        wheel.writestr(info + '/METADATA', f'Metadata-Version: 2.1\\nName: shng-demo-pkg\\nVersion: {version}\\n')
        wheel.writestr(info + '/WHEEL', 'Wheel-Version: 1.0\\nRoot-Is-Purelib: true\\nTag: py3-none-any\\n')
        wheel.writestr(info + '/RECORD', '')
    return name
"""


@pytest.fixture(scope='module')
def repository(tmp_path_factory) -> str:
    """Git repository with the tags v1 and v2 of a package, both with version 1.0. Returns its URL."""
    repo = tmp_path_factory.mktemp('repo')

    def git(*args):
        identity = ['-c', 'user.name=test', '-c', 'user.email=test@example.invalid']
        unsigned = ['-c', 'commit.gpgsign=false', '-c', 'tag.gpgsign=false']
        subprocess.run(['git', *identity, *unsigned, *args], cwd=repo, check=True, capture_output=True)

    (repo / 'pyproject.toml').write_text(
        '[build-system]\nrequires = []\nbuild-backend = "backend"\nbackend-path = ["."]\n', encoding='utf-8'
    )
    (repo / 'backend.py').write_text(BUILD_BACKEND, encoding='utf-8')
    (repo / 'VERSION').write_text('1.0\n', encoding='utf-8')
    git('init', '-q')
    for tag in ('v1', 'v2'):
        (repo / 'shng_demo_pkg.py').write_text(f'TAG = {tag!r}\n', encoding='utf-8')
        git('add', '-A')
        git('commit', '-qm', tag)
        git('tag', tag)
    return f'git+file://localhost{repo}'  # older pip rejects a URL without host


class Installation:
    """An shng directory with plugins, and a virtual environment pip installs into."""

    def __init__(self, base: Path, shpypi: Shpypi, site_packages: Path):
        self.base = base
        self.shpypi = shpypi
        self.site_packages = site_packages

    def add_plugin(self, name: str, *requirements: str) -> None:
        plugin = self.base / 'plugins' / name
        plugin.mkdir(parents=True, exist_ok=True)
        (plugin / 'plugin.yaml').write_text('plugin:\n  version: 1.0.0\n', encoding='utf-8')
        (plugin / 'requirements.txt').write_text(''.join(f'{line}\n' for line in requirements), encoding='utf-8')
        configured = sorted(path.name for path in (self.base / 'plugins').iterdir())
        (self.base / 'plugin.yaml').write_text(
            ''.join(f'{plugin}:\n    plugin_name: {plugin}\n' for plugin in configured), encoding='utf-8'
        )

    def check(self) -> int:
        return self.shpypi.test_conf_plugins_requirements(str(self.base / 'plugin'), str(self.base / 'plugins'))

    def generated(self) -> str:
        return (self.base / 'requirements' / 'conf_all.txt').read_text(encoding='utf-8')

    def installed_tag(self) -> str | None:
        module = self.site_packages / 'shng_demo_pkg.py'
        return module.read_text(encoding='utf-8').split("'")[1] if module.exists() else None


@pytest.fixture
def installation(tmp_path, monkeypatch):
    environment = tmp_path / 'venv'
    venv.create(environment, with_pip=True)
    site_packages = environment / 'lib' / f'python{sys.version_info[0]}.{sys.version_info[1]}' / 'site-packages'
    monkeypatch.syspath_prepend(str(site_packages))
    monkeypatch.setenv('PIP_NO_INDEX', '1')
    monkeypatch.setattr('lib.shpypi.is_virtualenv', lambda: True)
    monkeypatch.setattr('lib.shpypi._shpypi_instance', None)
    lib.vardir.set_var_dir(str(tmp_path / 'var'))

    base = tmp_path / 'shng'
    for directory in ('requirements', 'plugins', 'lib'):
        (base / directory).mkdir(parents=True)
    shpypi = Shpypi(base=str(base), version='2.1.0', for_tests=True)
    shpypi.req_files.sh_basedir = str(base)
    shpypi.sh = SimpleNamespace(_pip_command=str(environment / 'bin' / 'pip'))
    yield Installation(base, shpypi, site_packages)
    lib.vardir.set_var_dir(None)


def test_reference_is_installed_once_then_shng_starts(installation, repository):
    installation.add_plugin('one', f'{PACKAGE} @ {repository}@v1')

    assert installation.check() == 0
    assert installation.installed_tag() == 'v1'
    assert installation.check() == 1


def test_changed_ref_is_installed_although_the_version_is_the_same(installation, repository):
    installation.add_plugin('one', f'{PACKAGE} @ {repository}@v1')
    installation.check()
    installation.add_plugin('one', f'{PACKAGE} @ {repository}@v2')

    assert installation.check() == 0
    assert installation.installed_tag() == 'v2'


def test_failing_reference_neither_aborts_nor_restarts(installation, repository, caplog):
    installation.add_plugin('one', f'{PACKAGE} @ {repository}@no-such-tag')

    assert installation.check() == 1
    assert installation.installed_tag() is None
    assert "Plugin 'one' will not be loaded" in caplog.text


def test_bare_requirement_of_a_referenced_package_is_not_looked_up_in_the_index(installation, repository):
    installation.add_plugin('one', f'{PACKAGE} @ {repository}@v1')
    installation.add_plugin('two', f'{PACKAGE}>=1.0')

    assert installation.check() == 0
    assert installation.installed_tag() == 'v1'


def test_same_reference_of_two_plugins_is_written_once(installation, repository):
    line = f'{PACKAGE} @ {repository}@v1  # pinned'
    installation.add_plugin('one', line)
    installation.add_plugin('two', line)

    installation.check()

    generated = installation.generated()
    assert generated.count(f'{PACKAGE} @ {repository}@v1') == 1
    assert "configured plugin 'one'" in generated and "configured plugin 'two'" in generated


def test_conflicting_references_install_nothing_and_name_the_plugins(installation, repository, caplog):
    installation.add_plugin('one', f'{PACKAGE} @ {repository}@v1')
    installation.add_plugin('two', f'{PACKAGE} @ {repository}@v2')

    with caplog.at_level(logging.ERROR):
        assert installation.check() == 1

    assert installation.installed_tag() is None
    assert "plugin 'one'" in caplog.text and "plugin 'two'" in caplog.text


def test_reference_outside_of_a_plugin_is_left_out(installation, repository, caplog):
    (installation.base / 'lib' / 'requirements.txt').write_text(f'{PACKAGE} @ {repository}@v1\n', encoding='utf-8')
    installation.add_plugin('one', 'pytest')

    assert installation.check() == 1

    assert PACKAGE not in installation.generated()
    assert 'only plugins may require packages by URL' in caplog.text
    assert installed_distribution(PACKAGE) is None


def test_no_restart_if_pip_succeeds_but_the_requirement_stays_unmet(installation, tmp_path, caplog):
    pip = tmp_path / 'pip'
    pip.write_text('#!/bin/sh\n', encoding='utf-8')
    pip.chmod(0o700)
    installation.shpypi.sh = SimpleNamespace(_pip_command=str(pip))
    installation.add_plugin('one', 'shng-no-such-package>=1.0')

    assert installation.check() == 1
    assert 'still not met' in caplog.text


def test_reference_for_another_python_does_not_hide_the_index_requirement(installation, repository, caplog):
    installation.add_plugin('one', f'pytest @ {repository}@v1 ; python_version < "3.0"', 'pytest>=999999')

    installation.check()

    assert 'pytest>=999999' in (installation.base / 'requirements' / 'conf_all.txt').read_text(encoding='utf-8')
    assert 'No matching distribution found for pytest' in caplog.text


@pytest.mark.parametrize('line', ['{url}@v1', '-e {url}@v1', '{url}@v1#egg=shng-demo-pkg'])
def test_url_without_package_name_is_left_out_without_aborting(installation, repository, caplog, line):
    installation.add_plugin('one', 'pytest', line.format(url=repository))

    assert installation.check() == 1

    assert installation.installed_tag() is None
    assert repository not in installation.base.joinpath('requirements').joinpath('conf_all.txt').read_text()
    assert "Plugin 'one' will not be loaded" in caplog.text


@pytest.mark.parametrize('directory', ['lib', 'modules/demo'])
@pytest.mark.parametrize('line', ['shng-demo-pkg @ {url}@v1', '{url}@v1'])
def test_url_requirement_of_core_or_a_module_stops_the_start(installation, repository, capsys, directory, line):
    target = installation.base / directory
    target.mkdir(parents=True, exist_ok=True)
    (target / 'requirements.txt').write_text(line.format(url=repository) + '\n', encoding='utf-8')

    assert installation.shpypi.test_core_requirements(logging=False) == -1

    assert repository in capsys.readouterr().out
    assert installation.installed_tag() is None
