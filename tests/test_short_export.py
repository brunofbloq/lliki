"""TASK-140: the shorter context export names what it leaves out.

Instruction files are named, not copied; a decision entry is the shared short form
(id, title, status, decision sentence and the `lliki decisions show` command); a
history-only section of the task is skipped and named in Markdown and JSON. Every
printed command runs copied as printed, a private task needs the flag in them, and
a linked document comes before a ranked one and stays when the budget cuts it.
"""
from __future__ import annotations

import json
import re
import runpy
import shlex
import shutil
import subprocess
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import contextexport, records, takeover

try:
    from wp03_support import IsolatedHome
except ImportError:
    from tests.wp03_support import IsolatedHome

AGENTS_TEXT = "# Agents\n\nAGENTS-INSTRUCTION-MARKER: read the contract first.\n"
CLAUDE_TEXT = "# Claude contract\n\nCLAUDE-INSTRUCTION-MARKER: the stable contract.\n"

DECISIONS = """# Decision log

## DEC-001: Session cookies

- **Date:** 2026-01-01
- **Status:** Superseded by DEC-002
- **Decision:** REPLACED-DETAIL gateway cookies never expire.

## DEC-002: Short-lived tokens

- **Date:** 2026-01-02
- **Status:** Accepted
- **Context:** CONTEXT-DETAIL tokens must not live forever.
- **Decision:** CURRENT-SENTENCE tokens expire quickly. A second sentence follows.
- **Consequences:** CONSEQUENCE-DETAIL less risk.
"""

TASK_BODY = """# Goal

SHORT-EXPORT-GOAL harden authentication. See [[docs/linked-guide]] and DEC-002.

# Implementation

## Repair round (review `r1.md`, on top of `abc1234`)

HISTORY-ONLY-MARKER: changed after the review.

### Sub detail

HISTORY-SUB-MARKER.

# Validation

VALIDATION-MARKER run the tests.

# Result

RESULT-MARKER it works.
"""

COMMAND = re.compile(r"lliki (?:context|decisions show)[^\n\]]*")


def doc(title: str, body: str) -> str:
    return ("---\ntype: docs\ntitle: \"%s\"\ncreated: \"2026-01-01\"\nupdated: \"2026-01-01\"\n"
            "tags: []\n---\n\n# %s\n\n%s\n" % (title, title, body))


class ShortExportBase(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        self.wiki = self.root / "wiki"
        (self.root / "AGENTS.md").write_text(AGENTS_TEXT, encoding="utf-8")
        (self.root / "CLAUDE.md").write_text(CLAUDE_TEXT, encoding="utf-8")
        (self.wiki / "docs" / "linked-guide.md").write_text(
            doc("Linked guide", "LINKED-DOC-MARKER the guide."), encoding="utf-8")
        self.write_decisions(DECISIONS)
        self.write_task(TASK_BODY)

    def write_decisions(self, text: str) -> None:
        (self.wiki / "decisions.md").write_text(text, encoding="utf-8")

    def write_task(self, body: str, *, title: str = "Gateway authentication hardening",
                   extra: str = "", name: str = "TASK-001-gateway-authentication-hardening.md") -> Path:
        path = self.wiki / "tasks" / name
        path.write_text(f'---\nid: TASK-001\ntype: task\ntitle: "{title}"\nstatus: active\n'
                        f'tags: []\n{extra}---\n\n{body}', encoding="utf-8")
        return path

    def export(self, *extra: str, fmt: str = "json", tokens: str = "0"):
        code, out, err = self.make("context", "--task", "TASK-001", "--format", fmt, "--max-tokens", tokens, *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out) if fmt == "json" else out

    def run_printed(self, command: str) -> str:
        argv = shlex.split(command)
        self.assertEqual(argv[0], "lliki")
        code, out, err = self.make(*argv[1:])
        self.assertEqual(code, 0, f"{command}\n{err}")
        return out

    @staticmethod
    def printed_commands(data: dict) -> list:
        found = []
        for item in data["items"]:
            found += COMMAND.findall(item.get("content") or "")
            if item.get("full_text_command"):
                found.append(item["full_text_command"])
        return found

    @staticmethod
    def metadata_text(data: dict) -> str:
        """The export with the task's own text (which its author wrote) removed."""
        clean = json.loads(json.dumps(data))
        for item in clean["items"]:
            if item["kind"] == "task":
                item["content"] = ""
        return json.dumps(clean)


class ExportContractTests(ShortExportBase):
    def test_every_140_json_key_is_present_and_the_bytes_are_deterministic(self):
        data = self.export()
        self.assertEqual(set(data), {"schema_version", "task", "options", "budget",
                                     "items", "references", "omitted", "warnings"})
        self.assertEqual(set(data["task"]), {"id", "title", "status", "path", "selected_by"})
        self.assertEqual(set(data["budget"]),
                         {"max_tokens", "estimated_tokens", "approximation", "truncated"})
        self.assertTrue({"max_tokens", "include", "include_stale", "include_private",
                         "evidence_content"} <= set(data["options"]))
        self.assertEqual(set(data["options"]) - {"max_tokens", "include", "include_stale",
                                                 "include_private", "evidence_content"},
                         {"include_instructions", "include_decision_text", "include_history"})
        for item in data["items"]:
            self.assertTrue({"kind", "path", "title", "id", "selection", "score", "revision",
                             "warnings", "truncated", "tokens", "content"} <= set(item))
        first = self.make("context", "--task", "TASK-001", "--format", "json", "--max-tokens", "0")[1]
        second = self.make("context", "--task", "TASK-001", "--format", "json", "--max-tokens", "0")[1]
        self.assertEqual(first, second)

    def test_every_printed_command_in_markdown_and_json_runs(self):
        data = self.export()
        markdown = self.export(fmt="markdown")
        commands = set(self.printed_commands(data))
        commands |= set(re.findall(r"lliki (?:context|decisions show)[^\n\]]*", markdown))
        self.assertTrue(commands)
        for command in sorted(commands):
            self.assertTrue(self.run_printed(command))


class InstructionFileTests(ShortExportBase):
    def test_instruction_files_are_named_and_not_copied(self):
        data = self.export()
        instructions = [i for i in data["items"] if i["kind"] == "instructions"]
        self.assertEqual(sorted(i["path"] for i in instructions), ["AGENTS.md", "CLAUDE.md"])
        self.assertFalse(data["options"]["include_instructions"])
        text = json.dumps(data)
        for marker in ("AGENTS-INSTRUCTION-MARKER", "CLAUDE-INSTRUCTION-MARKER"):
            self.assertNotIn(marker, text)
        markdown = self.export(fmt="markdown")
        self.assertNotIn("AGENTS-INSTRUCTION-MARKER", markdown)
        self.assertIn("## [instructions] AGENTS.md", markdown)
        self.assertIn("## [instructions] CLAUDE.md", markdown)
        for item in instructions:
            self.assertFalse(item["text_included"])
            self.assertEqual(item["full_text_command"],
                             "lliki context --task TASK-001 --include-instructions --max-tokens 0")
            self.assertIn(item["full_text_command"], item["content"])
            out = self.run_printed(item["full_text_command"])
            self.assertIn("AGENTS-INSTRUCTION-MARKER", out)
            self.assertIn("CLAUDE-INSTRUCTION-MARKER", out)

    def test_instruction_text_is_included_with_the_option(self):
        data = self.export("--include-instructions")
        text = json.dumps(data)
        self.assertIn("AGENTS-INSTRUCTION-MARKER", text)
        self.assertIn("CLAUDE-INSTRUCTION-MARKER", text)
        self.assertTrue(data["options"]["include_instructions"])
        for item in [i for i in data["items"] if i["kind"] == "instructions"]:
            self.assertTrue(item["text_included"])
            self.assertNotIn("full_text_command", item)
            self.assertNotIn("not copied", item["content"])


class ShortDecisionTests(ShortExportBase):
    def test_short_decision_has_id_status_date_title_sentence_and_command(self):
        data = self.export()
        item = {i["id"]: i for i in data["items"] if i["kind"] == "decision"}["DEC-002"]
        self.assertEqual(item["content"].splitlines()[0],
                         "DEC-002 [Accepted] 2026-01-02 Short-lived tokens")
        self.assertIn("Decision: CURRENT-SENTENCE tokens expire quickly. A second sentence follows.", item["content"])
        self.assertIn("Full text: lliki decisions show DEC-002", item["content"])
        self.assertTrue(item["short"])
        self.assertEqual(item["decision_status"], "Accepted")
        self.assertEqual(item["decision_date"], "2026-01-02")
        self.assertEqual(item["decision_sentence"],
                         "CURRENT-SENTENCE tokens expire quickly. A second sentence follows.")
        self.assertEqual(item["full_text_command"], "lliki decisions show DEC-002")
        self.assertFalse(data["options"]["include_decision_text"])
        text = json.dumps(data)
        for hidden in ("CONTEXT-DETAIL", "CONSEQUENCE-DETAIL"):
            self.assertNotIn(hidden, text)
        out = self.run_printed(item["full_text_command"])
        self.assertIn("CONTEXT-DETAIL", out)
        self.assertIn("CONSEQUENCE-DETAIL", out)
        markdown = self.export(fmt="markdown")
        self.assertIn("DEC-002 [Accepted] 2026-01-02 Short-lived tokens", markdown)
        self.assertIn("lliki decisions show DEC-002", markdown)
        self.assertNotIn("CONTEXT-DETAIL", markdown)

    def test_long_decision_sentence_is_cut_and_marked(self):
        self.write_decisions(DECISIONS + "\n## DEC-003: Long choice\n\n- **Date:** 2026-01-03\n"
                                          "- **Status:** Accepted\n- **Decision:** " + "word " * 100 + "\n")
        self.write_task("# Goal\n\nApplies DEC-003.\n")
        item = {i["id"]: i for i in self.export()["items"] if i["kind"] == "decision"}["DEC-003"]
        self.assertEqual(item["content"].splitlines()[0], "DEC-003 [Accepted] 2026-01-03 Long choice")
        self.assertTrue(item["decision_sentence"].endswith(" [cut]"))
        self.assertLessEqual(len(item["decision_sentence"]), len(" [cut]") + contextexport.MAX_DECISION_SENTENCE)
        self.assertIn("Decision: word word", item["content"])
        self.assertIn("Full text: lliki decisions show DEC-003", item["content"])

    def test_each_decision_shows_its_own_status_whether_linked_or_ranked(self):
        # TASK-140 review: the ranked loop once showed the status left over from the
        # linked loop, so a Proposed or Rejected entry appeared as Accepted.
        self.write_decisions("""# Decision log

## DEC-010: Linked accepted one

- **Date:** 2026-01-01
- **Status:** Accepted
- **Decision:** LINKED-ACCEPTED gateway authentication.

## DEC-011: Linked proposed one

- **Date:** 2026-01-02
- **Status:** Proposed
- **Decision:** LINKED-PROPOSED gateway authentication.

## DEC-012: Gateway authentication rejected one

- **Date:** 2026-01-03
- **Status:** Rejected
- **Decision:** RANKED-REJECTED gateway authentication.

## DEC-013: Gateway authentication proposed one

- **Date:** 2026-01-04
- **Status:** Proposed
- **Decision:** RANKED-PROPOSED gateway authentication.
""")
        self.write_task("# Goal\n\nApplies DEC-010 and DEC-011.\n")
        items = {i["id"]: i for i in self.export()["items"] if i["kind"] == "decision"}
        self.assertEqual(sorted(items), ["DEC-010", "DEC-011", "DEC-012", "DEC-013"])
        self.assertEqual(items["DEC-010"]["selection"], ["linked"])
        self.assertEqual(items["DEC-011"]["selection"], ["linked"])
        self.assertEqual(items["DEC-012"]["selection"], ["ranked"])
        self.assertEqual(items["DEC-013"]["selection"], ["ranked"])
        expected = {"DEC-010": ("Accepted", "2026-01-01"), "DEC-011": ("Proposed", "2026-01-02"),
                    "DEC-012": ("Rejected", "2026-01-03"), "DEC-013": ("Proposed", "2026-01-04")}
        for ident, (status, date) in expected.items():
            item = items[ident]
            self.assertEqual(item["decision_status"], status, ident)
            self.assertEqual(item["decision_date"], date, ident)
            first = item["content"].splitlines()[0]
            self.assertTrue(first.startswith(f"{ident} [{status}] {date} "), first)

    def test_full_decision_text_with_the_option(self):
        data = self.export("--include-decision-text")
        self.assertTrue(data["options"]["include_decision_text"])
        content = {i["id"]: i for i in data["items"] if i["kind"] == "decision"}["DEC-002"]["content"]
        self.assertIn("CONTEXT-DETAIL", content)
        self.assertIn("CONSEQUENCE-DETAIL", content)
        self.assertNotIn("short", {i["id"]: i for i in data["items"] if i["kind"] == "decision"}["DEC-002"])

    def test_replaced_decision_mark_and_command_stay(self):
        self.write_task("# Goal\n\nApplies DEC-001 and DEC-002.\n")
        data = self.export()
        item = {i["id"]: i for i in data["items"] if i["kind"] == "decision"}["DEC-001"]
        self.assertEqual(len(item["content"].splitlines()), 1)
        self.assertTrue(item["content"].startswith(
            "DEC-001 is no longer in force. Status: Superseded by DEC-002"))
        self.assertTrue(item["compact"])
        self.assertEqual(item["full_text_command"], "lliki decisions show DEC-001")
        self.assertNotIn("REPLACED-DETAIL", json.dumps(data))
        self.assertIn("REPLACED-DETAIL", self.run_printed(item["full_text_command"]))
        again = {i["id"]: i for i in self.export("--include-decision-text")["items"] if i["kind"] == "decision"}
        self.assertTrue(again["DEC-001"]["compact"])
        self.assertNotIn("REPLACED-DETAIL", json.dumps(again["DEC-001"]))

    def test_the_view_and_the_export_share_one_short_decision_form(self):
        self.assertIs(takeover.decision_line, contextexport.decision_line)
        self.assertIs(takeover.short_decisions, contextexport.short_decisions)
        self.assertIs(takeover._line, contextexport.one_line)
        self.assertEqual(
            contextexport.decision_line({"id": "DEC-002", "title": "Short-lived tokens", "status": "Accepted"}),
            "DEC-002 [Accepted] Short-lived tokens")
        self.assertEqual(
            contextexport.decision_line({"id": "DEC-002", "title": "Short-lived tokens", "status": "Accepted",
                                         "date": "2026-01-02"}),
            "DEC-002 [Accepted] 2026-01-02 Short-lived tokens")
        self.assertEqual(contextexport.decision_line({"id": "DEC-999", "title": None, "status": None}),
                         "DEC-999: not found in wiki/decisions.md")


class HistorySectionTests(ShortExportBase):
    def test_history_section_is_skipped_and_named_in_markdown_and_json(self):
        data = self.export()
        task = [i for i in data["items"] if i["kind"] == "task"][0]
        self.assertNotIn("HISTORY-ONLY-MARKER", json.dumps(data))
        self.assertNotIn("HISTORY-SUB-MARKER", json.dumps(data))
        self.assertEqual(task["skipped_sections"], ["Repair round (review `r1.md`, on top of `abc1234`)"])
        self.assertIn("[skipped history section: Repair round (review `r1.md`, on top of `abc1234`) "
                      "(inside: Sub detail). "
                      "Full text: lliki context --task TASK-001 --include-history --max-tokens 0]",
                      task["content"])
        self.assertIn("VALIDATION-MARKER", task["content"])
        self.assertIn("RESULT-MARKER", task["content"])
        commands = COMMAND.findall(task["content"])
        self.assertEqual(commands, ["lliki context --task TASK-001 --include-history --max-tokens 0"])
        out = self.run_printed(commands[0])
        self.assertIn("HISTORY-ONLY-MARKER", out)
        self.assertIn("HISTORY-SUB-MARKER", out)
        markdown = self.export(fmt="markdown")
        self.assertNotIn("HISTORY-ONLY-MARKER", markdown)
        self.assertIn("skipped history section: Repair round", markdown)

    def test_history_sections_stay_with_the_option(self):
        data = self.export("--include-history")
        task = [i for i in data["items"] if i["kind"] == "task"][0]
        self.assertTrue(data["options"]["include_history"])
        self.assertIn("HISTORY-ONLY-MARKER", task["content"])
        self.assertIn("HISTORY-SUB-MARKER", task["content"])
        self.assertNotIn("skipped_sections", task)
        self.assertNotIn("skipped history", task["content"])

    def test_a_task_without_history_section_is_exported_whole(self):
        body = "# Goal\n\nPLAIN-GOAL.\n\n# Validation\n\nPLAIN-VALIDATION.\n"
        self.write_task(body)
        task = [i for i in self.export()["items"] if i["kind"] == "task"][0]
        self.assertNotIn("skipped_sections", task)
        self.assertNotIn("skipped history", task["content"])
        self.assertEqual(task["content"], body.strip("\n"))

    def test_protected_sections_are_never_skipped(self):
        body = ("# Goal\n\nGOAL-MARK.\n\n# Acceptance Criteria\n\nCRITERIA-MARK.\n\n"
                "# Criteria\n\nCRITERIA2-MARK.\n\n# Blocker\n\nBLOCKER-MARK.\n\n"
                "# Validation\n\nVALIDATION-MARK.\n\n# Result\n\nRESULT-MARK.\n\n"
                "## Correction after the hosted scan\n\nHISTORY-MARK.\n")
        self.write_task(body)
        task = [i for i in self.export()["items"] if i["kind"] == "task"][0]
        for marker in ("GOAL-MARK", "CRITERIA-MARK", "CRITERIA2-MARK", "BLOCKER-MARK",
                       "VALIDATION-MARK", "RESULT-MARK"):
            self.assertIn(marker, task["content"])
        self.assertNotIn("HISTORY-MARK", task["content"])
        self.assertEqual(task["skipped_sections"], ["Correction after the hosted scan"])

    def test_the_history_heading_rule_keeps_open_work_and_normal_text(self):
        # Only headings that name something finished are history (TASK-140 review).
        for title in ("Repair round (review `r1.md`, on top of `abc1234`)", "Second repair round",
                      "Third review round (`r3.md`)", "Review follow-up", "Rebase onto the privacy merge",
                      "Correction after review 1", "Correction after the hosted scan",
                      "Recheck after the guide changed", "Review 2", "Last review round",
                      "History", "Earlier review"):
            self.assertTrue(contextexport._history_heading(title), title)
        for title in ("Next correction", "Correction needed before release", "Rebase strategy",
                      "Next review", "Review correction", "Last review correction", "Goal",
                      "Acceptance Criteria", "Criteria", "Blocker", "Validation", "Result",
                      "Context", "Implementation", "Scope", "Layer A — deterministic record on the rebased code",
                      "Relationship to L02 (re-recorded after the rebase)", "Review criteria",
                      "Repair notes", "Changelog", "Next rebase onto main", "Result (second run)",
                      "Blocker: missing key", "Results of others", "Blockers removed in 2024"):
            self.assertFalse(contextexport._history_heading(title), title)

    def test_a_skipped_part_ends_at_a_template_heading_whatever_its_level(self):
        # lliki append TASK --heading Result writes '## Result' below '# Correction ...'.
        body = ("# Goal\n\nGOAL-MARK.\n\n# Correction after review 1\n\nHISTORY-MARK.\n\n"
                "## Result\n\nRESULT-AFTER-HISTORY.\n\n# Validation\n\nVALIDATION-MARK.\n")
        self.write_task(body)
        task = [i for i in self.export()["items"] if i["kind"] == "task"][0]
        self.assertNotIn("HISTORY-MARK", task["content"])
        self.assertIn("RESULT-AFTER-HISTORY", task["content"])
        self.assertIn("VALIDATION-MARK", task["content"])
        self.assertEqual(task["skipped_sections"], ["Correction after review 1"])

    def test_the_end_of_a_skip_compares_the_start_of_a_section_heading(self):
        # TASK-140 review: the whole heading was compared, so text below a
        # 'Result (second run)' or 'Blocker: ...' heading was dropped unnamed.
        body = ("# Goal\n\nGOAL-MARK.\n\n# History\n\nHISTORY-MARK.\n\n"
                "## Result (second run)\n\nRESULT2-MARK.\n\n"
                "# Correction after review 2\n\nCORR-MARK.\n\n## Blocker: missing key\n\nBLOCKER-MARK.\n\n"
                "# Earlier work\n\nEARLIER-MARK.\n\n## Results of others\n\nRESULTS-OTHERS-MARK.\n\n"
                "# Review 3\n\nREVIEW-MARK.\n\n## Blockers removed in 2024\n\nBLOCKERS-REMOVED-MARK.\n\n"
                "# Validation\n\nVALIDATION-MARK.\n")
        self.write_task(body)
        task = [i for i in self.export()["items"] if i["kind"] == "task"][0]
        self.assertIn("RESULT2-MARK", task["content"])
        self.assertIn("BLOCKER-MARK", task["content"])
        self.assertIn("VALIDATION-MARK", task["content"])
        for dropped in ("HISTORY-MARK", "CORR-MARK", "EARLIER-MARK", "REVIEW-MARK",
                        "RESULTS-OTHERS-MARK", "BLOCKERS-REMOVED-MARK"):
            self.assertNotIn(dropped, task["content"])
        self.assertEqual(task["skipped_sections"],
                         ["History", "Correction after review 2", "Earlier work", "Review 3"])
        line = task["content"].splitlines()[0]
        self.assertIn("Earlier work (inside: Results of others)", line)
        self.assertIn("Review 3 (inside: Blockers removed in 2024)", line)

    def test_nested_heading_names_are_bounded_in_the_skip_line(self):
        body = ("# Goal\n\nGOAL.\n\n# History\n\nHISTORY-MARK.\n\n## One detail\n\nA.\n\n"
                "## Two detail\n\nB.\n\n## Three detail\n\nC.\n\n## Four detail\n\nD.\n\n"
                "## Five detail\n\nE.\n\n# Validation\n\nVALIDATION-MARK.\n")
        self.write_task(body)
        task = [i for i in self.export()["items"] if i["kind"] == "task"][0]
        line = task["content"].splitlines()[0]
        self.assertIn("History (inside: One detail, Two detail, Three detail and 2 more)", line)
        self.assertNotIn("Four detail", line)
        self.assertEqual(task["skipped_sections"], ["History"])

    def test_a_history_section_with_an_open_checkbox_stays(self):
        body = ("# Goal\n\nGOAL-MARK.\n\n# Correction after review 1\n\n- [ ] OPEN-WORK-MARKER\n\n"
                "# Validation\n\nVALIDATION-MARK.\n\n# Review follow-up\n\n- [x] DONE-MARK\n")
        self.write_task(body)
        task = [i for i in self.export()["items"] if i["kind"] == "task"][0]
        self.assertIn("OPEN-WORK-MARKER", task["content"])
        self.assertNotIn("DONE-MARK", task["content"])
        self.assertEqual(task["skipped_sections"], ["Review follow-up"])

    def test_history_inside_code_or_comment_is_not_skipped(self):
        body = ("# Goal\n\nGOAL-MARK.\n\n# Context\n\n```markdown\n## Rebase onto the old base\n\n"
                "FENCED-MARK.\n```\n\n<!--\n## Correction after the review\n\nCOMMENTED-MARK.\n-->\n\n"
                "# Validation\n\nVALIDATION-MARK.\n")
        self.write_task(body)
        task = [i for i in self.export()["items"] if i["kind"] == "task"][0]
        self.assertNotIn("skipped_sections", task)
        self.assertIn("FENCED-MARK", task["content"])


class LinkBeforeRankTests(ShortExportBase):
    def test_linked_document_comes_before_ranked_and_stays_when_budget_cuts(self):
        (self.wiki / "docs" / "ranked-notes.md").write_text(
            doc("Gateway authentication notes", "RANKED-DOC-MARKER " + "gateway authentication " * 400),
            encoding="utf-8")
        self.write_task("# Goal\n\nGateway authentication hardening with [[docs/linked-guide]].\n")
        data = self.export()
        paths = [i["path"] for i in data["items"]]
        self.assertIn("wiki/docs/linked-guide.md", paths)
        self.assertIn("wiki/docs/ranked-notes.md", paths)
        self.assertLess(paths.index("wiki/docs/linked-guide.md"), paths.index("wiki/docs/ranked-notes.md"))
        linked = next(i for i in data["items"] if i["path"] == "wiki/docs/linked-guide.md")
        self.assertFalse(linked["truncated"])
        # A budget that fits everything before the ranked page and leaves too little for it.
        before = [i for i in data["items"] if i["path"] != "wiki/docs/ranked-notes.md"]
        budget = 400 + sum(i["tokens"] for i in before) + 10
        tight = self.export(tokens=str(budget))
        tight_paths = [i["path"] for i in tight["items"]]
        self.assertIn("wiki/docs/linked-guide.md", tight_paths)
        self.assertNotIn("wiki/docs/ranked-notes.md", tight_paths)
        kept = next(i for i in tight["items"] if i["path"] == "wiki/docs/linked-guide.md")
        self.assertFalse(kept["truncated"])
        self.assertIn("LINKED-DOC-MARKER", kept["content"])
        omitted = [o for o in tight["omitted"] if o.get("path") == "wiki/docs/ranked-notes.md"]
        self.assertEqual([o["reason"] for o in omitted], ["token-budget"])


class PrivacyTests(ShortExportBase):
    def test_private_task_commands_include_include_private_and_run(self):
        self.write_task(TASK_BODY, title="Private thing", extra="private: true\n")
        code, out, err = self.make("context", "--task", "TASK-001")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("private task", err)
        code, out, err = self.make("context", "--task", "TASK-001", "--format", "json",
                                   "--max-tokens", "0", "--include-private")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        commands = [command for command in self.printed_commands(data) if command.startswith("lliki context")]
        self.assertTrue(commands)
        for command in commands:
            self.assertIn("--task TASK-001", command)
            self.assertIn("--include-private", command, command)
        for command in sorted(set(self.printed_commands(data))):
            self.assertTrue(self.run_printed(command))
        self.assertNotIn("AGENTS-INSTRUCTION-MARKER", json.dumps(data))
        self.assertNotIn("next_action", data)

    def test_private_note_and_decision_log_are_not_revealed(self):
        (self.wiki / "notes" / "secret-merger.md").write_text(
            '---\ntype: note\ntitle: "Gateway authentication diary"\nprivate: true\n---\n\n'
            '# Gateway authentication diary\n\nPRIVATE-NOTE-MARKER.\n', encoding="utf-8")
        data = self.export()
        text = json.dumps(data)
        for hidden in ("PRIVATE-NOTE-MARKER", "secret-merger", "authentication diary"):
            self.assertNotIn(hidden, text)
        self.write_decisions("---\nprivate: true\n---\n\n" + DECISIONS)
        self.write_task("# Goal\n\nApplies DEC-002.\n")
        data = self.export()
        self.assertFalse([i for i in data["items"] if i["kind"] == "decision"])
        text = json.dumps(data)
        for hidden in ("Short-lived tokens", "CURRENT-SENTENCE", "DEC-002 [Accepted]"):
            self.assertNotIn(hidden, text)

    def test_a_renamed_private_document_is_counted_and_never_named(self):
        (self.wiki / "notes").mkdir(exist_ok=True)
        source = self.wiki / "notes" / "secret-merger.md"
        source.write_text('---\ntype: note\ntitle: "Secret merger"\nprivate: true\n---\n\n'
                          '# Secret merger\n\nSECRET-MERGER-TEXT.\n', encoding="utf-8")
        source.rename(self.wiki / "docs" / "secret-merger.md")
        self.write_task("# Goal\n\nSee [[docs/secret-merger]].\n")
        data = self.export()
        metadata = self.metadata_text(data)
        for hidden in ("SECRET-MERGER-TEXT", "Secret merger", "secret-merger"):
            self.assertNotIn(hidden, metadata)
        self.assertTrue([o for o in data["omitted"] if o["reason"] == "private"])

    def test_a_deleted_private_note_and_a_deleted_decision_entry_are_not_invented(self):
        note = self.wiki / "notes" / "secret-dieter.md"
        note.write_text('---\ntype: note\ntitle: "Gateway authentication diary"\nprivate: true\n---\n\n'
                        '# Gateway authentication diary\n\nDIARY-TEXT.\n', encoding="utf-8")
        note.unlink()
        self.write_task("# Goal\n\nApplies DEC-002 and DEC-004.\n")
        data = self.export()
        text = json.dumps(data)
        self.assertNotIn("DIARY-TEXT", text)
        self.assertNotIn("authentication diary", text)
        self.assertEqual([w for w in data["warnings"] if "note(s) in wiki/notes" in w], [])
        ids = [i["id"] for i in data["items"] if i["kind"] == "decision"]
        self.assertEqual(ids, ["DEC-002"])

    def test_a_renamed_task_file_is_still_found_by_id_and_its_commands_run(self):
        old = self.wiki / "tasks" / "TASK-001-gateway-authentication-hardening.md"
        old.rename(self.wiki / "tasks" / "TASK-001-renamed-task-file.md")
        data = self.export()
        self.assertEqual(data["task"]["path"], "wiki/tasks/TASK-001-renamed-task-file.md")
        commands = self.printed_commands(data)
        self.assertTrue(commands)
        for command in sorted(set(commands)):
            self.assertTrue(self.run_printed(command))


class RepositoryStatusTests(ShortExportBase):
    """This repository's real decisions: no short decision carries another entry's status.

    The log is read with ``git show`` so the test does not open files of the checkout:
    otherwise a recorded check would watch this task's own file and expire when the
    task bookkeeping changes."""

    def test_this_repository_decisions_show_their_own_status_when_ranked(self):
        repo = Path(__file__).resolve().parents[1]
        if not shutil.which("git") or not (repo / "wiki" / "decisions.md").is_file():
            self.skipTest("no git checkout of the wiki here")
        shown = subprocess.run(["git", "-C", str(repo), "show", "HEAD:wiki/decisions.md"],
                               capture_output=True, timeout=60)
        if shown.returncode != 0:
            self.skipTest("the wiki decisions log is not committed here")
        real_text = shown.stdout.decode("utf-8")
        real = {entry.id: (entry.status, entry.date)
                for entry in records.parse_entries(records.DECISION, records.scan(real_text))}
        self.assertGreater(len(real), 4)
        self.write_decisions(real_text)
        # Words many decision titles share, so the ranked short forms are real entries.
        self.write_task("# Goal\n\nPick the export decision.\n", title="Context export decision")
        short = {i["id"]: i for i in self.export()["items"] if i["kind"] == "decision" and i.get("short")}
        self.assertTrue([i for i in short.values() if "ranked" in i["selection"]])
        for item in short.values():
            status, date = real[item["id"]]
            self.assertEqual(item["decision_status"], status, item["id"])
            self.assertEqual(item["decision_date"], date, item["id"])
            first = item["content"].splitlines()[0]
            self.assertIn(f"[{contextexport.one_line(status or 'no status', 60)}]", first, item["id"])
            if status:
                self.assertNotIn("[no status]", first, item["id"])
            if date:
                self.assertIn(date, first, item["id"])


if __name__ == "__main__":
    unittest.main()
