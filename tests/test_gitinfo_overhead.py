"""Git helper consolidation and per-invocation caching (P2-12)."""
from __future__ import annotations

import runpy
import subprocess
import unittest
from unittest import mock
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core.gitinfo import git_info, git_info_cache
from test_bare_lists import cli
from wp03_support import IsolatedHome


class GitInfoOverheadTests(IsolatedHome):
    use_git = True

    def test_repository_info_uses_single_git_invocation(self):
        with mock.patch("lliki.core.gitinfo.subprocess.run", wraps=subprocess.run) as run:
            info = git_info(self.root)
        self.assertIsNotNone(info)
        self.assertEqual(info.toplevel, self.root)
        self.assertEqual(info.common_dir, self.root / ".git")
        self.assertEqual(info.exclude_file, self.root / ".git" / "info" / "exclude")
        self.assertEqual(info.git_dir, self.root / ".git")
        self.assertEqual(run.call_count, 1)
        args = run.call_args.args[0]
        self.assertEqual(
            args,
            [
                "git", "-C", str(self.root), "rev-parse",
                "--show-toplevel", "--git-common-dir", "--git-path", "info/exclude",
                "--absolute-git-dir",
            ],
        )

    def test_cache_reuses_nested_and_toplevel_info_only_inside_scope(self):
        nested = self.root / "wiki" / "docs"
        nested.mkdir(parents=True, exist_ok=True)
        with mock.patch("lliki.core.gitinfo.subprocess.run", wraps=subprocess.run) as run:
            with git_info_cache():
                nested_info = git_info(nested)
                top_info = git_info(self.root)
                again = git_info(self.root)
            after = git_info(self.root)
        self.assertIsNotNone(nested_info)
        self.assertEqual(nested_info, top_info)
        self.assertEqual(top_info, again)
        self.assertEqual(after, top_info)
        self.assertEqual(run.call_count, 2)

    def test_cli_command_caches_and_resets_per_invocation(self):
        self.assertEqual(self.make("task", "-n", "# First task")[0], 0)
        with mock.patch("lliki.core.gitinfo.subprocess.run", wraps=subprocess.run) as run:
            first = cli("task", "show", "TASK-001", "--json", "--root", str(self.root))
            second = cli("task", "show", "TASK-001", "--json", "--root", str(self.root))
        self.assertEqual(first[0], 0, first[2])
        self.assertEqual(second[0], 0, second[2])
        # One combined rev-parse per command: reused across helpers inside a
        # command (previously six calls) and not kept stale between commands.
        self.assertEqual(run.call_count, 2)


if __name__ == "__main__":
    unittest.main()
