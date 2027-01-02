"""lliki works in the repository of the project root, not in the one that inherited
Git variables name, as in a Git hook (KI-006, DEC-071)."""
from __future__ import annotations

import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import change, gitinfo
from lliki.core.cleanup import tracked_operation_files
from lliki.core.doctor import _is_tracked
from lliki.core.verify import Files, _ignored
from wp03_support import git_available, snapshot

SOURCE = str(Path(__file__).resolve().parents[1] / "src")
EXCLUDED = "/wiki/raw\n"


@unittest.skipUnless(git_available(), "git is not available")
class GitEnvironmentCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.env = {name: value for name, value in os.environ.items() if not name.startswith("LLIKI_")}
        self.env.update(LLIKI_HOME=str(self.base / "home"), LLIKI_NO_INPUT="1", PYTHONPATH=SOURCE,
                        GIT_CEILING_DIRECTORIES=str(self.base))
        patcher = mock.patch.dict(os.environ, self.env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, root, *args, **env):
        done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                              env={**self.env, **env}, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def repository(self, name, *files):
        root = self.base / name
        root.mkdir()
        self.git(root, "init", "-q", "-b", "main")
        self.identity(root)
        for file in files:
            (root / file).parent.mkdir(parents=True, exist_ok=True)
            (root / file).write_text(name + "\n", encoding="utf-8")
        if files:
            self.git(root, "add", "-A")
            self.git(root, "commit", "-qm", "start")
        return root

    def identity(self, root):
        self.git(root, "config", "user.name", "t")
        self.git(root, "config", "user.email", "t@example.invalid")

    def lliki(self, *args, cwd=None, code=0, **env):
        done = subprocess.run([sys.executable, "-m", "lliki", *args], capture_output=True, text=True, encoding="utf-8",
                              env={**self.env, **env}, cwd=str(cwd or self.base), stdin=subprocess.DEVNULL, check=False)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout

    def hook(self, git_dir, *lines):
        hook = Path(git_dir) / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nset -e\n" + "\n".join(lines) + "\n", encoding="utf-8")
        hook.chmod(0o755)

    def excluded(self, git_dir):
        return (Path(git_dir) / "info" / "exclude").read_text(encoding="utf-8")


class InheritedVariablesTests(GitEnvironmentCase):
    def variables(self, other):
        git_dir = str(other / ".git")
        yield {"GIT_DIR": git_dir}
        yield {"GIT_COMMON_DIR": git_dir}
        yield {"GIT_DIR": git_dir, "GIT_COMMON_DIR": git_dir}
        yield {"GIT_DIR": git_dir, "GIT_WORK_TREE": str(other), "GIT_INDEX_FILE": str(other / ".git" / "index"),
               "GIT_OBJECT_DIRECTORY": str(other / ".git" / "objects")}

    def test_commands_use_the_repository_of_root_and_leave_the_other_one_alone(self):
        other = self.repository("a", "wiki/docs/other.md")
        before = snapshot(other)
        for number, env in enumerate(self.variables(other)):
            with self.subTest(env=sorted(env)):
                root = self.repository(f"b{number}", "README.md")
                self.lliki("init", "--yes", "--root", str(root), **env)
                self.assertIn(EXCLUDED, self.excluded(root / ".git"))
                (root / ".git" / "info" / "exclude").unlink()
                self.lliki("update", "--root", str(root), **env)
                self.assertIn(EXCLUDED, self.excluded(root / ".git"))
                self.lliki("task", "-n", "First", "--root", str(root), **env)
                self.assertTrue(any((root / ".git" / "lliki").rglob("*")))
                (root / "seen.txt").write_text("x", encoding="utf-8")
                self.lliki("task", "start", "TASK-001", "--root", str(root), **env)
                self.lliki("task", "verify", "run", "TASK-001", "--root", str(root), "--", sys.executable, "-c", "", **env)
                self.lliki("task", "standby", "TASK-001", "--root", str(root), **env)
                shown = self.lliki("doctor", "--json", "--root", str(root), **env)
                self.assertEqual(shown, self.lliki("doctor", "--json", "--root", str(root)))
                self.assertEqual(snapshot(other), before)

    def test_every_reader_answers_for_root(self):
        other = self.repository("a", "other.md")
        root = self.repository("b", "wiki/x.md", ".lliki-state/kept", ".gitignore")
        (root / ".gitignore").write_text("*.log\n", encoding="utf-8")

        def read():
            return (gitinfo.git_info(root), gitinfo.tracked_files(root), change.below(root, ["wiki/x.md"]),
                    gitinfo.uncommitted_paths(root), gitinfo.changed_since(root, "HEAD", root / "wiki/x.md"),
                    tracked_operation_files(root), _is_tracked(root, "wiki/x.md"), _ignored(root, ["a.log", "b.md"]),
                    Files(root).everything())
        expected = read()
        self.assertEqual(expected[1], ["wiki/x.md"])
        self.assertEqual(expected[5:8], ([".lliki-state/kept"], True, {"a.log"}))
        for env in self.variables(other):
            with self.subTest(env=sorted(env)), mock.patch.dict(os.environ, env):
                self.assertEqual(read(), expected)

    def test_root_without_git_never_reaches_the_named_repository(self):
        other = self.repository("a", "other.md")
        before = snapshot(other)
        for number, env in enumerate(self.variables(other)):
            with self.subTest(env=sorted(env)):
                root = self.base / f"plain{number}"
                root.mkdir()
                self.lliki("init", "--yes", "--root", str(root), **env)
                self.lliki("task", "-n", "First", cwd=root, **env)
                self.assertTrue(list((root / "wiki" / "tasks").glob("TASK-001-*.md")))
                self.assertEqual(snapshot(other), before)

    def test_a_checked_command_keeps_its_environment(self):
        other = self.repository("a", "other.md")
        root = self.repository("b", "README.md")
        self.lliki("init", "--yes", "--root", str(root))
        self.lliki("task", "-n", "First", "--root", str(root))
        named = str(other / ".git")
        self.lliki("task", "verify", "run", "TASK-001", "--root", str(root), "--", sys.executable, "-c",
                   f"import os; assert os.environ['GIT_DIR'] == {named!r}", GIT_DIR=named)

    def test_no_further_git_process_unless_only_git_dir_can_name_the_repository(self):
        other = self.repository("a", "other.md")
        root = self.repository("b", "wiki/x.md")
        plain = self.base / "plain"
        plain.mkdir()
        named = {"GIT_DIR": str(other / ".git")}
        for folder, env, count in ((root, {}, 1), (root, named, 1), (plain, {}, 1), (plain, named, 2)):
            with self.subTest(folder=folder.name, env=env), mock.patch.dict(os.environ, env), \
                    mock.patch("lliki.core.gitinfo.subprocess.run", wraps=subprocess.run) as run, \
                    gitinfo.git_info_cache():
                gitinfo.git_info(folder)
                gitinfo.git_info(folder)
                self.assertEqual(run.call_count, count)


@unittest.skipIf(os.name == "nt", "the hooks are shell scripts")
class HookTests(GitEnvironmentCase):
    def setUp(self):
        super().setUp()
        self.root = self.repository("a", "code.py")
        self.lliki("init", "--yes", "--root", str(self.root))
        self.lliki("task", "-n", "First", "--root", str(self.root))
        self.git(self.root, "add", "-A")
        self.git(self.root, "commit", "-qm", "wiki")
        self.linked = self.base / "linked"
        self.git(self.root, "worktree", "add", "-q", str(self.linked))
        self.command = f'"{sys.executable}" -m lliki'

    def test_lliki_works_in_a_hook_of_the_same_repository(self):
        self.hook(self.root / ".git", f"{self.command} check --json", f'{self.command} task -n "From $(basename "$PWD")"',
                  f'cd wiki/docs && {self.command} task list')
        for number, root in enumerate((self.root, self.linked), 2):
            for args in (("-a",), ("code.py",)):
                (root / "code.py").write_text(f"{root} {args}\n", encoding="utf-8")
                self.git(root, "commit", "-qm", "change", *args)
            self.assertTrue(list((root / "wiki" / "tasks").glob("TASK-*-from-*.md")), root)
        numbers = [path.name[:8] for root in (self.root, self.linked) for path in (root / "wiki" / "tasks").glob("TASK-*-from-*")]
        self.assertEqual(len(numbers), 4)
        self.assertEqual(len(set(numbers)), 4)  # one counter for both worktrees
        self.assertFalse((self.linked / ".lliki-state").exists())

    def test_readers_see_the_index_of_the_commit_in_progress(self):
        out = self.base / "out"
        script = ("import sys; from pathlib import Path; from lliki.core.gitinfo import *; "
                  "print(tracked_files(Path(sys.argv[1]), 'gone.md'), uncommitted_paths(Path(sys.argv[2])))")
        for root, other in ((self.root, self.linked), (self.linked, self.root)):
            with self.subTest(root=root.name):
                (root / "gone.md").write_text("x", encoding="utf-8")
                self.git(root, "add", "gone.md")
                self.git(root, "commit", "-qm", "add")
                (root / "gone.md").unlink()
                self.hook(self.root / ".git", f'"{sys.executable}" -c "{script}" "{root}" "{other}" > "{out}"')
                self.git(root, "commit", "-qam", "remove")  # its index is index.lock, without gone.md
                self.hook(self.root / ".git")
                # and the other worktree is read with its own index, so it looks clean
                self.assertEqual(out.read_text(encoding="utf-8").strip(), "[] []")

    def test_contrast_in_a_hook_keeps_what_is_staged(self):
        self.git(self.root, "checkout", "-q", "-b", "topic")
        (self.root / "code.py").write_text("VALUE = 1\n", encoding="utf-8")
        (self.root / "test_code.py").write_text("import unittest, code\n\n\nclass T(unittest.TestCase):\n"
                                                "    def test_value(self):\n        self.assertTrue(True)\n", encoding="utf-8")
        self.git(self.root, "add", "-A")
        self.lliki("task", "verify", "run", "TASK-001", "--root", str(self.root), "--",
                   sys.executable, "-m", "unittest", "test_code")
        self.hook(self.root / ".git", f"{self.command} task verify contrast TASK-001 --yes > '{self.base / 'out'}' 2>&1 || true")
        self.git(self.root, "commit", "-qam", "feature")
        self.assertIn("test_value", (self.base / "out").read_text(encoding="utf-8"))  # it did run
        self.assertEqual(self.git(self.root, "show", "--name-only", "--format=", "HEAD").split(), ["code.py", "test_code.py"])

    def test_a_check_on_the_old_code_uses_the_index_of_the_old_checkout(self):
        for root in (self.root, self.linked):
            for command in (["add", "code.py"], ["show", ":code.py"]):
                with self.subTest(root=root.name, command=command[0]):
                    out, seen = self.base / "out", self.base / "seen"
                    self.git(root, "checkout", "-q", "-B", f"topic-{root.name}-{command[0]}", "main")
                    (root / "code.py").write_text("NEW = 1\n", encoding="utf-8")
                    (root / "test_code.py").write_text(
                        "import subprocess, unittest\n\n\nclass T(unittest.TestCase):\n    def test_index(self):\n"
                        f"        done = subprocess.run(['git', *{command!r}], capture_output=True, check=True)\n"
                        f"        open({str(seen)!r}, 'wb').write(done.stdout)\n", encoding="utf-8")
                    self.git(root, "add", "test_code.py")
                    self.lliki("task", "verify", "run", "TASK-001", "--root", str(root), "--",
                               sys.executable, "-m", "unittest", "test_code")
                    seen.unlink()
                    self.hook(self.root / ".git", f"{self.command} task verify contrast TASK-001 --yes > '{out}' 2>&1")
                    self.git(root, "commit", "-qam", "feature")
                    self.hook(self.root / ".git")
                    self.assertIn("test_index", out.read_text(encoding="utf-8"))
                    self.assertEqual(seen.read_text(encoding="utf-8"), "a\n" if command[0] == "show" else "")
                    self.assertEqual(self.git(root, "show", "HEAD:code.py"), "NEW = 1\n")
                    self.assertEqual(self.git(root, "status", "--short", "-uno"), "")


class DeclaredRepositoryTests(GitEnvironmentCase):
    """A bare repository with a separate work tree, known only through the environment."""

    def setUp(self):
        super().setUp()
        self.home = self.base / "user"
        self.root = self.home / "project"
        self.root.mkdir(parents=True)
        self.bare = self.base / "dotfiles"
        self.git(self.base, "init", "-q", "--bare", str(self.bare))
        self.env_names = {"GIT_DIR": str(self.bare), "GIT_WORK_TREE": str(self.home)}

    def test_the_declared_repository_still_works(self):
        self.lliki("init", "--yes", "--root", str(self.root), **self.env_names)
        self.assertIn("/project/wiki/raw\n", self.excluded(self.bare))
        (self.root / "wiki" / "raw" / "private.md").write_text("x", encoding="utf-8")
        self.git(self.home, "add", "project", **self.env_names)
        with mock.patch.dict(os.environ, self.env_names):
            tracked = gitinfo.tracked_files(self.root)
            self.assertIn("wiki/wiki-index.md", tracked)
            self.assertNotIn("wiki/raw/private.md", tracked)
            self.assertTrue(_is_tracked(self.root, "wiki/wiki-index.md"))

    def test_paths_are_relative_to_the_folder_lliki_starts_in(self):
        self.lliki("init", "--yes", "--root", "project", cwd=self.home, GIT_DIR="../dotfiles", GIT_WORK_TREE=".")
        self.assertIn("/project/wiki/raw\n", self.excluded(self.bare))

    def test_core_worktree_counts_as_the_work_tree(self):
        self.git(self.bare, "config", "core.bare", "false")
        self.git(self.bare, "config", "core.worktree", str(self.home))
        self.lliki("init", "--yes", "--root", str(self.root), GIT_DIR=str(self.bare))
        self.assertIn("/project/wiki/raw\n", self.excluded(self.bare))

    def test_contrast_checks_out_the_old_code_of_the_declared_repository(self):
        names = self.env_names
        self.identity(self.bare)
        self.lliki("init", "--yes", "--root", str(self.root), **names)
        self.lliki("task", "-n", "First", "--root", str(self.root), **names)
        (self.root / "code.py").write_text("OLD = 1\n", encoding="utf-8")
        self.git(self.home, "add", "project", **names)
        self.git(self.home, "commit", "-qm", "start", **names)
        (self.root / "code.py").write_text("NEW = 1\n", encoding="utf-8")
        (self.root / "test_code.py").write_text("import unittest, code\n\n\nclass T(unittest.TestCase):\n"
                                                "    def test_new(self):\n        code.NEW\n", encoding="utf-8")
        self.lliki("task", "verify", "run", "TASK-001", "--root", str(self.root), "--",
                   sys.executable, "-m", "unittest", "test_code", **names)
        self.assertIn("test_new", self.lliki("task", "verify", "contrast", "TASK-001", "--yes", "--base", "HEAD",
                                             "--root", str(self.root), **names))

    def test_a_repository_at_root_wins(self):
        self.git(self.root, "init", "-q")
        before = snapshot(self.bare)
        self.lliki("init", "--yes", "--root", str(self.root), **self.env_names)
        self.assertIn(EXCLUDED, self.excluded(self.root / ".git"))
        self.assertEqual(snapshot(self.bare), before)

    def test_a_damaged_repository_at_root_is_not_replaced_by_the_declared_one(self):
        (self.root / ".git").write_text("gitdir: /missing\n", encoding="utf-8")
        before = snapshot(self.bare)
        self.lliki("init", "--yes", "--root", str(self.root), **self.env_names)
        self.assertEqual(snapshot(self.bare), before)

    def test_a_root_outside_the_work_tree_is_not_in_the_repository(self):
        outside = self.base / "outside"
        outside.mkdir()
        before = snapshot(self.bare)
        self.lliki("init", "--yes", "--root", str(outside), **self.env_names)
        self.assertEqual(snapshot(self.bare), before)


if __name__ == "__main__":
    unittest.main()
