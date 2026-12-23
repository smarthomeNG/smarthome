#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for tools/check_plugin.py: the code check reads the plugin and its web interface.
"""

import contextlib
import importlib.util
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'tools'))


def load_tool():
    """Imports check_plugin, which imports its sibling tool by name and changes the working directory."""
    cwd = os.getcwd()
    sys.path.insert(0, TOOLS)
    try:
        spec = importlib.util.spec_from_file_location('check_plugin', os.path.join(TOOLS, 'check_plugin.py'))
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(TOOLS)
        os.chdir(cwd)


tool = load_tool()

PLUGIN = """\
class Foo(SmartPlugin):
    def __init__(self, sh):
        super().__init__()
        self.init_webinterface(WebInterface)

    def stop(self):
        pass

    def init_webinterface(self, cls):
        from .webif import WebInterface
"""

SAMPLE_HINT = 'sample plugin in the comments of the web interface code'


class TestCheckCode(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='SHNG_chkplg.')
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        Path('__init__.py').write_text(PLUGIN)

    def report(self, webif: str | None) -> str:
        if webif is not None:
            os.mkdir('webif')
            Path('webif/__init__.py').write_text(webif)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            tool.check_code('foo')
        return ' '.join(out.getvalue().split())  # the tool wraps its messages

    def test_template_comment_in_the_web_interface_is_reported(self):
        self.assertIn(SAMPLE_HINT, self.report('#  Web interface of the Sample Plugin\n'))

    def test_replaced_template_comment_is_not_reported(self):
        self.assertNotIn(SAMPLE_HINT, self.report('#  Web interface of foo\n'))

    def test_missing_web_interface_file_is_tolerated(self):
        self.assertNotIn(SAMPLE_HINT, self.report(None))

    def test_init_and_stop_are_looked_up_in_the_plugin_code(self):
        report = self.report('#  Web interface of foo\n')

        self.assertNotIn('__init__() method not found', report)
        self.assertNotIn('no stop() method found', report)


if __name__ == '__main__':
    unittest.main()
