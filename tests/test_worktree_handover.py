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
import threading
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

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO files need a POSIX system")
    def test_a_fifo_task_file_elsewhere_does_not_block_show_or_start(self):
        self.assertEqual(self.task(self.wt_a, "start", self.task_id)[0], 0)
        task_file = next((self.wt_a / "wiki" / "tasks").glob("TASK-001-*.md"))
        task_file.unlink()
        os.mkfifo(task_file)  # reading this blocks forever: it must never be opened
        outcome = {}

        def show_then_start():
            outcome["show"] = self.task(self.wt_b, "show", self.task_id, "--json")
            outcome["start"] = self.task(self.wt_b, "start", self.task_id, "--json")

        worker = threading.Thread(target=show_then_start, daemon=True)
        worker.start()
        worker.join(30)
        self.assertFalse(worker.is_alive(), "task show/start blocked on another worktree's FIFO")
        code, out, _ = outcome["show"]
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["active_in_other_worktrees"], [])
        self.assertEqual(outcome["start"][0], 0, outcome["start"][2])

    def test_the_current_worktree_is_never_reported_as_another(self):
        self.assertEqual(self.task(self.root, "start", self.task_id)[0], 0)
        code, out, _ = self.task(self.root, "show", self.task_id, "--json")
        self.assertEqual(json.loads(out)["active_in_other_worktrees"], [])


class TakeoverTests(IsolatedHome):
    """DEC-055: an explicit `task resume TASK --from-worktree PATH` copies another
    linked worktree's unsaved scratchpad, labelled, and never anything else."""
    use_git = True

    def setUp(self):
        super().setUp()
        code, _, err = self.make("tasks", "-n", "# First thing\n\nBody.", "--title", "First thing")
        self.assertEqual(code, 0, err)
        self.task_id = "TASK-001"
        self.assertEqual(git(self.root, "add", "-A").returncode, 0)
        self.assertEqual(git(self.root, "commit", "-q", "-m", "init").returncode, 0)
        base = Path(tempfile.mkdtemp(prefix="lliki-takeover-")).resolve()
        self.addCleanup(shutil.rmtree, base, True)
        self.wt_a = base / "a"
        self.wt_b = base / "b"
        self.assertEqual(git(self.root, "worktree", "add", "-q", str(self.wt_a), "-b", "take-a").returncode, 0)
        self.assertEqual(git(self.root, "worktree", "add", "-q", str(self.wt_b), "-b", "take-b").returncode, 0)
        self.outside = base / "outside"
        self.outside.mkdir()

    def scratch(self, wt: Path) -> Path:
        return wt / "wiki" / "tasks" / "scratchpad.md"

    def task(self, wt: Path, *argv):
        return run("task", *argv, "--root", str(wt))

    def digest(self, path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def standby_in_b(self):
        """wt_b ends with the task on standby and its own saved handover."""
        self.assertEqual(self.task(self.wt_b, "start", self.task_id)[0], 0)
        self.assertEqual(self.task(self.wt_b, "standby", self.task_id, "--reason", "own")[0], 0)

    def test_takeover_copies_labelled_content_lists_uncommitted_files_and_keeps_both_sides(self):
        self.assertEqual(self.task(self.wt_a, "start", self.task_id)[0], 0)
        self.scratch(self.wt_a).write_text(
            self.scratch(self.wt_a).read_text(encoding="utf-8").replace("Started on", f"{MARKER}. Started on", 1),
            encoding="utf-8")
        (self.wt_a / "draft-notes.txt").write_text("uncommitted\n", encoding="utf-8")
        a_before = self.digest(self.scratch(self.wt_a))
        self.standby_in_b()
        own_snapshot = self.task(self.wt_b, "show", self.task_id, "--json")[0]
        self.assertEqual(own_snapshot, 0)

        code, out, err = self.task(self.wt_b, "resume", self.task_id, "--from-worktree", str(self.wt_a), "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["scratchpad"]["action"], "taken-over")
        self.assertEqual(data["takeover"]["from"], str(self.wt_a))
        # The source's own task file and index are uncommitted too (start edits them): all are listed.
        self.assertIn("draft-notes.txt", data["takeover"]["uncommitted"])
        self.assertIn(f"wiki/tasks/TASK-001-first-thing.md", data["takeover"]["uncommitted"])
        self.assertTrue(data["takeover"]["local_snapshot_kept"])
        self.assertTrue(data["takeover"]["unsaved"])
        text_b = self.scratch(self.wt_b).read_text(encoding="utf-8")
        self.assertIn(MARKER, text_b)
        self.assertIn("Taken over from", text_b)
        self.assertIn("possibly outdated", text_b)
        self.assertIn("`draft-notes.txt`", text_b)
        self.assertFalse((self.wt_b / "draft-notes.txt").exists(), "uncommitted files must not be copied")
        self.assertEqual(self.digest(self.scratch(self.wt_a)), a_before, "the source worktree must not change")

    def test_the_takeover_is_refused_for_paths_that_are_not_linked_worktrees(self):
        self.standby_in_b()
        b_before = self.digest(self.scratch(self.wt_b))
        for bad in (self.outside, self.root, self.wt_b):
            code, out, err = self.task(self.wt_b, "resume", self.task_id, "--from-worktree", str(bad), "--json")
            self.assertEqual(code, 1, (bad, err))
            self.assertIn(json.loads(out)["error"], {"takeover-not-linked"}, bad)
        self.assertEqual(self.digest(self.scratch(self.wt_b)), b_before)

    def test_a_symlinked_source_scratchpad_is_refused_not_followed(self):
        self.assertEqual(self.task(self.wt_a, "start", self.task_id)[0], 0)
        real = self.outside / "scratchpad.md"
        shutil.copyfile(self.scratch(self.wt_a), real)
        self.scratch(self.wt_a).unlink()
        os.symlink(real, self.scratch(self.wt_a))
        self.standby_in_b()
        b_before = self.digest(self.scratch(self.wt_b))
        code, out, err = self.task(self.wt_b, "resume", self.task_id, "--from-worktree", str(self.wt_a), "--json")
        self.assertEqual(code, 1, err)
        self.assertEqual(json.loads(out)["error"], "takeover-unsafe-source")
        self.assertEqual(self.digest(self.scratch(self.wt_b)), b_before)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO files need a POSIX system")
    def test_a_fifo_source_scratchpad_is_refused_without_blocking(self):
        self.assertEqual(self.task(self.wt_a, "start", self.task_id)[0], 0)
        self.scratch(self.wt_a).unlink()
        os.mkfifo(self.scratch(self.wt_a))  # reading this would block forever
        self.standby_in_b()
        outcome = {}
        worker = threading.Thread(target=lambda: outcome.update(
            r=self.task(self.wt_b, "resume", self.task_id, "--from-worktree", str(self.wt_a), "--json")), daemon=True)
        worker.start()
        worker.join(30)
        self.assertFalse(worker.is_alive(), "the takeover blocked on another worktree's FIFO")
        self.assertEqual(outcome["r"][0], 1)
        self.assertEqual(json.loads(outcome["r"][1])["error"], "takeover-unsafe-source")

    def test_a_source_whose_scratchpad_does_not_name_the_task_is_refused(self):
        self.assertEqual(self.task(self.wt_a, "start", self.task_id)[0], 0)
        self.assertEqual(self.task(self.wt_a, "standby", self.task_id)[0], 0)  # no longer active there
        self.standby_in_b()
        code, out, _ = self.task(self.wt_b, "resume", self.task_id, "--from-worktree", str(self.wt_a), "--json")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["error"], "takeover-not-active")

    def test_resume_without_the_flag_never_copies_another_worktree(self):
        self.assertEqual(self.task(self.wt_a, "start", self.task_id)[0], 0)
        self.scratch(self.wt_a).write_text(
            self.scratch(self.wt_a).read_text(encoding="utf-8").replace("Started on", f"{MARKER}. Started on", 1),
            encoding="utf-8")
        self.standby_in_b()
        code, out, err = self.task(self.wt_b, "resume", self.task_id, "--json")
        self.assertEqual(code, 0, err)
        self.assertNotIn("takeover", json.loads(out))
        text_b = self.scratch(self.wt_b).read_text(encoding="utf-8")
        self.assertNotIn(MARKER, text_b)
        self.assertNotIn("Taken over", text_b)

    def test_the_flag_is_refused_for_other_commands(self):
        from lliki.core import lifecycle
        from lliki.core.lifecycle import LifecycleError
        with self.assertRaises(LifecycleError):
            lifecycle.transition(self.wt_b, "start", self.task_id, from_worktree=str(self.wt_a))


class NonGitRepositoryTests(IsolatedHome):
    use_git = False

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO files need a POSIX system")
    def test_a_fifo_task_file_in_this_worktree_does_not_block_task_commands(self):
        for title in ("One", "Two"):
            self.assertEqual(self.make("tasks", "-n", f"# {title}\n\nBody.", "--title", title)[0], 0)
        second = next((self.root / "wiki" / "tasks").glob("TASK-002-*.md"))
        second.unlink()
        os.mkfifo(second)  # reading this blocks forever
        outcome = {}

        def show_then_start():
            outcome["show"] = self.make("task", "show", "TASK-001", "--json")
            outcome["start"] = self.make("task", "start", "TASK-001", "--json")

        worker = threading.Thread(target=show_then_start, daemon=True)
        worker.start()
        worker.join(30)
        self.assertFalse(worker.is_alive(), "task show/start blocked on a FIFO task file")
        self.assertEqual(outcome["show"][0], 0)
        self.assertEqual(outcome["start"][0], 0, outcome["start"][2])

    def test_show_reports_no_other_worktrees_outside_git(self):
        code, _, err = self.make("tasks", "-n", "# Solo\n\nBody.", "--title", "Solo")
        self.assertEqual(code, 0, err)
        code, out, _ = run("task", "show", "TASK-001", "--json", "--root", str(self.root))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["active_in_other_worktrees"], [])


if __name__ == "__main__":
    unittest.main()
