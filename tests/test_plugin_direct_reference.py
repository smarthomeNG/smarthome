#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""A plugin whose requirements name a package by URL is only loaded if that package is installed."""

import json
from typing import Any

import pytest

from lib.scheduler import Scheduler
from tests import common
from tests.mock.core import MockSmartHome

common.register_shng_log_levels()

PLUGIN = """
from lib.model.smartplugin import SmartPlugin


class ReferencePlugin(SmartPlugin):
    PLUGIN_VERSION = '1.0.0'

    def __init__(self, sh, *args, **kwargs):
        super().__init__()

    def run(self):
        self.alive = True

    def stop(self):
        self.alive = False
"""


@pytest.fixture
def load(tmp_path, monkeypatch):
    """Return a function loading a plugin whose requirements.txt names shng-fake-pkg at the tag v1."""
    package = tmp_path / 'shng_reference_plugins' / 'reference'
    package.mkdir(parents=True)
    (package / '__init__.py').write_text(PLUGIN, encoding='utf-8')
    (package / 'requirements.txt').write_text('shng-fake-pkg @ git+https://example.org/repo.git@v1\n', encoding='utf-8')
    monkeypatch.syspath_prepend(str(tmp_path))
    sh: Any = MockSmartHome()
    sh.scheduler = Scheduler(sh)
    plugins = sh.with_plugins_from(common.BASE + '/tests/resources/plugin')

    def load_plugin():
        config = {
            'plugin_name': 'wol',
            'class_name': 'ReferencePlugin',
            'class_path': 'shng_reference_plugins.reference',
        }
        return plugins.load_plugin('reference', config)

    return load_plugin


def install(site, revision: str) -> None:
    """Write the metadata pip leaves behind for shng-fake-pkg installed from the given tag."""
    info = site / 'shng_fake_pkg-1.0.dist-info'
    info.mkdir()
    (info / 'METADATA').write_text('Metadata-Version: 2.1\nName: shng-fake-pkg\nVersion: 1.0\n', encoding='utf-8')
    origin = {'url': 'https://example.org/repo.git', 'vcs_info': {'vcs': 'git', 'requested_revision': revision}}
    (info / 'direct_url.json').write_text(json.dumps(origin), encoding='utf-8')


@pytest.mark.parametrize('revision', [None, 'v0'], ids=['not installed', 'installed from another tag'])
def test_plugin_with_unmet_reference_is_not_loaded(load, tmp_path, caplog, revision):
    if revision:
        install(tmp_path, revision)

    assert load() is False
    assert 'shng-fake-pkg @ git+https://example.org/repo.git@v1' in caplog.text


def test_plugin_with_url_without_package_name_is_not_loaded(load, tmp_path, caplog):
    requirements = tmp_path / 'shng_reference_plugins' / 'reference' / 'requirements.txt'
    requirements.write_text('git+https://example.org/repo.git@v1\n', encoding='utf-8')

    assert load() is False
    assert 'git+https://example.org/repo.git@v1' in caplog.text


def test_plugin_with_installed_reference_is_loaded(load, tmp_path):
    install(tmp_path, 'v1')

    assert load() is True
