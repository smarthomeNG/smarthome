"""The developer documentation quotes dev/sample_plugin/__init__.py between fixed lines."""

import os
import re
import unittest

BASE = os.path.realpath(os.path.join(os.path.dirname(__file__), '..'))
DOC = os.path.join(BASE, 'doc/user/source/entwicklung/plugins/kurzanleitung/plugin_in5minutes.rst')
SAMPLE = '/dev/sample_plugin/__init__.py'


class TestSamplePluginQuotes(unittest.TestCase):
    def test_quoted_lines_exist_in_order(self):
        with open(DOC, encoding='utf-8') as f:
            doc = f.read()
        with open(BASE + SAMPLE, encoding='utf-8') as f:
            code = f.read()

        quotes = re.findall(
            rf'literalinclude:: {re.escape(SAMPLE)}\n.*\n\s+:start-after: (.+)\n\s+:end-before: (.+)', doc
        )

        self.assertGreater(len(quotes), 0)
        for start, end in quotes:
            with self.subTest(start=start):
                self.assertIn(start, code)
                self.assertIn(end, code.split(start, 1)[1])
