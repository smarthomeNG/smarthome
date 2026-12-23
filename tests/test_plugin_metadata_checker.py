#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for tools/plugin_metadata_checker.py: the plugin type in plugin.yaml is mandatory and has to be a known value.
"""

import contextlib
import importlib.util
import io
import os
import shutil
import sys
import tempfile
import textwrap
import unittest
import unittest.mock

BASE = os.path.join(os.path.dirname(__file__), '..')
TOOL_PATH = os.path.join(BASE, 'tools', 'plugin_metadata_checker.py')
sys.path.insert(0, os.path.join(BASE, 'lib'))

from lib.constants import PLUGIN_TYPES  # noqa: E402


def load_tool():
    spec = importlib.util.spec_from_file_location('plugin_metadata_checker', TOOL_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tool = load_tool()


class TestPluginTypes(unittest.TestCase):
    def test_listing_sections_cover_the_plugin_types(self):
        sections = {section[0] for section in tool.plugin_sections} - {tool.type_unclassified}

        self.assertEqual(set(PLUGIN_TYPES), sections)


class TestLocalPluginList(unittest.TestCase):
    """get_local_pluginlist() names the plugin directories only, wherever it is called from."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix='SHNG_plglist.')
        self.addCleanup(self._tmp.cleanup)
        self.root = self._tmp.name
        for name in ('.git', '.github', '_pv_a', '_pv_b', '__pycache__', 'deprecated_plugins', 'alpha', 'beta'):
            os.mkdir(os.path.join(self.root, name))
        for name in ('README.md', 'conftest.py', 'notes.txt', 'pyproject.toml'):
            with open(os.path.join(self.root, name), 'w'):
                pass

    def test_adjacent_entries_to_drop_are_all_dropped(self):
        with unittest.mock.patch.object(tool.os, 'listdir', return_value=sorted(os.listdir(self.root))):
            self.addCleanup(os.chdir, os.getcwd())
            os.chdir(self.root)
            self.assertEqual(['alpha', 'beta'], tool.get_local_pluginlist())

    def test_files_are_dropped_from_another_directory(self):
        self.assertEqual(['alpha', 'beta'], tool.get_local_pluginlist(self.root))


class TestGetPluginType(unittest.TestCase):
    """get_plugintype() tells plugins derived from one of the plugin base classes from classic ones."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix='SHNG_plgtype.')
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self._tmp.name)
        os.mkdir('foo')

    def plugin_type(self, code: str) -> str:
        with open('foo/__init__.py', 'w') as f:
            f.write(code)
        return tool.get_plugintype('foo')

    def test_base_classes(self):
        for base in ('SmartPlugin', 'MqttPlugin', 'SmartDevicePlugin', 'model.smartplugin.SmartPlugin'):
            with self.subTest(base):
                self.assertEqual('Smart', self.plugin_type(f'class Foo({base}):\n    pass\n'))

    def test_base_class_with_further_bases(self):
        self.assertEqual('Smart', self.plugin_type('class Foo(Mixin, SmartDevicePlugin):\n    pass\n'))

    def test_classic_plugin(self):
        self.assertEqual('Classic', self.plugin_type('class Foo:\n    pass\n'))

    def test_base_class_name_in_a_comment_does_not_count(self):
        self.assertEqual('Classic', self.plugin_type('# class Foo(SmartPlugin)\nclass Foo:\n    pass\n'))


class TestPluginType(unittest.TestCase):
    """check_metadata() runs inside a plugins directory that holds one plugin."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix='SHNG_plgcheck.')
        self.addCleanup(self._tmp.cleanup)
        self._cwd = os.getcwd()
        self.addCleanup(os.chdir, self._cwd)
        os.chdir(self._tmp.name)

    def check(self, type_line: str) -> str:
        """Check a plugin whose global section carries *type_line* (may be empty) and return the report."""
        os.mkdir('foo')
        with open('foo/__init__.py', 'w') as f:
            f.write('class Foo(SmartPlugin):\n    pass\n')
        with open('foo/plugin.yaml', 'w') as f:
            f.write(
                textwrap.dedent(
                    f"""
                    plugin:
                        version: 1.0.0
                        classname: Foo
                        state: ready
                        maintainer: me
                        {type_line}
                    """
                )
            )
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            tool.check_metadata('foo', False)
        return out.getvalue()

    def type_findings(self, report: str) -> list[str]:
        return [line for line in report.splitlines() if 'type' in line.lower() and line.startswith(('ERROR', 'WARN'))]

    def test_missing_type_is_an_error(self):
        findings = self.type_findings(self.check(''))

        self.assertEqual(1, len(findings))
        self.assertTrue(findings[0].startswith('ERROR'))

    def test_empty_type_is_an_error(self):
        findings = self.type_findings(self.check('type:'))

        self.assertEqual(1, len(findings))
        self.assertTrue(findings[0].startswith('ERROR'))

    def test_unknown_type_is_an_error(self):
        findings = self.type_findings(self.check('type: gadget'))

        self.assertEqual(1, len(findings))
        self.assertTrue(findings[0].startswith('ERROR'))
        self.assertIn('gadget', findings[0])

    def test_known_types_are_accepted(self):
        for plugin_type in PLUGIN_TYPES:
            with self.subTest(plugin_type):
                shutil.rmtree('foo', ignore_errors=True)
                self.assertEqual([], self.type_findings(self.check(f'type: {plugin_type}')))
