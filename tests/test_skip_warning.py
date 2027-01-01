"""A passed check whose output says it was skipped says so, without copying the output (TASK-151)."""
from __future__ import annotations

import io
import json
import os
import runpy
import sys
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from lliki.core import localstate, testoutput, verify

from test_verify import VerifyCase
from wp03_support import git, run

PY = sys.executable
HINT = testoutput.SKIP_HINT
SHOWN = f"passed ({HINT})"

# One skipping form and one running form of each runner (TASK-151 asks for at least six).
RUNNERS = {
    "go test": ("--- SKIP: TestServer (0.00s)\n", "--- PASS: TestServer (0.00s)\n"),
    "cargo test": ("running 0 tests\n", "running 3 tests\n"),
    "jest": ("  ○ skipped integration\n", "Tests:       1 skipped, 2 passed, 3 total\n"),
    "npm script": ("SKIPPED: TEST_SERVER is not set\n", "3 passed, 1 skipped\n"),
    "make": ("make: Nothing to be done for 'test'.\n", "make[1]: Entering directory '/repo'\n"),
    "ctest": ("No tests were found!!!\n", "100% tests passed, 0 tests failed out of 3\n"),
    "shellcheck": ("SKIP: no shell files given\n", "shellcheck: 3 files checked, no issues\n"),
}


class SkipTextTests(unittest.TestCase):
    def test_each_runner_both_ways(self):
        self.assertGreaterEqual(len(RUNNERS), 6)
        for runner, (skipped, ran) in RUNNERS.items():
            with self.subTest(runner=runner, output="skipped"):
                self.assertEqual(testoutput.skip_hint(skipped), HINT)
            with self.subTest(runner=runner, output="ran"):
                self.assertEqual(testoutput.skip_hint(ran), "")

    def test_forms_that_say_skipped(self):
        for text in (
            "SKIPPED: TEST_SERVER is not set, 0 checks ran\n",
            "SKIPPED: TEST_SERVER is not set, 12 checks not run\n",
            "SKIPPED: postgres 16 not started\n",
            "SKIPPED: x\n12 checks not run\n",
            "SKIPPED: x\npostgres 16 not started\n",
            "SKIP: no database\n",
            "skipped: server down\n",
            "[SKIP] integration tests\n",
            "[SKIPPED]\n",
            "- skipped by configuration\n",
            "--- SKIP: TestFoo (0.00s)\n",
            "  ○ skipped renders the page\n",
            "SKIPPED\n",
            "⚠ SKIPPED: x\n",
            "**SKIPPED**\n",
            "SKIPPED. No server\n",
            "WARNING: SKIPPED\n",
            "no tests executed\n",
            "Skip to main content\n",
            "- skip the cache when it is stale\n",
            "0 checks ran\n",
            "0 tests\n",
            "0 tests.\n",
            "running 0 tests\n",
            "0 tests ran\n",
            "0 tests run\n",
            "0 tests executed\n",
            "0 tests collected\n",
            "0 tests found\n",
            "0 tests were found\n",
            "no tests ran\n",
            "No tests were found!!!\n",
            "nothing to do\n",
            "nothing to check\n",
            "make: Nothing to be done for 'test'.\n",
            "\x1b[33mSKIPPED:\x1b[0m server not set\n",
        ):
            with self.subTest(text=text):
                self.assertEqual(testoutput.skip_hint(text), HINT)

    def test_forms_that_do_not_say_skipped(self):
        for text in (
            "3 passed, 1 skipped in 0.10s\n",
            "0 skipped\n",
            "skipped: 0\n",
            "skipped=0\n",
            "skipped 0\n",
            "0 tests were skipped\n",
            "0 tests skipped\n",
            "we skipped 0 tests\n",
            "100% tests passed, 0 tests failed out of 3\n",
            "skip.py\n",
            "tests/test_skip.py\n",
            "skip-tests.sh\n",
            "skipped_results.txt\n",
            "The suite skipped nothing; 3 tests ran.\n",
            "1 test was skipped by the runner\n",
            "the word skip appears in a sentence\n",
            "ok\ndone\n",
            "",
        ):
            with self.subTest(text=text):
                self.assertEqual(testoutput.skip_hint(text), "")

    def test_false_hints_from_normal_runs(self):
        for text in (
            # review-151-1.md, must-fix 1 and its fix
            "test result: ok. 12 passed; 0 failed\nrunning 0 tests\n",
            "--- SKIP: TestX\n--- PASS: TestY\nPASS\nok pkg 0.1s\n",
            "✓ passes a case\n○ skipped another case\n",
            "[ 0 tests aborted ]\n",
            "make[1]: Nothing to be done for 'all'.\n12 checks passed\n",
            "Skipped: 1\n",
            "# skipped 1\n",
            "Skipped 4 files\n",
            "skipped: none\n",
            "0 check failures\n",
            "0 tests timed out\n",
            "0 checks need attention\n",
            # route-151.md
            "skipped 2 of 14 files, 12 checked\n",
            "SKIPPED: x\n12 tests, 0 failures\n",
            "SKIPPED: x\n[ 12 tests successful ]\n",
            "SKIPPED: x\nPassed: 4\n",
            "SKIPPED: x\n# pass 12\n",
            "SKIPPED: x\n100% tests passed, 0 tests failed out of 3\n",
            "SKIPPED: x\nAll tests passed\n",
            "SKIPPED: x\n5 passing (12ms)\n",
            "SKIPPED: x\n12 ok\n",
        ):
            with self.subTest(text=text):
                self.assertEqual(testoutput.skip_hint(text), "")

    def test_reading_is_bounded_and_fast_on_long_lines(self):
        for text in ("x" * 65536, "-" * 65536 + "SKIP", "SKIPPED: " + "x" * 65536,
                     "SKIPPED" + " " * 65536, "SKIPPED" + "\t" * 65536,
                     "[" * 65536 + "SKIPPED", "\x1b[33mSKIPPED\x1b[0m" + " " * 65536,
                     "SKIPPED" + "x" * (1024 * 1024),
                     "0 tests " + "y" * 65536, "0 tests" + " " * 65536,
                     "no tests ran " + "z" * 65536):
            with self.subTest(start=text[:12]):
                began = time.monotonic()
                testoutput.skip_hint(text)
                self.assertLess(time.monotonic() - began, 0.1)

    def test_spaces_after_skipped_still_give_the_hint(self):
        self.assertEqual(testoutput.skip_hint("SKIPPED" + " " * 65536), HINT)
        self.assertEqual(testoutput.skip_hint("SKIPPED" + "\t" * 65536), HINT)
        self.assertEqual(testoutput.skip_hint("\x1b[33mSKIPPED\x1b[0m" + " " * 65536), HINT)

    def test_only_the_first_and_last_windows_are_read(self):
        middle = "a\n" * 40000 + "SKIPPED: far in the middle\n" + "b\n" * 40000
        self.assertEqual(testoutput.skip_hint(middle), "")
        self.assertEqual(testoutput.skip_hint("SKIPPED: at the start\n" + "a\n" * 40000 + "b\n" * 40000), HINT)
        self.assertEqual(testoutput.skip_hint("a\n" * 40000 + "b\n" * 40000 + "SKIPPED: at the end\n"), HINT)


class SkipWarningCase(VerifyCase):
    def prints(self, text, *more, **kwargs):
        """Record a program that prints ``text`` and exits with 0."""
        self.write("printed.txt", text)
        return self.record(PY, "-c", "print(open('printed.txt', encoding='utf-8').read(), end='')", *more, **kwargs)

    def task_text(self):
        return next((self.root / "wiki" / "tasks").glob("TASK-001*.md")).read_text(encoding="utf-8")


class RecordedSkipTests(SkipWarningCase):
    def test_result_stays_passed_and_the_record_says_it_in_fixed_words(self):
        data = self.prints("SKIPPED: TEST_SERVER is not set, 0 checks ran\n")
        check = data["check"]
        self.assertTrue(data["ok"])
        self.assertEqual((check["result"], check["state"], check["exit_code"], check["tests"], check["reason"]),
                         ("passed", "valid", 0, None, None))
        self.assertEqual(check["skip_hint"], HINT)
        self.assertEqual(data["output_tail"], "")
        self.assertIn(SHOWN, self.lliki("task", "verify", "status", "TASK-001"))

        stored = self.stored()[0]
        self.assertEqual((stored["result"], stored["skip_hint"], stored["reason"]), ("passed", HINT, None))

    def test_only_when_no_test_summary_was_read(self):
        for text, tests, reason, hint in (
            ("SKIPPED: x\nRan 1 test in 0.001s\n\nOK\n", 1, None, None),
            ("SKIPPED: x\n1 passed in 0.10s\n", 1, None, None),
            ("SKIPPED: x\nRan 1 test in 0.001s\n\nOK (skipped=1)\n", 1, "1 skipped", None),
            ("SKIPPED: x\n", None, None, HINT),
        ):
            with self.subTest(text=text):
                check = self.prints(text)["check"]
                self.assertEqual((check["result"], check["tests"], check["reason"], check.get("skip_hint")),
                                 ("passed", tests, reason, hint))

    def test_failed_check_has_no_hint(self):
        self.write("printed.txt", "SKIPPED: x\n")
        data = self.record(PY, "-c", "print(open('printed.txt', encoding='utf-8').read(), end=''); raise SystemExit(1)",
                           code=1)
        self.assertEqual((data["check"]["result"], data["check"].get("skip_hint")), ("failed", None))

    def test_every_reader_shows_the_hint(self):
        self.lliki("task", "start", "TASK-001")
        self.prints("SKIPPED: TEST_SERVER is not set\n", options=("--shared",))
        self.assertIn(SHOWN, self.task_text())
        self.assertIn(SHOWN, self.lliki("task", "verify", "status", "TASK-001"))
        status = json.loads(self.lliki("task", "verify", "status", "TASK-001", "--json"))
        self.assertEqual(status["checks"][0]["skip_hint"], HINT)
        self.assertIn("1 says skipped", self.lliki("task", "show", "TASK-001"))
        shown = json.loads(self.lliki("task", "show", "TASK-001", "--json"))
        self.assertIn("1 recorded check: 1 valid (1 says skipped)", shown["checks"])
        export = json.loads(self.lliki("context", "--task", "TASK-001", "--format", "json"))
        self.assertIn("1 says skipped", export["checks"]["summary"])
        self.assertIn("1 says skipped", self.lliki("context"))
        routing = json.loads(self.lliki("context", "--json"))
        self.assertEqual(routing["work"]["checks"]["skipped"], 1)
        self.assertIn("1 valid (need no rerun; not a review), 1 says skipped", self.lliki("context"))
        self.assertIn(SHOWN, self.lliki("task", "verify", "rerun", "TASK-001", "--all", "--yes"))
        self.assertIn(HINT, self.lliki("task", "summary", "TASK-001", "--base", "HEAD"))
        self.lliki("task", "complete", "TASK-001")
        text = self.task_text()
        self.assertIn("1 check (" + HINT + ")", text)
        self.assertIn(HINT, text)

    def test_the_context_view_is_unchanged_without_such_a_check(self):
        self.lliki("task", "start", "TASK-001")
        self.assertIn("Checks: none recorded on this machine\n", self.lliki("context"))
        self.record("git", "--version")
        out = self.lliki("context")
        self.assertIn("Checks: 1 valid (need no rerun; not a review)\n", out)
        self.assertNotIn("says skipped", out)
        self.assertNotIn("skipped", json.loads(self.lliki("context", "--json"))["work"]["checks"])

    def test_the_shared_warning_survives_a_fresh_clone(self):
        secret = "s3cret-token-value"
        self.lliki("task", "start", "TASK-001")
        self.prints("SKIPPED: " + secret + "\n", options=("--shared",))
        self.lliki("task", "complete", "TASK-001", "--not-verified", "nothing")
        git(self.root, "add", "-A")
        committed = git(self.root, "commit", "-qm", "record the shared skip check")
        self.assertEqual(committed.returncode, 0, committed.stderr)

        clone = self.root.parent / "fresh-clone"
        cloned = git(self.root, "clone", "-q", str(self.root), str(clone))
        self.assertEqual(cloned.returncode, 0, cloned.stderr)
        text = next((clone / "wiki" / "tasks").glob("TASK-001*.md")).read_text(encoding="utf-8")
        self.assertIn(SHOWN, text)  # the shared line in the task file
        self.assertIn("1 check (" + HINT + ")", text)  # the completion evidence
        self.assertNotIn(secret, text)
        # A reader in the clone gets the task file, with the shared line and completion evidence.
        code, out, err = run("context", "--task", "TASK-001", "--format", "markdown", "--root", str(clone))
        self.assertEqual(code, 0, out + err)
        self.assertIn(SHOWN, out)
        self.assertIn("1 check (" + HINT + ")", out)

    def test_text_output_of_run_names_the_hint_and_exits_0(self):
        self.write("printed.txt", "SKIPPED: TEST_SERVER is not set\n")
        out = self.lliki("task", "verify", "run", "TASK-001", "--", PY, "-c",
                         "print(open('printed.txt', encoding='utf-8').read(), end='')")
        self.assertIn(SHOWN, out)

    def test_the_output_line_is_never_copied(self):
        secret = "s3cret-token-value"
        self.lliki("task", "start", "TASK-001")
        self.prints("SKIPPED: " + secret + "\n", options=("--shared",))
        self.assertNotIn(secret, json.dumps(self.stored()))
        self.assertNotIn(secret, self.task_text())
        self.assertNotIn(secret, self.lliki("task", "verify", "status", "TASK-001"))
        self.assertNotIn(secret, self.lliki("task", "verify", "status", "TASK-001", "--json"))
        self.assertNotIn(secret, self.lliki("task", "summary", "TASK-001", "--base", "HEAD"))
        self.assertNotIn(secret, self.lliki("task", "verify", "run", "TASK-001", "--json", "--", PY, "-c",
                                            "print(open('printed.txt', encoding='utf-8').read(), end='')"))

    def test_an_older_record_has_no_hint_and_stays_readable(self):
        self.prints("SKIPPED: x\n")
        old = {key: value for key, value in self.stored()[0].items() if key not in ("reason", "skip_hint")}
        localstate.write(self.root, verify.VERIFY, "TASK-001", {"task_id": "TASK-001", "checks": [old]})
        status = json.loads(self.lliki("task", "verify", "status", "TASK-001", "--json"))
        check = status["checks"][0]
        self.assertEqual((check["state"], check["result"], check.get("reason"), check.get("skip_hint")),
                         ("valid", "passed", None, None))
        self.assertNotIn(HINT, self.lliki("task", "verify", "status", "TASK-001"))
        self.assertEqual(verify.skip_text(check), "")
        self.assertFalse(verify.says_skipped(check))
        self.assertNotIn("says skipped", self.lliki("context"))
        self.assertNotIn("says skipped", self.lliki("task", "show", "TASK-001"))
        self.assertNotIn("says skipped", self.lliki("status"))

        # A record written by 1.4.0 of a run whose tests were all skipped has no reason field:
        # nothing says skipped, and nothing is invented.
        self.prints("Ran 2 tests in 0.001s\n\nOK (skipped=2)\n")
        old = {key: value for key, value in self.stored()[0].items() if key not in ("reason", "skip_hint")}
        localstate.write(self.root, verify.VERIFY, "TASK-001", {"task_id": "TASK-001", "checks": [old]})
        check = json.loads(self.lliki("task", "verify", "status", "TASK-001", "--json"))["checks"][0]
        self.assertEqual((check["state"], check["result"], check.get("reason")), ("valid", "passed", None))
        self.assertFalse(verify.says_skipped(check))
        self.assertNotIn("says skipped", self.lliki("status"))


class AllSkippedTests(SkipWarningCase):
    """A run in which every counted test was skipped says so in every count line (DEC-077)."""

    UNITTEST_ALL = "Ran 2 tests in 0.001s\n\nOK (skipped=2)\n"
    UNITTEST_PART = "Ran 2 tests in 0.001s\n\nOK (skipped=1)\n"
    PYTEST_ALL = "3 skipped in 0.01s\n"
    PYTEST_PART = "2 passed, 1 skipped in 0.01s\n"

    def plain(self):
        cwd, out, err = os.getcwd(), io.StringIO(), io.StringIO()
        try:
            os.chdir(self.root)
            with redirect_stdout(out), redirect_stderr(err):
                code = main([])
        finally:
            os.chdir(cwd)
        return code, out.getvalue(), err.getvalue()

    def check(self, text, *, all_skipped, detail):
        if not (self.root / "wiki" / "tasks" / "scratchpad.md").read_text(encoding="utf-8").count("TASK-001"):
            self.lliki("task", "start", "TASK-001")
        data = self.prints(text)
        check = data["check"]
        self.assertEqual(check["state"], "valid")
        self.assertEqual(verify.says_skipped(check), all_skipped)
        self.assertIn(detail, self.lliki("task", "verify", "status", "TASK-001"))

        count = "Checks: 1 recorded, all valid (1 says skipped)" if all_skipped else "Checks: 1 recorded, all valid"
        status = self.lliki("status")
        self.assertIn(count + "\n", status)
        self.assertEqual("The exit code covers only the wiki" in status, all_skipped)
        code, out, err = self.plain()
        self.assertEqual((code, err), (0, ""))
        self.assertIn(count + "\n", out)

        context = self.lliki("context")
        self.assertIn("Checks: 1 valid (need no rerun; not a review)", context)
        self.assertEqual("1 says skipped" in context, all_skipped)
        routing = json.loads(self.lliki("context", "--json"))
        self.assertEqual(routing["work"]["checks"].get("skipped"), 1 if all_skipped else None)

        shown = json.loads(self.lliki("task", "show", "TASK-001", "--json"))
        self.assertEqual("1 says skipped" in shown["checks"], all_skipped)
        self.assertEqual("1 recorded check: 1 valid (1 says skipped)" in shown["checks"], all_skipped)
        export = json.loads(self.lliki("context", "--task", "TASK-001", "--format", "json"))
        self.assertEqual("1 says skipped" in export["checks"]["summary"], all_skipped)

    def test_unittest_all_skipped(self):
        self.check(self.UNITTEST_ALL, all_skipped=True, detail="passed, 2 tests (2 skipped)")

    def test_unittest_partly_skipped_stays_as_it_is(self):
        self.check(self.UNITTEST_PART, all_skipped=False, detail="passed, 2 tests")

    def test_pytest_all_skipped(self):
        self.check(self.PYTEST_ALL, all_skipped=True, detail="passed, 0 tests (3 skipped)")

    def test_pytest_partly_skipped_stays_as_it_is(self):
        self.check(self.PYTEST_PART, all_skipped=False, detail="passed, 2 tests")

    def test_completion_and_shared_line_of_an_all_skipped_run(self):
        self.lliki("task", "start", "TASK-001")
        self.prints(self.UNITTEST_ALL, options=("--shared",))
        self.assertIn("passed, 2 tests (2 skipped)", self.task_text())
        self.assertIn("1 says skipped", self.lliki("context"))
        self.lliki("task", "complete", "TASK-001")
        text = self.task_text()
        self.assertIn("1 check (every counted test was skipped)", text)
        # A shared line only (no local record) counts too.
        self.lliki("task", "reopen", "TASK-001")
        localstate.write(self.root, verify.VERIFY, "TASK-001", {"task_id": "TASK-001", "checks": []})
        self.assertIn("1 says skipped", self.lliki("context"))
        self.assertEqual(json.loads(self.lliki("context", "--json"))["work"]["checks"]["skipped"], 1)


if __name__ == "__main__":
    unittest.main()
