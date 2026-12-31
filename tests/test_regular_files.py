"""TASK-143: no command waits for a scratchpad or task file that is a FIFO, a device or a folder.

Every command runs under a time limit. A FIFO without a writer blocks a plain ``open``
forever, so a read that does not go through ``fsutil.open_regular`` fails here by name.
"""
from __future__ import annotations

import ast
import contextlib
import json
import os
import runpy
import signal
import stat
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

try:
    from wp03_support import IsolatedHome, git, mark_private, run
except ImportError:
    from tests.wp03_support import IsolatedHome, git, mark_private, run

from lliki.core import fsutil
from lliki.core.fsutil import NotRegularFile, open_regular, read_regular_bytes, read_regular_text

SOURCE = Path(fsutil.__file__).resolve().parents[1]
SCRATCHPAD = "wiki/tasks/scratchpad.md"
LIMIT = 20.0
needs_fifo = unittest.skipUnless(hasattr(os, "mkfifo"), "this system has no FIFO")


class Blocked(BaseException):
    """Not an ``Exception``, so no handler in lliki can hide it."""


@contextlib.contextmanager
def time_limit(what: str):
    """Interrupt a blocked system call. Only used with FIFO files, so ``setitimer`` exists."""
    def stop(_signum, _frame):
        raise Blocked(what)

    previous = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, LIMIT)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


class ReaderTests(IsolatedHome):
    def file(self, data: bytes, name: str = "sample.md") -> Path:
        path = self.root / name
        path.write_bytes(data)
        return path

    def test_regular_content_is_read_as_before(self):
        for data in (b"", b"plain\n", b"\xef\xbb\xbfbom\r\nline\r\n", b"old mac\rline\n", "ação\r\n".encode("utf-8")):
            path = self.file(data)
            self.assertEqual(read_regular_bytes(path), data)
            self.assertEqual(read_regular_text(path), path.read_text(encoding="utf-8"))
        with self.assertRaises(UnicodeDecodeError):
            read_regular_text(self.file(b"\xff\xfe"))

    def test_a_hidden_file_is_read_and_a_missing_one_is_not_found(self):
        self.assertEqual(read_regular_bytes(self.file(b"x", ".hidden.md")), b"x")
        with self.assertRaises(FileNotFoundError):
            open_regular(self.root / "missing.md")

    def test_a_symlink_to_a_file_is_followed(self):
        target = self.file(b"content")
        link = self.root / "link.md"
        try:
            os.symlink(target, link)
        except OSError:
            self.skipTest("symlinks are not available")
        self.assertEqual(read_regular_bytes(link), b"content")

    def test_a_folder_and_a_device_are_refused(self):
        with self.assertRaisesRegex(NotRegularFile, "a folder"):
            open_regular(self.root)
        if os.name == "posix":
            with self.assertRaisesRegex(NotRegularFile, "a device"):
                open_regular(Path(os.devnull))

    def test_the_message_has_the_path_in_the_repository(self):
        folder = self.root / "wiki/docs/wiki"
        for path, shown in ((folder / "x.md", "wiki/docs/wiki/*.md"), (self.root / "wiki/tasks/scratchpad.md", SCRATCHPAD),
                            (self.root / "AGENTS.md", "AGENTS.md")):
            text = str(NotRegularFile(path, stat.S_IFIFO))
            self.assertTrue(text.startswith(f"{shown} is not a regular file but a FIFO"), text)

    @needs_fifo
    def test_a_fifo_that_replaces_the_file_after_the_check_does_not_block(self):
        path = self.root / "swapped.md"
        os.mkfifo(path)
        before = len(os.listdir("/dev/fd")) if os.path.isdir("/dev/fd") else None
        with mock.patch.object(fsutil.os, "stat", return_value=SimpleNamespace(st_mode=stat.S_IFREG)):
            with time_limit("open after the check"), self.assertRaisesRegex(NotRegularFile, "a FIFO"):
                open_regular(path)
        if before is not None:
            self.assertEqual(len(os.listdir("/dev/fd")), before, "the handle was not closed")


@needs_fifo
class CommandTests(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        for title in ("Alpha", "Beta", "Gamma"):
            self.assertEqual(self.make("task", "-n", title)[0], 0)
        self.assertEqual(self.make("task", "start", "TASK-001")[0], 0)
        self.assertEqual(git(self.root, "add", "-A").returncode, 0)
        self.assertEqual(git(self.root, "commit", "-qm", "x").returncode, 0)

    def fifo(self, relative: str) -> Path:
        path = self.root / relative
        path.unlink()
        os.mkfifo(path)
        return path

    def record_check(self):
        return run("task", "verify", "run", "TASK-001", "--root", str(self.root), "--watch", "wiki", "--", "git", "--version")

    def timed(self, *argv):
        with time_limit(" ".join(argv)):
            return self.make(*argv)

    def check(self, commands, name: str) -> None:
        """``commands``: (expected exit code, arguments). Each names the file and the repair, also with ``--json``."""
        with_json = [(code, (*argv, "--json")) for code, argv in commands if "--json" not in argv and "--format" not in argv]
        for expected, argv in [*commands, *with_json]:
            with self.subTest(" ".join(argv)):
                code, out, err = self.timed(*argv)
                self.assertEqual(code, expected, out + err)
                self.assertIn(name, out + err)
                self.assertNotIn(self._tmp.name, out + err)  # no absolute path: this output is shared
                self.assertNotIn(str(self.root), out + err)
                self.assertIn("move it aside or delete it", out + err)

    def test_a_fifo_scratchpad_blocks_no_command(self):
        path = self.fifo(SCRATCHPAD)
        # The codes are those for a scratchpad without read permission.
        self.check([
            (2, ("doctor",)), (2, ("check",)), (2, ("update",)),
            (0, ("context",)), (0, ("context", "--json")), (0, ("context", "--task", "TASK-003")),
            (0, ("context", "--format", "json")),
            (0, ("task", "list")), (0, ("tasks",)), (0, ("task", "show", "TASK-001")),
            (0, ("index", "tasks")), (0, ("index", "--check")),
            (2, ("task", "start", "TASK-003")), (2, ("task", "start", "TASK-003", "--standby-current")),
            (2, ("task", "resume", "TASK-001")), (2, ("task", "standby")), (2, ("task", "complete")),
            (0, ("capture", "record", "--exit-code", "1", "--command", "pytest -q")),
        ], SCRATCHPAD)
        with time_limit("task verify run"):
            code, _, err = self.record_check()
        self.assertEqual(code, 0, err)
        self.assertIn(f"WARNING: {SCRATCHPAD} is not a regular file", err)
        self.assertNotIn(str(self.root), err)
        self.assertTrue(stat.S_ISFIFO(os.lstat(path).st_mode), "the file was replaced")
        self.assertIn("status: planned", self.read(next(
            p.relative_to(self.root).as_posix() for p in (self.root / "wiki/tasks").glob("TASK-003*"))))

    def test_a_fifo_task_file_blocks_no_command(self):
        name = next((self.root / "wiki/tasks").glob("TASK-002*")).relative_to(self.root).as_posix()
        self.assertEqual(self.record_check()[0], 0)
        self.fifo(name)
        # The codes are those for a task file without read permission.
        self.check([
            (2, ("doctor",)), (2, ("check",)), (2, ("update",)), (2, ("index", "--check")), (2, ("index", "tasks")),
            (2, ("context", "--task", "TASK-001")), (2, ("task", "list")), (2, ("task", "show", "TASK-001")),
            (2, ("task", "show", "TASK-002")), (2, ("task", "start", "TASK-003")), (2, ("task", "verify", "status", "TASK-001")),
            (0, ("search", "Alpha")),
        ], name)

    def test_a_new_task_is_refused_before_it_is_written(self):
        self.fifo(next((self.root / "wiki/tasks").glob("TASK-003*")).relative_to(self.root).as_posix())
        before = sorted(os.listdir(self.root / "wiki/tasks"))
        for argv in (("task", "-n", "New"), ("task", "-n", "New", "--dry-run")):
            code, out, err = self.timed(*argv)
            self.assertEqual(code, 2, out + err)
            self.assertIn("is not a regular file but a FIFO", err)
        self.assertEqual(sorted(os.listdir(self.root / "wiki/tasks")), before)
        with time_limit("task counter"):
            from lliki.core import taskids
            self.assertEqual((taskids.scan(self.root).count, taskids.quick_state(self.root)), (3, (3, 3)))

    def test_an_issue_number_is_not_given_twice(self):
        new = ("issues", "new", "--title", "Two", "--reproduce", "x")
        self.assertEqual(self.make("issues", "new", "--title", "One", "--reproduce", "x")[0], 0)
        self.assertEqual(self.make("issues", "resolve", "KI-001", "--task", "TASK-002")[0], 0)  # now only TASK-002 names it
        self.assertIn("KI-002", self.timed(*new, "--dry-run")[1])
        before = self.read("wiki/tasks/known-issues.md")
        name = next((self.root / "wiki/tasks").glob("TASK-002*")).relative_to(self.root).as_posix()
        with mock.patch("lliki.core.issues.read_regular_bytes", side_effect=PermissionError(13, "Permission denied")):
            code, out, err = self.timed(*new)
        self.assertEqual(code, 2, out + err)
        self.assertIn("cannot be read (Permission denied)", err)
        self.fifo(name)
        self.check([(2, new), (2, (*new, "--dry-run"))], name)
        self.assertEqual(self.read("wiki/tasks/known-issues.md"), before)

    def test_the_issue_list_of_another_worktree_is_named_with_its_worktree(self):
        other = self.root.parent / "other"
        self.assertEqual(git(self.root, "worktree", "add", "-q", "--detach", str(other)).returncode, 0)
        listed = other / "wiki/tasks/known-issues.md"
        listed.unlink()
        os.mkfifo(listed)
        code, out, err = self.timed("issues", "new", "--title", "Two", "--reproduce", "x")
        self.assertEqual(code, 2, out + err)
        self.assertIn("in the worktree other: wiki/tasks/known-issues.md is not a regular file but a FIFO", err)
        self.assertNotIn(str(other), out + err)

    def test_the_hashes_of_a_check_do_not_wait_for_a_fifo(self):
        from lliki.core import verify
        self.fifo(SCRATCHPAD)
        with time_limit("hash"):
            self.assertEqual(verify.Files(self.root).hash(SCRATCHPAD), verify.MISSING)

    def test_the_bare_command_names_the_file(self):
        self.fifo(SCRATCHPAD)
        with mock.patch.object(os, "getcwd", return_value=str(self.root)), time_limit("lliki"):
            code, out, _ = run()
        self.assertEqual(code, 0)
        self.assertIn(f"Warning: {SCRATCHPAD} is not a regular file but a FIFO", out)
        self.assertNotIn("Active task", out)

    def test_an_active_task_file_that_is_a_fifo_is_named_as_the_reason(self):
        from lliki.core.context import scratchpad_problem
        name = next((self.root / "wiki/tasks").glob("TASK-001*")).relative_to(self.root).as_posix()
        self.fifo(name)
        with time_limit("scratchpad_problem"):
            self.assertIn(f"{name} is not a regular file but a FIFO", scratchpad_problem(self.root) or "")

    def test_the_agent_hooks_end(self):
        self.fifo(SCRATCHPAD)
        for event in ("claude-session-start", "claude-stop"):
            with self.subTest(event), mock.patch("sys.stdin", mock.Mock(read=lambda: "{}")):
                self.assertEqual(self.timed("integration", "hook", event)[0], 0)

    def test_a_private_task_is_not_named(self):
        secret = "TASK-002-merger-with-acme.md"
        old = next((self.root / "wiki/tasks").glob("TASK-002*"))
        path = old.with_name(secret)
        old.rename(path)
        mark_private(self.root, f"wiki/tasks/{secret}")
        for tracked in (False, True):  # Git can track a private file by mistake
            if tracked:
                path.unlink()
                path.write_bytes(b"---\ntype: task\nprivate: true\n---\n# Secret\n")
                self.assertEqual(git(self.root, "add", "-f", f"wiki/tasks/{secret}").returncode, 0)
            self.fifo(f"wiki/tasks/{secret}")
            for argv in (("doctor",), ("check",), ("task", "list"), ("task", "list", "--json"), ("search", "Alpha"),
                         ("index", "--check"), ("context", "--task", "TASK-001"), ("update",)):
                with self.subTest(" ".join(argv), tracked=tracked):
                    _, out, err = self.timed(*argv)
                    self.assertNotIn("merger", out + err)
                    self.assertIn("TASK-002*.md", out + err)

    def test_a_name_without_an_id_is_left_out(self):
        path = self.root / "wiki/tasks/merger with acme.md"
        os.mkfifo(path)
        _, out, err = self.timed("task", "list")
        self.assertNotIn("merger", out + err)
        self.assertIn("*.md is not a regular file", err)


class FolderTests(IsolatedHome):
    """Not skipped anywhere: a folder is the other file that is not regular on every system."""

    def test_a_folder_as_scratchpad_is_named(self):
        path = self.root / SCRATCHPAD
        path.unlink()
        path.mkdir()
        for expected, command in ((2, "doctor"), (0, "context")):
            code, out, err = self.make(command)
            self.assertEqual(code, expected, out + err)
            self.assertIn(f": {SCRATCHPAD} is not a regular file but a folder", err)
            self.assertNotIn(str(self.root), out + err)
        warnings = json.loads(self.make("context", "--format", "json")[1])["warnings"]
        self.assertTrue(any("not a regular file but a folder" in line for line in warnings), warnings)


class NoDirectReadTests(unittest.TestCase):
    # Files that are neither the scratchpad nor a task file: Git's and lliki's own state, settings,
    # templates, session files, sources of tests, and files the user names (a FIFO is allowed there).
    ALLOWED = {
        "_version.py": 1, "cli.py": 1, "core/agents.py": 2, "core/backups.py": 3, "core/config.py": 1,
        "core/contextexport.py": 2, "core/contrast.py": 1, "core/creation.py": 1, "core/doctemplates.py": 1,
        "core/fsutil.py": 5, "core/gitignore.py": 2, "core/gitinfo.py": 2, "core/localstate.py": 1,
        "core/resources.py": 2, "core/sessions.py": 4, "core/taskids.py": 1, "core/updatecheck.py": 1,
        "core/verify.py": 2,
    }

    def test_no_new_place_reads_a_file_directly(self):
        found = {}
        for path in sorted(SOURCE.rglob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if not isinstance(node, ast.Call):
                    continue
                name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                on_os = isinstance(node.func, ast.Attribute) and getattr(node.func.value, "id", "") == "os"
                if name in {"read_text", "read_bytes"} or name == "open" and not on_os:
                    key = path.relative_to(SOURCE).as_posix()
                    found[key] = found.get(key, 0) + 1
        self.assertEqual(found, self.ALLOWED,
                         "use fsutil.open_regular (or read_regular_*, read_text_exact) for a file in wiki/")


if __name__ == "__main__":
    unittest.main()
