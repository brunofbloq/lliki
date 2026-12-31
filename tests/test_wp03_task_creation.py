"""LLIKI-070 / F04: `task -n` and `exploratory -n` on the shared engine."""
from __future__ import annotations

import io
import json
import runpy
import unittest
from datetime import datetime
from unittest import mock
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core.context import context_routes
from lliki.core.creation import CreateOptions, create
from lliki.core.tasks import load_tasks, parse_frontmatter

try:
    from wp03_support import IsolatedHome, mark_private, run, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, mark_private, run, snapshot

NOW = datetime(2026, 12, 19, 9, 0, 0)


class TaskCreationTests(IsolatedHome):
    def test_create_and_start_preview_and_json(self):
        before = snapshot(self.root)
        code, out, err = self.make("task", "new", "Example", "--start", "--dry-run", "--json")
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["start"]["dry_run"])
        self.assertEqual(snapshot(self.root), before)
        code, out, err = self.make("task", "new", "Example", "--start", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["start"]["to"], "active")
        self.assertEqual(data["start"]["scratchpad"]["active_task"], data["path"])
        self.assertIn("status: active", self.read(data["path"]))
        self.assertIn(data["path"], self.read("wiki/tasks/scratchpad.md"))

    def test_same_title_starts_only_the_new_task(self):
        first = self.task("Example")
        second = self.task("Example", start=True)
        self.assertEqual(second["warnings"], [])
        self.assertEqual(second["start"]["task"]["id"], second["id"])
        self.assertIn("status: active", self.read(second["path"]))
        self.assertIn("status: planned", self.read(first["path"]))

    def test_start_needs_wiki(self):
        empty = self.root / "empty"
        empty.mkdir()
        code, _, err = run("task", "-n", "Example", "--start", "--root", str(empty))
        self.assertNotEqual(code, 0)
        self.assertIn("wiki", err)
        self.assertEqual(list(empty.iterdir()), [])

    def test_start_refusals_create_nothing(self):
        for kind in ("note", "doc", "explore"):
            before = snapshot(self.root)
            with self.assertRaises(SystemExit) as refused:
                self.make(kind, "-n", "Example", "--start")
            self.assertEqual(refused.exception.code, 2)
            self.assertEqual(snapshot(self.root), before)
        self.assertNotEqual(self.make("task", "-n", "Example", "--private", "--start")[0], 0)
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(self.make("task", "-n", "First", "--start")[0], 0)
        before = snapshot(self.root)
        code, _, err = self.make("task", "new", "Second", "--start")
        self.assertNotEqual(code, 0)
        self.assertIn("TASK-001", err)
        self.assertEqual(snapshot(self.root), before)

    def test_unsafe_scratchpad_prevents_creation(self):
        pad = self.root / "wiki/tasks/scratchpad.md"
        pad.unlink()
        pad.mkdir()
        before = snapshot(self.root)
        self.assertNotEqual(self.make("task", "-n", "Example", "--start")[0], 0)
        self.assertEqual(snapshot(self.root), before)

    def test_late_start_failure_names_existing_task(self):
        with mock.patch("lliki.core.lifecycle.safe_update", side_effect=OSError("write failed")):
            code, _, err = self.make("task", "-n", "Example", "--start")
        self.assertNotEqual(code, 0)
        self.assertIn("lliki task start TASK-001", err)
        self.assertEqual([task.task_id for task in load_tasks(self.root)], ["TASK-001"])

    def task(self, text=None, **kw):
        return create(self.root, CreateOptions(kind="task", text=text, **kw), now=NOW)

    def test_default_task_gets_task_prefix_metadata_and_is_indexed(self):
        result = self.task("# Improve indexing\nMake it fast.")
        self.assertEqual(result["id"], "TASK-001")
        self.assertEqual(result["path"], "wiki/tasks/TASK-001-improve-indexing.md")
        text = self.read(result["path"])
        for line in ('id: "TASK-001"', "type: task", 'title: "Improve indexing"', "status: planned", "priority: normal"):
            self.assertIn(line, text)
        self.assertIn("Make it fast.", text)
        self.assertNotIn("# Improve indexing", text)  # the inferred title line is not repeated
        self.assertEqual(text.count("# Goal"), 0)  # empty skeleton sections are omitted when content is supplied
        self.assertIn("[[tasks/TASK-001-improve-indexing|TASK-001 - Improve indexing]]", self.read("wiki/tasks/tasks-index.md"))
        self.assertTrue(result["indexed"])
        self.assertFalse(result["private"])

    def test_bare_title_without_h1_gets_skeleton_free_body(self):
        result = self.task("Implement API", title="Implement API")
        text = self.read(result["path"])
        self.assertIn("Implement API", text)
        self.assertEqual(parse_frontmatter(self.root / result["path"]).title, "Implement API")

    def test_task_is_discoverable_by_existing_mechanisms(self):
        result = self.task("# Wire discovery", priority="high")
        records = [t for t in load_tasks(self.root) if t.task_id == result["id"]]
        self.assertEqual(len(records), 1)
        self.assertEqual((records[0].status, records[0].priority), ("planned", "high"))
        self.assertIn("priority: high", self.read("wiki/tasks/tasks-index.md"))
        # scratchpad routing resolves the new task as the active one
        (self.root / "wiki/tasks/scratchpad.md").write_text(
            f"# Active Task Scratchpad\n\n## Task\n\n- **File:** `{result['path']}`\n\n## Current State\n\nNone.\n",
            encoding="utf-8",
        )
        routes = context_routes(self.root)
        self.assertEqual((routes["mode"], routes["active_task"]), ("resume", result["path"]))
        run("index", "tasks", "--root", str(self.root))
        self.assertIn("**Task:** [[tasks/" + result["path"].split("/")[-1][:-3], self.read("wiki/tasks/tasks-index.md"))
        self.assertEqual(run("doctor", "--root", str(self.root))[0], 0)

    def test_priority_validation(self):
        for good in ("critical", "HIGH", "normal", "low"):
            self.task(f"# Prio {good}", priority=good)
        before = snapshot(self.root)
        with self.assertRaises(ValueError):
            self.task("# Bad", priority="urgent")
        self.assertEqual(snapshot(self.root), before)
        with self.assertRaises(ValueError):
            create(self.root, CreateOptions(kind="note", text="# x", priority="high"), now=NOW)

    def test_bug_template_places_body_and_keeps_task_metadata(self):
        result = self.task("# Fix parser\nCrashes on empty input.", template="bug", priority="high")
        text = self.read(result["path"])
        self.assertIn("## Summary\n\nCrashes on empty input.", text)
        self.assertIn("## Steps to Reproduce", text)
        self.assertEqual(text.count("# Fix parser"), 1)
        self.assertIn("priority: high", text)
        record = parse_frontmatter(self.root / result["path"])
        self.assertEqual((record.task_id, record.status), (result["id"], "planned"))

    def test_task_file_spec_keeps_user_structure(self):
        spec = self.root / "task-spec.md"
        spec.write_text("# Ship the thing\n\n# Goal\nShip it.\n\n# Acceptance Criteria\n- works\n", encoding="utf-8")
        result = create(self.root, CreateOptions(kind="task", file=str(spec)), now=NOW)
        text = self.read(result["path"])
        self.assertEqual(text.count("# Goal"), 1)
        self.assertEqual(text.count("# Acceptance Criteria"), 1)
        self.assertEqual(result["title"], "Ship the thing")

    def test_stdin_and_title_override(self):
        stream = io.TextIOWrapper(io.BytesIO("- item one\n- item two\n".encode()), encoding="utf-8")
        result = create(self.root, CreateOptions(kind="task", use_stdin=True, title="From pipe"), now=NOW, stdin=stream)
        self.assertEqual(result["title"], "From pipe")
        self.assertIn("- item one", self.read(result["path"]))

    def test_no_index_defers_listing_until_refresh(self):
        result = self.task("# Quiet task", index=False)
        self.assertNotIn("quiet-task", self.read("wiki/tasks/tasks-index.md"))
        run("index", "tasks", "--root", str(self.root))
        self.assertIn("quiet-task", self.read("wiki/tasks/tasks-index.md"))
        self.assertFalse(result["indexed"])

    def test_private_task_never_appears_in_tracked_index(self):
        self.task("# Visible one")
        result = self.task("# Hidden one", index=False)
        mark_private(self.root, result["path"])
        run("index", "tasks", "--root", str(self.root))
        index = self.read("wiki/tasks/tasks-index.md")
        self.assertIn("visible-one", index)
        self.assertNotIn("hidden", index.lower())
        self.assertIn("private: true", self.read(result["path"]))
        self.assertEqual(run("doctor", "--root", str(self.root))[0], 0)

    def test_collision_and_custom_filename(self):
        first = self.task("# One", filename="shared-name.md")
        with self.assertRaises(FileExistsError):
            self.task("# Two", filename="shared-name.md")
        self.assertIn('title: "One"', self.read(first["path"]))
        self.assertEqual(first["path"], "wiki/tasks/shared-name.md")
        self.assertEqual(first["id"], "TASK-001")

    def test_cli_task_and_alias_and_json(self):
        code, out, _ = self.make("task", "-n", "# Via CLI", "--priority", "low", "--tag", "x", "--json")
        data = json.loads(out)
        self.assertEqual((code, data["id"], data["kind"]), (0, "TASK-001", "task"))
        code, out, _ = self.make("tasks", "-n", "# Via plural", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("Would create wiki/tasks/TASK-002-via-plural.md", out)
        self.assertFalse((self.root / "wiki/tasks/TASK-002-via-plural.md").exists())

    def test_existing_task_commands_are_unchanged(self):
        self.assertEqual(self.make("tasks", "new", "Legacy way")[0], 0)
        self.assertTrue((self.root / "wiki/tasks/TASK-001-legacy-way.md").exists())
        code, out, _ = self.make("tasks")
        self.assertEqual(code, 0)
        self.assertFalse(out.startswith("usage: lliki tasks"))
        self.assertIn("TASK-001  planned  normal  Legacy way\n1 task(s)\n", out)
        self.assertEqual(self.make("task", "--json")[0], 0)

    def test_existing_llikis_ids_are_preserved_and_numbering_continues_after_them(self):
        (self.root / "wiki/tasks/LLIKI-054-existing.md").write_text(
            '---\nid: LLIKI-054\ntitle: Existing\nstatus: completed\n---\n# Existing\n', encoding="utf-8")
        before = self.read("wiki/tasks/LLIKI-054-existing.md")
        result = self.task("# After legacy")
        self.assertEqual(result["id"], "TASK-055")
        self.assertEqual(self.read("wiki/tasks/LLIKI-054-existing.md"), before)


class ExploratoryCreationTests(IsolatedHome):
    def test_exploratory_inline_and_index(self):
        code, out, _ = self.make("exploratory", "-n", "# Investigate semantic search\nWhat can we do offline?")
        self.assertEqual(code, 0)
        path = "wiki/exploratory/investigate-semantic-search.md"
        text = self.read(path)
        self.assertIn("type: exploratory", text)
        self.assertIn("status: active", text)
        self.assertIn("What can we do offline?", text)
        self.assertEqual(text.count("# Question"), 0)
        self.assertIn("investigate-semantic-search", self.read("wiki/exploratory/exploratory-index.md"))
        self.assertEqual(self.make("doctor")[0], 0)

    def test_explore_alias_file_input_and_collision(self):
        src = self.root / "idea.md"
        src.write_text("# Offline embeddings\n\nNotes.\n", encoding="utf-8")
        self.assertEqual(self.make("explore", "-n", "--file", str(src))[0], 0)
        code, _, err = self.make("explore", "-n", "--file", str(src))
        self.assertEqual(code, 2)
        self.assertIn("Refusing to overwrite", err)

    def test_legacy_explore_new_still_works_and_bare_command_lists(self):
        self.assertEqual(self.make("explore", "new", "Legacy exploration")[0], 0)
        self.assertTrue((self.root / "wiki/exploratory/legacy-exploration.md").exists())
        code, out, _ = self.make("explore")
        self.assertEqual(code, 0)
        self.assertFalse(out.startswith("usage: lliki explore"))
        self.assertNotIn("--new", out)
        self.assertIn("legacy-exploration.md", out)
        self.assertIn("exploratory document(s) in wiki/exploratory/", out)

    def test_notes_bare_command_lists_notes_without_help(self):
        code, out, _ = self.make("note")
        self.assertEqual(code, 0)
        self.assertIn("note(s) in wiki/notes/", out)
        self.assertNotIn("--new", out)

    def test_stdin_via_cli(self):
        stream = io.TextIOWrapper(io.BytesIO("# Piped exploration\n".encode()), encoding="utf-8")
        with mock.patch("sys.stdin", stream):
            code, _, _ = self.make("exploratory", "-n", "--stdin")
        self.assertEqual(code, 0)
        self.assertTrue((self.root / "wiki/exploratory/piped-exploration.md").exists())

    def test_config_filename_pattern_for_exploratory(self):
        run("config", "set", "documents.exploratory.filename_pattern", "{date}-{slug}.md")
        result = create(self.root, CreateOptions(kind="exploratory", text="# Dated"), now=NOW)
        self.assertEqual(result["path"], "wiki/exploratory/2026-12-19-dated.md")


class StartRecoveryTests(IsolatedHome):
    use_git = True

    def test_issue_link_failure_explains_manual_recovery(self):
        self.assertEqual(self.make("issues", "new", "--title", "Example", "--reproduce", "Try it")[0], 0)
        with mock.patch("lliki.core.issues.assign", side_effect=OSError("write failed")):
            code, _, err = self.make("task", "new", "--from-issue", "KI-001", "--start")
        self.assertEqual(code, 2)
        self.assertNotIn("start failed", err)
        self.assertIn("KI-001", err)
        self.assertIn("wiki/tasks/known-issues.md", err)
        self.assertIn("- **Task:** [[tasks/TASK-001-example]]", err)
        self.assertIn("lliki task start TASK-001", err)

    def test_damaged_index_preserves_number(self):
        index = self.root / "wiki/tasks/tasks-index.md"
        original = index.read_text(encoding="utf-8")
        index.write_text(original.replace("lliki:generated:end", "missing"), encoding="utf-8")
        for flags in ([], ["--no-index"]):
            self.assertEqual(self.make("task", "new", "Example", "--start", *flags)[0], 2)
            self.assertEqual(load_tasks(self.root), [])
        index.write_text(original, encoding="utf-8")
        self.assertIn("TASK-001", self.make("task", "new", "Example", "--start")[1])

    def test_late_refresh_failure_reports_task(self):
        def refresh(root, folder, *, dry_run=False):
            if not dry_run:
                raise OSError("index write failed")

        self.assertEqual(self.make("issues", "new", "--title", "Example", "--reproduce", "Try it")[0], 0)
        with mock.patch("lliki.core.creation.refresh_folder", refresh):
            code, _, err = self.make("task", "new", "--from-issue", "KI-001", "--start")
        self.assertIn("[[tasks/TASK-001-example]]", self.read("wiki/tasks/known-issues.md"))
        self.assertEqual(code, 2)
        self.assertIn("wiki/tasks/TASK-001-example.md", err)
        self.assertIn("lliki task start TASK-001", err)

    def test_late_start_failure_keeps_issue_link(self):
        self.assertEqual(self.make("issues", "new", "--title", "Example", "--reproduce", "Try it")[0], 0)
        with mock.patch("lliki.core.lifecycle.safe_update", side_effect=OSError("write failed")):
            code, _, err = self.make("task", "new", "--from-issue", "KI-001", "--start")
        self.assertEqual(code, 2)
        self.assertIn("lliki task start TASK-001", err)
        self.assertIn("[[tasks/TASK-001-example]]", self.read("wiki/tasks/known-issues.md"))

    def test_active_task_refusal_only_names_existing_task(self):
        self.assertEqual(self.make("task", "new", "First", "--start")[0], 0)
        code, _, err = self.make("task", "new", "Second", "--start")
        self.assertEqual(code, 2)
        self.assertIn("lliki task standby", err)
        self.assertNotIn("--standby-current", err)
        self.assertNotIn("TASK-002", err)

    def test_bad_status_directs_user_to_template(self):
        path = self.root / "wiki/templates/tasks/bad.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        for status in ("completed", "unknown"):
            path.write_text('---\nid: "{id}"\ntitle: "{title}"\nstatus: ' + status + '\n---\n# Goal\n', encoding="utf-8")
            code, _, err = self.make("task", "new", "Example", "--template", "bad", "--start")
            self.assertEqual(code, 2)
            self.assertIn("template", err)
            self.assertIn("status", err)
            self.assertNotIn("TASK-001", err)


if __name__ == "__main__":
    unittest.main()
