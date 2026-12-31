"""WP-02 project discovery, exact options and mutation safety."""
import io
import os
import runpy
from unittest import mock
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from test_bare_lists import cli
from wp03_support import IsolatedHome, git, snapshot


class ProjectTests(IsolatedHome):
    def enter(self, path):
        path.mkdir(parents=True, exist_ok=True)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(path)

    def test_nearest_wiki_explicit_root_and_local_init(self):
        nested = self.root / "sub"
        self.enter(nested)
        self.assertEqual(cli("notes"), self.make("notes"))
        self.assertEqual(cli("notes", "--root", ".", "list")[0], 2)
        before = snapshot(self.root)
        self.assertEqual(cli("init", "--default", "--yes")[0], 0)
        self.assertTrue((nested / "wiki/wiki-index.md").is_file())
        self.enter(nested / "src")
        self.assertEqual(cli("doc", "-n", "# Inner")[0], 0)
        self.assertTrue((nested / "wiki/docs/inner.md").is_file())
        self.assertEqual(before, {k: v for k, v in snapshot(self.root).items() if not k.startswith("sub/")})
        self.assertEqual(cli("doc", "-n", "# Outer", "--root", str(self.root))[0], 0)
        self.assertTrue((self.root / "wiki/docs/outer.md").is_file())

    def test_legacy_non_git_wiki(self):
        (self.root / "wiki/wiki-index.md").rename(self.root / "wiki/index.md")
        self.enter(self.root / "src")
        self.assertEqual(cli("notes")[0], 0)

    def test_invalid_git_boundary_and_global_commands(self):
        nested = self.root / "nested"
        self.enter(nested / "src")
        (nested / ".git").write_text("gitdir: missing", encoding="utf-8")
        self.assertEqual(cli("notes")[0], 2)
        self.assertEqual(cli("version")[0], 0)
        self.assertEqual(cli("config", "show")[0], 0)

    def test_no_option_prefixes_or_unknown_short_commands(self):
        before = snapshot(self.root)
        for args in (("note", "--ne", "Title"), ("tasks", "new", "Title", "--priv"),
                     ("doc", "-n", "Body", "--filen", "short.md"), ("t", "new", "Title"), ("--vers",)):
            self.assertEqual(cli(*args, "--root", str(self.root))[0], 2, args)
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(self.make("note", "-n", "# Supported")[0], 0)

    def test_interactive_bare_categories_skip_update_cache(self):
        with mock.patch("lliki.cli.update_notice") as notice, mock.patch("sys.stdout") as out:
            out.isatty.return_value = True
            for name in ("notes", "tasks", "explore", "decision", "lesson"):
                self.assertEqual(main([name, "--root", str(self.root)]), 0)
            notice.assert_not_called()

    def test_bad_references_do_not_mutate(self):
        self.assertEqual(self.make("task", "-n", "# First")[0], 0)
        self.assertEqual(self.make("note", "-n", "# from-TASK-999")[0], 0)
        before = snapshot(self.root)
        for target in (".md", "TASK-999"):
            self.assertEqual(self.make("append", target, "Wrong")[0], 2)
        with mock.patch("sys.stdin", io.StringIO("Wrong")):
            self.assertEqual(self.make("notes", "append", "notes-index.md")[0], 2)
        for path in ("other/TASK-001-first.md", "wiki/tasks/TASK-001.md"):
            self.assertEqual(self.make("task", "start", path)[0], 2)
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(self.make("task", "start", "wiki/tasks/TASK-001-first.md")[0], 0)


class WorktreeTests(IsolatedHome):
    use_git = True

    def test_nested_repo_and_init(self):
        nested = self.root / "child"
        nested.mkdir()
        self.assertEqual(git(nested, "init", "-q").returncode, 0)
        sub = nested / "src"
        sub.mkdir()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(sub)
        (nested / "wiki/docs").mkdir(parents=True)
        self.assertEqual(cli("doc", "-n", "# Missing")[0], 2)
        self.assertFalse((nested / "wiki/docs/missing.md").exists())
        self.assertFalse((self.root / "wiki/docs/missing.md").exists())
        self.assertEqual(cli("init", "--default", "--yes")[0], 0)
        self.assertTrue((nested / "wiki/wiki-index.md").is_file())
        self.assertFalse((sub / "wiki").exists())
        self.assertEqual(cli("notes", "--root", ".")[0], 2)
        self.assertEqual(cli("notes")[0], 0)

    def test_linked_worktree(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "init")
        linked = self.root.parent / "linked"
        result = git(self.root, "worktree", "add", "-q", str(linked), "-b", "side")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(linked / "wiki/docs")
        self.assertEqual(cli("doc", "-n", "# Linked")[0], 0)
        self.assertTrue((linked / "wiki/docs/linked.md").is_file())
        self.assertFalse((self.root / "wiki/docs/linked.md").exists())
