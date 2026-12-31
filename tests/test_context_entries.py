"""TASK-103: record entries, replaced decisions and known issues in the context export,
and the doctor checks for known-issue ids."""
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

DECISIONS = """
## DEC-001: Session cookies

- **Date:** 2026-01-01
- **Status:** Superseded by DEC-002 (short-lived tokens)
- **Decision:** REPLACED-TEXT gateway cookies never expire.

## DEC-002: Short-lived tokens

- **Date:** 2026-01-02
- **Status:** Accepted
- **Decision:** CURRENT-TEXT tokens expire quickly.

## DEC-003: Gateway audit log

- **Date:** 2026-01-03
- **Status:** Accepted; partly superseded by DEC-002
- **Decision:** PARTLY-TEXT log every refusal.
"""
ISSUES = """# Known Issues

## KI-001: Login fails with accented names

- **Found in:** TASK-001 (2026-01-01)
- **Impact:** NAMED-ISSUE users cannot sign in.

## KI-002: Slow report

- **Found in:** TASK-001 (2026-01-01)
- **Impact:** OTHER-ISSUE

<!--
## KI-009: Template

- **Impact:** TEMPLATE-ISSUE
-->
"""


class EntryBase(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        self.wiki = self.root / "wiki"
        self.issues = self.wiki / "tasks" / "known-issues.md"
        self.issues.write_text(ISSUES, encoding="utf-8")
        with (self.wiki / "decisions.md").open("a", encoding="utf-8") as handle:
            handle.write(DECISIONS)

    def task(self, body, *, status="active", title="Unrelated words"):
        (self.wiki / "tasks" / "TASK-001-sample.md").write_text(
            f'---\nid: TASK-001\ntype: task\ntitle: "{title}"\nstatus: {status}\n---\n\n# Goal\n\n{body}\n', encoding="utf-8")

    def export(self, *extra, tokens="0"):
        code, out, err = self.make("context", "--task", "TASK-001", "--format", "json", "--max-tokens", tokens, *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def markdown(self, *extra, tokens="0"):
        code, out, err = self.make("context", "--task", "TASK-001", "--max-tokens", tokens, *extra)
        self.assertEqual(code, 0, err)
        return out


class RecordLogTests(EntryBase):
    def test_link_to_the_log_exports_only_named_entries(self):
        self.task("Follow [[decisions]], `wiki/lessons_learned.md` and DEC-002.")
        data = self.export()
        self.assertNotIn("PARTLY-TEXT", json.dumps(data["items"]))
        self.assertEqual([i["id"] for i in data["items"] if i["path"] == "wiki/decisions.md"], ["DEC-002"])
        logs = [o for o in data["omitted"] if o["reason"] == "record-log"]
        self.assertEqual({o["path"] for o in logs}, {"wiki/decisions.md", "wiki/lessons_learned.md"})
        self.assertTrue(all("--include" in o["detail"] and o["title"] for o in logs))

    def test_explicit_include_still_exports_the_whole_log(self):
        self.task("Follow [[decisions]].")
        data = self.export("--include", "wiki/decisions.md")
        self.assertIn("PARTLY-TEXT", json.dumps(data["items"]))
        self.assertFalse([o for o in data["omitted"] if o["path"] == "wiki/decisions.md"])

    def test_current_decision_is_not_pushed_out_by_the_log_or_a_linked_document(self):
        with (self.wiki / "decisions.md").open("a", encoding="utf-8") as handle:
            handle.write("\n## DEC-004: Filler\n\n- **Status:** Accepted\n- **Decision:** " + "word " * 6000 + "\n")
        (self.wiki / "a-long.md").write_text("# Long\n\n" + "text " * 6000, encoding="utf-8")
        self.task("See [[a-long]], [[decisions]] and DEC-002.")
        data = self.export(tokens="1500")
        decision = [i for i in data["items"] if i["id"] == "DEC-002"]
        self.assertEqual(len(decision), 1)
        self.assertFalse(decision[0]["truncated"])
        self.assertIn("CURRENT-TEXT", decision[0]["content"])

    def test_budget_omission_shows_the_title(self):
        with (self.wiki / "decisions.md").open("a", encoding="utf-8") as handle:
            handle.write("\n## DEC-004: Filler\n\n- **Status:** Accepted\n- **Decision:** " + "word " * 6000 + "\n"
                         "\n## DEC-005: The dropped choice\n\n- **Status:** Accepted\n- **Decision:** short\n")
        self.task("Apply DEC-004 and DEC-005.")
        # The full decision text (--include-decision-text) is what fills the budget;
        # the short decision form of TASK-140 would fit both entries.
        dropped = [o for o in self.export("--include-decision-text", tokens="700")["omitted"]
                   if o["reason"] == "token-budget" and o["id"] == "DEC-005"]
        self.assertEqual([o["title"] for o in dropped], ["DEC-005: The dropped choice"])
        self.assertIn("DEC-005: The dropped choice: token-budget",
                      self.markdown("--include-decision-text", tokens="700"))


class ReplacedDecisionTests(EntryBase):
    def test_named_replaced_decision_is_one_line_naming_its_replacement(self):
        self.task("Apply DEC-001 and DEC-003.")
        items = {i["id"]: i for i in self.export()["items"] if i["kind"] == "decision"}
        self.assertNotIn("REPLACED-TEXT", items["DEC-001"]["content"])
        self.assertEqual(len(items["DEC-001"]["content"].splitlines()), 1)
        self.assertIn("Superseded by DEC-002", items["DEC-001"]["content"])
        self.assertTrue(items["DEC-001"]["compact"])
        self.assertIn("PARTLY-TEXT", items["DEC-003"]["content"])  # partly superseded is still in force
        self.assertNotIn("compact", items["DEC-003"])

    def test_in_part_supersession_is_in_force_in_context_too(self):
        # One rule with search (KI-007/DEC-057): "Superseded in part by ..."
        # stays in force, and "**Superseded** by ..." with emphasis does not.
        with (self.wiki / "decisions.md").open("a", encoding="utf-8") as handle:
            handle.write(
                "\n## DEC-004: Retry window\n\n- **Status:** Superseded in part by DEC-002\n"
                "- **Decision:** IN-PART-TEXT retry for ten minutes.\n\n"
                "## DEC-005: Audit depth\n\n- **Status:** **Superseded** by DEC-004\n"
                "- **Decision:** BOLD-TEXT audit every call.\n"
            )
        self.task("Apply DEC-004 and DEC-005.")
        items = {i["id"]: i for i in self.export()["items"] if i["kind"] == "decision"}
        self.assertIn("IN-PART-TEXT", items["DEC-004"]["content"])
        self.assertNotIn("compact", items["DEC-004"])
        self.assertNotIn("BOLD-TEXT", items["DEC-005"]["content"])
        self.assertTrue(items["DEC-005"]["compact"])
        self.assertIn("no longer in force", items["DEC-005"]["content"])

    def test_replaced_decision_sorts_after_current_ones(self):
        self.task("Apply DEC-001, KI-001 and DEC-002.")
        self.assertEqual([i["id"] for i in self.export()["items"] if i["selection"] == ["linked"]],
                         ["DEC-002", "KI-001", "DEC-001"])

    def test_replaced_decision_is_never_ranked(self):
        self.task("Nothing named here.", title="Gateway cookies session")
        ids = {i["id"] for i in self.export()["items"] if i["kind"] == "decision"}
        self.assertNotIn("DEC-001", ids)


class KnownIssueTests(EntryBase):
    def warnings(self, code):
        issues = json.loads(self.make("doctor", "--json")[1])["issues"]
        return [(i["path"], i.get("detail")) for i in issues if i["code"] == code]

    def test_only_the_named_issue_is_exported(self):
        for body in ("Fix KI-001.", "Fix [[tasks/known-issues#KI-001]]."):
            with self.subTest(body=body):
                self.task(body)
                data = self.export()
                found = [i for i in data["items"] if i["kind"] == "issue"]
                self.assertEqual([(i["id"], i["path"]) for i in found], [("KI-001", "wiki/tasks/known-issues.md")])
                self.assertIn("NAMED-ISSUE", found[0]["content"])
                self.assertNotIn("OTHER-ISSUE", json.dumps(data))
        self.assertIn("## [issue] KI-001: Login fails with accented names", self.markdown())

    def test_a_task_without_issue_ids_exports_none(self):
        self.task("See [[tasks/known-issues]].\n\n```text\nKI-001\n```")
        data = self.export()
        self.assertFalse([i for i in data["items"] if i["kind"] == "issue"])
        self.assertEqual(data["warnings"], [])

    def test_unlisted_issue_is_a_warning_in_the_export_and_in_doctor(self):
        self.task("Fix KI-009.")  # only in the commented template entry
        data = self.export()
        self.assertTrue(any("KI-009 is not listed" in w for w in data["warnings"]))
        self.assertNotIn("TEMPLATE-ISSUE", json.dumps(data))
        self.assertEqual(self.warnings("known-issue-missing"), [("wiki/tasks/TASK-001-sample.md", "KI-009")])

    def test_finished_task_may_name_a_resolved_issue(self):
        self.task("Fixed KI-009.", status="completed")
        self.assertEqual(self.warnings("known-issue-missing"), [])

    def test_duplicate_ids_are_reported(self):
        self.task("Fix KI-001.")
        self.assertEqual(self.warnings("duplicate-record-id"), [])
        with self.issues.open("a", encoding="utf-8") as handle:
            handle.write("\n## KI-001: Again\n\n- **Impact:** x\n")
        self.assertEqual([p for p, _ in self.warnings("duplicate-record-id")], ["wiki/tasks/known-issues.md"])
        item = [i for i in self.export()["items"] if i["kind"] == "issue"][0]
        self.assertIn("2 entries", item["warnings"][0])

    def test_missing_or_linked_file_is_not_followed(self):
        self.task("Fix KI-001.")
        self.issues.unlink()
        self.assertFalse([i for i in self.export()["items"] if i["kind"] == "issue"])
        outside = self.root.parent / "outside-issues.md"
        outside.write_text(ISSUES, encoding="utf-8")
        try:
            self.issues.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        self.assertNotIn("NAMED-ISSUE", json.dumps(self.export()))


if __name__ == "__main__":
    unittest.main()
