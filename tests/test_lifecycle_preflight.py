"""Task transitions preflight every write target: a refused command changes nothing.

Regression for the half-finished ``lliki task start`` seen with a symlinked
``wiki/tasks/scratchpad.md`` (benchmark LL-003): the task file used to become
active and get a backup before the scratchpad write was refused.
"""
from __future__ import annotations

import os
import re
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

try:
    from wp03_support import IsolatedHome, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, snapshot


class SymlinkPreflightTests(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        for title in ("First thing", "Second thing"):
            code, _, err = self.make("tasks", "-n", f"# {title}\n\nBody.", "--title", title)
            self.assertEqual(code, 0, err)
        self.outside = Path(tempfile.mkdtemp(prefix="lliki-preflight-"))
        self.addCleanup(shutil.rmtree, self.outside, True)

    # helpers -------------------------------------------------------------

    def task_file(self, ident: str) -> Path:
        return next((self.root / "wiki" / "tasks").glob(f"{ident}-*.md"))

    def status_of(self, ident: str) -> str:
        text = self.task_file(ident).read_text(encoding="utf-8")
        return re.search(r"^status: (.*)$", text, re.MULTILINE).group(1)

    def scratchpad(self) -> Path:
        return self.root / "wiki" / "tasks" / "scratchpad.md"

    def link_to_outside(self, path: Path) -> Path:
        """Replace ``path`` with a symlink to a copy kept outside the repository."""
        target = self.outside / path.name
        shutil.copyfile(path, target)
        path.unlink()
        os.symlink(target, path)
        return target

    def task(self, *argv):
        return self.make("task", *argv)

    def assert_refused_without_change(self, command_argv, expected_error="unsafe-target"):
        before = snapshot(self.root)
        code, out, err = self.task(*command_argv)
        self.assertEqual(code, 1, (out, err))
        self.assertIn("Refusing to write through symlink", err)
        self.assertIn("changed nothing", err)
        self.assertEqual(snapshot(self.root), before, f"`task {' '.join(command_argv)}` changed files on refusal")
        return err

    def test_start_refusal_leaves_task_planned_and_tree_unchanged(self):
        self.link_to_outside(self.scratchpad())
        before = snapshot(self.root)
        code, out, err = self.task("start", "TASK-001", "--json")
        self.assertEqual(code, 1, err)
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(self.status_of("TASK-001"), "planned")
        self.assertIn("unsafe-target", out + err)

    def test_refusal_message_says_what_to_do(self):
        self.link_to_outside(self.scratchpad())
        err = self.assert_refused_without_change(["start", "TASK-001"])
        self.assertIn("wiki/tasks/scratchpad.md", err)
        self.assertIn("rm wiki/tasks/scratchpad.md", err)
        self.assertIn("lliki task standby", err)

    def test_every_scratchpad_writing_transition_is_refused_unchanged(self):
        # start -> active (scratchpad written)
        self.assertEqual(self.task("start", "TASK-001")[0], 0)
        self.link_to_outside(self.scratchpad())
        for command in (["standby", "TASK-001"], ["block", "TASK-001", "--reason", "x"],
                        ["cancel", "TASK-001", "--reason", "x"], ["complete", "TASK-001"]):
            with self.subTest(command=command[0]):
                self.assert_refused_without_change(command)
        self.assertEqual(self.status_of("TASK-001"), "active")

    def test_resume_and_reopen_are_refused_unchanged(self):
        self.assertEqual(self.task("start", "TASK-001")[0], 0)
        self.assertEqual(self.task("standby", "TASK-001", "--reason", "pause")[0], 0)
        self.link_to_outside(self.scratchpad())
        self.assert_refused_without_change(["resume", "TASK-001"])
        self.assertEqual(self.status_of("TASK-001"), "standby")

        self.scratchpad().unlink()
        self.assertEqual(self.task("resume", "TASK-001")[0], 0)  # restore first, then link again
        self.assertEqual(self.task("complete", "TASK-001")[0], 0)
        self.link_to_outside(self.scratchpad())
        self.assert_refused_without_change(["reopen", "TASK-001"])
        self.assertEqual(self.status_of("TASK-001"), "completed")

    def test_switching_tasks_refuses_before_suspending_the_first(self):
        self.assertEqual(self.task("start", "TASK-001")[0], 0)
        self.link_to_outside(self.scratchpad())
        self.assert_refused_without_change(["start", "TASK-002", "--standby-current"])
        self.assertEqual(self.status_of("TASK-001"), "active")
        self.assertEqual(self.status_of("TASK-002"), "planned")

    def test_symlinked_task_file_is_refused_before_any_effect(self):
        path = self.task_file("TASK-001")
        self.link_to_outside(path)
        self.assert_refused_without_change(["start", "TASK-001"])
        self.assertNotIn("TASK-001", self.scratchpad().read_text(encoding="utf-8"))

    def test_symlinked_tasks_index_is_refused_before_any_effect(self):
        self.link_to_outside(self.root / "wiki" / "tasks" / "tasks-index.md")
        self.assert_refused_without_change(["start", "TASK-001"])
        self.assertEqual(self.status_of("TASK-001"), "planned")

    def test_dry_run_reports_the_same_refusal_and_writes_nothing(self):
        self.link_to_outside(self.scratchpad())
        before = snapshot(self.root)
        code, _, err = self.task("start", "TASK-001", "--dry-run")
        self.assertEqual(code, 1, err)
        self.assertEqual(snapshot(self.root), before)

    def test_transition_that_never_touches_the_scratchpad_still_works(self):
        # Blocking a planned task writes only its own file and the index.
        self.link_to_outside(self.scratchpad())
        code, _, err = self.task("block", "TASK-002", "--reason", "waiting")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.status_of("TASK-002"), "blocked")

    def test_non_regular_scratchpad_is_refused_unchanged(self):
        self.scratchpad().unlink()
        self.scratchpad().mkdir()
        before = snapshot(self.root)
        code, _, err = self.task("start", "TASK-001")
        self.assertEqual(code, 1, err)
        self.assertIn("not a regular file", err)
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(self.status_of("TASK-001"), "planned")


if __name__ == "__main__":
    unittest.main()
