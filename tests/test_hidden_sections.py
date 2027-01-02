"""A section that a code block hides is never called "not written" (TASK-153, DEC-087)."""
from __future__ import annotations

import json
import runpy
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import criteria
from lliki.core.context import SCRATCHPAD_SECTIONS
from lliki.core.fences import scan, unclosed, unread

from test_verify import PY, VerifyCase
from wp03_support import mark_private

PASS = (PY, "-c", "print('fine')")
NOTES = "## Next Action\n\nFix the parser.\n\n## Blocker\n\nWaiting for a key.\n"
LIST = "# Acceptance Criteria\n\n- one\n- two\n"


class UnreadTests(unittest.TestCase):
    def test_the_reason_and_the_text(self):
        for text, line, words, below in (
            ("a\n```\nb\n" + NOTES, 2, "never closed", "Fix the parser."),
            ("a\n```\nb\n" + NOTES + "```sh\nx\n```\n", 2, "its heading stands in", "Fix the parser."),
            ("```\nb\n" + NOTES + "```\nx\n```\n", 1, "its heading stands in", "Fix the parser."),
            ("~~~\n## Next Action\nold\n## Next Action\nnew\n", 1, "never closed", "new"),
            ("a\n\n```\nb\n", 3, "never closed", None),
            ("```\n ## Next Action\nindented\n", 1, "never closed", None),
        ):
            with self.subTest(text=text):
                found = unread(scan(text), "Next Action", SCRATCHPAD_SECTIONS)
                self.assertEqual((found.line, found.text), (line, below))
                self.assertIn(words, found.reason)
                self.assertIn(f"opened in line {line}", found.reason)

    def test_nothing_hides_a_section_that_is_found_or_missing(self):
        for text in (NOTES, NOTES + "```\nx\n", "```\nx\n```\n", "", "- a\n  ```\n  x\n- b\n"):
            self.assertIsNone(unread(scan(text), "Next Action"), text)
        self.assertEqual([unclosed(text) for text in ("```\nx\n```", "a\n```\nx", "- a\n  ```\n  x\nb")], [None, 2, None])

    def test_criteria(self):
        front = "---\nid: TASK-001\n---\n"
        self.assertIsNone(criteria.problem(front + LIST))
        self.assertIsNone(criteria.problem(front + "# Goal\n"))
        self.assertIn("cannot be read: the code block opened in line 5", criteria.problem(front + "\n```\n" + LIST))
        self.assertIn("more acceptance criteria can be hidden: the code block opened in line 8", criteria.problem(front + LIST + "```\n- three\n"))
        self.assertIsNone(criteria.problem(front + LIST + "# Notes\n```\nx\n"))
        # The number of the line counts the lines of a comment and of CRLF text.
        self.assertIn("line 7", criteria.problem((front + "<!--\n```\n-->\n```\n" + LIST).replace("\n", "\r\n")))


class HiddenCase(VerifyCase):
    def setUp(self):
        super().setUp()
        self.path = next((self.root / "wiki" / "tasks").glob("TASK-001*.md"))
        self.lliki("task", "start", "TASK-001")
        self.pad = self.root / "wiki" / "tasks" / "scratchpad.md"
        rel = self.path.relative_to(self.root).as_posix()
        self.head = f"# Active Task Scratchpad\n\n## Task\n\n- **File:** `{rel}`\n- **ID:** TASK-001\n\n## Current State\n\nRan it.\n\n"
        self.front = "---\n" + self.path.read_bytes().decode("utf-8").split("---\n")[1] + "---\n"

    def notes(self, text):
        self.pad.write_bytes((self.head + text).encode("utf-8"))

    def task(self, text):
        self.path.write_bytes((self.front + text).encode("utf-8"))

    def line(self, text):
        return text[:text.index("```")].count("\n") + 1

    def codes(self):
        data = json.loads(self.lliki("doctor", "--json"))
        return [(item["code"], item["path"].rpartition("/")[2][:8], item.get("detail")) for item in data["issues"]
                if item["code"] in ("unclosed-code-block", "scratchpad-missing-next-action")]


class ScratchpadTests(HiddenCase):
    def test_every_view_names_the_line_and_shows_the_text(self):
        opened = self.line(self.head + "```")
        for tail, reason in (("", f"the code block opened in line {opened} is never closed"),
                             ("\n```sh\nmake\n```\n", f"its heading stands in the code block opened in line {opened}")):
            with self.subTest(tail=tail):
                self.notes("```\nhalf an output\n\n" + NOTES + tail)
                out = self.lliki("context")
                self.assertNotIn("not written", out.partition("Commits")[0].partition("Next action")[2])
                self.assertIn(f"cannot be read for certain: {reason}. The text there: Fix the parser.\n", out)
                self.assertIn(f"cannot be read for certain: {reason}. The text there: Waiting for a key.", out)
                work = json.loads(self.lliki("context", "--json"))["work"]
                self.assertEqual(set(work["unread"]) & {"next_action", "blocker"}, {"next_action", "blocker"})
                self.assertEqual((work["next_action"], work["blocker"]), ({"written": None}, {"written": None}))
                self.assertNotIn("parser", json.dumps(work))  # the JSON view never has the private text
                data = json.loads(self.lliki("context", "--include-private", "--json"))
                self.assertTrue(data["resume"]["next_action"].startswith("Fix the parser."))
                self.assertIn(f"the next action and blocker in the local notes cannot be read for certain: {reason}", data["warnings"])
                self.assertEqual(self.codes(), [("unclosed-code-block", "scratchp", reason)])

    def test_nothing_below_the_block_and_no_blocker(self):
        self.notes("```\nhalf\n")
        out = self.lliki("context")
        self.assertRegex(out, r"Next action, blocker \(private, local\): cannot be read for certain: the code block opened in line \d+ is never closed\n")
        self.assertEqual(json.loads(self.lliki("context", "--json"))["work"]["next_action"], {"written": None})
        self.notes("```\nhalf\n\n## Next Action\n\nGo.\n\n## Blocker\n\n- None.\n")
        self.assertIn("is never closed. The text there: none\n", self.lliki("context"))

    def test_standby_and_completion_say_it_and_keep_the_notes(self):
        self.notes("```\nhalf\n\n" + NOTES)
        pad, words = self.pad.read_bytes(), "the code block opened in line "
        self.assertIn(words, self.lliki("task", "standby", "TASK-001") + self.err)
        self.lliki("task", "resume", "TASK-001")
        self.assertEqual(self.pad.read_bytes(), pad)
        other = self.path.with_name("TASK-002-other.md")
        other.write_bytes(self.path.read_bytes().replace(b"TASK-001", b"TASK-002"))
        self.lliki("task", "complete", "TASK-002", "--not-verified", "x")
        self.assertEqual(self.pad.read_bytes(), pad)
        self.assertIn(words, self.lliki("task", "complete", "TASK-001", "--not-verified", "x") + self.err)
        kept = b"".join(path.read_bytes() for path in (self.root / ".git" / "lliki" / "handover").rglob("*") if path.is_file())
        self.assertIn(b"Waiting for a key.", kept)

    def test_no_form_of_text_is_called_not_written(self):
        forms = ("Word.", "- Word.", "  * Word.", "    Word.", "\tWord.", "1. Word.", "> Word.", "| Word. |\n|---|", "### Part\n\nWord.",
                 "```\nWord.\n```", "<b>Word.</b>", "<!-- hint --> Word.")
        for form in forms:
            with self.subTest(form=form):
                self.notes(f"## Next Action\n\n{form}\n\n## Blocker\n\n{form}\n")
                self.task(f"# Goal\n\n{form}\n")
                out = self.lliki("context")
                self.assertRegex(out, r"(?m)^Goal: .*(Word\.|Part \[cut\])")
                self.assertRegex(out, r"(?m)^Next action .*Word\.")
                self.assertRegex(out, r"(?m)^Blocker .*Word\.")
        for head in ("  ## {}", "{}\n---"):
            self.notes(f"{head.format('Next Action')}\n\nWord.\n\n{head.format('Blocker')}\n\nWord.\n")
            self.task(f"{head.format('Goal')}\n\nWord.\n")
            out = self.lliki("context")
            self.assertEqual(out.count("is indented or underlined"), 3, out)

    def test_cancel_says_it(self):
        self.notes("```\nhalf\n")
        self.assertIn("is never closed", self.lliki("task", "cancel", "TASK-001", "--reason", "x") + self.err)

    def test_a_block_after_the_notes_hides_nothing_in_the_view(self):
        self.notes(NOTES + "```\nhalf\n")
        out = self.lliki("context")
        self.assertIn("Fix the parser.", out)
        self.assertNotIn("cannot be read", out)
        self.assertNotIn("unread", json.loads(self.lliki("context", "--json"))["work"])
        self.assertEqual([code for code, *_ in self.codes()], ["unclosed-code-block"])

    def test_notes_that_are_not_written_are_said_as_before(self):
        self.notes("")
        self.assertIn("Next action, blocker (private, local): not written\n", self.lliki("context"))
        self.assertEqual([code for code, *_ in self.codes()], ["scratchpad-missing-next-action"])

    def test_a_hidden_task_section_is_said_and_the_notes_are_kept(self):
        text = "# Pad\n\n```\nhalf\n" + self.head.partition("\n\n")[2] + NOTES
        self.pad.write_bytes(text.encode("utf-8"))
        self.assertIn("cannot be read: the code block opened in line 3 is never closed", self.lliki("context"))
        self.assertEqual([code for code, *_ in self.codes()], ["unclosed-code-block"])
        self.lliki("task", "start", "TASK-001")
        kept = self.pad.read_bytes() + b"".join(
            path.read_bytes() for base in (self.root / ".git", self.root / "wiki" / "tasks") for path in base.rglob("*") if path.is_file())
        self.assertIn(b"Waiting for a key.", kept)


class TaskFileTests(HiddenCase):
    def setUp(self):
        super().setUp()
        self.task("# Context\n\n```\nhalf an output\n\n# Goal\n\nReal goal.\n\n" + LIST)
        self.reason = f"the code block opened in line {self.line(self.front + '# Context' + chr(10) * 2 + '```')} is never closed"

    def test_context_summary_and_doctor(self):
        out = self.lliki("context")
        self.assertIn(f"Goal: cannot be read: {self.reason}\nOpen criteria: cannot be read: {self.reason}\n", out)
        self.assertNotIn("none written", out)
        self.assertEqual(set(json.loads(self.lliki("context", "--json"))["work"]["unread"]), {"goal", "criteria"})
        page = self.lliki("task", "summary", "TASK-001")
        self.assertIn(f"- The goal cannot be read: {self.reason}\n- The acceptance criteria cannot be read: {self.reason}\n", page)
        self.assertIn(("unclosed-code-block", "TASK-001", self.reason), self.codes())

    def test_the_export_carries_the_reason(self):
        words = f"a part of the task file can be hidden: {self.reason}"
        for options in (("--include-private",), ("--task", "TASK-001")):
            self.assertIn(words, json.loads(self.lliki("context", *options, "--json"))["warnings"])
            self.assertIn(words, self.lliki("context", *options, "--format", "markdown"))

    def test_indented_code_opens_no_block(self):
        self.task("# Acceptance Criteria\n\n    ~~~\n    code\n\n- foo\n\n# Result\n")
        out = self.lliki("context")
        self.assertIn("Open criteria: 1 of 1\n- foo\n", out)
        self.assertNotIn("hidden", out)
        self.lliki("task", "verify", "run", "TASK-001", "--for", "1", "--", *PASS)
        self.assertNotIn("code block", self.err)

    def test_verify(self):
        words = f"the acceptance criteria cannot be read: {self.reason}"
        self.lliki("task", "verify", "run", "TASK-001", "--for", "1", "--", *PASS, code=2)
        self.assertIn(words, self.err)
        self.assertNotIn("has no list", self.err)
        self.lliki("task", "verify", "status", "TASK-001")
        self.assertIn(words, self.err)
        self.assertEqual(json.loads(self.lliki("task", "verify", "status", "TASK-001", "--json"))["warnings"], [words])

    def test_a_list_that_can_be_longer(self):
        self.task(LIST + "\n```\n- three\n")
        words = "more acceptance criteria can be hidden: the code block opened in line "
        self.assertIn(f"- two ``` - three\n- {words}", self.lliki("context"))
        self.lliki("task", "verify", "run", "TASK-001", "--for", "3", "--", *PASS, code=2)
        self.assertIn(words, self.err)
        self.lliki("task", "verify", "run", "TASK-001", "--for", "2", "--", *PASS)
        self.assertIn(words, self.err)

    def test_shared_check_lines_in_the_block(self):
        self.task("```\nhalf\n\n<!-- lliki:managed:start id=task-checks -->\n# Recorded checks\n\n"
                  "- `make`: failed at `abc` (2026-01-01)\n<!-- lliki:managed:end id=task-checks -->\n")
        self.assertRegex(self.lliki("context"), r"the shared check lines of the task file cannot be read: the code block opened in line \d+ is")
        self.assertRegex(self.lliki("task", "summary", "TASK-001"), r"The check lines in the task file cannot be read: the code block opened in line \d+ is")

    def test_complete_does_not_say_that_there_are_none(self):
        out = self.lliki("task", "complete", "TASK-001", "--not-verified", "x") + self.err
        self.assertRegex(out, r"the acceptance criteria cannot be read: the code block opened in line \d+ is never closed, so nobody can tell")
        self.assertRegex(out, r"the Validation section of \S+ cannot be read: the code block opened in line \d+ is never closed")
        self.assertNotIn("has no recorded validation", out)
        self.assertRegex(out, r"no completion evidence was written: .*the code block opened in line \d+")

    def test_a_private_task_shows_no_text(self):
        mark_private(self.root, self.path.relative_to(self.root).as_posix())
        for out in (self.lliki("context"), self.lliki("context", "--json")):
            self.assertNotIn("Real goal", out)


if __name__ == "__main__":
    unittest.main()
