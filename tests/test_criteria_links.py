"""Acceptance criteria that the author linked to recorded checks (TASK-141, DEC-085)."""
from __future__ import annotations

import io
import json
import os
import re
import runpy
import time
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import criteria, localstate, verify

from test_verify import PY, VerifyCase
from wp03_support import git, mark_private, run

LIST = "- [ ] Value is one.\n  - nested point\n- [x] Ticked thing.\n- Third `code`.\n- Four.\n"
PASS = (PY, "-c", "print('fine')")
FAIL = (PY, "-c", "raise SystemExit(1)")
SKIP = (PY, "-c", "print('SKIPPED: no database')")
JUDGED = re.compile(r"\b(proven|proved|met|verified|covered|reviewed|satisfied|fulfilled)\b", re.IGNORECASE)


class ParseTests(unittest.TestCase):
    def texts(self, body):
        return [(item.number, item.text, item.open) for item in criteria.parse(body)]

    def test_items(self):
        self.assertEqual(self.texts("Intro\n\n" + LIST), [
            (1, "Value is one. - nested point", True), (2, "Ticked thing.", False), (3, "Third `code`.", True), (4, "Four.", True)])
        self.assertEqual(self.texts("1. a\n2) b\n* [X] c\n+ d"), [(1, "a", True), (2, "b", True), (3, "c", False), (4, "d", True)])
        self.assertEqual(self.texts("only text"), [])

    def test_a_list_in_a_code_block_is_no_criterion(self):
        for block in ("```\n- no\n```", "~~~~ text\n- no\n~~~\n- no\n~~~~", "```\n- no\n``` x\n- no\n````"):
            with self.subTest(block=block):
                self.assertEqual([item[0] for item in self.texts(f"- a\n{block}\n- b")], [1, 2])
                self.assertEqual([item[1] for item in self.texts(f"{block}\n- b")], ["b"])
        # A block that is never closed inside an item ends with the item.
        self.assertEqual(len(self.texts("- a\n  ```\n  x\n- b")), 2)
        self.assertEqual(len(self.texts("- ```\n  x\n- b")), 2)

    def test_a_heading_ends_a_criterion_and_records_of_lliki_are_none(self):
        self.assertEqual(self.texts("- a\n\n## Windows\n\nText.\n\n- b\n  ```\n# no heading\n  ```"), [
            (1, "a", True), (2, "b ``` # no heading ```", True)])
        for name in ("Result", "Validation", "Recorded checks", "Completion Evidence", "Evidence"):
            self.assertEqual(self.texts(f"- a\n\n## {name}\n\n- no\n\n## More\n\n- b"), [(1, "a", True), (2, "b", True)], name)

    def test_the_key_follows_the_text_only(self):
        def key(body):
            return criteria.parse(body)[0].key

        same = key("- [ ] One two.")
        for body in ("- [x] One two.", "3. One\n   two.", "-  One \t two. "):
            self.assertEqual(key(body), same, body)
        for body in ("- One two", "- one two.", "- One two. ", "- One two.\n  - more"):
            self.assertEqual(key(body) == same, body == "- One two. ", body)
        self.assertNotEqual(key("- " + "x" * 5000 + "a"), key("- " + "x" * 5000 + "b"))

    def test_windows_line_ends_and_comments(self):
        text = "# Acceptance Criteria\n\n<!-- - hint -->\n- a\n  b\n- c\n"
        self.assertEqual(criteria.read(text), criteria.read(text.replace("\n", "\r\n")))
        self.assertEqual([item.text for item in criteria.read(text)], ["a b", "c"])
        self.assertEqual(criteria.read("# Goal\n\n- a\n"), [])

    def test_malformed_text_takes_linear_time(self):
        size = 200000
        for body in ("`" * size, "```\n" * size, "- ```\n" * (size // 4), "- " * size, " " * size + "```", "- [ ]" + " " * size,
                     "- same\n" * (size // 4)):
            started = time.monotonic()
            items = criteria.parse(body)
            criteria.resolve(items, [item.key for item in items[:3]])
            self.assertLess(time.monotonic() - started, 5, body[:8])


class LinkCase(VerifyCase):
    def setUp(self):
        super().setUp()
        self.path = next((self.root / "wiki" / "tasks").glob("TASK-001*.md"))
        self.front = self.path.read_bytes()
        self.lliki("task", "start", "TASK-001")
        self.front = self.path.read_bytes()
        self.criteria(LIST)

    def criteria(self, text):
        self.path.write_bytes(self.front + b"\n# Acceptance Criteria\n\n" + text.encode("utf-8"))

    def link(self, *numbers, command=PASS, options=(), code=0):
        chosen = [part for number in numbers for part in ("--for", str(number))]
        return self.record(*command, options=("--watch", "src/mod.py", *chosen, *options), code=code)

    def status(self):
        return json.loads(self.lliki("task", "verify", "status", "TASK-001", "--json"))

    def rows(self):
        return [(row["number"], row["state"], row["checks"]) for row in self.status()["criteria"]]

    def context(self, *extra):
        return self.lliki("context", *extra)

    def summary(self, *extra):
        return self.lliki("task", "summary", "TASK-001", *extra)


class RunTests(LinkCase):
    def test_a_wrong_number_stops_before_the_command(self):
        with mock.patch.object(verify, "execute", side_effect=AssertionError("started")):
            for number in ("0", "-1", "5", "99999999999999999999"):
                self.lliki(
                    "task", "verify", "run", "TASK-001", "--for", "1", "--for", number, "--", *PASS, code=2)
                self.assertIn("from 1 to 4", self.err)
            for number in ("x", "1,2", ""):
                with self.assertRaises(SystemExit) as stopped, redirect_stderr(io.StringIO()):
                    run("task", "verify", "run", "TASK-001", "--root", str(self.root), "--for", number, "--", *PASS)
                self.assertEqual(stopped.exception.code, 2)
            self.criteria("No list.\n")
            self.lliki("task", "verify", "run", "TASK-001", "--for", "1", "--", *PASS, code=2)
            self.assertIn("no list of acceptance criteria", self.err)
            self.criteria("- same\n- other\n- [x] same\n")
            self.lliki("task", "verify", "run", "TASK-001", "--for", "3", "--", *PASS, code=2)
            self.assertIn("criteria 1, 3 of TASK-001 have the same text", self.err)
        self.assertEqual(self.status()["checks"], [])

    def test_several_criteria_and_several_checks(self):
        data = self.link(4, 1, 4)
        self.assertEqual((data["check"]["criteria"], data["check"]["criteria_lost"]), ([1, 4], 0))
        self.link(1, command=FAIL, code=1)
        self.assertEqual(self.rows(), [(1, "failed", [1, 2]), (2, None, []), (3, None, []), (4, "valid", [1])])

    def test_run_says_which_criterion_was_linked(self):
        out = self.lliki("task", "verify", "run", "TASK-001", "--for", "3", "--", *PASS)
        self.assertIn("linked by the author to criterion 3\n   criterion 3: Third `code`.\n", out)

    def test_the_same_command_keeps_its_links_until_a_new_for(self):
        self.link(1)
        self.link()
        self.assertEqual(self.rows()[0], (1, "valid", [1]))
        self.link(2)
        self.assertEqual([row[1] for row in self.rows()], [None, "valid", None, None])

    def test_rerun_keeps_the_links(self):
        self.link(1)
        self.link(3, command=FAIL, code=1)
        before = self.rows()
        self.lliki("task", "verify", "rerun", "TASK-001", "--yes", code=1)
        self.assertEqual(self.rows(), before)
        self.lliki("task", "verify", "rerun", "TASK-001", "--all", "--yes", code=1)
        self.assertEqual(self.rows(), before)
        self.assertEqual(self.states(), ["valid", "failed"])


class ChangedTextTests(LinkCase):
    def test_moved_and_ticked_criteria_keep_their_link(self):
        self.link(1)
        self.link(4, command=FAIL, code=1)
        self.criteria("- New one.\n- [x] Four.\n- [x] Value is one.\n  - nested\n    point\n")
        self.assertEqual(self.rows(), [(1, None, []), (2, "failed", [2]), (3, "valid", [1])])
        self.path.write_bytes(self.path.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(self.rows(), [(1, None, []), (2, "failed", [2]), (3, "valid", [1])])

    def test_a_changed_removed_or_doubled_criterion_has_no_link(self):
        self.link(4)
        for text in (LIST.replace("Four.", "Four!"), LIST.replace("- Four.\n", ""), LIST + "- Four.\n", "No list.\n"):
            with self.subTest(text=text):
                self.criteria(text)
                data = self.status()
                self.assertEqual([row["number"] for row in data["criteria"] if row["checks"]], [])
                self.assertEqual((data["checks"][0]["criteria"], data["checks"][0]["criteria_lost"]), ([], 1))
                self.assertIn("1 link to a criterion is gone", self.lliki("task", "verify", "status", "TASK-001"))
                self.assertIn("1 link to a criterion is gone", self.summary())
        self.criteria(LIST.replace("Four.", "Four!"))
        self.assertIn("- [no check] Four!", self.context())
        self.assertIn("- no check: 4. Four!", self.summary())
        self.lliki("task", "verify", "rerun", "TASK-001", "--all", "--yes")
        self.assertEqual(self.status()["checks"][0]["criteria_lost"], 1)


class ReaderTests(LinkCase):
    def test_nothing_is_added_without_a_link(self):
        self.link()
        out = self.context()
        self.assertIn("Open criteria: 3 of 4\n- Value is one. - nested point\n- Third `code`.\n- Four.\n", out)
        for word in ("linked", "no check", "[check"):
            self.assertNotIn(word, out)
        self.assertNotIn("linked", json.loads(self.context("--json"))["work"]["criteria"])
        page = self.summary()
        self.assertNotIn("**Acceptance criteria**", page)
        self.assertIn("- 4 of 4 acceptance criteria without a check that the author linked on this machine\n", page)
        self.assertNotIn("criteri", self.lliki("task", "verify", "status", "TASK-001"))

    def test_a_task_without_a_list(self):
        self.criteria("Just text.\n")
        self.link()
        self.assertIn("Open criteria: none written\n", self.context())
        self.assertNotIn("criteri", self.summary())
        self.assertEqual(self.status()["criteria"], [])

    def test_each_state_is_shown_at_the_criterion(self):
        self.link(1)
        self.link(3, command=SKIP)
        self.link(4, command=FAIL, code=1)
        out = self.context()
        self.assertIn("Open criteria: 3 of 4 (checks linked by the author, all 4: 1 failed, 1 says skipped, 1 valid, 1 no check; "
                      "`lliki task verify status TASK-001", out)
        self.assertIn("- [check valid] Value is one. - nested point\n- [check says skipped] Third `code`.\n- [check failed] Four.\n", out)
        page = self.summary()
        self.assertLess(page.index("- check failed: 4. Four. (linked by the author: `"), page.index("- check says skipped: 3. Third"))
        self.assertLess(page.index("- check says skipped: 3. Third"), page.index("- no check: 2. Ticked thing.\n"))
        self.assertLess(page.index("- no check: 2. Ticked thing.\n"), page.index("- check valid: 1. Value is one."))
        self.write("src/mod.py", "def value():\n    return 2\n")
        self.assertIn("- [check outdated] Value is one.", self.context())
        self.assertIn("- check outdated: 1. Value is one.", self.summary())
        self.assertEqual([row[1] for row in self.rows()], ["outdated", None, "outdated", "failed"])

    def test_no_word_calls_a_criterion_done(self):
        for number, command, code in ((1, PASS, 0), (3, SKIP, 0), (4, FAIL, 1)):
            self.link(number, command=command, code=code)
        for out in (self.context(), self.summary(), self.lliki("task", "verify", "status", "TASK-001")):
            self.assertIn("linked by the author", out)
            self.assertIsNone(JUDGED.search(out.replace(verify.SCOPE_NOTE, "")), out)  # the note is about files

    def test_a_hidden_criterion_without_a_passed_check_is_counted(self):
        self.criteria("".join(f"- Number {number}.\n" for number in range(1, 9)) + "- [x] Done.\n")
        self.link(*range(1, 6))
        self.link(7, command=FAIL, code=1)
        out = self.context()
        self.assertIn("Open criteria: 8 of 9 (checks linked by the author, all 9: 1 failed, 5 valid, 3 no check; `lliki task verify status", out)
        self.assertIn("- 3 more: ", out)
        self.assertIn("Criteria without a linked check: 6, 8, 9 (of 9, counted from the top)\n", self.lliki("task", "verify", "status", "TASK-001"))
        self.criteria("- Number 1.\n- [x] Number 2.\n")
        self.assertIn("all 2: 2 valid)\n", self.context())  # nothing hidden needs attention, so no command

    def test_a_failed_link_is_never_cut_from_the_page(self):
        self.criteria("".join(f"- Number {number}.\n" for number in range(1, 31)))
        self.link(*range(1, 13), command=FAIL, code=1)
        page = self.summary()
        self.assertEqual(page.count("- check failed: "), 12)
        self.assertEqual(page.count("- no check: "), 8)
        self.assertIn("- and 10 more\n", page)
        self.assertEqual(len(json.loads(self.summary("--json"))["criteria"]), 30)

    def test_long_text_is_cut_and_the_mark_is_kept(self):
        self.criteria("- " + "word " * 400 + "end\n")
        self.link(1)
        line = next(line for line in self.context().split("\n") if line.startswith("- [check valid]"))
        self.assertTrue(line.endswith("[cut]"))
        self.assertLess(len(line), 200)
        self.assertIn("[cut] (linked by the author: `", self.summary())

    def test_json(self):
        self.link(1)
        data = json.loads(self.context("--json"))["work"]["criteria"]
        self.assertEqual((data["open"], data["total"], data["items"][1]), (3, 4, "Third `code`."))
        self.assertEqual(data["linked"]["items"], ["valid", None, None])
        self.assertEqual(data["linked"]["counts"], {"failed": 0, "outdated": 0, "skipped": 0, "valid": 1, "none": 3})
        row = json.loads(self.summary("--json"))["criteria"][0]
        self.assertEqual(row, {"number": 1, "open": True, "checks": [1], "state": "valid", "text": "Value is one. - nested point"})

    def test_the_notes_of_task_complete(self):
        self.link(1, options=("--shared",))
        self.link(1, command=(*PASS, "x"))
        out = self.lliki("task", "complete", "TASK-001", "--not-verified", "nothing", "--result", "- Done.")
        self.assertEqual(self.rows()[3], (4, None, []))
        self.assertEqual(len(self.rows()), 4)
        self.assertIn("  - 3 of 4 acceptance criteria without a check that the author linked on this machine\n", out)


class RecordTests(LinkCase):
    def test_the_record_holds_no_text(self):
        self.link(1)
        stored = self.stored()[0]["criteria"]
        self.assertEqual(stored, [criteria.read(self.path.read_bytes().decode("utf-8"))[0].key])
        self.assertNotIn("nested point", json.dumps(self.stored()))

    def test_a_record_of_an_older_version_has_no_link(self):
        self.link(1)
        old = [{key: value for key, value in check.items() if key != "criteria"} for check in self.stored()]
        localstate.write(self.root, verify.VERIFY, "TASK-001", {"task_id": "TASK-001", "checks": old})
        data = self.status()
        self.assertEqual((data["checks"][0]["state"], data["checks"][0]["criteria"], data["checks"][0]["criteria_lost"]), ("valid", [], 0))

    def test_a_damaged_link_is_said_and_nothing_is_overwritten(self):
        self.link(1)
        good = self.stored()
        for value in (None, "x", {}, [1], [None], ["short"], [[]], ["A" * 64], ["0" * 64 + "\n"]):
            with self.subTest(value=value):
                bad = {"task_id": "TASK-001", "checks": [dict(good[0], criteria=value)]}
                localstate.write(self.root, verify.VERIFY, "TASK-001", bad)
                self.lliki("task", "verify", "status", "TASK-001", code=2)
                self.assertIn("its criteria has the wrong type", self.err)
                self.lliki("task", "verify", "run", "TASK-001", "--for", "1", "--", *PASS, code=2)
                out = self.context()
                self.assertIn("the recorded checks cannot be read", out)
                self.assertNotIn("no check]", out)
                self.assertEqual(self.stored(), bad["checks"])

    def test_the_shared_line_says_nothing_about_a_link(self):
        self.link(options=("--shared",))
        plain = self.path.read_bytes()
        self.link(1, options=("--shared",))
        self.assertEqual(re.sub(rb"at `\w+`", b"", self.path.read_bytes()), re.sub(rb"at `\w+`", b"", plain))
        self.assertEqual(self.rows()[0][1], "valid")  # the block below the criteria is not a part of the last one

    def test_a_private_task_shows_no_criterion(self):
        mark_private(self.root, self.path.relative_to(self.root).as_posix())
        out = self.lliki("task", "verify", "run", "TASK-001", "--for", "1", "--", *PASS)
        out += self.lliki("task", "verify", "status", "TASK-001", "--json") + self.context() + self.context("--json")
        self.assertNotIn("Value is one", out)
        self.assertNotIn("linked", json.loads(self.context("--json"))["work"]["criteria"])

    def test_another_worktree_sees_the_links(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "criteria")
        self.link(1)
        other = self.root.parent / "other"
        self.assertEqual(git(self.root, "worktree", "add", "-q", str(other)).returncode, 0)
        before = os.getcwd()
        os.chdir(other)
        try:
            code, out, err = run("context")
        finally:
            os.chdir(before)
        self.assertEqual(code, 0, err)
        self.assertIn("- [check valid] Value is one.", out)


if __name__ == "__main__":
    unittest.main()
