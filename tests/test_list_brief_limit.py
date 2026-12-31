"""P1 item 7: additive --limit and --brief options on the list commands."""
from __future__ import annotations

import json
import runpy
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

try:
    from wp03_support import IsolatedHome
except ImportError:
    from tests.wp03_support import IsolatedHome


class ListOptionsTests(IsolatedHome):
    def setUp(self):
        super().setUp()
        # Tasks: load_tasks orders by priority, then id.
        self.write_task("TASK-001-first-task.md", "TASK-001", "First task", status="planned", priority="normal")
        self.write_task("TASK-002-second-task.md", "TASK-002", "Second task", status="planned", priority="normal")
        self.write_task("TASK-003-third-task.md", "TASK-003", "Third task", status="completed", priority="high")

        notes = self.root / "wiki" / "notes"
        notes.joinpath("u-note.md").write_text("# Undated note\n", encoding="utf-8")
        notes.joinpath("b-first.md").write_text(
            '---\ncreated: "2026-12-18"\ntags: [hw]\n---\n# Alpha note\n', encoding="utf-8"
        )
        notes.joinpath("a-second.md").write_text(
            '---\ncreated: "2026-12-20"\ntags: [hw, ux]\n---\n# Beta note\n', encoding="utf-8"
        )

        exploratory = self.root / "wiki" / "exploratory"
        exploratory.joinpath("u-idea.md").write_text("# Undated idea\n", encoding="utf-8")
        exploratory.joinpath("b-idea.md").write_text(
            '---\ncreated: "2026-12-19"\ntags: [hw]\n---\n# Idea one\n', encoding="utf-8"
        )
        exploratory.joinpath("a-idea.md").write_text(
            '---\ncreated: "2026-12-21"\ntags: [hw]\n---\n# Idea two\n', encoding="utf-8"
        )

        for title, status in (("First decision", "Accepted"), ("Second decision", "Superseded"),
                              ("Third decision", "Accepted")):
            code, _, err = self.make("decisions", "new", "--title", title, "--status", status)
            self.assertEqual(code, 0, err)
        for title in ("First lesson", "Second lesson", "Third lesson"):
            code, _, err = self.make("lessons", "new", "--title", title)
            self.assertEqual(code, 0, err)

    def write_task(self, filename, task_id, title, *, status, priority):
        (self.root / "wiki" / "tasks" / filename).write_text(
            f'---\nid: {task_id}\ntitle: "{title}"\nstatus: {status}\npriority: {priority}\n---\n# {title}\n',
            encoding="utf-8",
        )

    def data(self, *argv):
        code, out, err = self.make(*argv, "--json")
        self.assertEqual(code, 0, err)
        return json.loads(out)

    # ------------------------------------------------------------ validation
    def test_limit_rejects_negative_and_non_integer_values(self):
        commands = (
            ("tasks", "list"), ("notes", "list"), ("explore", "list"),
            ("decisions", "list"), ("lessons", "list"),
            ("tasks",), ("notes",), ("explore",), ("decisions",), ("lessons",),
        )
        for argv in commands:
            with self.subTest(argv=argv):
                code, out, err = self.make(*argv, "--limit", "-1")
                self.assertEqual((code, out), (2, ""))
                self.assertIn("--limit must be 0 (all) or positive", err)
                code, out, err = self.make(*argv, "--limit", "-1", "--json")
                self.assertEqual((code, out), (2, ""))
                payload = json.loads(err)
                self.assertEqual(payload["code"], "invalid-input")
                self.assertIn("--limit must be 0 (all) or positive", payload["message"])
                code, out, err = self.make(*argv, "--limit", "abc", "--json")
                self.assertEqual((code, out), (2, ""))
                self.assertEqual(json.loads(err)["code"], "usage")

    # ------------------------------------------------------ order and filters
    def test_limit_keeps_order_and_applies_after_filters(self):
        data = self.data("tasks", "list", "--limit", "2")
        self.assertEqual([t["id"] for t in data["tasks"]], ["TASK-003", "TASK-001"])
        self.assertEqual((data["count"], data["returned"], data["truncated"]), (3, 2, True))

        data = self.data("tasks", "list", "--status", "planned", "--limit", "1")
        self.assertEqual([t["id"] for t in data["tasks"]], ["TASK-001"])
        self.assertEqual((data["count"], data["returned"], data["truncated"]), (2, 1, True))

        data = self.data("notes", "list", "--limit", "2")
        self.assertEqual([n["filename"] for n in data["notes"]], ["u-note.md", "b-first.md"])
        self.assertEqual((data["count"], data["returned"], data["truncated"]), (3, 2, True))

        data = self.data("notes", "list", "--tag", "hw", "--limit", "1")
        self.assertEqual([n["filename"] for n in data["notes"]], ["b-first.md"])
        self.assertEqual((data["count"], data["returned"], data["truncated"]), (2, 1, True))

        data = self.data("explore", "list", "--limit", "1")
        self.assertEqual([d["filename"] for d in data["exploratory"]], ["u-idea.md"])
        data = self.data("explore", "list", "--tag", "hw", "--limit", "1")
        self.assertEqual([d["filename"] for d in data["exploratory"]], ["b-idea.md"])
        self.assertEqual((data["count"], data["returned"], data["truncated"]), (2, 1, True))

        data = self.data("decisions", "list", "--limit", "2")
        self.assertEqual([e["id"] for e in data["entries"]], ["DEC-001", "DEC-002"])
        self.assertEqual((data["count"], data["returned"], data["truncated"]), (3, 2, True))
        data = self.data("decisions", "list", "--status", "accepted", "--limit", "1")
        self.assertEqual([e["id"] for e in data["entries"]], ["DEC-001"])
        self.assertEqual((data["count"], data["returned"], data["truncated"]), (2, 1, True))

        data = self.data("lessons", "list", "--limit", "1")
        self.assertEqual([e["id"] for e in data["entries"]], ["LL-001"])
        self.assertEqual((data["count"], data["returned"], data["truncated"]), (3, 1, True))

    def test_limit_zero_shows_all_and_text_footer_reports_truncation(self):
        default = self.data("tasks", "list")
        zero = self.data("tasks", "list", "--limit", "0")
        self.assertEqual(zero["tasks"], default["tasks"])
        self.assertEqual((zero["count"], zero["returned"], zero["truncated"]), (3, 3, False))

        code, out, err = self.make("tasks", "list", "--limit", "1")
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.rstrip().endswith("3 task(s) (showing 1; use --limit 0 for all)"))
        code, out, err = self.make("notes", "list", "--limit", "1")
        self.assertTrue(out.rstrip().endswith("3 note(s) in wiki/notes/ (showing 1; use --limit 0 for all)"))
        code, out, err = self.make("decisions", "list", "--limit", "1")
        self.assertTrue(out.rstrip().endswith("3 decision(s) in wiki/decisions.md (showing 1; use --limit 0 for all)"))
        code, out, err = self.make("notes", "list")
        self.assertNotIn("(showing", out)

    # ------------------------------------------------------ JSON schema shape
    def test_default_json_schemas_and_item_shapes_are_unchanged(self):
        tasks = self.data("tasks", "list")
        self.assertEqual(set(tasks), {"schema_version", "filter", "count", "tasks"})
        self.assertEqual(
            set(tasks["tasks"][0]),
            {"id", "title", "status", "status_raw", "priority", "path", "private", "updated", "reason", "active"},
        )
        notes = self.data("notes", "list")
        self.assertEqual(set(notes), {"schema_version", "filter", "location", "count", "notes", "warnings"})
        self.assertEqual(
            set(notes["notes"][0]), {"path", "name", "filename", "title", "created", "updated", "tags", "private"}
        )
        exploratory = self.data("explore", "list")
        self.assertEqual(
            set(exploratory), {"schema_version", "filter", "location", "count", "exploratory", "warnings"}
        )
        self.assertEqual(
            set(exploratory["exploratory"][0]),
            {"path", "name", "filename", "title", "created", "updated", "tags", "private"},
        )
        decisions = self.data("decisions", "list")
        self.assertEqual(
            set(decisions),
            {"schema_version", "kind", "location", "filter", "count", "returned", "truncated", "entries", "warnings"},
        )
        self.assertEqual(set(decisions["entries"][0]), {"id", "number", "title", "date", "status", "line"})
        lessons = self.data("lessons", "list")
        self.assertEqual(set(lessons["entries"][0]), {"id", "number", "title", "date", "line"})

    def test_limit_adds_returned_and_truncated_only_for_tasks_notes_exploratory(self):
        data = self.data("tasks", "list", "--limit", "2")
        self.assertEqual(set(data), {"schema_version", "filter", "count", "returned", "truncated", "tasks"})
        self.assertEqual(set(data["tasks"][0]),
                         {"id", "title", "status", "status_raw", "priority", "path", "private", "updated", "reason",
                          "active"})
        notes = self.data("notes", "list", "--limit", "1")
        self.assertEqual(set(notes), {"schema_version", "filter", "location", "count", "returned", "truncated",
                                      "notes", "warnings"})
        exploratory = self.data("explore", "list", "--limit", "1")
        self.assertEqual(set(exploratory), {"schema_version", "filter", "location", "count", "returned", "truncated",
                                            "exploratory", "warnings"})

    # ------------------------------------------------------------- brief shape
    def test_brief_json_keeps_the_envelope_and_projects_stable_fields(self):
        tasks = self.data("tasks", "list", "--brief")
        self.assertEqual(set(tasks), {"schema_version", "filter", "count", "tasks"})
        self.assertEqual(set(tasks["tasks"][0]), {"id", "status", "title", "path"})
        self.assertEqual(tasks["tasks"][0], {
            "id": "TASK-003", "status": "completed", "title": "Third task",
            "path": "wiki/tasks/TASK-003-third-task.md",
        })

        notes = self.data("notes", "list", "--brief")
        self.assertEqual(set(notes), {"schema_version", "filter", "location", "count", "notes", "warnings"})
        self.assertEqual(set(notes["notes"][0]), {"path", "created", "title"})
        self.assertEqual(notes["notes"][0], {"path": "wiki/notes/u-note.md", "created": None, "title": "Undated note"})

        exploratory = self.data("explore", "list", "--brief")
        self.assertEqual(set(exploratory["exploratory"][0]), {"path", "created", "title"})

        decisions = self.data("decisions", "list", "--brief")
        self.assertEqual(set(decisions["entries"][0]), {"id", "date", "status", "title"})
        self.assertEqual(decisions["entries"][0]["id"], "DEC-001")
        self.assertEqual(decisions["entries"][0]["status"], "Accepted")

        lessons = self.data("lessons", "list", "--brief")
        self.assertEqual(set(lessons["entries"][0]), {"id", "date", "title"})

        combined = self.data("tasks", "list", "--brief", "--limit", "1")
        self.assertEqual(set(combined), {"schema_version", "filter", "count", "returned", "truncated", "tasks"})
        self.assertEqual(len(combined["tasks"]), 1)
        self.assertEqual(set(combined["tasks"][0]), {"id", "status", "title", "path"})

    def test_brief_text_is_compact_and_uses_the_same_fields(self):
        code, out, err = self.make("tasks", "list", "--brief")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines()[0], "TASK-003  completed  Third task  wiki/tasks/TASK-003-third-task.md")
        self.assertTrue(out.rstrip().endswith("3 task(s)"))

        code, out, err = self.make("notes", "list", "--brief")
        self.assertEqual(out.splitlines()[0], "wiki/notes/u-note.md  -  Undated note")
        self.assertEqual(out.splitlines()[1], "wiki/notes/b-first.md  2026-12-18  Alpha note")
        self.assertTrue(out.rstrip().endswith("3 note(s) in wiki/notes/"))

        code, out, err = self.make("explore", "list", "--brief")
        self.assertEqual(out.splitlines()[0], "wiki/exploratory/u-idea.md  -  Undated idea")

        decisions = self.data("decisions", "list")["entries"]
        code, out, err = self.make("decisions", "list", "--brief")
        self.assertEqual(out.splitlines()[0], f"DEC-001  {decisions[0]['date']}  Accepted  First decision")
        self.assertNotIn("Accepted               ", out)  # no column padding in brief output

        lessons = self.data("lessons", "list")["entries"]
        code, out, err = self.make("lessons", "list", "--brief")
        self.assertEqual(out.splitlines()[0], f"LL-001  {lessons[0]['date']}  First lesson")

        code, out, err = self.make("notes", "list", "--brief", "--limit", "1")
        self.assertTrue(out.rstrip().endswith("3 note(s) in wiki/notes/ (showing 1; use --limit 0 for all)"))

    def test_bare_category_commands_accept_limit_and_brief(self):
        pairs = (
            (("tasks",), ("tasks", "list")),
            (("notes",), ("notes", "list")),
            (("explore",), ("explore", "list")),
            (("decisions",), ("decisions", "list")),
            (("lessons",), ("lessons", "list")),
        )
        for bare, listing in pairs:
            with self.subTest(bare=bare):
                for extra in (("--limit", "1", "--brief"), ("--limit", "1", "--brief", "--json")):
                    self.assertEqual(self.make(*bare, *extra), self.make(*listing, *extra))
        # Parent options before the subcommand keep working as well.
        for bare, listing in pairs:
            with self.subTest(before_subcommand=bare):
                self.assertEqual(
                    self.make(bare[0], "--limit", "1", "--brief", "list"),
                    self.make(*listing, "--limit", "1", "--brief"),
                )


if __name__ == "__main__":
    unittest.main()
