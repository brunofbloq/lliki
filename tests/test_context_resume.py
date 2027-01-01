"""P1 item 9: additive resume and session metadata in `context --format json`."""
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

BASE_KEYS = {"schema_version", "task", "options", "budget", "items", "references", "omitted", "warnings"}


def scratchpad_text(task_rel, *, summary="None.", next_action="None."):
    return (
        "# Active Task Scratchpad\n\n"
        "> Local, ignored checkpoint for one active task. Keep only state, next action, blocker.\n\n"
        "## Task\n\n"
        f"- **File:** `{task_rel}`\n\n"
        f"## Current State\n\n{summary}\n\n"
        f"## Next Action\n\n{next_action}\n\n"
        "## Blocker\n\n- None.\n"
    )


class ResumeBase(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        self.assertEqual(self.make("task", "-n", "Resume probe")[0], 0)
        self.task_id = self.tasks()[0][0]
        self.task_rel = self.tasks()[0][1]

    def tasks(self):
        code, out, err = self.make("task", "list", "--json")
        self.assertEqual(code, 0, err)
        return [(t["id"], t["path"]) for t in json.loads(out)["tasks"]]

    def export(self, *extra, fmt="json"):
        code, out, err = self.make(
            "context", "--task", self.task_id, "--format", fmt, "--max-tokens", "0", *extra
        )
        self.assertEqual(code, 0, err)
        return json.loads(out) if fmt == "json" else out

    def write_scratchpad(self, task_rel, *, summary="None.", next_action="None."):
        (self.root / "wiki" / "tasks" / "scratchpad.md").write_text(
            scratchpad_text(task_rel, summary=summary, next_action=next_action), encoding="utf-8"
        )


class ScratchpadResumeTests(ResumeBase):
    def test_active_scratchpad_summary_and_next_action_with_include_private(self):
        self.assertEqual(self.make("task", "start", self.task_id)[0], 0)
        self.write_scratchpad(self.task_rel, summary="CHECKPOINT_STATE: halfway.", next_action="Run the parser tests.")
        data = self.export("--include-private")
        self.assertEqual(data["resume"], {
            "source": "scratchpad",
            "path": "wiki/tasks/scratchpad.md",
            "active_task": self.task_rel,
            "summary": "CHECKPOINT_STATE: halfway.",
            "next_action": "Run the parser tests.",
        })
        self.assertEqual(list(data["resume"]), ["source", "path", "active_task", "summary", "next_action"])
        # Deterministic output and key order.
        self.assertEqual(self.export("--include-private"), data)

    def test_large_resume_is_fenced_and_disclosed_outside_budget(self):
        self.assertEqual(self.make("task", "start", self.task_id)[0], 0)
        self.write_scratchpad(self.task_rel, summary="x" * 40000 + "\n~~~~\ncode\n~~~~")
        args = ("context", "--task", self.task_id, "--include-private", "--max-tokens", "2000")
        data = json.loads(self.make(*args, "--json")[1])
        size = data["budget"]["resume_tokens_outside_budget"]
        self.assertGreater(size, 10000)
        markdown = self.make(*args)[1]
        self.assertIn(f"{size} estimated tokens outside the item budget", markdown)
        self.assertIn("~~~~~markdown", markdown)
        self.assertIn("\n~~~~\ncode\n~~~~\n", markdown)
        self.assertLess(markdown.index("~~~~~markdown"), markdown.index("## [task]"))

    def test_placeholder_sections_are_absent(self):
        self.assertEqual(self.make("task", "start", self.task_id)[0], 0)
        self.write_scratchpad(self.task_rel, summary="None.", next_action="None.")
        data = self.export("--include-private")
        self.assertEqual(list(data["resume"]), ["source", "path", "active_task"])
        self.write_scratchpad(self.task_rel, summary="ONLY_STATE", next_action="- None.")
        data = self.export("--include-private")
        self.assertEqual(data["resume"]["summary"], "ONLY_STATE")
        self.assertNotIn("next_action", data["resume"])
        self.write_scratchpad(self.task_rel, summary="None.", next_action="ONLY_ACTION")
        data = self.export("--include-private")
        self.assertNotIn("summary", data["resume"])
        self.assertEqual(data["resume"]["next_action"], "ONLY_ACTION")

    def test_missing_next_action_heading_is_absent(self):
        self.assertEqual(self.make("task", "start", self.task_id)[0], 0)
        (self.root / "wiki" / "tasks" / "scratchpad.md").write_text(
            "# Active Task Scratchpad\n\n## Task\n\n- **File:** `%s`\n\n## Current State\n\nNO_ACTION_HEADING_STATE\n"
            % self.task_rel, encoding="utf-8"
        )
        data = self.export("--include-private")
        self.assertEqual(data["resume"]["summary"], "NO_ACTION_HEADING_STATE")
        self.assertNotIn("next_action", data["resume"])

    def test_inactive_scratchpad_has_no_resume_key(self):
        (self.root / "wiki" / "tasks" / "scratchpad.md").write_text(
            "# Active Task Scratchpad\n\n## Task\n\nNo active task.\n\n"
            "## Current State\n\nNone.\n\n## Next Action\n\nNone.\n\n## Blocker\n\n- None.\n",
            encoding="utf-8",
        )
        for extra in ((), ("--include-private",)):
            data = self.export(*extra)
            self.assertNotIn("resume", data)
            self.assertEqual(set(data), BASE_KEYS)

    def test_other_tasks_scratchpad_is_not_exposed(self):
        self.assertEqual(self.make("task", "-n", "Second task")[0], 0)
        other = [t for t in self.tasks() if t[0] != self.task_id][0]
        self.assertEqual(self.make("task", "start", self.task_id)[0], 0)
        self.write_scratchpad(self.task_rel, summary="SECRET_OTHER_TASK_STATE", next_action="SECRET_ACTION")
        # Select the other task explicitly: the active scratchpad belongs to TASK-001.
        code, out, err = self.make(
            "context", "--task", other[0], "--format", "json", "--max-tokens", "0", "--include-private"
        )
        self.assertEqual(code, 0, err)
        self.assertNotIn("SECRET_OTHER_TASK_STATE", out)
        self.assertNotIn("SECRET_ACTION", out)
        self.assertNotIn("resume", json.loads(out))

    def test_privacy_gating_default_export_unchanged(self):
        self.assertEqual(self.make("task", "start", self.task_id)[0], 0)
        self.write_scratchpad(self.task_rel, summary="PRIVATE_LOCAL_STATE", next_action="PRIVATE_LOCAL_ACTION")
        baseline = self.export()
        self.assertEqual(set(baseline), BASE_KEYS)
        text = json.dumps(baseline)
        self.assertNotIn("PRIVATE_LOCAL_STATE", text)
        self.assertNotIn("PRIVATE_LOCAL_ACTION", text)
        self.assertNotIn("resume", baseline)
        # The default output does not change when the scratchpad gains content.
        self.write_scratchpad(self.task_rel, summary="OTHER_LOCAL_STATE", next_action="OTHER_LOCAL_ACTION")
        self.assertEqual(json.dumps(self.export()), text)
        markdown = self.export(fmt="markdown")
        self.assertNotIn("OTHER_LOCAL_STATE", markdown)
        self.assertNotIn("OTHER_LOCAL_ACTION", markdown)
        gated_markdown = self.export("--include-private", fmt="markdown")
        self.assertIn("OTHER_LOCAL_STATE", gated_markdown)
        self.assertIn("OTHER_LOCAL_ACTION", gated_markdown)

    def test_private_task_still_requires_include_private(self):
        path = self.root / self.task_rel
        text = path.read_text(encoding="utf-8").replace("type: task", "type: task\nprivate: true")
        path.write_text(text, encoding="utf-8")
        self.assertEqual(self.make("task", "start", self.task_id)[0], 0)
        self.write_scratchpad(self.task_rel, summary="PRIVATE_TASK_STATE", next_action="PRIVATE_TASK_ACTION")
        code, out, err = self.make("context", "--task", self.task_id, "--format", "json")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("private task", err)
        self.assertNotIn("PRIVATE_TASK_STATE", err)
        data = self.export("--include-private")
        self.assertEqual(data["resume"]["summary"], "PRIVATE_TASK_STATE")
        self.assertEqual(data["resume"]["next_action"], "PRIVATE_TASK_ACTION")


class HandoverResumeTests(ResumeBase):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.make("task", "start", self.task_id)[0], 0)
        self.write_scratchpad(
            self.task_rel, summary="HANDOVER_STATE: stopped mid-refactor.", next_action="Finish the refactor."
        )
        code, out, err = self.make("task", "standby", self.task_id, "--reason", "pause", "--json")
        self.assertEqual(code, 0, err)

    def test_saved_handover_summary_when_task_is_not_active(self):
        data = self.export("--include-private")
        markdown = self.export("--include-private", fmt="markdown")
        self.assertIn("Finish the refactor.", markdown)
        self.assertIn("HANDOVER_STATE", markdown)
        self.assertEqual(data["resume"], {
            "source": "handover",
            "saved_status": "standby",
            "reason": "pause",
            "summary": "HANDOVER_STATE: stopped mid-refactor.",
            "next_action": "Finish the refactor.",
        })
        self.assertEqual(list(data["resume"]), ["source", "saved_status", "reason", "summary", "next_action"])
        self.assertEqual(self.export("--include-private"), data)

    def test_handover_is_gated_by_include_private(self):
        data = self.export()
        self.assertNotIn("resume", data)
        text = json.dumps(data)
        self.assertNotIn("HANDOVER_STATE", text)
        self.assertNotIn("Finish the refactor.", text)
        code, out, _ = self.make("context", "--task", self.task_id, "--format", "markdown", "--max-tokens", "0")
        self.assertEqual(code, 0)
        self.assertNotIn("HANDOVER_STATE", out)

    def test_resume_restores_scratchpad_as_source(self):
        self.assertEqual(self.make("task", "resume", self.task_id)[0], 0)
        data = self.export("--include-private")
        self.assertEqual(data["resume"]["source"], "scratchpad")
        self.assertEqual(data["resume"]["summary"], "HANDOVER_STATE: stopped mid-refactor.")
        self.assertEqual(data["resume"]["next_action"], "Finish the refactor.")

    def test_handover_of_suspended_task_while_another_task_is_active(self):
        self.assertEqual(self.make("task", "resume", self.task_id)[0], 0)
        self.assertEqual(self.make("task", "standby", self.task_id)[0], 0)
        self.assertEqual(self.make("task", "-n", "Active other")[0], 0)
        other = [t for t in self.tasks() if t[0] != self.task_id][0]
        self.assertEqual(self.make("task", "start", other[0])[0], 0)
        self.write_scratchpad(other[1], summary="OTHER_ACTIVE_STATE", next_action="OTHER_ACTIVE_ACTION")
        data = self.export("--include-private")
        self.assertEqual(data["resume"]["source"], "handover")
        self.assertEqual(data["resume"]["summary"], "HANDOVER_STATE: stopped mid-refactor.")
        self.assertNotIn("OTHER_ACTIVE_STATE", json.dumps(data))

    def test_unreadable_handover_is_ignored(self):
        handover = self.root / ".git" / "lliki" / "handover"
        for path in handover.glob("*.json"):
            path.write_text("{not json", encoding="utf-8")
        data = self.export("--include-private")
        self.assertNotIn("resume", data)
        self.assertEqual(set(data), BASE_KEYS)


class SessionMetadataTests(ResumeBase):
    def setUp(self):
        super().setUp()
        self.source = self.root.parent.resolve() / "raw-session.jsonl"
        self.source.write_text("alpha line\nbeta PROMPT_2\ngamma line\ndelta\n", encoding="utf-8")
        self.args = ("context", "--task", self.task_id, "--session", str(self.source),
                     "--format", "json", "--max-tokens", "0")

    def export_session(self, *extra):
        code, out, err = self.make(*self.args, *extra)
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertNotIn(str(self.source.parent), out)
        return data

    def test_whole_file_session_metadata(self):
        data = self.export_session()
        self.assertEqual(data["session"], {
            "basename": "raw-session.jsonl",
            "start_line": 1,
            "pointer": None,
            "whole_file": True,
        })
        self.assertEqual(list(data["session"]), ["basename", "start_line", "pointer", "whole_file"])
        self.assertEqual(self.export_session(), data)

    def test_pointer_session_metadata(self):
        data = self.export_session("-b", "PROMPT_2")
        self.assertEqual(data["session"], {
            "basename": "raw-session.jsonl",
            "start_line": 2,
            "pointer": "PROMPT_2",
            "whole_file": False,
        })
        self.assertEqual(self.export_session("-b", "PROMPT_2"), data)

    def test_line_number_fallback_and_line_one_whole_file(self):
        data = self.export_session("-b", "3")
        self.assertEqual(data["session"]["start_line"], 3)
        self.assertEqual(data["session"]["pointer"], "3")
        self.assertFalse(data["session"]["whole_file"])
        data = self.export_session("-b", "1")
        self.assertEqual(data["session"]["start_line"], 1)
        self.assertEqual(data["session"]["pointer"], "1")
        self.assertTrue(data["session"]["whole_file"])

    def test_no_session_has_no_session_metadata_key(self):
        data = self.export()
        self.assertNotIn("session", data)
        self.assertEqual(set(data), BASE_KEYS)

    def test_existing_fields_and_markdown_unchanged_by_metadata(self):
        data = self.export_session()
        self.assertEqual(set(data), BASE_KEYS | {"session"})
        items = [i for i in data["items"] if i["kind"] == "session"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["path"], "raw-session.jsonl")
        self.assertEqual(items[0]["start_line"], 1)
        code, out, err = self.make(
            "context", "--task", self.task_id, "--session", str(self.source), "--max-tokens", "0"
        )
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("# Lliki context export\n"))
        self.assertNotIn('"session":', out)


if __name__ == "__main__":
    unittest.main()
