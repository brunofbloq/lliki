"""Completion evidence written by ``task complete`` (DEC-062)."""
from __future__ import annotations

import json
import re
import runpy
import sys
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import completion, verify

from test_verify import VerifyCase
from wp03_support import IsolatedHome, git, run

PY = sys.executable


class EvidenceCase(VerifyCase):
    def task_file(self, number=1):
        return next((self.root / "wiki" / "tasks").glob(f"TASK-{number:03d}*.md"))

    def text(self):
        return self.task_file().read_text(encoding="utf-8")

    def head(self):
        return git(self.root, "rev-parse", "HEAD").stdout.strip()

    def commit(self, message="work"):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", message)
        return self.head()

    def moved(self):
        return json.loads(self.lliki("task", "verify", "status", "TASK-001", "--json"))["evidence"]


class CompleteTests(EvidenceCase):
    def test_range_files_hashes_and_checks(self):
        start = self.head()
        self.lliki("task", "start", "TASK-001")
        self.assertIn(f'base_commit: "{start[:12]}"', self.text())
        self.write("src/other.py", "x = 2\n")
        self.commit("one")
        self.write("src/new.py", "y = 1\n")
        end = self.commit("two")
        self.record(PY, "-m", "unittest", "tests.test_mod", options=("--shared",))
        self.lliki("task", "complete", "TASK-001", "--not-verified", "Windows")
        text = self.text()
        blob = git(self.root, "rev-parse", "HEAD:src/new.py").stdout.strip()
        self.assertIn(f"- Commits: `{start[:12]}` to `{end[:12]}`\n- Files changed: 2, fingerprint `", text)
        self.assertIn(f"  - `src/new.py` @ `{blob[:12]}`\n", text)
        self.assertIn("- Checks: 1 valid (see Recorded checks)\n- Not verified: Windows\n", text)
        self.assertRegex(text, r"tests\.test_mod`: passed, 1 test at `")
        self.assertNotIn("wiki/tasks/", text.split("Completion Evidence")[1])

    def test_uncommitted_new_and_deleted_files(self):
        self.lliki("task", "start", "TASK-001")
        self.write("src/new.py", "y = 1\n")
        (self.root / "src" / "other.py").unlink()
        self.lliki("task", "complete", "TASK-001")
        self.assertIn("with uncommitted changes", self.text())
        self.assertIn("  - `src/other.py` @ `deleted`", self.text())
        self.assertIn("- Checks: none recorded\n- Not verified: not stated", self.text())
        self.commit()
        self.assertEqual(self.moved()["changed"], [])  # committing the same content changes nothing

    def test_hashes_survive_a_squash_merge_and_name_the_file_that_moved_on(self):
        git(self.root, "branch", "-M", "main")
        git(self.root, "checkout", "-qb", "work")
        self.lliki("task", "start", "TASK-001")
        self.write("src/other.py", "x = 2\n")
        self.commit("one")
        self.write("src/mod.py", "def value():\n    return 1  # one\n")
        self.lliki("task", "complete", "TASK-001")
        self.commit("two")
        git(self.root, "checkout", "-q", "main")
        git(self.root, "merge", "-q", "--squash", "work")
        self.commit("squashed")
        self.assertEqual(self.moved()["changed"], [])
        self.write("src/other.py", "x = 3\n")
        self.assertEqual(self.moved()["changed"], ["src/other.py"])
        self.assertIn("1 changed since (src/other.py)", self.lliki("task", "verify", "status", "TASK-001"))
        self.assertNotIn("other.py", self.lliki("doctor"))  # finished work may move on

    def test_private_command_is_not_published(self):
        self.lliki("task", "start", "TASK-001")
        self.record(PY, "-c", "'s3cret-token'")
        self.lliki("task", "complete", "TASK-001")
        self.assertNotIn("s3cret", self.text())
        self.assertIn("1 valid; 1 recorded privately, without a line in this file", self.text())

    def test_a_written_task_file_is_not_an_uncommitted_change(self):
        self.commit("task")
        for command in ("1", "2"):
            self.record(PY, "-c", command, options=("--shared",))
        self.assertEqual(self.text().count(": passed at"), 2)
        self.assertNotIn("uncommitted", self.text())
        self.write("src/other.py", "x = 2\n")
        self.record(PY, "-c", "3", options=("--shared",))
        self.assertEqual(self.text().count("with uncommitted changes"), 1)

    def test_result_section_can_still_be_filled(self):
        self.task_file().write_text(self.text().replace("Do it\n", "# Goal\n\nDo it\n\n# Validation\n\n# Result\n"), encoding="utf-8")
        self.lliki("task", "start", "TASK-001")
        self.record(PY, "-c", "1", options=("--shared",))
        self.lliki("task", "evidence", "add", "TASK-001", "src/mod.py", "--shared")
        self.lliki("task", "complete", "TASK-001", "--result", "Done.")
        self.assertRegex(self.text(), r"# Result\n\nDone\.\n")
        self.assertIn("\n# Completion Evidence\n", self.text())

    def test_warning_when_a_validation_has_no_recorded_check(self):
        self.lliki("append", "TASK-001", "--heading", "Validation", "All tests pass")
        self.lliki("task", "start", "TASK-001")
        self.assertIn("no check is recorded", self.lliki("task", "complete", "TASK-001", "--dry-run"))
        self.record(PY, "-c", "1")
        self.assertNotIn("no check is recorded", self.lliki("task", "complete", "TASK-001"))

    def test_dry_run_repeat_and_reopen(self):
        self.lliki("task", "start", "TASK-001")
        before = self.text()
        self.lliki("task", "complete", "TASK-001", "--dry-run")
        self.assertEqual(self.text(), before)
        self.lliki("task", "complete", "TASK-001", "--not-verified", "macOS")
        done = self.text()
        self.lliki("task", "complete", "TASK-001")
        self.assertEqual(self.text(), done)
        self.lliki("task", "complete", "TASK-001", "--not-verified", "x", code=2)
        self.assertEqual(self.text(), done)
        self.lliki("task", "reopen", "TASK-001")
        self.write("src/other.py", "x = 9\n")
        self.lliki("task", "complete", "TASK-001")
        self.assertEqual(self.text().count("Completion Evidence"), 1)
        self.assertIn("src/other.py", self.text())
        self.assertIn("- Not verified: macOS", self.text())

    def test_saved_commit_outside_this_history(self):
        git(self.root, "branch", "-M", "main")
        self.lliki("task", "start", "TASK-001")
        self.task_file().write_text(re.sub(r'base_commit: ".*"', 'base_commit: "deadbeefdead"', self.text()), encoding="utf-8")
        self.lliki("task", "complete", "TASK-001")
        self.assertIn("(the start commit is gone, so the work is counted from the first commit with the task file)", self.text())


class CaptureTests(EvidenceCase):
    def test_commit_range_uses_the_files_of_that_commit(self):
        start = self.head()
        self.write("src/other.py", "x = 2\n")
        middle = self.commit("one")
        blob = git(self.root, "rev-parse", "HEAD:src/other.py").stdout.strip()
        self.write("src/other.py", "x = 3\n")
        self.write("src/later.py", "")
        self.commit("two")
        out = self.lliki("task", "evidence", "capture", "TASK-001", "--base", start, "--commit", middle, "--not-verified", "nothing else")
        self.assertIn(f"  - `src/other.py` @ `{blob[:12]}`", out)
        self.assertNotIn("later.py", self.text())
        self.assertNotIn("uncommitted", self.text())
        self.assertEqual(self.moved()["changed"], ["src/other.py"])

    def test_refusals_change_nothing(self):
        before = self.text()
        for extra in (("--base", "nope"), ("--commit", "--output=x"), ("--not-verified", "<!-- x -->"), ("--not-verified", "x --!> y")):
            self.lliki("task", "evidence", "capture", "TASK-001", extra[0] + "=" + extra[1], code=2)
        self.lliki("task", "start", "TASK-001")
        before = self.text()
        self.lliki("task", "complete", "TASK-001", "--base", "nope", code=2)
        self.lliki("task", "evidence", "capture", "TASK-001", "--base", "HEAD", "--dry-run")
        self.assertEqual(self.text(), before)

    def test_long_list_is_cut_and_the_export_has_one_line(self):
        for number in range(50):
            self.write(f"src/part{number:02d}.py", str(number))
        self.lliki("task", "evidence", "capture", "TASK-001", "--base", "HEAD")
        self.assertIn(f"  - and {50 - completion.MAX_FILES} more", self.text())
        out = self.lliki("context", "--task", "TASK-001")
        self.assertIn("- Files: 50 files in the completion evidence", out)
        self.assertNotIn("src/part01.py", out)

    def test_test_counts(self):
        self.assertEqual(verify.count_tests("Ran 12 tests in 0.1s\n\nOK\n"), 12)
        self.assertEqual(verify.count_tests("===== 2 failed, 5 passed, 1 skipped in 0.10s =====\n"), 7)
        self.assertEqual(verify.count_tests("5 passed in 0.10s\n"), 5)
        self.assertIsNone(verify.count_tests("done\n"))


class WithoutGitTests(IsolatedHome):
    def test_complete_works_without_a_block(self):
        base = ("--root", str(self.root))
        run("task", "new", "Do it", "--title", "Do it", *base)
        run("task", "start", "TASK-001", *base)
        code, out, err = run("task", "complete", "TASK-001", *base)
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("Completion Evidence", next((self.root / "wiki" / "tasks").glob("TASK-001*.md")).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
