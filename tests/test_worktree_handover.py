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
import random
import re
import runpy
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

try:
    from wp03_support import IsolatedHome, git, run
except ImportError:
    from tests.wp03_support import IsolatedHome, git, run

MARKER = "HANDOVER-MARKER step 2 of 5 done"
EDIT_BASE = 1_700_000_000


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
        self.assertNotIn("uncommitted_private", data["takeover"])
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

    def test_a_source_behind_a_linked_folder_is_refused_and_not_listed(self):
        for folder in ("wiki", "wiki/tasks"):
            with self.subTest(folder=folder):
                self.ok(self.wt_a, "start", self.task_id)
                real = self.outside / folder.replace("/", "-")
                shutil.move(str(self.wt_a / folder), str(real))
                os.symlink(real, self.wt_a / folder, target_is_directory=True)
                self.standby_in_b()
                b_before = self.digest(self.scratch(self.wt_b))
                self.assertEqual(self.ok(self.wt_b, "show", self.task_id)["active_in_other_worktrees"], [])
                code, out, err = self.task(self.wt_b, "resume", self.task_id, "--from-worktree", str(self.wt_a), "--json")
                self.assertEqual(code, 1, err)
                self.assertEqual(json.loads(out)["error"], "takeover-unsafe-source")
                self.assertEqual(self.digest(self.scratch(self.wt_b)), b_before)
                (self.wt_a / folder).unlink()
                shutil.move(str(real), str(self.wt_a / folder))
                self.ok(self.wt_a, "standby", self.task_id)
                for wt in (self.wt_a, self.wt_b):
                    self.assertEqual(git(wt, "checkout", "-q", "--", "wiki").returncode, 0)

    def test_an_unrelated_repository_at_a_stale_worktree_path_is_refused(self):
        self.ok(self.wt_a, "start", self.task_id)
        foreign = self.outside / "foreign"
        shutil.copytree(self.wt_a, foreign, ignore=shutil.ignore_patterns(".git"))
        shutil.rmtree(self.wt_a)
        shutil.move(str(foreign), str(self.wt_a))
        self.assertEqual(git(self.wt_a, "init", "-q").returncode, 0)
        self.standby_in_b()
        self.assertEqual(self.ok(self.wt_b, "show", self.task_id)["active_in_other_worktrees"], [])
        code, out, err = self.task(self.wt_b, "resume", self.task_id, "--from-worktree", str(self.wt_a), "--json")
        self.assertEqual(code, 1, err)
        self.assertEqual(json.loads(out)["error"], "takeover-not-linked")

    def test_a_worktree_of_another_repository_at_a_stale_path_is_refused(self):
        self.ok(self.wt_a, "start", self.task_id)
        content = self.outside / "content"
        shutil.copytree(self.wt_a, content, ignore=shutil.ignore_patterns(".git"))
        shutil.rmtree(self.wt_a)
        other = self.outside / "other"
        self.assertEqual(git(self.outside, "init", "-q", str(other)).returncode, 0)
        self.assertEqual(git(other, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                             "commit", "-q", "--allow-empty", "-m", "x").returncode, 0)
        self.assertEqual(git(other, "worktree", "add", "-q", str(self.wt_a), "-b", "a").returncode, 0)
        shutil.copytree(content / "wiki", self.wt_a / "wiki")
        self.standby_in_b()
        code, out, err = self.task(self.wt_b, "resume", self.task_id, "--from-worktree", str(self.wt_a), "--json")
        self.assertEqual(code, 1, err)
        self.assertEqual(json.loads(out)["error"], "takeover-not-linked")

    def test_a_worktree_with_relative_paths_is_recognised(self):
        """What ``git worktree add --relative-paths`` writes (Git 2.48), made by hand so
        that the test does not need that version."""
        record = Path(git(self.wt_a, "rev-parse", "--absolute-git-dir").stdout.strip()).resolve()
        link = self.wt_a / ".git"
        to_link, to_record = (os.path.relpath(*pair).replace(os.sep, "/") for pair in ((link, record), (record, self.wt_a)))
        (record / "gitdir").write_bytes(f"{to_link}\n".encode("utf-8"))
        link.unlink()  # Git for Windows hides this file, and a hidden file cannot be overwritten there
        link.write_bytes(f"gitdir: {to_record}\n".encode("utf-8"))
        self.ok(self.wt_a, "start", self.task_id)
        self.standby_in_b()
        self.assertEqual(self.ok(self.wt_b, "show", self.task_id)["active_in_other_worktrees"], [str(self.wt_a)])
        data = self.ok(self.wt_b, "resume", self.task_id, "--from-worktree", str(self.wt_a))
        self.assertEqual(data["scratchpad"]["action"], "taken-over")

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

    # -- a saved handover is never overwritten by different text (DEC-031) --------------

    def edit(self, wt: Path, marker: str, second: int):
        """Write ``marker`` in the scratchpad and give it a fixed edit time: file systems
        with coarse timestamps would otherwise make the order of two edits a tie."""
        path = self.scratch(wt)
        path.write_text(path.read_text(encoding="utf-8").replace(
            "## Next Action\n", f"## Next Action\n\n{marker}\n", 1), encoding="utf-8")
        os.utime(path, (EDIT_BASE + second, EDIT_BASE + second))

    def saved_texts(self) -> str:
        return "\n".join(path.read_text(encoding="utf-8")
                         for path in sorted((self.root / ".git" / "lliki" / "handover").glob("*.json")))

    def ok(self, wt: Path, *argv):
        code, out, err = self.task(wt, *argv, "--json")
        self.assertEqual(code, 0, err or out)
        return json.loads(out)

    def taken_over_and_edited_in_a(self):
        """b holds unsaved work; a, on standby here, takes it over and goes on."""
        self.ok(self.wt_b, "start", self.task_id)
        self.edit(self.wt_b, "OLD-TEXT-FROM-B", 0)
        self.ok(self.wt_a, "start", self.task_id)
        self.ok(self.wt_a, "standby", self.task_id)
        self.ok(self.wt_a, "resume", self.task_id, "--from-worktree", str(self.wt_b))
        self.edit(self.wt_a, "NEWER-TEXT-FROM-A", 100)

    def test_the_advised_standby_in_the_source_does_not_lose_the_newer_text(self):
        self.taken_over_and_edited_in_a()
        self.ok(self.wt_a, "standby", self.task_id)
        data = self.ok(self.wt_b, "standby", self.task_id)
        self.assertIn("NEWER-TEXT-FROM-A", self.saved_texts())
        kept = Path(data["handover"]["kept"])
        self.assertIn("OLD-TEXT-FROM-B", kept.read_text(encoding="utf-8"))
        self.assertNotIn("NEWER-TEXT-FROM-A", kept.read_text(encoding="utf-8"))
        self.assertTrue(any(f"lliki/handover/{kept.name} in the common Git directory" in w for w in data["warnings"]), data["warnings"])
        self.assertFalse(any(str(kept.parent) in w for w in data["warnings"]), data["warnings"])

        code, out, err = self.task(self.wt_a, "resume", self.task_id)
        self.assertEqual(code, 0, err)
        self.assertIn("NEWER-TEXT-FROM-A", self.scratch(self.wt_a).read_text(encoding="utf-8"))
        self.assertIn(f"lliki/handover/{kept.name}", out)
        self.assertNotIn(str(kept.parent), out)

    def test_the_text_edited_last_is_restored_when_the_source_went_on_working(self):
        self.taken_over_and_edited_in_a()
        self.ok(self.wt_a, "standby", self.task_id)
        self.edit(self.wt_b, "LATEST-TEXT-FROM-B", 200)
        data = self.ok(self.wt_b, "standby", self.task_id)
        self.assertIn("NEWER-TEXT-FROM-A", Path(data["handover"]["kept"]).read_text(encoding="utf-8"))
        self.ok(self.wt_a, "resume", self.task_id)
        self.assertIn("LATEST-TEXT-FROM-B", self.scratch(self.wt_a).read_text(encoding="utf-8"))

    def test_the_order_of_the_two_standbys_does_not_matter(self):
        self.taken_over_and_edited_in_a()
        self.ok(self.wt_b, "standby", self.task_id)
        self.ok(self.wt_a, "standby", self.task_id)
        self.assertIn("OLD-TEXT-FROM-B", self.saved_texts())
        self.ok(self.wt_a, "resume", self.task_id)
        self.assertIn("NEWER-TEXT-FROM-A", self.scratch(self.wt_a).read_text(encoding="utf-8"))

    def test_every_command_that_saves_a_handover_keeps_the_other_text(self):
        for command in ("block", "complete", "cancel"):
            with self.subTest(command=command):
                self.taken_over_and_edited_in_a()
                self.ok(self.wt_a, "standby", self.task_id)
                extra = ("--reason", "r") if command in ("block", "cancel") else ()
                self.ok(self.wt_b, command, self.task_id, *extra)
                self.assertIn("NEWER-TEXT-FROM-A", self.saved_texts())
                self.assertIn("OLD-TEXT-FROM-B", self.saved_texts())
                shutil.rmtree(self.root / ".git" / "lliki" / "handover")
                for wt in (self.wt_a, self.wt_b):
                    self.assertEqual(git(wt, "checkout", "-q", "--", "wiki").returncode, 0)
                    self.scratch(wt).unlink()

    def test_the_same_text_is_kept_once_and_a_dry_run_keeps_nothing(self):
        self.ok(self.wt_a, "start", self.task_id)
        self.edit(self.wt_a, "ONE", 0)
        self.assertIsNone(self.ok(self.wt_a, "standby", self.task_id)["handover"]["kept"])
        self.ok(self.wt_a, "resume", self.task_id)
        self.edit(self.wt_a, "TWO", 100)
        folder = self.root / ".git" / "lliki" / "handover"
        before = {path.name: path.read_bytes() for path in folder.glob("*.json")}
        dry = self.ok(self.wt_a, "standby", self.task_id, "--dry-run")
        self.assertEqual({path.name: path.read_bytes() for path in folder.glob("*.json")}, before)
        data = self.ok(self.wt_a, "standby", self.task_id)
        self.assertEqual(data["handover"]["kept"], dry["handover"]["kept"])
        self.assertEqual(len(list(folder.glob("*.json"))), 2)
        self.assertFalse(any("handover" in w for w in data["warnings"]), "a normal standby must stay quiet")

    def test_a_snapshot_of_an_older_version_without_an_edit_time_is_kept(self):
        self.ok(self.wt_a, "start", self.task_id)
        self.edit(self.wt_a, "SAVED-BY-1.3.0", 0)
        self.ok(self.wt_a, "standby", self.task_id)
        saved = self.root / ".git" / "lliki" / "handover" / "TASK-001.json"
        data = json.loads(saved.read_text(encoding="utf-8"))
        data.pop("edited_ns", None)
        saved.write_text(json.dumps(data), encoding="utf-8")
        os.utime(saved, (EDIT_BASE + 50, EDIT_BASE + 50))
        self.ok(self.wt_b, "start", self.task_id)
        self.scratch(self.wt_b).write_text(
            self.scratch(self.wt_b).read_text(encoding="utf-8").replace("SAVED-BY-1.3.0", "REWRITTEN"), encoding="utf-8")
        os.utime(self.scratch(self.wt_b), (EDIT_BASE + 100, EDIT_BASE + 100))
        self.ok(self.wt_b, "standby", self.task_id)
        self.assertIn("SAVED-BY-1.3.0", self.saved_texts())
        self.assertIn("REWRITTEN", saved.read_text(encoding="utf-8"))

    def test_an_unreadable_saved_handover_is_reported_and_not_overwritten(self):
        self.ok(self.wt_a, "start", self.task_id)
        saved = self.root / ".git" / "lliki" / "handover" / "TASK-001.json"
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text("{ not json", encoding="utf-8")
        before = self.digest(self.scratch(self.wt_a))
        code, _, err = self.task(self.wt_a, "standby", self.task_id)
        self.assertEqual(code, 2)
        self.assertIn("TASK-001.json", err)
        self.assertEqual(saved.read_text(encoding="utf-8"), "{ not json")
        self.assertEqual(self.digest(self.scratch(self.wt_a)), before)

    def test_a_scratchpad_nobody_edited_never_outranks_real_work(self):
        self.ok(self.wt_a, "start", self.task_id)
        self.edit(self.wt_a, "REAL-WORK", 0)
        self.ok(self.wt_b, "start", self.task_id)  # later, and only the generated text
        self.ok(self.wt_b, "standby", self.task_id)
        self.ok(self.wt_a, "standby", self.task_id)
        self.ok(self.wt_b, "resume", self.task_id)
        self.assertIn("REAL-WORK", self.scratch(self.wt_b).read_text(encoding="utf-8"))

    def test_switching_tasks_reports_the_kept_text(self):
        self.taken_over_and_edited_in_a()
        self.ok(self.wt_a, "standby", self.task_id)
        self.assertEqual(run("tasks", "-n", "# Second\n\nBody.", "--title", "Second", "--root", str(self.wt_b))[0], 0)
        second = next((self.wt_b / "wiki" / "tasks").glob("TASK-002-*.md")).stem
        data = self.ok(self.wt_b, "start", second, "--standby-current")
        self.assertIn("OLD-TEXT-FROM-B", Path(data["handover"]["kept"]).read_text(encoding="utf-8"))
        self.assertTrue(any("continues from" in w for w in data["warnings"]), data["warnings"])

    def test_a_third_active_worktree_is_named_as_itself(self):
        wt_c = self.wt_a.parent / "c"
        self.assertEqual(git(self.root, "worktree", "add", "-q", str(wt_c), "-b", "wt-c").returncode, 0)
        self.standby_in_b()
        self.ok(self.wt_a, "start", self.task_id)
        self.ok(wt_c, "start", self.task_id)
        warnings = self.ok(self.wt_b, "resume", self.task_id, "--from-worktree", str(self.wt_a))["warnings"]
        self.assertEqual(sum("was taken over from" in w for w in warnings), 1, warnings)
        self.assertTrue(any(str(wt_c) in w and "not copied" in w for w in warnings), warnings)

    # -- text that lliki wrote and nobody edited keeps the edit time of its source ------

    def old_saved_and_new_unsaved(self):
        """a saved OLD-TEXT and has no active task; b holds NEW-TEXT, edited later."""
        self.ok(self.wt_a, "start", self.task_id)
        self.ok(self.wt_b, "start", self.task_id)
        self.edit(self.wt_a, "OLD-TEXT", 0)
        self.ok(self.wt_a, "standby", self.task_id)
        self.edit(self.wt_b, "NEW-TEXT", 100)

    def assert_new_is_restored(self, wt: Path):
        self.ok(wt, "resume", self.task_id)
        self.assertIn("NEW-TEXT", self.scratch(wt).read_text(encoding="utf-8"))
        self.assertIn("OLD-TEXT", self.saved_texts())

    def test_a_restored_text_nobody_edited_stays_older_than_newer_work(self):
        self.old_saved_and_new_unsaved()
        self.ok(self.wt_a, "resume", self.task_id)
        self.ok(self.wt_a, "standby", self.task_id)
        self.ok(self.wt_b, "standby", self.task_id)
        self.assert_new_is_restored(self.wt_a)

    def test_a_restored_text_saved_after_the_newer_work_does_not_replace_it(self):
        self.old_saved_and_new_unsaved()
        self.ok(self.wt_a, "resume", self.task_id)
        self.ok(self.wt_b, "standby", self.task_id)
        os.utime(self.scratch(self.wt_a))  # a checkout, copy or editor changes the file time, not the text
        self.ok(self.wt_a, "standby", self.task_id)
        self.assert_new_is_restored(self.wt_a)

    def test_every_command_that_restores_keeps_the_edit_time(self):
        for command in ("start", "reopen", "switch"):
            with self.subTest(command=command):
                self.old_saved_and_new_unsaved()
                if command == "start":  # the task is still planned in a third worktree
                    wt = self.wt_a.parent / "c"
                    self.assertEqual(git(self.root, "worktree", "add", "-q", str(wt), "-b", "wt-c").returncode, 0)
                    self.ok(wt, "start", self.task_id)
                elif command == "reopen":
                    wt = self.wt_a
                    self.ok(wt, "complete", self.task_id)
                    self.ok(wt, "reopen", self.task_id)
                else:
                    wt = self.wt_a
                    self.assertEqual(run("tasks", "-n", "# Second\n\nBody.", "--title", "Second", "--root", str(wt))[0], 0)
                    second = next((wt / "wiki" / "tasks").glob("TASK-*-second.md"))
                    self.ok(wt, "start", second.stem)
                    self.ok(wt, "resume", self.task_id, "--standby-current")
                self.assertIn("OLD-TEXT", self.scratch(wt).read_text(encoding="utf-8"))
                self.ok(self.wt_b, "standby", self.task_id)
                if command == "switch":
                    self.ok(wt, "resume", second.stem, "--standby-current")
                    self.ok(wt, "standby", second.stem)
                    second.unlink()
                else:
                    self.ok(wt, "standby", self.task_id)
                self.assert_new_is_restored(wt)
                shutil.rmtree(self.root / ".git" / "lliki" / "handover")
                for tree in (self.wt_a, self.wt_b):
                    self.assertEqual(git(tree, "checkout", "-q", "--", "wiki").returncode, 0)
                    self.scratch(tree).unlink()

    def test_a_takeover_nobody_edited_has_the_edit_time_of_its_source(self):
        self.ok(self.wt_b, "start", self.task_id)
        self.edit(self.wt_b, "OLD-TEXT", 0)
        self.ok(self.wt_a, "start", self.task_id)
        self.ok(self.wt_a, "standby", self.task_id)
        self.ok(self.wt_a, "resume", self.task_id, "--from-worktree", str(self.wt_b))
        self.edit(self.wt_b, "NEW-TEXT", 100)
        self.ok(self.wt_b, "standby", self.task_id)
        self.ok(self.wt_a, "standby", self.task_id)
        self.assert_new_is_restored(self.wt_a)

    def test_an_edit_after_a_restore_counts(self):
        self.ok(self.wt_a, "start", self.task_id)
        self.edit(self.wt_a, "OLD-TEXT", 0)
        self.ok(self.wt_a, "standby", self.task_id)
        self.ok(self.wt_a, "resume", self.task_id)
        self.edit(self.wt_a, "NEW-TEXT", 100)
        self.ok(self.wt_a, "standby", self.task_id)
        self.assert_new_is_restored(self.wt_a)

    def test_an_edit_after_a_takeover_counts(self):
        self.taken_over_and_edited_in_a()
        self.edit(self.wt_b, "SECOND-EDIT-IN-B", 50)
        self.ok(self.wt_a, "standby", self.task_id)
        self.ok(self.wt_b, "standby", self.task_id)
        self.ok(self.wt_a, "resume", self.task_id)
        text = self.scratch(self.wt_a).read_text(encoding="utf-8")
        self.assertIn("NEWER-TEXT-FROM-A", text)

    def test_restoring_and_saving_again_without_an_edit_adds_nothing(self):
        self.ok(self.wt_a, "start", self.task_id)
        self.edit(self.wt_a, "ONLY-TEXT", 0)
        self.ok(self.wt_a, "standby", self.task_id)
        folder = self.root / ".git" / "lliki" / "handover"
        saved = json.loads((folder / "TASK-001.json").read_text(encoding="utf-8"))
        for _ in range(2):
            self.ok(self.wt_a, "resume", self.task_id)
            self.ok(self.wt_a, "standby", self.task_id)
        self.assertEqual(json.loads((folder / "TASK-001.json").read_text(encoding="utf-8")), saved)
        self.assertEqual(len(list(folder.glob("*.json"))), 1)

    def test_equal_edit_times_keep_both_say_so_and_do_not_depend_on_the_order(self):
        restored = []
        for order in ((self.wt_a, self.wt_b), (self.wt_b, self.wt_a)):
            self.ok(self.wt_a, "start", self.task_id)
            self.ok(self.wt_b, "start", self.task_id)
            self.edit(self.wt_a, "TEXT-A", 0)
            self.edit(self.wt_b, "TEXT-B", 0)
            self.ok(order[0], "standby", self.task_id)
            data = self.ok(order[1], "standby", self.task_id)
            self.assertTrue(any("same edit time" in w for w in data["warnings"]), data["warnings"])
            self.assertIn("TEXT-A", self.saved_texts())
            self.assertIn("TEXT-B", self.saved_texts())
            self.ok(self.wt_a, "resume", self.task_id)
            restored.append("TEXT-A" in self.scratch(self.wt_a).read_text(encoding="utf-8"))
            shutil.rmtree(self.root / ".git" / "lliki" / "handover")
            for tree in (self.wt_a, self.wt_b):
                self.assertEqual(git(tree, "checkout", "-q", "--", "wiki").returncode, 0)
                self.scratch(tree).unlink()
        self.assertEqual(restored[0], restored[1])

    # -- a text never outranks one that was made from it, whatever the file times say ----

    def test_a_touched_takeover_source_does_not_replace_the_continued_text(self):
        self.taken_over_and_edited_in_a()
        path = self.scratch(self.wt_b)
        path.write_bytes(path.read_bytes())  # as a checkout or copy of the same text does
        os.utime(path, (EDIT_BASE + 900, EDIT_BASE + 900))
        self.ok(self.wt_a, "standby", self.task_id)
        data = self.ok(self.wt_b, "standby", self.task_id)
        self.assertTrue(any("continues from" in w for w in data["warnings"]), data["warnings"])
        self.ok(self.wt_a, "resume", self.task_id)
        self.assertIn("NEWER-TEXT-FROM-A", self.scratch(self.wt_a).read_text(encoding="utf-8"))

    def test_a_text_typed_back_to_an_earlier_version_is_the_newest(self):
        self.ok(self.wt_a, "start", self.task_id)
        path = self.scratch(self.wt_a)
        template = path.read_text(encoding="utf-8").replace("## Next Action\n", "## Next Action\n\nMARK\n", 1)
        for text in ("ALPHA", "BETA", "ALPHA", "BETA"):
            path.write_text(template.replace("MARK", text), encoding="utf-8")
            data = self.ok(self.wt_a, "standby", self.task_id)
            self.assertFalse(any("handover" in w for w in data["warnings"]), data["warnings"])
            self.ok(self.wt_a, "resume", self.task_id)
            self.assertIn(text, path.read_text(encoding="utf-8"))

    def test_an_edit_with_an_older_file_time_than_its_source_is_newer(self):
        self.ok(self.wt_a, "start", self.task_id)
        self.edit(self.wt_a, "OLD-TEXT", 500)
        self.ok(self.wt_a, "standby", self.task_id)
        self.ok(self.wt_a, "resume", self.task_id)
        self.edit(self.wt_a, "NEW-TEXT", 0)
        self.ok(self.wt_a, "standby", self.task_id)
        self.assert_new_is_restored(self.wt_a)

    def test_two_edits_of_one_source_are_kept_with_a_warning(self):
        self.taken_over_and_edited_in_a()
        self.edit(self.wt_b, "OTHER-EDIT-IN-B", 50)
        self.ok(self.wt_b, "standby", self.task_id)
        data = self.ok(self.wt_a, "standby", self.task_id)
        self.assertTrue(any("neither continues" in w for w in data["warnings"]), data["warnings"])
        self.assertIn("OTHER-EDIT-IN-B", Path(data["handover"]["kept"]).read_text(encoding="utf-8"))

    def test_the_source_of_a_scratchpad_is_forgotten_when_it_is_cleared(self):
        self.taken_over_and_edited_in_a()
        self.assertEqual([self.note(wt).is_file() for wt in (self.wt_a, self.wt_b)], [True, True])
        self.ok(self.wt_a, "standby", self.task_id)
        self.ok(self.wt_b, "standby", self.task_id)
        self.assertEqual([self.note(wt).exists() for wt in (self.wt_a, self.wt_b)], [False, False])

    # -- the note on a scratchpad's source belongs to the worktree's Git record ----------

    def note(self, wt: Path) -> Path:
        return Path(git(wt, "rev-parse", "--absolute-git-dir").stdout.strip()) / "lliki" / "handover" / "base-TASK-001.json"

    def touch(self, wt: Path, second: int = 900):
        os.utime(self.scratch(wt), (EDIT_BASE + second, EDIT_BASE + second))

    def test_a_moved_worktree_keeps_the_source_of_its_scratchpad(self):
        self.taken_over_and_edited_in_a()
        moved = self.outside / "moved"
        self.assertEqual(git(self.root, "worktree", "move", str(self.wt_b), str(moved)).returncode, 0)
        # The vacated path gets a new worktree, which must not get the note.
        self.assertEqual(git(self.root, "worktree", "add", "-q", str(self.wt_b), "-b", "again").returncode, 0)
        self.assertTrue(self.note(moved).is_file())
        self.assertFalse(self.note(self.wt_b).exists())
        self.edit(moved, "LINE-B", 10)  # an edit after the move still has its source
        self.ok(self.wt_a, "standby", self.task_id)
        data = self.ok(moved, "standby", self.task_id)
        self.assertTrue(any("neither continues" in w for w in data["warnings"]), data["warnings"])

    def test_a_moved_and_touched_takeover_source_stays_older(self):
        self.taken_over_and_edited_in_a()
        moved = self.outside / "moved"
        self.assertEqual(git(self.root, "worktree", "move", str(self.wt_b), str(moved)).returncode, 0)
        self.touch(moved)
        self.ok(self.wt_a, "standby", self.task_id)
        self.ok(moved, "standby", self.task_id)
        self.ok(self.wt_a, "resume", self.task_id)
        self.assertIn("NEWER-TEXT-FROM-A", self.scratch(self.wt_a).read_text(encoding="utf-8"))

    def test_a_new_worktree_with_the_same_path_and_record_name_inherits_nothing(self):
        self.taken_over_and_edited_in_a()
        note = self.note(self.wt_b)
        self.assertTrue(note.is_file())
        shutil.rmtree(self.wt_b)
        self.assertEqual(git(self.root, "worktree", "prune").returncode, 0)
        self.assertEqual(git(self.root, "worktree", "add", "-q", str(self.wt_b), "-b", "again").returncode, 0)
        self.assertEqual(self.note(self.wt_b), note)
        self.assertFalse(note.exists())

    def test_without_a_note_a_known_ancestor_is_older_in_both_orders(self):
        for order in ("ab", "ba"):
            with self.subTest(order=order):
                self.taken_over_and_edited_in_a()
                self.note(self.wt_b).unlink()
                self.touch(self.wt_b)
                for name in order:
                    self.ok(self.wt_a if name == "a" else self.wt_b, "standby", self.task_id)
                self.ok(self.wt_a, "resume", self.task_id)
                self.assertIn("NEWER-TEXT-FROM-A", self.scratch(self.wt_a).read_text(encoding="utf-8"))
                shutil.rmtree(self.root / ".git" / "lliki" / "handover")
                for tree in (self.wt_a, self.wt_b):
                    self.assertEqual(git(tree, "checkout", "-q", "--", "wiki").returncode, 0)
                    self.scratch(tree).unlink()

    def test_without_a_note_an_unknown_order_is_reported_and_both_are_kept(self):
        self.taken_over_and_edited_in_a()
        self.edit(self.wt_b, "OTHER-EDIT-IN-B", 50)
        self.note(self.wt_b).unlink()
        self.ok(self.wt_a, "standby", self.task_id)
        data = self.ok(self.wt_b, "standby", self.task_id)
        self.assertTrue(any("order is unknown" in w for w in data["warnings"]), data["warnings"])
        self.assertIn("NEWER-TEXT-FROM-A", self.saved_texts())
        self.assertIn("OTHER-EDIT-IN-B", self.saved_texts())

    def test_random_orders_lose_no_text_and_never_prefer_an_ancestor(self):
        """The model knows, for each text, which texts it was made from; file times are random."""
        from lliki.core import lifecycle
        from lliki.core.gitinfo import git_info_cache

        wt_c = self.wt_a.parent / "c"
        self.assertEqual(git(self.root, "worktree", "add", "-q", str(wt_c), "-b", "wt-c").returncode, 0)
        folder = self.root / ".git" / "lliki" / "handover"
        body = re.compile(r"WORK-\d+")
        rng = random.Random(20261231)

        def state(wt):
            return body.search(self.scratch(wt).read_text(encoding="utf-8"))

        with mock.patch.object(lifecycle, "refresh_folder", return_value=None), git_info_cache():
            for case in range(30):
                trees = [self.wt_a, self.wt_b, wt_c][:2 + case % 2]
                made_from = {}     # version -> the versions it was made from
                text_of = {}       # version -> its WORK marker; a marker can come back
                holds = {}         # worktree -> version in its active scratchpad
                saved = set()
                trace = []
                for wt in trees:
                    lifecycle.transition(wt, "start", self.task_id)
                    version = len(made_from)
                    made_from[version], text_of[version], holds[wt] = set(), f"WORK-{version}", version
                    path = self.scratch(wt)
                    path.write_text(path.read_text(encoding="utf-8").replace(
                        "## Next Action\n", f"## Next Action\n\n{text_of[version]}\n", 1), encoding="utf-8")
                for _ in range(16):
                    wt = rng.choice(trees)
                    path = self.scratch(wt)
                    moment = EDIT_BASE + rng.randrange(1000)
                    if wt in holds:
                        action = rng.choice(("edit", "revert", "touch", "standby", "standby"))
                    else:
                        action = rng.choice(("resume", "takeover"))
                    trace.append((action, wt.name, holds.get(wt)))
                    if action in ("edit", "revert"):
                        version = len(made_from)
                        old = holds[wt]
                        earlier = [text_of[v] for v in sorted(made_from[old]) if text_of[v] != text_of[old]]
                        text = rng.choice(earlier) if action == "revert" and earlier else f"WORK-{version}"
                        made_from[version], text_of[version], holds[wt] = made_from[old] | {old}, text, version
                        path.write_text(body.sub(text, path.read_text(encoding="utf-8"), count=1), encoding="utf-8")
                        os.utime(path, (moment, moment))
                    elif action == "touch":
                        os.utime(path, (moment, moment))
                    elif action == "standby":
                        lifecycle.transition(wt, "standby", self.task_id)
                        saved.add(holds.pop(wt))
                    elif action == "takeover":
                        sources = [other for other in trees if other in holds]
                        if sources:
                            source = rng.choice(sources)
                            lifecycle.transition(wt, "resume", self.task_id, from_worktree=str(source))
                            holds[wt] = holds[source]
                            self.assertEqual(state(wt).group(), text_of[holds[wt]], trace)
                    else:
                        lifecycle.transition(wt, "resume", self.task_id)
                        found = state(wt).group()
                        best = [v for v in saved if not any(v in made_from[u] for u in saved)]
                        matching = [v for v in best if text_of[v] == found]
                        self.assertTrue(matching, (case, found, best, trace))
                        # Equal texts of two lines: either can be meant, so follow what both share.
                        holds[wt] = matching[0]
                        if len(matching) > 1:
                            shared = set.intersection(*(made_from[v] for v in matching))
                            version = len(made_from)
                            made_from[version], text_of[version], holds[wt] = shared, found, version
                    texts = self.saved_texts()
                    for version in saved:
                        self.assertRegex(texts, text_of[version] + r"\b", trace)
                for wt in trees:
                    if wt in holds:
                        lifecycle.transition(wt, "standby", self.task_id)
                    self.scratch(wt).unlink()
                    git(wt, "checkout", "-q", "--", "wiki")
                shutil.rmtree(folder)

    def test_the_takeover_advice_says_what_happens_to_both_texts(self):
        self.ok(self.wt_b, "start", self.task_id)
        self.ok(self.wt_a, "start", self.task_id)
        self.ok(self.wt_a, "standby", self.task_id)
        code, out, err = self.task(self.wt_a, "resume", self.task_id, "--from-worktree", str(self.wt_b))
        self.assertEqual(code, 0, err)
        self.assertIn("neither text is lost", out)
        self.assertIn("the saved handover of TASK-001 was not restored", out)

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
        for name in ("show", "start"):  # not left out in silence: the codes of an unreadable task file (TASK-143)
            self.assertEqual(outcome[name][0], 2)
            self.assertIn("not a regular file but a FIFO", outcome[name][2])

    def test_show_reports_no_other_worktrees_outside_git(self):
        code, _, err = self.make("tasks", "-n", "# Solo\n\nBody.", "--title", "Solo")
        self.assertEqual(code, 0, err)
        code, out, _ = run("task", "show", "TASK-001", "--json", "--root", str(self.root))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["active_in_other_worktrees"], [])


if __name__ == "__main__":
    unittest.main()
