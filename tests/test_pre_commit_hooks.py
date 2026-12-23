#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for the pre-commit hooks of core (.githooks/pre-commit) and plugins (written by tools/install-hooks.sh).

Real `git commit` calls in temporary repositories run the real hooks with the real ruff.
"""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

CORE_DIR = pathlib.Path(__file__).resolve().parents[1]

RUFF_CONFIG = "[tool.ruff]\nexclude = ['excluded']\n[tool.ruff.format]\nquote-style = 'single'\n"

# two blocks far enough apart to be separate hunks
BASE = 'A = 1\n' + '# spacer\n' * 8 + 'B = 2\n'


class PreCommitContract:
    """Keeps the abstract case out of the module, where pytest would collect it."""

    class Case(unittest.TestCase):
        """Cases that both hooks have to pass; subclasses provide the repository."""

        def make_repo(self) -> pathlib.Path:
            """Create the git repository in the shng tree self.shng and install its hooks."""
            raise NotImplementedError

        def setUp(self):
            tmp = tempfile.TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            root = pathlib.Path(tmp.name).resolve()
            self.env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
            self.env |= {'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_SYSTEM': os.devnull}
            self.env['PATH'] = f'{pathlib.Path(sys.executable).parent}{os.pathsep}{self.env["PATH"]}'
            self.shng = root / 'shng'
            (self.shng / 'lib/item').mkdir(parents=True)
            (self.shng / 'tox.ini').touch()
            self.repo = self.make_repo()
            self.write('pyproject.toml', RUFF_CONFIG)
            self.write('mod.py', BASE)
            self.git('add', 'pyproject.toml', 'mod.py')
            self.git('commit', '-q', '-m', 'base')

        def run_cmd(self, *cmd, cwd, check=True, **kwargs):
            return subprocess.run(cmd, cwd=cwd, env=self.env, check=check, capture_output=True, text=True, **kwargs)

        def git(self, *args, check=True):
            return self.run_cmd('git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args, cwd=self.repo, check=check)

        def write(self, name: str, content: str) -> None:
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)

        def read(self, name: str) -> str:
            return (self.repo / name).read_text()

        def committed(self, name: str) -> str:
            return self.git('show', f'HEAD:{name}').stdout

        def commit(self) -> subprocess.CompletedProcess[str]:
            return self.git('commit', '-q', '-m', 'change', check=False)

        def test_staged_file_is_committed_formatted(self):
            self.write('mod.py', BASE.replace('A = 1', 'A = "x"'))
            self.git('add', 'mod.py')

            self.assertEqual(0, self.commit().returncode)

            self.assertEqual(BASE.replace('A = 1', "A = 'x'"), self.committed('mod.py'))
            self.assertEqual(self.committed('mod.py'), self.read('mod.py'))
            self.assertEqual('', self.git('status', '--porcelain', '--untracked-files=no').stdout)

        def test_unstaged_changes_stay_unstaged(self):
            self.write('mod.py', BASE.replace('A = 1', 'A = "x"'))
            self.git('add', 'mod.py')
            self.write('mod.py', BASE.replace('A = 1', 'A = "x"').replace('B = 2', 'B = "unstaged"'))

            result = self.commit()

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual(BASE.replace('A = 1', "A = 'x'"), self.committed('mod.py'))
            self.assertEqual(BASE.replace('A = 1', "A = 'x'").replace('B = 2', 'B = "unstaged"'), self.read('mod.py'))

        def test_conflicting_unstaged_change_leaves_the_file_alone(self):
            self.write('mod.py', BASE.replace('A = 1', 'A = "x"'))
            self.git('add', 'mod.py')
            self.write('mod.py', BASE.replace('A = 1', 'A = "newer"'))

            result = self.commit()

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual(BASE.replace('A = 1', "A = 'x'"), self.committed('mod.py'))
            self.assertEqual(BASE.replace('A = 1', 'A = "newer"'), self.read('mod.py'))

        def test_lint_error_in_unstaged_part_does_not_block(self):
            self.write('mod.py', BASE.replace('A = 1', 'A = 3'))
            self.git('add', 'mod.py')
            self.write('mod.py', BASE.replace('A = 1', 'A = 3').replace('B = 2', 'B = undefined'))

            result = self.commit()

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)

        def test_lint_error_in_staged_part_blocks_although_fixed_unstaged(self):
            self.write('mod.py', BASE.replace('A = 1', 'A = undefined'))
            self.git('add', 'mod.py')
            self.write('mod.py', BASE)

            result = self.commit()

            self.assertNotEqual(0, result.returncode)
            self.assertIn('mod.py', result.stderr)  # git sends the output of hooks to stderr
            self.assertEqual(BASE, self.read('mod.py'))

        def test_syntax_error_blocks_and_keeps_the_content(self):
            self.write('mod.py', 'def (:\n')
            self.git('add', 'mod.py')

            self.assertNotEqual(0, self.commit().returncode)

            self.assertEqual('def (:\n', self.git('show', ':mod.py').stdout)
            self.assertEqual('def (:\n', self.read('mod.py'))

        def test_excluded_file_is_committed_unchanged(self):
            self.write('excluded/script.py', 'x = "a"\nsh.item(x)\n')
            self.git('add', 'excluded/script.py')

            result = self.commit()

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual('x = "a"\nsh.item(x)\n', self.committed('excluded/script.py'))

        def test_unusual_file_names(self):
            names = ['with space.py', 'sub dir/[x],y.py', 'ümlaut.py']
            for name in names:
                self.write(name, 'x = "a"\n')
            self.git('add', *names)

            result = self.commit()

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            for name in names:
                self.assertEqual("x = 'a'\n", self.committed(name))


class TestCoreHook(PreCommitContract.Case):
    def make_repo(self):
        shutil.copytree(CORE_DIR / '.githooks', self.shng / '.githooks')
        self.run_cmd('git', 'init', '-q', cwd=self.shng)
        self.run_cmd('git', 'config', 'core.hooksPath', '.githooks', cwd=self.shng)
        return self.shng


class TestPluginsHook(PreCommitContract.Case):
    def make_repo(self):
        shutil.copytree(CORE_DIR / '.githooks', self.shng / '.githooks')
        (self.shng / 'tools').mkdir()
        shutil.copy(CORE_DIR / 'tools/install-hooks.sh', self.shng / 'tools')
        plugins = self.shng / 'plugins'
        plugins.mkdir()
        self.run_cmd('git', 'init', '-q', cwd=plugins)
        self.run_cmd('bash', 'tools/install-hooks.sh', cwd=self.shng, input='p\n\n')
        return plugins


class TestInstallCoreHooks(unittest.TestCase):
    def test_hooks_path_is_set_in_a_fresh_clone(self):
        with tempfile.TemporaryDirectory() as tmp:
            shng = pathlib.Path(tmp)
            shutil.copytree(CORE_DIR / '.githooks', shng / '.githooks')
            (shng / 'tools').mkdir()
            shutil.copy(CORE_DIR / 'tools/install-hooks.sh', shng / 'tools')
            (shng / 'lib/item').mkdir(parents=True)
            (shng / 'tox.ini').touch()
            env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
            env |= {'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_SYSTEM': os.devnull}
            subprocess.run(['git', 'init', '-q'], cwd=shng, env=env, check=True)

            result = subprocess.run(
                ['bash', 'tools/install-hooks.sh'], cwd=shng, env=env, input='c\n', capture_output=True, text=True
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            hooks_path = subprocess.run(
                ['git', 'config', '--get', 'core.hooksPath'], cwd=shng, env=env, capture_output=True, text=True
            )
            self.assertEqual('.githooks', hooks_path.stdout.strip())


if __name__ == '__main__':
    unittest.main()
