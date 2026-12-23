#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for lib/shyaml.py

Coverage:
  - yaml_load()             — valid file, missing file, malformed YAML
  - yaml_load_fromstring()  — string input, ordered dict
  - yaml_save()             — round-trip write + reload
  - yaml_save_roundtrip()   — ruamel-based round-trip preserving comments
  - yaml_load_roundtrip()   — ruamel-based load
  - setInDict() / get_parent() / get_key()  — path helpers
  - Shyaml class            — getvalue, setvalue, getnode
"""

import contextlib
import os
import signal
import stat
import sys
import tempfile
import textwrap
import unittest
from collections import OrderedDict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import lib.shyaml as shyaml


# ===========================================================================
# yaml_load
# ===========================================================================


class TestYamlLoad(unittest.TestCase):
    def _write_tmpfile(self, content):
        f = tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8')
        f.write(textwrap.dedent(content))
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    # --- happy path ---

    def test_loads_simple_dict(self):
        path = self._write_tmpfile("""
            key1: value1
            key2: 42
        """)
        result = shyaml.yaml_load(path)
        self.assertIsInstance(result, dict)
        self.assertEqual(result['key1'], 'value1')
        self.assertEqual(result['key2'], 42)

    def test_loads_nested_dict(self):
        path = self._write_tmpfile("""
            outer:
                inner: hello
                num: 7
        """)
        result = shyaml.yaml_load(path)
        self.assertEqual(result['outer']['inner'], 'hello')
        self.assertEqual(result['outer']['num'], 7)

    def test_loads_list_value(self):
        path = self._write_tmpfile("""
            items:
                - alpha
                - beta
                - gamma
        """)
        result = shyaml.yaml_load(path)
        self.assertEqual(result['items'], ['alpha', 'beta', 'gamma'])

    def test_loads_boolean_values(self):
        path = self._write_tmpfile("""
            flag_true: true
            flag_false: false
        """)
        result = shyaml.yaml_load(path)
        self.assertIs(result['flag_true'], True)
        self.assertIs(result['flag_false'], False)

    def test_loads_null_as_none(self):
        path = self._write_tmpfile("""
            empty: null
        """)
        result = shyaml.yaml_load(path)
        self.assertIsNone(result['empty'])

    def test_ordered_returns_ordered_dict(self):
        path = self._write_tmpfile("""
            z_key: last
            a_key: first
        """)
        result = shyaml.yaml_load(path, ordered=True)
        self.assertIsInstance(result, OrderedDict)

    # --- error path ---

    def test_missing_file_returns_none(self):
        result = shyaml.yaml_load('/nonexistent/path/file.yaml', ignore_notfound=True)
        self.assertIsNone(result)

    def test_missing_file_without_ignore_also_returns_none(self):
        # With ignore_notfound=False a warning is logged but None still returned
        result = shyaml.yaml_load('/nonexistent/path/file.yaml')
        self.assertIsNone(result)

    def test_malformed_yaml_returns_none(self):
        path = self._write_tmpfile("""
            key: [unclosed bracket
        """)
        result = shyaml.yaml_load(path)
        self.assertIsNone(result)


# ===========================================================================
# yaml_load_fromstring
# ===========================================================================


class TestYamlLoadFromString(unittest.TestCase):
    # yaml_load_fromstring returns a (data, errstr) tuple

    def test_content_is_not_logged(self):
        with self.assertLogs('lib.shyaml', level='DEBUG') as logs:
            shyaml.yaml_load_fromstring('password: secret_value\n')
            shyaml.yaml_load_fromstring('password: secret_value\n', ordered=True)
        self.assertNotIn('secret_value', '\n'.join(logs.output))

    def test_simple_dict(self):
        data, err = shyaml.yaml_load_fromstring('key: value\nnum: 3\n')
        self.assertEqual(data['key'], 'value')
        self.assertEqual(data['num'], 3)
        self.assertEqual(err, '')

    def test_empty_string_returns_none_data(self):
        data, err = shyaml.yaml_load_fromstring('')
        self.assertIsNone(data)

    def test_nested_structure(self):
        yaml_str = textwrap.dedent("""
            parent:
                child: value
        """)
        data, err = shyaml.yaml_load_fromstring(yaml_str)
        self.assertEqual(data['parent']['child'], 'value')

    def test_ordered_returns_ordered_dict(self):
        data, err = shyaml.yaml_load_fromstring('z: 1\na: 2\n', ordered=True)
        self.assertIsInstance(data, OrderedDict)
        keys = list(data.keys())
        self.assertEqual(keys[0], 'z')
        self.assertEqual(keys[1], 'a')

    def test_list_at_top_level(self):
        data, err = shyaml.yaml_load_fromstring('- one\n- two\n- three\n')
        self.assertEqual(data, ['one', 'two', 'three'])

    def test_malformed_yaml_returns_none_with_error(self):
        data, err = shyaml.yaml_load_fromstring('key: [unclosed')
        self.assertIsNone(data)
        self.assertNotEqual(err, '')


# ===========================================================================
# yaml_save + round-trip
# ===========================================================================


class TestYamlComposeFromString(unittest.TestCase):
    def test_scalar_nodes_keep_text_and_quoting(self):
        root = shyaml.yaml_compose_fromstring("a: 3.10\nb: '3.10'\n")
        (_, plain), (_, quoted) = root.value
        self.assertEqual(('3.10', None), (plain.value, plain.style))
        self.assertEqual(('3.10', "'"), (quoted.value, quoted.style))

    def test_text_with_yaml_directive(self):
        root = shyaml.yaml_compose_fromstring('%YAML 1.1\n---\nroom:\n    cache: yes\n')

        key_node, value_node = root.value[0]
        self.assertEqual('room', key_node.value)
        self.assertEqual('yes', value_node.value[0][1].value)

    def test_empty_document_is_none(self):
        self.assertIsNone(shyaml.yaml_compose_fromstring(''))

    def test_invalid_yaml_raises(self):
        from ruamel.yaml import YAMLError

        with self.assertRaises(YAMLError):
            shyaml.yaml_compose_fromstring('a: [\n')


class TestYamlSave(unittest.TestCase):
    def test_save_and_reload(self):
        f = tempfile.NamedTemporaryFile(suffix='.yaml', delete=False)
        f.close()
        self.addCleanup(os.unlink, f.name)

        data = {'key1': 'value1', 'num': 42, 'nested': {'a': 1}}
        shyaml.yaml_save(f.name, data)

        reloaded = shyaml.yaml_load(f.name)
        self.assertIsNotNone(reloaded)
        self.assertEqual(reloaded['key1'], 'value1')
        self.assertEqual(reloaded['num'], 42)
        self.assertEqual(reloaded['nested']['a'], 1)

    def test_save_creates_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, 'test.yaml')
            shyaml.yaml_save(path, {'x': 1})
            self.assertTrue(os.path.exists(path))


class TestYamlRoundtrip(unittest.TestCase):
    """yaml_load_roundtrip / yaml_save_roundtrip use ruamel.yaml."""

    def test_roundtrip_preserves_data(self):
        src = textwrap.dedent("""\
            # A comment
            key1: value1
            key2: 42
        """)
        f = tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8')
        f.write(src)
        f.close()
        self.addCleanup(os.unlink, f.name)

        data = shyaml.yaml_load_roundtrip(f.name)
        self.assertIsNotNone(data)
        self.assertEqual(data['key1'], 'value1')
        self.assertEqual(data['key2'], 42)

    def test_save_roundtrip_writes_file(self):
        f = tempfile.NamedTemporaryFile(suffix='.yaml', delete=False)
        f.close()
        self.addCleanup(os.unlink, f.name)

        data = shyaml.yaml_load_roundtrip(f.name) or shyaml.get_emptynode()
        data['newkey'] = 'newvalue'
        shyaml.yaml_save_roundtrip(f.name, data, create_backup=False)

        reloaded = shyaml.yaml_load(f.name)
        self.assertIsNotNone(reloaded)
        self.assertEqual(reloaded['newkey'], 'newvalue')


# ===========================================================================
# Path helpers: setInDict, get_parent, get_key
# ===========================================================================


DUPLICATE_KEY_YAML = textwrap.dedent("""\
    kino:
        ps3:
            enter:
                lirc_key: kreuz
            left:
                lirc_key: left
            enter:
                lirc_key: return
""")


class TestDuplicateKeys(unittest.TestCase):
    """A key defined twice in one mapping is reported with its real line numbers."""

    def _write_tmpfile(self, content):
        f = tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8')
        f.write(content)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_yaml_load_warns_naming_key_and_lines(self):
        path = self._write_tmpfile(DUPLICATE_KEY_YAML)
        with self.assertLogs('lib.shyaml', 'WARNING') as logs:
            result = shyaml.yaml_load(path, ordered=True)
        text = '\n'.join(logs.output)
        self.assertIn('"enter"', text)
        self.assertIn('line 7', text)
        self.assertIn('line 3', text)
        self.assertNotIn('line 13', text)
        self.assertEqual(result['kino']['ps3']['enter']['lirc_key'], 'return')

    def test_yaml_load_unordered_rejects_duplicates_with_real_lines(self):
        path = self._write_tmpfile(DUPLICATE_KEY_YAML)
        with self.assertLogs('lib.shyaml', 'ERROR') as logs:
            result = shyaml.yaml_load(path)
        self.assertIsNone(result)
        text = '\n'.join(logs.output)
        self.assertIn('"enter"', text)
        self.assertIn('line 7', text)
        self.assertNotIn('line 13', text)

    def test_yaml_load_fromstring_warns_with_unscaled_lines(self):
        with self.assertLogs('lib.shyaml', 'WARNING') as logs:
            shyaml.yaml_load_fromstring(DUPLICATE_KEY_YAML, ordered=True)
        text = '\n'.join(logs.output)
        self.assertIn('line 7', text)
        self.assertIn('line 3', text)

    def test_no_warning_for_unique_keys(self):
        path = self._write_tmpfile('a:\n    x: 1\nb:\n    x: 2\n')
        with self.assertNoLogs('lib.shyaml', 'WARNING'):
            shyaml.yaml_load(path, ordered=True)

    def test_no_warning_for_key_overriding_a_merge(self):
        path = self._write_tmpfile('base: &b\n    a: 1\nx:\n    <<: *b\n    a: 2\n')
        with self.assertNoLogs('lib.shyaml', 'WARNING'):
            result = shyaml.yaml_load(path)
        self.assertEqual(result['x']['a'], 2)

    def test_roundtrip_error_has_key_and_real_line_numbers(self):
        path = self._write_tmpfile(DUPLICATE_KEY_YAML)
        with self.assertLogs('lib.shyaml', 'ERROR') as logs:
            with self.assertRaises(Exception) as ctx:
                shyaml.yaml_load_roundtrip(path, raise_on_error=True)
        for text in (str(ctx.exception), '\n'.join(logs.output)):
            self.assertIn('"enter"', text)
            self.assertIn('line 7', text)
            self.assertNotIn('line 13', text)


class TestRoundtripFidelity(unittest.TestCase):
    """Loading and saving a file changes nothing but the edited values."""

    def _write_tmpfile(self, content):
        f = tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8')
        f.write(content)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def _save_unchanged(self, content):
        path = self._write_tmpfile(content)
        shyaml.yaml_save_roundtrip(path, shyaml.yaml_load_roundtrip(path, raise_on_error=True))
        with open(path, encoding='utf-8') as f:
            return path, f.read()

    def test_unchanged_file_is_written_back_as_it_was(self):
        content = textwrap.dedent("""\
            # header comment

            room:
                # comment before a key
                light:
                    type: bool  # inline comment
                    visu_acl: 'rw'
                    knx_listen:
                    -   1/1/1
                    -   1/1/2

                temp:
                    type: num
        """)
        self.assertEqual(content, self._save_unchanged(content)[1])

    def test_edit_changes_only_the_edited_line(self):
        content = 'a:\n    # keep me\n    b: 1\n    c: two\n'
        path = self._write_tmpfile(content)
        data = shyaml.yaml_load_roundtrip(path, raise_on_error=True)
        data['a']['b'] = 2
        shyaml.yaml_save_roundtrip(path, data)
        with open(path, encoding='utf-8') as f:
            self.assertEqual('a:\n    # keep me\n    b: 2\n    c: two\n', f.read())

    def test_block_scalars_are_read_unchanged(self):
        path = self._write_tmpfile('literal: |\n    line 1\n    line 2\nfolded: >\n    one\n    two\n')
        for data in (shyaml.yaml_load(path), shyaml.yaml_load_roundtrip(path)):
            self.assertEqual('line 1\nline 2\n', data['literal'])
            self.assertEqual('one two\n', data['folded'])

    def test_yaml_version_of_the_file_is_kept(self):
        path, text = self._save_unchanged('%YAML 1.1\n---\na: yes\nb: 1\n')
        self.assertTrue(text.startswith('%YAML 1.1'))
        self.assertIs(True, shyaml.yaml_load(path)['a'])

        path, text = self._save_unchanged('a: yes\nb: 1\n')
        self.assertNotIn('%YAML', text)
        self.assertEqual('yes', shyaml.yaml_load(path)['a'])

    def test_comments_between_directive_and_document_start_are_kept(self):
        content = '%YAML 1.1\n# vim: set expandtab\n---\n\na:\n    b: 1\n'
        self.assertEqual(content, self._save_unchanged(content)[1])
        content = '\n%YAML 1.1\n# vim: set expandtab\n---\na: 1\n'
        self.assertEqual(content, self._save_unchanged(content)[1])

    def test_data_is_written_in_shng_style(self):
        self.assertEqual('a:\n    l:\n    -   x\n', shyaml.yaml_dump_roundtrip({'a': {'l': ['x']}}))

    def test_numbers_with_leading_zeros_keep_their_value(self):
        path, _ = self._save_unchanged('a: 010\nb: 0123\nphone: 0049123456\n')
        data = shyaml.yaml_load(path)
        self.assertEqual({'a': 10, 'b': 123, 'phone': 49123456}, data)

    def test_new_file_has_no_yaml_directive(self):
        path = self._write_tmpfile('')
        data = shyaml.get_emptynode()
        data['a'] = 'on'
        shyaml.yaml_save_roundtrip(path, data)
        with open(path, encoding='utf-8') as f:
            text = f.read()
        self.assertNotIn('%YAML', text)
        self.assertEqual('on', shyaml.yaml_load(path)['a'])

    def test_parse_error_reports_the_real_line(self):
        path = self._write_tmpfile('a: 1\nb: 2\nc: [unclosed\n')
        with self.assertLogs('lib.shyaml', 'ERROR') as logs:
            shyaml.yaml_load(path)
        self.assertIn('line 3', '\n'.join(logs.output))


class TestPathHelpers(unittest.TestCase):
    def test_set_in_dict_top_level(self):
        d = {}
        shyaml.setInDict(d, 'key', 'value')
        self.assertEqual(d['key'], 'value')

    def test_set_in_dict_nested_path(self):
        d = {'a': {'b': {}}}
        shyaml.setInDict(d, 'a.b.c', 'deep')
        self.assertEqual(d['a']['b']['c'], 'deep')

    def test_get_parent_simple(self):
        self.assertEqual(shyaml.get_parent('outer.inner'), 'outer')

    def test_get_parent_deep(self):
        self.assertEqual(shyaml.get_parent('a.b.c.d'), 'a.b.c')

    def test_get_parent_single_key(self):
        # Single key has no parent — returns empty string
        self.assertEqual(shyaml.get_parent('key'), '')

    def test_get_key_simple(self):
        self.assertEqual(shyaml.get_key('outer.inner'), 'inner')

    def test_get_key_deep(self):
        self.assertEqual(shyaml.get_key('a.b.c.d'), 'd')

    def test_get_key_single(self):
        self.assertEqual(shyaml.get_key('only'), 'only')


# ===========================================================================
# Shyaml class
# ===========================================================================


class TestYamlfileClass(unittest.TestCase):
    """Tests for the yamlfile class (path without .yaml extension expected)."""

    def _make_file(self, content):
        """Write content to a temp .yaml file; return path WITHOUT .yaml."""
        f = tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8')
        f.write(textwrap.dedent(content))
        f.close()
        self.addCleanup(os.unlink, f.name)
        # yamlfile appends YAML_FILE (.yaml) internally, so strip it
        return f.name[:-5]  # remove '.yaml'

    def test_getvalue_top_level(self):
        path = self._make_file("""
            key1: hello
            key2: 99
        """)
        yf = shyaml.yamlfile(path)
        yf.load()
        self.assertEqual(yf.getvalue('key1'), 'hello')
        self.assertEqual(yf.getvalue('key2'), 99)

    def test_getvalue_nested(self):
        path = self._make_file("""
            outer:
                inner: world
        """)
        yf = shyaml.yamlfile(path)
        yf.load()
        self.assertEqual(yf.getvalue('outer.inner'), 'world')

    def test_getvalue_missing_returns_none(self):
        path = self._make_file('key: value\n')
        yf = shyaml.yamlfile(path)
        yf.load()
        self.assertIsNone(yf.getvalue('nonexistent'))

    def test_getnode_returns_subtree(self):
        path = self._make_file("""
            section:
                a: 1
                b: 2
        """)
        yf = shyaml.yamlfile(path)
        yf.load()
        node = yf.getnode('section')
        self.assertIsNotNone(node)

    def test_setvalue_and_reload(self):
        path = self._make_file('key: original\n')
        yf = shyaml.yamlfile(path)
        yf.load()
        yf.setvalue('key', 'modified')
        yf.save()
        yf2 = shyaml.yamlfile(path)
        yf2.load()
        self.assertEqual(yf2.getvalue('key'), 'modified')

    def test_setvalue_none_removes_top_level_key(self):
        path = self._make_file("""
            first: 1
            second: 2
        """)
        yf = shyaml.yamlfile(path)
        yf.load()
        yf.setvalue('first', None)
        self.assertIsNone(yf.getvalue('first'))
        self.assertEqual(yf.getvalue('second'), 2)

    def test_setvalue_none_removes_top_level_key_persists_after_save(self):
        path = self._make_file('first: 1\nsecond: 2\n')
        yf = shyaml.yamlfile(path)
        yf.load()
        yf.setvalue('first', None)
        yf.save()
        yf2 = shyaml.yamlfile(path)
        yf2.load()
        self.assertIsNone(yf2.getvalue('first'))
        self.assertEqual(yf2.getvalue('second'), 2)

    def test_setvalue_none_removes_nested_key(self):
        path = self._make_file("""
            parent:
                child: 1
                sibling: 2
        """)
        yf = shyaml.yamlfile(path)
        yf.load()
        yf.setvalue('parent.child', None)
        self.assertIsNone(yf.getvalue('parent.child'))
        self.assertEqual(yf.getvalue('parent.sibling'), 2)

    def test_setvalue_after_loading_null_root(self):
        # A file whose only top-level key was removed (setvalue(path, None)'s
        # "cleanup empty parent" branch) ends up with a literal `null` root.
        # Loading that must not leave self.data as None, or every subsequent
        # setvalue() silently no-ops (TypeError swallowed in setInDict).
        path = self._make_file('null\n')
        yf = shyaml.yamlfile(path)
        yf.load()
        yf.setvalue('new', {'type': 'num'})
        yf.save()

        yf2 = shyaml.yamlfile(path)
        yf2.load()
        self.assertEqual(yf2.getnode('new'), {'type': 'num'})

    def test_setvalue_creates_missing_ancestors(self):
        path = self._make_file('existing: yes\n')
        yf = shyaml.yamlfile(path)
        yf.load()

        self.assertTrue(yf.setvalue('a.b.c', {'type': 'num'}))
        yf.save()

        yf2 = shyaml.yamlfile(path)
        yf2.load()
        self.assertEqual(yf2.getnode('a.b.c'), {'type': 'num'})
        self.assertEqual(yf2.getvalue('existing'), 'yes')

    def test_setvalue_below_a_leaf_fails_and_keeps_the_leaf(self):
        path = self._make_file('a:\n    type: num\n')
        yf = shyaml.yamlfile(path)
        yf.load()

        self.assertFalse(yf.setvalue('a.type.x', 1))
        self.assertFalse(yf.setvalue('a.type.x.y', 1))
        self.assertEqual(yf.getvalue('a.type'), 'num')

    def test_setleafvalue_creates_branch_and_leaf(self):
        # setleafvalue creates the branch of the leaf and the leaf.
        path = self._make_file('existing: yes\n')
        yf = shyaml.yamlfile(path)
        yf.load()
        yf.setleafvalue('new.nested', 'key', 'deep_value')
        yf.save()
        yf2 = shyaml.yamlfile(path)
        yf2.load()
        self.assertEqual(yf2.getvalue('new.nested.key'), 'deep_value')

    def test_getnodetype_leaf(self):
        # yamlfile uses 'leaf' (not 'scalar') for terminal value nodes
        path = self._make_file('key: value\n')
        yf = shyaml.yamlfile(path)
        yf.load()
        self.assertEqual(yf.getnodetype('key'), 'leaf')

    def test_getnodetype_branch(self):
        # yamlfile uses 'branch' (not 'map') for non-terminal nodes
        path = self._make_file('section:\n    child: x\n')
        yf = shyaml.yamlfile(path)
        yf.load()
        self.assertEqual(yf.getnodetype('section'), 'branch')

    def test_getvaluetype_str(self):
        path = self._make_file('key: hello\n')
        yf = shyaml.yamlfile(path)
        yf.load()
        self.assertEqual(yf.getvaluetype('key'), 'str')

    def test_getvaluetype_int(self):
        path = self._make_file('key: 42\n')
        yf = shyaml.yamlfile(path)
        yf.load()
        self.assertEqual(yf.getvaluetype('key'), 'int')

    def test_getvaluetype_bool(self):
        path = self._make_file('key: true\n')
        yf = shyaml.yamlfile(path)
        yf.load()
        self.assertEqual(yf.getvaluetype('key'), 'bool')


def _save_roundtrip(path, value):
    data = shyaml.get_emptynode()
    data['key'] = value
    shyaml.yaml_save_roundtrip(path, data)


def _save_plain(path, value):
    shyaml.yaml_save(path, {'key': value})


@contextlib.contextmanager
def _file_size_limit(size):
    """Let writing beyond ``size`` bytes of a file fail, as a full disk does."""
    import resource

    limits = resource.getrlimit(resource.RLIMIT_FSIZE)
    handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (size, limits[1]))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, limits)
        signal.signal(signal.SIGXFSZ, handler)


@unittest.skipIf(os.name == 'nt', 'POSIX file semantics')
class TestAtomicSave(unittest.TestCase):
    """yaml_save() replaces a file as a whole."""

    save = staticmethod(_save_plain)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = os.path.realpath(tmp.name)
        self.path = os.path.join(self.dir, 'test.yaml')

    def _write(self, path, text='key: old\n', mode=0o640):
        with open(path, 'w') as f:
            f.write(text)
        os.chmod(path, mode)

    def _read(self, path):
        with open(path) as f:
            return f.read()

    def test_old_content_is_not_overwritten_in_place(self):
        self._write(self.path)
        os.link(self.path, self.path + '.link')

        self.save(self.path, 'new')

        self.assertEqual('key: new', self._read(self.path).strip())
        self.assertEqual('key: old\n', self._read(self.path + '.link'))

    def test_failed_write_keeps_the_file_and_leaves_nothing_behind(self):
        self._write(self.path)

        with _file_size_limit(100), self.assertRaises(OSError):
            self.save(self.path, 'x' * 1000)

        self.assertEqual('key: old\n', self._read(self.path))
        self.assertEqual(['test.yaml'], os.listdir(self.dir))

    def test_mode_is_kept(self):
        self._write(self.path, mode=0o604)

        self.save(self.path, 'new')

        self.assertEqual(0o604, stat.S_IMODE(os.stat(self.path).st_mode))

    def test_new_file_gets_the_mode_of_the_umask(self):
        self.addCleanup(os.umask, os.umask(0o027))

        self.save(self.path, 'new')

        self.assertEqual(0o640, stat.S_IMODE(os.stat(self.path).st_mode))

    def test_group_is_kept(self):
        others = [gid for gid in os.getgroups() if gid != os.getegid()]
        if not others:
            self.skipTest('no second group')
        self._write(self.path)
        os.chown(self.path, -1, others[0])

        self.save(self.path, 'new')

        self.assertEqual(others[0], os.stat(self.path).st_gid)

    def test_symlink_is_followed(self):
        os.mkdir(os.path.join(self.dir, 'real'))
        target = os.path.join(self.dir, 'real', 'linked.yaml')
        self._write(target)
        os.symlink(target, self.path)

        self.save(self.path, 'new')

        self.assertTrue(os.path.islink(self.path))
        self.assertIn('new', self._read(target))

    @unittest.skipIf(os.name != 'nt' and os.geteuid() == 0, 'root ignores permissions')
    def test_writable_file_in_read_only_directory_is_written(self):
        self._write(self.path)
        os.chmod(self.dir, 0o500)
        self.addCleanup(os.chmod, self.dir, 0o700)

        self.save(self.path, 'new')

        self.assertIn('new', self._read(self.path))

    @unittest.skipIf(os.name != 'nt' and os.geteuid() == 0, 'root ignores permissions')
    def test_write_protected_file_is_not_replaced(self):
        self._write(self.path, mode=0o400)

        with self.assertRaises(PermissionError):
            self.save(self.path, 'new')

        self.assertEqual('key: old\n', self._read(self.path))


class TestAtomicSaveRoundtrip(TestAtomicSave):
    """yaml_save_roundtrip() and yamlfile replace a file as a whole."""

    save = staticmethod(_save_roundtrip)

    def test_backup_holds_the_previous_content(self):
        self._write(self.path)
        data = shyaml.yaml_load_roundtrip(self.path)
        assert data is not None
        data['key'] = 'new'

        shyaml.yaml_save_roundtrip(self.path, data, create_backup=True)

        self.assertEqual('key: old\n', self._read(self.path + '.bak'))

    def test_yamlfile_with_backup_keeps_symlink_and_backup(self):
        target = os.path.join(self.dir, 'linked.yaml')
        self._write(target)
        os.symlink(target, self.path)
        yamlfile = shyaml.yamlfile(os.path.join(self.dir, 'test'), create_bak=True)
        yamlfile.load()
        yamlfile.setvalue('key', 'new')

        yamlfile.save()

        self.assertTrue(os.path.islink(self.path))
        self.assertIn('new', self._read(target))
        self.assertEqual('key: old\n', self._read(os.path.join(self.dir, 'test.bak.yaml')))


if __name__ == '__main__':
    unittest.main()
