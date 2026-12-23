#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for the shell scripts in tools/: each one is copied into a throwaway installation and run there, with
stubs on the PATH for what would reach the network or the real Python installations.
"""

import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / 'tools'


class ScriptTestCase(unittest.TestCase):
    """A temporary installation (tools/, venvs/, plugins/, var/) with its own HOME and stub directory."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='SHNG_scripts.')
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.base = self.tmp / 'shng'
        self.home = self.tmp / 'home'
        self.stubs = self.tmp / 'stubs'
        for path in (self.base / 'tools', self.base / 'venvs', self.base / 'plugins', self.base / 'var', self.home):
            path.mkdir(parents=True)
        self.stubs.mkdir()

    def script(self, name: str, content: str) -> None:
        """Write an executable shell script to the path name, relative to the temporary directory."""
        path = self.tmp / name
        path.write_text(f'#!/bin/bash\n{content}\n')
        path.chmod(0o755)

    def run_tool(self, name: str, *args: str) -> subprocess.CompletedProcess[str]:
        """Copy tools/name into the installation and run it with a clean environment."""
        shutil.copy(TOOLS / name, self.base / 'tools' / name)
        env = {'HOME': str(self.home), 'PATH': f'{self.stubs}{os.pathsep}/usr/bin{os.pathsep}/bin'}
        return subprocess.run(
            ['bash', str(self.base / 'tools' / name), *args], env=env, cwd=self.tmp, capture_output=True, text=True
        )


class TestPostinstall(ScriptTestCase):
    def test_current_directory_is_not_put_on_the_path(self):
        (self.home / '.bashrc').write_text('')
        self.script('stubs/python3.11', 'echo "Python 3.11.0"')
        self.script('shng/tools/setpermissions', 'true')
        self.script('shng/tools/make_venv', f'echo "$PATH" > "{self.tmp}/path_seen"')

        result = self.run_tool('postinstall')

        self.assertEqual(0, result.returncode, result.stderr)
        exported = [line for line in (self.home / '.bashrc').read_text().splitlines() if 'PATH=' in line]
        self.assertEqual([f'export PATH={self.base}/tools:{self.base}/venvs:$PATH'], exported)
        path = (self.tmp / 'path_seen').read_text().strip().split(':')
        self.assertIn(f'{self.base}/tools', path)
        self.assertNotIn('.', path)
        self.assertNotIn('', path)


class TestInstallPluginFromDevelop(ScriptTestCase):
    def setUp(self):
        super().setUp()
        self.archive = self.tmp / 'develop.zip'
        self.publish('v1')
        self.script('stubs/wget', f'cp "{self.archive}" develop.zip')
        self.target = self.base / 'plugins' / 'foo_dev'

    def publish(self, content: str) -> None:
        """Set the content of plugin foo in the develop branch."""
        with zipfile.ZipFile(self.archive, 'w') as archive:
            archive.writestr('plugins-develop/foo/__init__.py', content)

    def backups(self) -> list[Path]:
        return sorted((self.base / 'var' / 'backup' / 'plugins').glob('foo_dev*'))

    def install(self, name: str = 'foo') -> subprocess.CompletedProcess[str]:
        return self.run_tool('install_plugin_from_develop', name)

    def test_first_run_installs_the_plugin(self):
        result = self.install()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual('v1', (self.target / '__init__.py').read_text())
        self.assertEqual([], self.backups())

    def test_second_run_replaces_the_plugin_and_keeps_the_old_one(self):
        self.install()
        (self.target / 'mine.txt').write_text('local change')
        self.publish('v2')

        result = self.install()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(['__init__.py'], sorted(os.listdir(self.target)))
        self.assertEqual('v2', (self.target / '__init__.py').read_text())
        (backup,) = self.backups()
        self.assertEqual('local change', (backup / 'mine.txt').read_text())
        self.assertIn(str(backup), result.stdout)

    def test_runs_in_quick_succession_keep_every_backup(self):
        for _ in range(3):
            self.assertEqual(0, self.install().returncode)

        self.assertEqual(2, len(self.backups()))
        for backup in self.backups():
            self.assertEqual(['__init__.py'], os.listdir(backup))

    def test_unknown_plugin_leaves_an_installed_one_alone(self):
        self.install()

        result = self.install('bar')

        self.assertNotEqual(0, result.returncode)
        self.assertTrue(self.target.is_dir())
        self.assertEqual([], self.backups())

    def test_plugin_name_with_a_path_is_refused(self):
        for name in ('../foo', 'foo/..', '..', '', 'a b'):
            with self.subTest(name):
                result = self.install(name)

                self.assertNotEqual(0, result.returncode)
                self.assertFalse((self.base / 'var' / 'downloads').exists())


class TestMakeVenv(ScriptTestCase):
    def setUp(self):
        super().setUp()
        self.venv = self.make_venv_dir(self.base / 'venvs' / 'py_foo')
        shutil.copy(TOOLS / 'act', self.base / 'tools' / 'act')
        # stands in for 'python -m venv <dir>'
        self.script(
            'stubs/python9.9',
            'mkdir -p "$3/bin" && touch "$3/pyvenv.cfg" && echo "deactivate() { :; }" > "$3/bin/activate"',
        )
        self.script('stubs/pip', 'true')

    def make_venv_dir(self, path: Path, config: bool = True) -> Path:
        (path / 'bin').mkdir(parents=True)
        (path / 'bin' / 'activate').write_text('deactivate() { :; }\n')
        (path / 'old_package').write_text('')
        if config:
            (path / 'pyvenv.cfg').write_text('')
        return path

    def test_old_venv_is_removed(self):
        result = self.run_tool('make_venv', '9.9', 'foo')

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertFalse((self.venv / 'old_package').exists())
        self.assertTrue((self.venv / 'pyvenv.cfg').exists())

    def test_directory_in_tools_is_left_alone(self):
        other = self.make_venv_dir(self.base / 'tools' / 'py_foo')

        self.run_tool('make_venv', '9.9', 'foo')

        self.assertTrue((other / 'old_package').exists())

    def test_directory_that_is_no_venv_is_not_removed(self):
        data = self.make_venv_dir(self.base / 'venvs' / 'py_data', config=False)

        result = self.run_tool('make_venv', '9.9', 'data')

        self.assertNotEqual(0, result.returncode)
        self.assertTrue((data / 'old_package').exists())

    def test_linked_venv_is_not_removed(self):
        elsewhere = self.make_venv_dir(self.tmp / 'elsewhere')
        (self.base / 'venvs' / 'py_link').symlink_to(elsewhere)

        result = self.run_tool('make_venv', '9.9', 'link')

        self.assertNotEqual(0, result.returncode)
        self.assertTrue((elsewhere / 'old_package').exists())
        self.assertTrue((self.base / 'venvs' / 'py_link').is_symlink())

    def test_old_venv_is_kept_without_the_python_version(self):
        result = self.run_tool('make_venv', '8.8', 'foo')

        self.assertNotEqual(0, result.returncode)
        self.assertTrue((self.venv / 'old_package').exists())

    def test_venv_name_with_a_path_is_refused(self):
        for name in ('foo/..', '../x', '', 'a b', '*'):
            with self.subTest(name):
                result = self.run_tool('make_venv', '9.9', name)

                self.assertNotEqual(0, result.returncode)
                self.assertTrue((self.venv / 'old_package').exists())
                self.assertEqual(['py_foo'], os.listdir(self.base / 'venvs'))


if __name__ == '__main__':
    unittest.main()
