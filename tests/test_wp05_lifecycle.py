"""LLIKI-073 / WP05 F12: human-supervised task lifecycle with recoverable handover."""
from __future__ import annotations

import hashlib
import json
import os
import runpy
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import lifecycle

try:
    from wp03_support import IsolatedHome
except ImportError:
    from tests.wp03_support import IsolatedHome

STATUS_CASES = {
    "planned": "planned", "todo": "planned", "backlog": "planned", "active": "active", "in-progress": "active",
    "in_progress": "active", "standby": "standby", "blocked": "blocked", "completed": "completed",
    "done": "completed", "cancelled": "cancelled", "canceled": "cancelled",
}


class LifecycleBase(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        for title in ("First thing", "Second thing"):
            code, _, err = self.make("tasks", "-n", f"# {title}\n\nBody.", "--title", title)
            self.assertEqual(code, 0, err)
        for ident in ("TASK-001", "TASK-002"):
            path = self.task_file(ident)
            text = path.read_text(encoding="utf-8").rstrip("\n")
            path.write_text(text + "\n\n# Implementation\n\n# Validation\n\n# Result\n", encoding="utf-8")
        self.t1 = self.task_file("TASK-001")
        self.t2 = self.task_file("TASK-002")

    def task_file(self, ident: str) -> Path:
        return next((self.root / "wiki" / "tasks").glob(f"{ident}-*.md"))

    def set_status(self, ident: str, status: str, **extra) -> None:
        path = self.task_file(ident)
        text = path.read_text(encoding="utf-8")
        import re
        text = re.sub(r"^status: .*$", f"status: {status}", text, count=1, flags=re.MULTILINE)
        path.write_text(text, encoding="utf-8")

    def status_of(self, ident: str) -> str:
        import re
        return re.search(r"^status: (.*)$", self.task_file(ident).read_text(encoding="utf-8"), re.MULTILINE).group(1)

    def scratch(self) -> str:
        return (self.root / "wiki" / "tasks" / "scratchpad.md").read_text(encoding="utf-8")

    def handover_dir(self) -> Path:
        return self.root / ".git" / "lliki" / "handover"

    def task(self, *argv):
        return self.make("task", *argv)

    def route(self):
        code, out, _ = self.make("context", "--json")
        return json.loads(out)

    @staticmethod
    def digest(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()


class CrashRecoveryFlowTests(LifecycleBase):
    def test_crash_standby_resume_complete_without_manual_markdown_edits(self):
        self.assertEqual(self.task("start", "TASK-001")[0], 0)
        self.assertEqual(self.route()["active_task"], self.t1.relative_to(self.root).as_posix())
        # the agent works, then crashes leaving real handover state behind
        pad = self.scratch().replace("## Current State\n\nStarted", "## Current State\n\nHANDOVER-MARKER step 3 of 5 done.\nStarted")
        pad = pad.replace("\r\n", "\n")
        (self.root / "wiki/tasks/scratchpad.md").write_text(pad, encoding="utf-8")
        code, out, err = self.task("standby", "--reason", "Agent stopped unexpectedly")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.route()["mode"], "new-work")  # active designation cleared
        self.assertIsNone(self.route()["active_task"])
        self.assertEqual(self.status_of("TASK-001"), "standby")
        self.assertIn("Agent stopped unexpectedly", self.t1.read_text(encoding="utf-8"))
        self.assertIn("lliki task resume TASK-001", self.scratch())  # recovery pointer stays
        self.assertTrue(list(self.handover_dir().glob("TASK-001*.json")))
        code, out, _ = self.task("list", "--status", "standby")
        self.assertIn("TASK-001", out)
        self.assertIn("Agent stopped unexpectedly", out)
        # recover
        code, out, err = self.task("resume", "TASK-001")
        self.assertEqual(code, 0, err)
        self.assertIn("HANDOVER-MARKER", self.scratch())
        self.assertEqual(self.route()["active_task"], self.t1.relative_to(self.root).as_posix())
        self.assertEqual(self.status_of("TASK-001"), "active")
        self.assertNotIn("status_reason", self.t1.read_text(encoding="utf-8"))
        # complete the active task without an id
        code, out, _ = self.task("complete")
        self.assertEqual(code, 0)
        self.assertEqual(self.status_of("TASK-001"), "completed")
        self.assertEqual(self.route()["mode"], "new-work")
        self.assertIn("No active task.", self.scratch())

    def test_completion_never_claims_validation(self):
        self.task("start", "TASK-001")
        code, out, _ = self.task("complete", "--json")
        data = json.loads(out)
        self.assertFalse(data["validation_checked"])
        self.assertTrue(any("does not verify" in w for w in data["warnings"]))
        self.assertTrue(any("no recorded validation" in w for w in data["warnings"]))
        text = self.t1.read_text(encoding="utf-8")
        self.assertIn("# Validation", text)
        self.assertNotIn("passed", text.lower().split("# validation", 1)[1])

    def test_body_and_unrelated_front_matter_preserved(self):
        text = self.t1.read_text(encoding="utf-8")
        text = text.replace("tags: []", "tags: []\n# keep me\nowner: Alice")
        text = text.replace("# Implementation\n", "# Implementation\n\nIMPLEMENTATION-NOTES\n").replace(
            "# Validation\n", "# Validation\n\nVALIDATION-NOTES\n")
        self.t1.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))  # CRLF checkout
        before = self.t1.read_bytes()
        for command in (("start", "TASK-001"), ("standby", "--reason", "r"), ("resume", "TASK-001"), ("complete",)):
            self.assertEqual(self.task(*command)[0], 0, command)
        with self.t1.open("r", encoding="utf-8", newline="") as handle:
            after = handle.read()
        self.assertIn("IMPLEMENTATION-NOTES", after)
        self.assertIn("VALIDATION-NOTES", after)
        self.assertIn("# keep me\r\nowner: Alice", after)
        self.assertNotIn("\n", after.replace("\r\n", ""))  # still CRLF throughout
        self.assertEqual(after.split("---", 2)[2], before.decode("utf-8").split("---", 2)[2])  # body byte-identical

    def test_reopen_restores_active_and_snapshot(self):
        self.task("start", "TASK-001")
        self.task("complete")
        code, out, _ = self.task("reopen", "TASK-001")
        self.assertEqual(code, 0)
        self.assertEqual(self.status_of("TASK-001"), "active")
        self.assertEqual(self.route()["active_task"], self.t1.relative_to(self.root).as_posix())
        self.assertNotIn("completed:", self.t1.read_text(encoding="utf-8"))
        self.task("cancel", "TASK-001")
        self.assertEqual(self.status_of("TASK-001"), "cancelled")
        self.assertEqual(self.task("reopen", "TASK-001")[0], 0)
        self.assertEqual(self.status_of("TASK-001"), "planned")


class TransitionMatrixTests(LifecycleBase):
    COMMANDS = ("start", "resume", "standby", "block", "complete", "cancel", "reopen")

    def test_matrix_allowed_refused_idempotent(self):
        for raw, canonical in sorted(STATUS_CASES.items()):
            for command in self.COMMANDS:
                with self.subTest(status=raw, command=command):
                    self.set_status("TASK-001", raw)
                    # no active task so activation never conflicts
                    (self.root / "wiki/tasks/scratchpad.md").write_text(lifecycle.INACTIVE_SCRATCHPAD, encoding="utf-8")
                    before = self.digest(self.t1)
                    code, out, err = self.task(command, "TASK-001", "--json")
                    table = lifecycle.TRANSITIONS[command]
                    target = table.get(canonical)
                    already = canonical == lifecycle.TARGET.get(command) or (command == "reopen" and canonical in lifecycle.REOPEN_NOOP)
                    if target is None and not already:
                        self.assertEqual(code, 1, (out, err))
                        self.assertEqual(self.digest(self.t1), before)  # refused: untouched
                        data = json.loads(out)
                        self.assertFalse(data["ok"])
                        self.assertEqual(data["error"], "transition-not-allowed")
                    else:
                        self.assertEqual(code, 0, (out, err))
                        data = json.loads(out)
                        self.assertTrue(data["ok"])
                        self.assertEqual(data["to"], canonical if already else target)
                        if already and command not in {"start", "resume"}:
                            self.assertFalse(data["changed"])
                            self.assertEqual(self.digest(self.t1), before)  # alias left as written

    def test_aliases_stay_readable_and_listed_canonically(self):
        self.set_status("TASK-001", "in-progress")
        self.set_status("TASK-002", "done")
        code, out, _ = self.task("list", "--json")
        data = {t["id"]: t for t in json.loads(out)["tasks"]}
        self.assertEqual(data["TASK-001"]["status"], "active")
        self.assertEqual(data["TASK-001"]["status_raw"], "in-progress")
        self.assertEqual(data["TASK-002"]["status"], "completed")
        self.assertEqual([t["id"] for t in json.loads(self.task("list", "--status", "done", "--json")[1])["tasks"]], ["TASK-002"])
        self.assertEqual(self.task("list", "--status", "nonsense")[0], 2)

    def test_unknown_status_is_refused_not_overwritten(self):
        self.set_status("TASK-001", "wip")
        before = self.digest(self.t1)
        self.assertEqual(self.task("start", "TASK-001")[0], 1)
        self.assertEqual(self.digest(self.t1), before)

    def test_idempotent_repeat_writes_nothing(self):
        self.assertEqual(self.task("start", "TASK-001")[0], 0)
        self.assertEqual(self.task("standby", "--reason", "pause")[0], 0)
        first = self.digest(self.t1)
        backups = sorted(p.name for p in (self.root / ".git" / "lliki" / "backups").glob("*")) if (self.root / ".git/lliki/backups").exists() else []
        pad = self.scratch()
        code, out, _ = self.task("standby", "TASK-001", "--reason", "pause", "--json")
        data = json.loads(out)
        self.assertEqual(code, 0)
        self.assertTrue(data["idempotent"])
        self.assertFalse(data["changed"])
        self.assertEqual(self.digest(self.t1), first)
        self.assertEqual(self.scratch(), pad)
        after = sorted(p.name for p in (self.root / ".git" / "lliki" / "backups").glob("*")) if (self.root / ".git/lliki/backups").exists() else []
        self.assertEqual(backups, after)
        # a new reason on an equivalent transition updates only the reason
        code, out, _ = self.task("standby", "TASK-001", "--reason", "different", "--json")
        self.assertTrue(json.loads(out)["changed"])
        self.assertIn("different", self.t1.read_text(encoding="utf-8"))

    def test_dry_run_changes_nothing(self):
        self.task("start", "TASK-001")
        before = {p: p.read_bytes() for p in (self.root / "wiki").rglob("*") if p.is_file()}
        code, out, _ = self.task("standby", "--dry-run", "--json")
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["dry_run"])
        self.assertEqual(before, {p: p.read_bytes() for p in (self.root / "wiki").rglob("*") if p.is_file()})
        self.assertFalse(list(self.handover_dir().glob("*"))) if self.handover_dir().exists() else None


class ScratchpadPolicyTests(LifecycleBase):
    def test_second_start_is_refused_and_handover_kept(self):
        self.task("start", "TASK-001")
        before_pad, before_task = self.scratch(), self.digest(self.t2)
        code, out, err = self.task("start", "TASK-002")
        self.assertEqual(code, 1)
        self.assertIn("TASK-001 is the active task", err)
        self.assertEqual(self.scratch(), before_pad)
        self.assertEqual(self.digest(self.t2), before_task)
        self.assertEqual(self.status_of("TASK-002"), "planned")

    def test_standby_current_preserves_first_handover(self):
        self.task("start", "TASK-001")
        pad = self.scratch().replace("## Current State\n\n", "## Current State\n\nFIRST-HANDOVER\n").replace("\r\n", "\n")
        (self.root / "wiki/tasks/scratchpad.md").write_text(pad, encoding="utf-8")
        code, out, _ = self.task("start", "TASK-002", "--standby-current", "--json")
        data = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(data["switched"], {"standby": "TASK-001"})
        self.assertEqual(self.status_of("TASK-001"), "standby")
        self.assertEqual(self.status_of("TASK-002"), "active")
        self.assertNotIn("FIRST-HANDOVER", self.scratch())  # one active task only
        self.assertEqual(self.task("resume", "TASK-001")[0], 1)  # TASK-002 owns the scratchpad
        self.assertEqual(self.task("resume", "TASK-001", "--standby-current")[0], 0)
        self.assertIn("FIRST-HANDOVER", self.scratch())

    def test_unsaved_scratchpad_content_is_never_lost(self):
        (self.root / "wiki/tasks/scratchpad.md").write_text(
            "# Active Task Scratchpad\n\n## Task\n\nNo active task.\n\n## Current State\n\nORPHAN-WORK in progress\n\n"
            "## Next Action\n\nFinish it\n\n## Blocker\n\n- None.\n", encoding="utf-8")
        code, out, _ = self.task("start", "TASK-001", "--json")
        data = json.loads(out)
        self.assertTrue(data["handover"]["orphan_saved"])
        self.assertNotIn("ORPHAN-WORK", self.scratch())
        saved = [p.read_text(encoding="utf-8") for p in self.handover_dir().glob("orphan-*.json")]
        self.assertTrue(any("ORPHAN-WORK" in text for text in saved))

    def test_omitted_id_needs_unambiguous_active_task(self):
        for command in ("standby", "complete"):
            code, _, err = self.task(command)
            self.assertEqual(code, 2)
            self.assertIn("No active task", err)
        for command in ("start", "resume", "block", "cancel", "reopen"):
            with self.assertRaises(SystemExit):
                self.task(command)

    def test_block_clears_active_designation_and_records_reason(self):
        self.task("start", "TASK-001")
        code, out, _ = self.task("block", "TASK-001", "--reason", "Waiting for hardware")
        self.assertEqual(code, 0)
        self.assertEqual(self.status_of("TASK-001"), "blocked")
        self.assertIn("Waiting for hardware", self.t1.read_text(encoding="utf-8"))
        self.assertEqual(self.route()["mode"], "new-work")
        self.assertEqual(self.task("resume", "TASK-001")[0], 0)
        self.assertNotIn("status_reason", self.t1.read_text(encoding="utf-8"))

    def test_changing_a_non_active_task_does_not_touch_the_scratchpad(self):
        self.task("start", "TASK-001")
        pad = self.scratch()
        self.assertEqual(self.task("block", "TASK-002", "--reason", "x")[0], 0)
        self.assertEqual(self.task("cancel", "TASK-002")[0], 0)
        self.assertEqual(self.scratch(), pad)

    def test_resume_without_snapshot_claims_with_note(self):
        self.set_status("TASK-001", "standby")
        code, out, _ = self.task("resume", "TASK-001")
        self.assertEqual(code, 0)
        self.assertIn("No saved recovery context", self.scratch())

    def test_corrupt_snapshot_is_reported_not_overwritten(self):
        self.task("start", "TASK-001")
        self.task("standby")
        snapshot = next(self.handover_dir().glob("TASK-001*.json"))
        snapshot.write_text("{not json", encoding="utf-8")
        code, _, err = self.task("resume", "TASK-001")
        self.assertEqual(code, 2)
        self.assertEqual(snapshot.read_text(encoding="utf-8"), "{not json")

    def test_context_sees_lifecycle_status(self):
        self.task("start", "TASK-001")
        code, out, _ = self.make("context", "--format", "json")  # active task from the scratchpad
        self.assertEqual(json.loads(out)["task"]["status"], "active")
        self.assertEqual(json.loads(out)["task"]["selected_by"], "scratchpad")


class IndexAndShowTests(LifecycleBase):
    def test_standby_group_listed_only_when_needed(self):
        index = self.root / "wiki/tasks/tasks-index.md"
        self.assertNotIn("## Standby", index.read_text(encoding="utf-8"))
        self.task("start", "TASK-001")
        self.task("standby")
        text = index.read_text(encoding="utf-8")
        self.assertIn("## Standby", text)
        self.assertIn("TASK-001", text.split("## Standby")[1].split("## Blocked")[0])
        self.task("resume", "TASK-001")
        self.assertNotIn("## Standby", index.read_text(encoding="utf-8"))
        self.assertIn("TASK-001", index.read_text(encoding="utf-8").split("## Current Task")[1])
        self.assertEqual(self.make("index", "--check")[0], 0)

    def test_show_reports_state(self):
        self.task("start", "TASK-001")
        code, out, _ = self.task("show", "TASK-001", "--json")
        data = json.loads(out)
        self.assertEqual((data["status"], data["active"], data["allowed"]),
                         ("active", True, ["block", "cancel", "complete", "standby"]))
        self.assertFalse(data["handover_available"])
        self.task("standby")
        data = json.loads(self.task("show", "TASK-001", "--json")[1])
        self.assertTrue(data["handover_available"])
        self.assertEqual(data["allowed"], ["block", "cancel", "complete", "resume"])
        self.assertIn("allowed commands", self.task("show", "TASK-001")[1])

    def test_task_reference_forms(self):
        for ref in ("task-001", "TASK-001", "wiki\\tasks\\" + self.t1.name, "wiki/tasks/" + self.t1.name, self.t1.stem):
            self.assertEqual(self.task("show", ref)[0], 0, ref)
        self.assertEqual(self.task("show", "TASK-404")[0], 2)

    def test_duplicate_id_is_ambiguous(self):
        (self.root / "wiki/tasks/TASK-001-copy.md").write_text(self.t1.read_text(encoding="utf-8"), encoding="utf-8")
        code, _, err = self.task("start", "TASK-001")
        self.assertEqual(code, 2)
        self.assertIn("ambiguous", err)

    def test_existing_tasks_commands_keep_working(self):
        self.assertEqual(self.make("tasks")[0], 0)
        self.assertEqual(self.make("task")[0], 0)
        self.assertEqual(self.make("tasks", "counter")[0], 0)
        self.assertEqual(self.make("tasks", "new", "Third")[0], 0)


class CompletionSummaryTests(LifecycleBase):
    def test_complete_with_result_and_validation_in_one_command(self):
        self.task("start", "TASK-001")
        code, out, err = self.task(
            "complete", "--result", "Fixed the parser.\n\n- Added tests",
            "--validation", "Ran `python -m unittest`: 12 tests passed.", "--json",
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertEqual(data["to"], "completed")
        self.assertFalse(data["validation_checked"])
        self.assertEqual(data["summary"], {
            "result": {"action": "updated", "section": "Result"},
            "validation": {"action": "updated", "section": "Validation"},
        })
        self.assertFalse(any("no recorded validation" in warning for warning in data["warnings"]))
        self.assertEqual(self.status_of("TASK-001"), "completed")
        self.assertEqual(self.route()["mode"], "new-work")
        text = self.t1.read_text(encoding="utf-8")
        self.assertIn("# Result\n\nFixed the parser.\n\n- Added tests", text)
        self.assertIn("# Validation\n\nRan `python -m unittest`: 12 tests passed.", text)
        self.assertEqual(text.count("# Result"), 1)
        self.assertEqual(text.count("# Validation"), 1)

    def test_summary_text_can_come_from_result_files(self):
        result_file = Path(self._tmp.name) / "result.md"
        result_file.write_text("File result summary\n\nDetails.\n", encoding="utf-8")
        validation_file = Path(self._tmp.name) / "validation.md"
        validation_file.write_text("File validation summary.\n", encoding="utf-8")
        self.task("start", "TASK-001")
        code, out, err = self.task(
            "complete", "--result-file", str(result_file), "--validation-file", str(validation_file), "--json",
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["summary"]["result"]["action"], "updated")
        self.assertEqual(data["summary"]["validation"]["action"], "updated")
        text = self.t1.read_text(encoding="utf-8")
        self.assertIn("# Result\n\nFile result summary\n\nDetails.", text)
        self.assertIn("# Validation\n\nFile validation summary.", text)

    def test_missing_invalid_empty_and_conflicting_summary_inputs(self):
        self.task("start", "TASK-001")
        before = self.digest(self.t1)
        missing = Path(self._tmp.name) / "missing.md"
        code, out, err = self.task("complete", "--result-file", str(missing), "--json")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        payload = json.loads(err)
        self.assertEqual(payload["code"], "not-found")
        self.assertIn("--result-file", payload["message"])
        self.assertEqual(self.digest(self.t1), before)
        self.assertEqual(self.status_of("TASK-001"), "active")
        self.assertEqual(self.route()["mode"], "resume")

        bad = Path(self._tmp.name) / "bad.md"
        bad.write_bytes(b"\xff\xfe\x00bad")
        code, out, err = self.task("complete", "--result-file", str(bad), "--json")
        self.assertEqual(code, 2)
        payload = json.loads(err)
        self.assertEqual(payload["code"], "invalid-input")
        self.assertIn("--result-file file is invalid", payload["message"])
        self.assertEqual(self.digest(self.t1), before)

        empty = Path(self._tmp.name) / "empty.md"
        empty.write_text("\n\n", encoding="utf-8")
        code, out, err = self.task("complete", "--validation-file", str(empty), "--json")
        self.assertEqual(code, 2)
        payload = json.loads(err)
        self.assertEqual(payload["code"], "invalid-input")
        self.assertIn("must not be empty", payload["message"])
        self.assertEqual(self.digest(self.t1), before)

        result_file = Path(self._tmp.name) / "result.md"
        result_file.write_text("x", encoding="utf-8")
        code, out, err = self.task(
            "complete", "--result", "inline", "--result-file", str(result_file), "--json",
        )
        self.assertEqual(code, 2)
        payload = json.loads(err)
        self.assertEqual(payload["code"], "usage")
        self.assertEqual(self.digest(self.t1), before)
        self.assertEqual(self.status_of("TASK-001"), "active")

    def test_existing_result_content_is_refused_and_identical_is_noop(self):
        self.task("start", "TASK-001")
        text = self.t1.read_text(encoding="utf-8").replace("# Result\n", "# Result\n\nExisting result text.\n")
        self.t1.write_text(text, encoding="utf-8")
        before, pad = self.digest(self.t1), self.scratch()
        code, out, err = self.task("complete", "--result", "Replacement.", "--json")
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertFalse(data["ok"])
        self.assertEqual(data["error"], "summary-conflict")
        self.assertEqual(data["summary"], {"result": {"action": "conflict", "section": "Result"}})
        self.assertIn("already has content", err)
        payload = json.loads(err)
        self.assertEqual(payload["code"], "summary-conflict")
        self.assertIn("omit the conflicting summary option", payload["hint"])
        self.assertEqual(self.digest(self.t1), before)
        self.assertEqual(self.status_of("TASK-001"), "active")
        self.assertEqual(self.scratch(), pad)
        self.assertEqual(self.route()["mode"], "resume")

        code, out, err = self.task("complete", "--result", "Existing result text.", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["summary"]["result"]["action"], "unchanged")
        self.assertEqual(self.status_of("TASK-001"), "completed")
        self.assertEqual(self.t1.read_text(encoding="utf-8").count("Existing result text."), 1)

    def test_missing_sections_are_appended_without_duplicates_and_idempotent(self):
        code, _, err = self.make("tasks", "-n", "# Third thing\n\nBody.", "--title", "Third thing")
        self.assertEqual(code, 0, err)
        t3 = self.task_file("TASK-003")
        self.assertEqual(self.task("start", "TASK-003")[0], 0)
        code, out, err = self.task(
            "complete", "--result", "Done.", "--validation", "Checks passed.", "--json",
        )
        self.assertEqual(code, 0, err)
        text = t3.read_text(encoding="utf-8")
        self.assertIn("## Result\n\nDone.", text)
        self.assertIn("## Validation\n\nChecks passed.", text)
        self.assertEqual(text.count("## Result"), 1)
        self.assertEqual(text.count("## Validation"), 1)
        first = self.digest(t3)
        code, out, err = self.task(
            "complete", "TASK-003", "--result", "Done.", "--validation", "Checks passed.", "--json",
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertTrue(data["idempotent"])
        self.assertFalse(data["changed"])
        self.assertEqual(data["summary"], {
            "result": {"action": "unchanged", "section": "Result"},
            "validation": {"action": "unchanged", "section": "Validation"},
        })
        self.assertEqual(self.digest(t3), first)

    def test_dry_run_previews_summary_without_writing(self):
        self.task("start", "TASK-001")
        witness = {p: p.read_bytes() for p in (self.root / "wiki").rglob("*") if p.is_file()}
        code, out, err = self.task(
            "complete", "--result", "Dry run result.", "--validation", "Dry run validation.", "--dry-run", "--json",
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertTrue(data["dry_run"])
        self.assertTrue(data["changed"])
        self.assertEqual(data["summary"], {
            "result": {"action": "updated", "section": "Result"},
            "validation": {"action": "updated", "section": "Validation"},
        })
        self.assertEqual(witness, {p: p.read_bytes() for p in (self.root / "wiki").rglob("*") if p.is_file()})
        self.assertEqual(self.status_of("TASK-001"), "active")
        code, out, err = self.task("complete", "--result", "Dry run result.", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertIn("would update Result section", out)

    def test_without_summary_flags_json_is_unchanged(self):
        self.task("start", "TASK-002")
        code, out, err = self.task("complete", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertNotIn("summary", data)
        self.assertTrue(any("no recorded validation" in warning for warning in data["warnings"]))

    def test_crlf_and_existing_body_preserved_with_summary(self):
        self.task("start", "TASK-001")
        text = self.t1.read_text(encoding="utf-8").replace(
            "# Validation\n", "# Validation\n\nEXISTING-VALIDATION\n"
        )
        self.t1.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
        code, out, err = self.task("complete", "--result", "CRLF result\nsecond line", "--json")
        self.assertEqual(code, 0, err)
        with self.t1.open("r", encoding="utf-8", newline="") as handle:
            after = handle.read()
        self.assertIn("EXISTING-VALIDATION", after)
        self.assertIn("CRLF result\r\nsecond line", after)
        self.assertNotIn("\n", after.replace("\r\n", ""))

    def test_validation_conflict_and_duplicate_headings_refused(self):
        self.task("start", "TASK-001")
        text = self.t1.read_text(encoding="utf-8").replace(
            "# Validation\n", "# Validation\n\nExisting validation.\n"
        )
        self.t1.write_text(text, encoding="utf-8")
        before = self.digest(self.t1)
        code, out, err = self.task("complete", "--validation", "New validation.", "--json")
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["summary"], {"validation": {"action": "conflict", "section": "Validation"}})
        self.assertEqual(self.digest(self.t1), before)
        self.assertEqual(self.status_of("TASK-001"), "active")

        self.set_status("TASK-002", "active")
        text = self.t2.read_text(encoding="utf-8") + "\n## Result\n\nOne.\n"
        self.t2.write_text(text, encoding="utf-8")
        before = self.digest(self.t2)
        code, out, err = self.task("complete", "TASK-002", "--result", "Two.", "--json")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("2 Result headings", err)
        self.assertEqual(self.digest(self.t2), before)
        self.assertEqual(self.status_of("TASK-002"), "active")

    def test_summary_options_are_rejected_for_other_transitions(self):
        with self.assertRaises(lifecycle.LifecycleError):
            lifecycle.transition(self.root, "standby", "TASK-001", result="x")


LEGACY_SCRATCHPAD = """# Active Task Scratchpad

## Task

- **File:** `wiki/tasks/LLIKI-054-old-task.md`

## Current State

LEGACY-STATE verified the parser.

## Confirmed Outcomes

- one finding

## Focus

- `src/lliki/core/tasks.py`

## Next Action

Run the tests.

## Active Blockers

- None.
"""


class LegacyRepositoryTests(IsolatedHome):
    """v0.4.1-style repository: aliases and a legacy scratchpad survive the lifecycle."""

    use_git = True

    def test_legacy_aliases_and_scratchpad_are_preserved(self):
        tasks = self.root / "wiki" / "tasks"
        old = tasks / "LLIKI-054-old-task.md"
        old.write_text('---\nid: LLIKI-054\ntype: task\ntitle: "Old task"\nstatus: in-progress\npriority: high\n'
                       'created: 2026-08-01\nupdated: 2026-08-01\n---\n# Old\n\n## Validation\n\nran v0.4.1 tests\n', encoding="utf-8")
        done = tasks / "LLIKI-053-done-task.md"
        done.write_text('---\nid: LLIKI-053\ntype: task\ntitle: "Done task"\nstatus: done\n---\n# Done\n', encoding="utf-8")
        todo = tasks / "LLIKI-052-todo-task.md"
        todo.write_text('---\nid: LLIKI-052\ntitle: "Todo task"\nstatus: todo\n---\n# Todo\n', encoding="utf-8")
        (tasks / "scratchpad.md").write_text(LEGACY_SCRATCHPAD, encoding="utf-8")
        done_before, todo_before = done.read_bytes(), todo.read_bytes()
        self.assertEqual(json.loads(self.make("context", "--json")[1])["active_task"], "wiki/tasks/LLIKI-054-old-task.md")
        statuses = {t["id"]: t["status"] for t in json.loads(self.make("task", "list", "--json")[1])["tasks"]}
        self.assertEqual(statuses["LLIKI-054"], "active")
        self.assertEqual(statuses["LLIKI-053"], "completed")
        self.assertEqual(statuses["LLIKI-052"], "planned")
        code, out, err = self.make("task", "standby", "--reason", "crash")
        self.assertEqual(code, 0, err)
        text = old.read_text(encoding="utf-8")
        self.assertIn("status: standby", text)
        self.assertIn("created: 2026-08-01", text)
        self.assertIn("updated: ", text)
        self.assertIn("ran v0.4.1 tests", text)
        self.assertEqual(self.make("task", "resume", "LLIKI-054")[0], 0)
        restored = (tasks / "scratchpad.md").read_text(encoding="utf-8")
        self.assertEqual(restored.replace("\r\n", "\n"), LEGACY_SCRATCHPAD)  # nothing lost, byte for byte
        self.assertEqual(self.make("task", "complete")[0], 0)
        self.assertEqual(done.read_bytes(), done_before)  # untouched tasks stay byte-identical
        self.assertEqual(todo.read_bytes(), todo_before)
        self.assertEqual(self.make("task", "reopen", "LLIKI-053")[1].count("->"), 1)
        self.assertEqual(self.make("doctor")[0], 0)


class NonGitFallbackTests(IsolatedHome):
    use_git = False

    def test_state_falls_back_to_self_ignoring_directory(self):
        self.assertEqual(self.make("tasks", "-n", "# Only\n\nBody.", "--title", "Only")[0], 0)
        self.assertEqual(self.make("task", "start", "TASK-001")[0], 0)
        self.assertEqual(self.make("task", "standby")[0], 0)
        state = self.root / ".lliki-state"
        self.assertTrue(list((state / "handover").glob("TASK-001*.json")))
        self.assertEqual((state / ".gitignore").read_text(encoding="utf-8").strip(), "*")
        self.assertEqual(self.make("task", "resume", "TASK-001")[0], 0)


if __name__ == "__main__":
    unittest.main()
