"""TASK-098: handover between linked worktrees (DEC-031 snapshots in the Git common dir).

The scratchpad is per worktree and is never shared or linked. Handover works
through a standby (snapshot in ``<git-common-dir>/lliki/handover``) followed by
start or resume elsewhere; unsaved active work in another worktree is named by
``task show`` and the activation warning, but its content is not copied.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

try:
    from wp03_support import IsolatedHome, git, run
except ImportError:
    from tests.wp03_support import IsolatedHome, git, run

MARKER = "HANDOVER-MARKER step 2 of 5 done"


class LinkedWorktreeTests(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        code, _, err = self.make("tasks", "-n", "# First thing\n\nBody.", "--title", "First thing")
        self.assertEqual(code, 0, err)
        self.task_id = "TASK-001"
        self.assertEqual(git(self.root, "add", "-A").returncode, 0)
        self.assertEqual(git(self.root, "commit", "-q", "-m", "init").returncode, 0)
        # resolve: on macOS /var is a link to /private/var, and git reports the resolved path
        base = Path(tempfile.mkdtemp(prefix="lliki-worktrees-")).resolve()
        self.addCleanup(shutil.rmtree, base, True)
        self.wt_a = base / "a"
        self.wt_b = base / "b"
        self.assertEqual(git(self.root, "worktree", "add", "-q", str(self.wt_a), "-b", "wt-a").returncode, 0)
        self.assertEqual(git(self.root, "worktree", "add", "-q", str(self.wt_b), "-b", "wt-b").returncode, 0)
        self.outside = base / "outside"
        self.outside.mkdir()

    def scratch(self, wt: Path) -> Path:
        return wt / "wiki" / "tasks" / "scratchpad.md"

    def task(self, wt: Path, *argv):
        return run("task", *argv, "--root", str(wt))

    def put_marker(self, wt: Path):
        path = self.scratch(wt)
        path.write_text(path.read_text(encoding="utf-8").replace(
            "Started on", f"{MARKER}. Started on", 1), encoding="utf-8")

    def digest(self, path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def test_standby_in_one_worktree_is_restored_by_start_in_another(self):
        self.assertEqual(self.task(self.wt_a, "start", self.task_id)[0], 0)
        self.put_marker(self.wt_a)
        code, _, err = self.task(self.wt_a, "standby", self.task_id, "--reason", "paused")
        self.assertEqual(code, 0, err)
        code, out, err = self.task(self.wt_b, "start", self.task_id)
        self.assertEqual(code, 0, err)
        self.assertIn("saved recovery context restored", out)
        self.assertIn(MARKER, self.scratch(self.wt_b).read_text(encoding="utf-8"))

    def test_unsaved_active_task_elsewhere_is_named_and_not_copied(self):
        self.assertEqual(self.task(self.wt_a, "start", self.task_id)[0], 0)
        self.put_marker(self.wt_a)
        a_before = self.digest(self.scratch(self.wt_a))

        code, out, _ = self.task(self.wt_b, "show", self.task_id, "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["active_in_other_worktrees"], [str(self.wt_a)])

        code, out, err = self.task(self.wt_b, "start", self.task_id, "--json")
        self.assertEqual(code, 0, err)
        warnings = json.loads(out)["warnings"]
        self.assertTrue(any(str(self.wt_a) in w and "not copied" in w for w in warnings), warnings)
        self.assertNotIn(MARKER, self.scratch(self.wt_b).read_text(encoding="utf-8"))
        self.assertEqual(self.digest(self.scratch(self.wt_a)), a_before, "the other worktree was changed")

    def test_standby_worktree_is_not_reported(self):
        self.assertEqual(self.task(self.wt_a, "start", self.task_id)[0], 0)
        self.assertEqual(self.task(self.wt_a, "standby", self.task_id)[0], 0)
        code, out, _ = self.task(self.wt_b, "show", self.task_id, "--json")
        self.assertEqual(json.loads(out)["active_in_other_worktrees"], [])

    def test_symlinked_scratchpad_elsewhere_is_skipped_not_followed(self):
        self.assertEqual(self.task(self.wt_a, "start", self.task_id)[0], 0)
        real = self.outside / "scratchpad.md"
        shutil.copyfile(self.scratch(self.wt_a), real)
        self.scratch(self.wt_a).unlink()
        os.symlink(real, self.scratch(self.wt_a))
        code, out, _ = self.task(self.wt_b, "show", self.task_id, "--json")
        self.assertEqual(json.loads(out)["active_in_other_worktrees"], [])

    def test_the_current_worktree_is_never_reported_as_another(self):
        self.assertEqual(self.task(self.root, "start", self.task_id)[0], 0)
        code, out, _ = self.task(self.root, "show", self.task_id, "--json")
        self.assertEqual(json.loads(out)["active_in_other_worktrees"], [])


class NonGitRepositoryTests(IsolatedHome):
    use_git = False

    def test_show_reports_no_other_worktrees_outside_git(self):
        code, _, err = self.make("tasks", "-n", "# Solo\n\nBody.", "--title", "Solo")
        self.assertEqual(code, 0, err)
        code, out, _ = run("task", "show", "TASK-001", "--json", "--root", str(self.root))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["active_in_other_worktrees"], [])


if __name__ == "__main__":
    unittest.main()
