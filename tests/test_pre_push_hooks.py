#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for the pre-push hooks of core (.githooks/pre-push) and plugins (written by tools/install-hooks.sh).

Real `git push` calls between temporary repositories run the real hooks; only pytest and python of
the venv are stubs, which record that they were called.
"""

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

CORE_DIR = pathlib.Path(__file__).resolve().parents[1]


class PrePushContract:
    """Keeps the abstract case out of the module, where pytest would collect it."""

    class Case(unittest.TestCase):
        """Cases that both hooks have to pass; subclasses provide the repository."""

        checks: list[str]  # tools the hook calls for a push of commits, in order

        def make_repo(self) -> pathlib.Path:
            """Create the git repository in the shng tree self.shng and install its hooks."""
            raise NotImplementedError

        def setUp(self):
            tmp = tempfile.TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            root = pathlib.Path(tmp.name).resolve()
            self.env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
            self.env |= {'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_SYSTEM': os.devnull}
            self.calls = root / 'calls'
            self.shng = root / 'shng'
            bin_dir = self.shng / 'venvs/shng/bin'
            bin_dir.mkdir(parents=True)
            for name in ('pytest', 'python'):
                stub = bin_dir / name
                stub.write_text(f'#!/bin/sh\necho {name} >> "{self.calls}"\n')
                stub.chmod(0o755)
            (self.shng / 'lib/item').mkdir(parents=True)
            (self.shng / 'tox.ini').touch()
            (self.shng / 'tools').mkdir()
            (self.shng / 'tools/check_versions.py').touch()

            self.run_cmd('git', 'init', '-q', '--bare', str(root / 'remote.git'), cwd=root)
            self.repo = self.make_repo()
            self.git(
                '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--no-verify', '--allow-empty', '-m', 'x'
            )
            self.git('remote', 'add', 'origin', str(root / 'remote.git'))
            self.git('push', '-q', '--no-verify', 'origin', 'HEAD:refs/heads/old', 'HEAD:refs/heads/older')

        def run_cmd(self, *cmd, cwd, **kwargs):
            subprocess.run(cmd, cwd=cwd, env=self.env, check=True, capture_output=True, text=True, **kwargs)

        def git(self, *args):
            self.run_cmd('git', *args, cwd=self.repo)

        def called(self) -> list[str]:
            return self.calls.read_text().split() if self.calls.exists() else []

        def test_push_of_commits_runs_the_checks(self):
            self.git('push', 'origin', 'HEAD:refs/heads/new')
            self.assertEqual(self.checks, self.called())

        def test_deleting_branches_runs_no_checks(self):
            self.git('push', 'origin', '--delete', 'old', 'older')
            self.assertEqual([], self.called())

        def test_deletion_together_with_commits_runs_the_checks(self):
            self.git('push', 'origin', ':refs/heads/old', 'HEAD:refs/heads/new')
            self.assertEqual(self.checks, self.called())


class TestCoreHook(PrePushContract.Case):
    checks = ['python', 'pytest']

    def make_repo(self):
        shutil.copytree(CORE_DIR / '.githooks', self.shng / '.githooks')
        self.run_cmd('git', 'init', '-q', cwd=self.shng)
        self.run_cmd('git', 'config', 'core.hooksPath', '.githooks', cwd=self.shng)
        return self.shng


class TestPluginsHook(PrePushContract.Case):
    checks = ['python', 'python', 'pytest']

    def make_repo(self):
        shutil.copy(CORE_DIR / 'tools/install-hooks.sh', self.shng / 'tools')
        plugins = self.shng / 'plugins'
        plugins.mkdir()
        self.run_cmd('git', 'init', '-q', cwd=plugins)
        self.run_cmd('bash', 'tools/install-hooks.sh', cwd=self.shng, input='p\n\n')
        return plugins

    def test_pytest_gets_the_pushed_plugins_as_required(self):
        """The plugins named by check_versions.py --list-changed must not be skipped for missing packages."""
        python = self.shng / 'venvs/shng/bin/python'
        python.write_text('#!/bin/sh\ncase "$*" in *--list-changed*) printf "bar\\nfoo\\n";; esac\n')
        pytest_stub = self.shng / 'venvs/shng/bin/pytest'
        pytest_stub.write_text(f'#!/bin/sh\necho "$SHNG_TEST_REQUIRED_PLUGINS" > "{self.calls}"\n')
        self.git('push', 'origin', 'HEAD:refs/heads/new')
        self.assertEqual(['bar', 'foo'], self.called())


if __name__ == '__main__':
    unittest.main()
