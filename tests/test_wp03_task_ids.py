"""LLIKI-070 / F07: configurable task identifiers and the shared counter."""
from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import taskids
from lliki.core.bootstrap import initialize_repository
from lliki.core.creation import CreateOptions, create
from lliki.core.models import SetupConfig

try:
    from wp03_support import IsolatedHome, git, git_available, run, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, git, git_available, run, snapshot

NOW = datetime(2026, 12, 19, 9, 0, 0)
SRC = str(Path(__file__).resolve().parents[1] / "src")


class IdTests(IsolatedHome):
    use_git = True

    def task(self, text="# T", **kw):
        return create(self.root, CreateOptions(kind="task", text=text, **kw), now=NOW)

    def counter_file(self) -> Path:
        return self.root / ".git" / "lliki" / "task-counter.json"

    def test_counter_state_lives_only_under_git_lliki(self):
        self.task("# One")
        self.assertTrue(self.counter_file().is_file())
        self.assertEqual(json.loads(self.counter_file().read_text())["highest"], 1)
        self.assertEqual(sorted(p.name for p in (self.root / ".git" / "lliki").iterdir()), ["locks", "task-counter.json"])
        self.assertEqual(list((self.root / ".git" / "lliki" / "locks").iterdir()), [])  # lock released
        self.assertFalse((self.root / ".lliki").exists())
        self.assertFalse(any(p.name in {"state.json"} or p.suffix == ".log" for p in self.root.rglob("*") if ".git" not in p.parts))

    def test_ids_increase_and_prefix_is_shared_across_prefixes(self):
        ids = [self.task("# A")["id"], self.task("# B", prefix="BUG")["id"], self.task("# C", prefix="FEAT")["id"], self.task("# D")["id"]]
        self.assertEqual(ids, ["TASK-001", "BUG-002", "FEAT-003", "TASK-004"])
        self.assertEqual(self.task("# E", prefix="BUG")["path"], "wiki/tasks/BUG-005-e.md")

    def test_prefix_and_width_from_config_and_cli_override(self):
        run("config", "set", "tasks.prefix", "WORK")
        run("config", "set", "tasks.index_width", "5")
        self.assertEqual(self.task("# A")["id"], "WORK-00001")
        self.assertEqual(self.task("# B", prefix="BUG")["id"], "BUG-00002")
        run("config", "set", "tasks.index_width", "1")
        self.assertEqual(self.task("# C")["id"], "WORK-3")
        with self.assertRaises(ValueError):
            self.task("# bad", prefix="9X")
        with self.assertRaises(ValueError):
            self.task("# bad", prefix="has space")

    def test_id_is_independent_of_overridden_filename(self):
        result = self.task("# Custom", filename="custom-task.md")
        self.assertEqual(result["path"], "wiki/tasks/custom-task.md")
        self.assertIn('id: "TASK-001"', self.read(result["path"]))
        self.assertEqual(self.task("# Next")["id"], "TASK-002")

    def test_deleted_ids_are_not_reused_but_rebuild_can_lower_the_counter(self):
        self.task("# A")
        self.task("# B")
        third = self.task("# C")
        (self.root / third["path"]).unlink()
        self.assertEqual(self.task("# D")["id"], "TASK-004")
        (self.root / self.task("# E")["path"]).unlink()
        (self.root / "wiki/tasks/TASK-004-d.md").unlink()
        dry = taskids.rebuild(self.root, dry_run=True)
        self.assertEqual((dry["previous"], dry["highest"]), (5, 2))
        self.assertEqual(json.loads(self.counter_file().read_text())["highest"], 5)  # dry run unchanged
        self.assertEqual(run("tasks", "counter", "rebuild", "--root", str(self.root))[0], 0)
        self.assertEqual(json.loads(self.counter_file().read_text())["highest"], 2)
        self.assertEqual(self.task("# F")["id"], "TASK-003")

    def test_merge_or_manual_additions_trigger_reconciliation(self):
        self.task("# Local")
        (self.root / "wiki/tasks/TASK-007-from-teammate.md").write_text(
            '---\nid: "TASK-007"\ntype: task\ntitle: "From teammate"\nstatus: planned\n---\n', encoding="utf-8")
        self.assertEqual(self.task("# After merge")["id"], "TASK-008")
        # a task whose file name carries no id but whose metadata does
        (self.root / "wiki/tasks/handwritten.md").write_text(
            '---\nid: "BUG-020"\ntitle: "Handwritten"\nstatus: planned\n---\n', encoding="utf-8")
        self.assertEqual(self.task("# After handwritten")["id"], "TASK-021")

    def test_normal_path_does_not_scan_task_metadata(self):
        self.task("# One")
        with mock.patch.object(taskids, "scan", side_effect=AssertionError("full scan in normal path")):
            self.assertEqual(self.task("# Two")["id"], "TASK-002")

    def test_corrupt_counter_is_reconciled_and_rewritten(self):
        self.task("# One")
        for garbage in ("{not json", '{"schema_version": 1, "highest": -4, "count": 1}', "[]", ""):
            self.counter_file().write_text(garbage, encoding="utf-8")
            result = self.task(f"# After {abs(hash(garbage)) % 1000}")
            data = json.loads(self.counter_file().read_text())
            self.assertEqual(data["highest"], int(result["id"].split("-")[1]))
        self.assertEqual(len({p.name[:8] for p in (self.root / "wiki/tasks").glob("TASK-*.md")}), 5)

    def test_duplicate_ids_are_detected_not_silently_accepted(self):
        self.task("# Original")
        dup = self.root / "wiki/tasks/TASK-001-other-clone.md"
        dup.write_text('---\nid: "TASK-001"\ntitle: "Other clone"\nstatus: planned\n---\n', encoding="utf-8")
        code, out, _ = self.make("tasks", "counter")
        self.assertEqual(code, 2)
        self.assertIn("CONFLICT: id TASK-001", out)
        result = self.task("# Next")
        self.assertEqual(result["id"], "TASK-002")
        self.assertTrue(any("duplicate task id TASK-001" in w for w in result["warnings"]))
        self.assertIn("duplicate-task-id", self.make("doctor")[1])

    def test_file_name_and_metadata_id_mismatch_is_reported(self):
        (self.root / "wiki/tasks/TASK-003-renamed.md").write_text(
            '---\nid: "TASK-009"\ntitle: "Renamed"\nstatus: planned\n---\n', encoding="utf-8")
        found = taskids.scan(self.root)
        self.assertEqual(found.highest, 9)
        self.assertEqual(len(found.mismatches), 1)

    def test_existing_ids_and_links_are_preserved(self):
        legacy = self.root / "wiki/tasks/LLIKI-054-old.md"
        legacy.write_text('---\nid: "LLIKI-054"\ntitle: "Old"\nstatus: completed\n---\nSee [[tasks/LLIKI-053-x]]\n', encoding="utf-8")
        before = legacy.read_bytes()
        self.assertEqual(self.task("# New")["id"], "TASK-055")
        self.assertEqual(legacy.read_bytes(), before)
        self.assertIn("LLIKI-054", self.read("wiki/tasks/tasks-index.md"))

    def test_failure_before_publish_does_not_advance_the_counter(self):
        self.task("# One")
        with mock.patch("lliki.core.creation.atomic_write", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.task("# Two")
        self.assertEqual(json.loads(self.counter_file().read_text())["highest"], 1)
        self.assertEqual(self.task("# Two again")["id"], "TASK-002")
        self.assertEqual([p.name for p in (self.root / "wiki/tasks").glob("*.tmp")], [])

    def test_crash_between_file_and_counter_is_recovered_without_reuse(self):
        self.task("# One")
        with mock.patch.object(taskids.Allocation, "commit", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.task("# Two")
        self.assertTrue((self.root / "wiki/tasks/TASK-002-two.md").exists())
        self.assertEqual(json.loads(self.counter_file().read_text())["highest"], 1)  # stale
        self.assertEqual(self.task("# Three")["id"], "TASK-003")

    def test_dry_run_has_no_side_effects_even_for_the_counter_and_locks(self):
        self.task("# One")
        before = snapshot(self.root)
        result = self.task("# Dry", dry_run=True)
        self.assertEqual(result["id"], "TASK-002")
        self.assertEqual(snapshot(self.root), before)
        fresh = self.root.parent / "fresh"
        fresh.mkdir()
        git(fresh, "init", "-q")
        initialize_repository(fresh, SetupConfig(), interactive=False, yes=True)
        before = snapshot(fresh)
        create(fresh, CreateOptions(kind="task", text="# Dry", dry_run=True), now=NOW)
        self.assertEqual(snapshot(fresh), before)
        self.assertFalse((fresh / ".git" / "lliki").exists())

    def test_collision_with_existing_file_name_refuses_and_keeps_counter(self):
        self.task("# One")
        (self.root / "wiki/tasks/TASK-002-two.md").write_text("manual", encoding="utf-8")
        # counter says 1, file name says 2: reconcile first, so the manual file wins its number
        self.assertEqual(self.task("# Two")["id"], "TASK-003")
        self.task("# Clash", filename="custom.md")
        with self.assertRaises(FileExistsError):
            self.task("# Clash2", filename="custom.md")

    def test_concurrent_creation_from_processes_never_duplicates_or_overwrites(self):
        env = dict(os.environ, PYTHONPATH=SRC, PYTHONUTF8="1", LLIKI_HOME=str(self.home))
        procs = [
            subprocess.Popen(
                [sys.executable, "-m", "lliki", "task", "-n", f"# Parallel {i}", "--root", str(self.root), "--json"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
            )
            for i in range(8)
        ]
        results = []
        for proc in procs:
            out, err = proc.communicate(timeout=120)
            self.assertEqual(proc.returncode, 0, err.decode())
            results.append(json.loads(out.decode()))
        ids = sorted(r["id"] for r in results)
        self.assertEqual(ids, [f"TASK-{n:03d}" for n in range(1, 9)])
        self.assertEqual(len(list((self.root / "wiki/tasks").glob("TASK-*.md"))), 8)
        self.assertEqual(json.loads(self.counter_file().read_text())["highest"], 8)

    def test_worktrees_share_one_counter(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "init")
        linked = self.root.parent / "linked"
        completed = git(self.root, "worktree", "add", "-q", str(linked), "-b", "side")
        if completed.returncode != 0:
            self.skipTest("git worktree unavailable")
        self.assertEqual(self.task("# Main")["id"], "TASK-001")
        other = create(linked, CreateOptions(kind="task", text="# Linked"), now=NOW)
        self.assertEqual(other["id"], "TASK-002")
        self.assertFalse((linked / ".git" / "lliki").exists())  # .git is a pointer file there
        self.assertTrue(self.counter_file().is_file())

    def test_root_with_spaces_and_non_ascii_name(self):
        odd = self.root.parent / "my répo ü"
        odd.mkdir()
        git(odd, "init", "-q")
        initialize_repository(odd, SetupConfig(), interactive=False, yes=True)
        self.assertEqual(create(odd, CreateOptions(kind="task", text="# Spaced"), now=NOW)["id"], "TASK-001")
        self.assertTrue((odd / ".git" / "lliki" / "task-counter.json").is_file())
        self.assertEqual(run("tasks", "counter", "--root", str(odd))[0], 0)


class NonGitFallbackTests(IsolatedHome):
    def task(self, text="# T", **kw):
        return create(self.root, CreateOptions(kind="task", text=text, **kw), now=NOW)

    def test_ids_are_derived_from_existing_tasks_without_any_state(self):
        before = set(p.name for p in self.root.iterdir())
        self.assertEqual([self.task("# A")["id"], self.task("# B")["id"]], ["TASK-001", "TASK-002"])
        self.assertEqual(set(p.name for p in self.root.iterdir()), before)
        code, out, _ = self.make("tasks", "counter")
        self.assertEqual(code, 0)
        self.assertIn("No persisted counter", out)

    def test_wiki_in_a_subdirectory_of_a_git_repo_falls_back_to_scanning(self):
        if not git_available():
            self.skipTest("git is not available")
        outer = self.root.parent / "outer"
        inner = outer / "docs-repo"
        inner.mkdir(parents=True)
        git(outer, "init", "-q")
        initialize_repository(inner, SetupConfig(), interactive=False, yes=True)
        self.assertEqual(create(inner, CreateOptions(kind="task", text="# Sub"), now=NOW)["id"], "TASK-001")
        self.assertFalse((outer / ".git" / "lliki").exists())

    def test_concurrent_creation_without_git_uses_the_folder_lock(self):
        env = dict(os.environ, PYTHONPATH=SRC, PYTHONUTF8="1", LLIKI_HOME=str(self.home))
        procs = [
            subprocess.Popen(
                [sys.executable, "-m", "lliki", "task", "-n", f"# Plain {i}", "--root", str(self.root), "--json"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
            )
            for i in range(6)
        ]
        ids = []
        for proc in procs:
            out, err = proc.communicate(timeout=120)
            self.assertEqual(proc.returncode, 0, err.decode())
            ids.append(json.loads(out.decode())["id"])
        self.assertEqual(sorted(ids), [f"TASK-{n:03d}" for n in range(1, 7)])

    def test_rebuild_without_git_reports_nothing_to_persist(self):
        self.task("# A")
        code, out, _ = self.make("tasks", "counter", "rebuild")
        self.assertEqual(code, 0)
        self.assertIn("No persisted counter", out)


class MigrationTests(IsolatedHome):
    """A repository initialised by an earlier lliki keeps its ids, links and tracked files."""

    use_git = True

    def test_v041_style_repository_keeps_ids_links_and_tracked_files(self):
        for number, title in ((1, "First legacy"), (2, "Second legacy")):
            (self.root / f"wiki/tasks/LLIKI-{number:03d}-{title.lower().replace(' ', '-')}.md").write_text(
                f'---\nid: LLIKI-{number:03d}\ntype: task\ntitle: "{title}"\nstatus: planned\npriority: normal\n'
                'created: "2026-01-01"\nupdated: "2026-01-01"\ntags: []\n---\n\n# Goal\n',
                encoding="utf-8",
            )
        (self.root / "wiki/notes/2026-01-01-tracked-legacy-note.md").write_text(
            '---\ntype: note\ntitle: "Tracked legacy note"\ncreated: "2026-01-01"\nupdated: "2026-01-01"\n'
            'tags: []\n---\n\n# Tracked legacy note\n',
            encoding="utf-8",
        )
        private_tracked = self.root / "wiki/notes/2026-01-01-old-private.md"
        private_tracked.write_text('---\ntype: note\ntitle: "Old private"\nprivate: true\n---\n# Old private\n', encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "add", "-f", str(private_tracked))
        git(self.root, "commit", "-qm", "v0.4.1 state")
        tracked_before = git(self.root, "ls-files").stdout
        legacy_bytes = {p.name: p.read_bytes() for p in (self.root / "wiki/tasks").glob("LLIKI-*.md")}
        self.assertEqual(len(legacy_bytes), 2)

        self.assertEqual(self.make("update")[0], 0)
        self.assertEqual(self.make("task", "-n", "# After upgrade")[0], 0)
        self.assertEqual(self.make("note", "-n", "# Fresh private note")[0], 0)

        for name, data in legacy_bytes.items():
            self.assertEqual((self.root / "wiki/tasks" / name).read_bytes(), data)
        self.assertTrue((self.root / "wiki/tasks/TASK-003-after-upgrade.md").exists())
        tasks_index = self.read("wiki/tasks/tasks-index.md")
        for needle in ("LLIKI-001", "LLIKI-002", "TASK-003"):
            self.assertIn(needle, tasks_index)
        notes_index = self.read("wiki/notes/notes-index.md")
        self.assertIn("tracked-legacy-note", notes_index)
        self.assertNotIn("fresh-private-note", notes_index)
        self.assertNotIn("old-private", notes_index)  # tracked private file is dropped from the shared index ...
        after = git(self.root, "ls-files").stdout
        self.assertTrue(set(tracked_before.split()) <= set(after.split()))  # ... but never untracked
        code, out, _ = self.make("doctor")
        self.assertIn("private-document-tracked", out)
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
