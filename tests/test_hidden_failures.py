"""A recorded check must not say "passed" when the test summary says otherwise (DEC-075)."""
from __future__ import annotations

import io
import json
import os
import runpy
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki import hooks
from lliki.core import capture, localstate, verify

from test_verify import VerifyCase
from wp03_support import git, next_second, run

PY = sys.executable
BASH = shutil.which("bash") if os.name != "nt" else None  # on Windows it can be the one of WSL
needs_bash = unittest.skipUnless(BASH, "needs bash")
FAILING = "import unittest\n\nclass X(unittest.TestCase):\n    def test_x(self):\n        self.fail('no')\n"
RAN = "-" * 70 + "\nRan {} in 0.001s\n\n{}\n"
WHY_FAILED = "exit code 0, but the test summary reports 1 failure"
WHY_NONE = "exit code 0, but the test summary says that no test ran"


class HiddenCase(VerifyCase):
    def setUp(self):
        super().setUp()
        self.write("test_x.py", FAILING)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "failing test")

    def prints(self, text, *more, **kwargs):
        """Record a program that prints ``text`` and exits with 0."""
        self.write("printed.txt", text)
        return self.record(PY, "-c", "print(open('printed.txt', encoding='utf-8').read(), end='')", *more, **kwargs)

    def bash(self, text, *flags, code=1, options=()):
        return self.record(BASH, *flags, "-c", text.replace("python3", PY), code=code, options=options)

    def assert_hidden(self, data, reason, tests):
        check = data["check"]
        self.assertFalse(data["ok"])
        self.assertEqual((check["state"], check["result"], check["exit_code"], check.get("reason"), check["tests"]),
                         ("failed", "failed", 0, reason, tests))
        self.assertNotEqual(data["output_tail"], "")
        self.assertEqual(self.states()[check["number"] - 1], "failed")


class SummaryTests(HiddenCase):
    def test_collection_error_and_large_counts(self):
        from lliki.core.testoutput import read_summary

        self.assert_hidden(self.prints("no tests collected, 1 error in 0.14s\r\n", code=1),
                           "exit code 0, but the test summary reports 1 error", 0)
        self.assertIsNone(read_summary("Ran " + "1" * 5000 + " tests in 0.1s"))
        self.assertIsNone(read_summary("FAILED (errors=" + "1" * 5000 + ")"))
        self.assertFalse(read_summary("Ran 1 test in 0.1s\n\nOK (" + "a" * 30000 + ")").problem)

    def test_capture_preserves_the_last_summary_beyond_the_tail(self):
        for suffix, failed in (("", True), ("1 passed in 0.01s", False)):
            script = ("print('FAILED (failures=1)'); print('x' * 70000); print(" + repr(suffix) + ")")
            ran = capture.run([PY, "-c", script], copy_to=io.BytesIO())
            self.assertEqual(ran.summary_failed, failed)
            self.assertLessEqual(len(ran.output), capture.WINDOW)


    def test_failures_that_the_exit_code_already_shows(self):
        data = self.record(PY, "-m", "unittest", "test_x", code=1)
        self.assertEqual((data["check"]["exit_code"], data["check"].get("reason"), data["warnings"]), (1, None, []))

    @needs_bash
    def test_pipefail_keeps_the_exit_code(self):
        data = self.bash("python3 -m unittest test_x 2>&1 | tail -3", "-o", "pipefail")
        self.assertEqual((data["check"]["exit_code"], data["check"].get("reason")), (1, None))
        self.assertNotIn("can hide a failure", " ".join(data["warnings"]))

    @needs_bash
    def test_shell_that_drops_the_exit_code(self):
        for text, tests in (
            ("python3 -m unittest test_x 2>&1 | tail -3", 1),
            ("python3 -m unittest test_x 2>&1 | tail -1", None),  # only "FAILED (failures=1)" is left
            ("python3 -m unittest test_x; echo done", 1),
            ("python3 -m unittest test_x || true", 1),
        ):
            with self.subTest(text=text):
                data = self.bash(text)
                self.assert_hidden(data, WHY_FAILED, tests)
                self.assertIn("this shell command can hide a failure", " ".join(data["warnings"]))

    def test_no_test_ran(self):
        for text in (RAN.format("0 tests", "OK"), RAN.format("0 tests", "NO TESTS RAN"), "NO TESTS RAN\n",
                     "==== no tests ran in 0.01s ====\n", "no tests ran in 0.01s\n", "3 deselected in 0.01s\n"):
            with self.subTest(text=text):
                self.assert_hidden(self.prints(text, code=1), WHY_NONE, 0)

    def test_failures_in_the_summary_of_each_runner(self):
        for text, reason, tests in (
            (RAN.format("3 tests", "FAILED (failures=2, errors=1, skipped=1)"), "2 failures and 1 error", 3),
            (RAN.format("1 test", "FAILED (unexpected successes=1)"), "1 unexpected success", 1),
            ("==== 1 failed, 2 passed, 1 warning in 65.00s (0:01:05) ====\n", "1 failure", 3),
            ("1 failed, 2 passed, 3 subtests passed in 0.10s\n", "1 failure", 3),
            ("==== 2 errors in 0.10s ====\n", "2 errors", 0),
            ("\x1b[31m\x1b[1m1 failed\x1b[0m, \x1b[32m2 passed\x1b[0m\x1b[31m in 0.10s\x1b[0m\n", "1 failure", 3),
            (RAN.format("1 test", "FAILED (failures=1)") + "coverage: 80%\ndone\n", "1 failure", 1),
        ):
            with self.subTest(text=text):
                self.assert_hidden(self.prints(text, code=1), f"exit code 0, but the test summary reports {reason}", tests)

    def test_output_that_is_no_failure_still_passes(self):
        inner = RAN.format("1 test", "FAILED (failures=1)")
        for text, tests in (
            ("test FAILED as expected\nFAILED\nFAILED tests/a.py::test_b - x\n2 failed attempts\n", None),
            (inner + "1 failed in 0.10s\n" + RAN.format("4 tests", "OK"), 4),
            (inner + "==== 4 passed in 0.10s ====\n", 4),
            (RAN.format("3 tests", "OK (skipped=2)"), 3),
            (RAN.format("6 tests", "OK (expected failures=5)"), 6),
            ("==== 3 passed, 1 xfailed in 0.10s ====\n", 4),
            ("3 passed, 1 skipped, 2 warnings in 0.10s\n", 3),
            ("10 passed, 0 failed in 0.10s\n", 10),
            ("==== 5 tests collected in 0.01s ====\n", None),
            ("3 files checked, 2 errors in 0.2s\n", None),
            ("5 warnings in 0.3s\n", None),
            ("done\n", None),
        ):
            with self.subTest(text=text):
                check = self.prints(text)["check"]
                self.assertEqual((check["state"], check.get("reason"), check["tests"]), ("valid", None, tests))

    def test_a_run_with_only_skipped_tests_passes_and_says_so(self):
        for text, tests, note in ((RAN.format("2 tests", "OK (skipped=2)"), 2, "2 skipped"),
                                  (RAN.format("0 tests", "OK (skipped=1)"), 0, "1 skipped"),
                                  ("==== 2 skipped in 0.01s ====\n", 0, "2 skipped")):
            with self.subTest(text=text):
                check = self.prints(text)["check"]
                self.assertEqual((check["state"], check.get("reason"), check["tests"]), ("valid", note, tests))
        self.assertIn("passed, 0 tests (2 skipped)", self.lliki("task", "verify", "status", "TASK-001"))

    def test_text_printed_before_the_final_summary_stays_before_it(self):
        """Python would hold back standard output, which goes to a file here, until the real summary is out."""
        self.write("test_inner.py", "import unittest\n\nclass I(unittest.TestCase):\n    def test_i(self):\n"
                                    f"        print({RAN.format('1 test', 'FAILED (failures=1)')!r})\n")
        for command in ((PY, "-m", "unittest", "test_inner"),
                        (PY, "-c", "import subprocess, sys; subprocess.run([sys.executable, '-m', 'unittest', 'test_inner'], check=True)")):
            with self.subTest(command=command):
                check = self.record(*command)["check"]
                self.assertEqual((check["state"], check["tests"]), ("valid", 1))


class EveryReaderTests(HiddenCase):
    """The judgement is stored once; nothing reads the exit code again."""

    def hide(self, **kwargs):
        return self.record(PY, "-c", "import subprocess, sys; subprocess.run([sys.executable, '-m', 'unittest', 'test_x'])", **kwargs)

    def task_text(self):
        return next((self.root / "wiki" / "tasks").glob("TASK-001*.md")).read_text(encoding="utf-8")

    def test_shared_line_completion_status_and_summary(self):
        self.lliki("task", "start", "TASK-001")
        self.assert_hidden(self.hide(code=1, options=("--shared",)), WHY_FAILED, 1)
        self.assertRegex(self.task_text(), rf"`: failed, 1 test \({WHY_FAILED}\) at `")
        self.assertIn(WHY_FAILED, self.lliki("task", "verify", "status", "TASK-001"))
        self.lliki("task", "verify", "status", "TASK-001", "--check", code=1)
        self.assertIn(WHY_FAILED, self.lliki("task", "summary", "TASK-001", "--base", "HEAD"))
        before = os.getcwd()
        os.chdir(self.root)
        try:
            self.assertIn("1 failed or outdated", run()[1])
        finally:
            os.chdir(before)
        self.lliki("task", "complete", "TASK-001")
        self.assertIn("- Checks: 1 failed (see Recorded checks)", self.task_text())

    def test_text_output_names_the_reason_and_exits_with_1(self):
        self.write("printed.txt", RAN.format("1 test", "FAILED (failures=1)"))
        out = self.lliki("task", "verify", "run", "TASK-001", "--", PY, "-c", "print(open('printed.txt').read())", code=1)
        self.assertIn("FAILED (failures=1)", out)
        self.assertIn(f"failed, 1 test ({WHY_FAILED})", out)

    def test_rerun_judges_again(self):
        self.hide(code=1)
        self.lliki("task", "verify", "rerun", "TASK-001", "--yes", code=1)
        self.write("test_x.py", FAILING.replace("self.fail('no')", "pass"))
        self.lliki("task", "verify", "rerun", "TASK-001", "--yes")
        self.assertEqual(self.states(), ["valid"])
        self.assertIsNone(self.stored()[0].get("reason"))

    def test_contrast_refuses_a_hidden_failure(self):
        self.hide(code=1)
        self.lliki("task", "verify", "contrast", "TASK-001", "--yes", "--base", "HEAD", code=2)
        self.assertIn("is failed", self.err)

    def test_contrast_sees_a_hidden_failure_on_the_old_code(self):
        git(self.root, "branch", "-f", "main")
        git(self.root, "checkout", "-qb", "feature")
        self.write("src/mod.py", "def value():\n    return 2\n")
        path = self.root / "tests" / "test_mod.py"
        path.write_text(path.read_text(encoding="utf-8").replace("value(), 1", "value(), 2") + "# new\n", encoding="utf-8")
        self.record(PY, "-c", "import subprocess, sys; subprocess.run([sys.executable, '-m', 'unittest', 'tests.test_mod'])")
        data = json.loads(self.lliki("task", "verify", "contrast", "TASK-001", "--json", "--yes", "--base", "main"))
        self.assertEqual(data["counts"], {"fails": 1, "passes": 0, "inconclusive": 0})

    def test_record_of_an_older_version_is_read_and_not_judged_again(self):
        self.suite()
        old = {key: value for key, value in self.stored()[0].items() if key != "reason"}
        localstate.write(self.root, verify.VERIFY, "TASK-001", {"task_id": "TASK-001", "checks": [dict(old, tests=0)]})
        check = json.loads(self.lliki("task", "verify", "status", "TASK-001", "--json"))["checks"][0]
        self.assertEqual((check["state"], check.get("reason"), check["tests"]), ("valid", None, 0))
        self.assertIn("passed, 0 tests, ", self.lliki("task", "verify", "status", "TASK-001"))

    def test_capture_does_not_close_a_failure(self):
        failed = RAN.format("1 test", "FAILED (failures=1)")
        self.assertEqual(capture.record(self.root, "run-tests", 1, failed)["state"], capture.FAILING)
        next_second()  # a pass would count from here on
        self.assertIsNone(capture.record(self.root, "run-tests", 0, failed))
        event = {"tool_name": "Bash", "tool_input": {"command": "run-tests"}, "cwd": str(self.root),
                 "tool_response": {"stdout": failed, "stderr": ""}}
        with mock.patch("sys.stdin", io.StringIO(json.dumps(event))):
            hooks.run_hook("claude-command-passed", self.root)
        self.assertEqual(capture.listing(self.root)["counts"], {"failing": 1, "passed_later": 0, "pass_reported": 0})
        self.assertEqual(capture.record(self.root, "run-tests", 0, "done", known=capture.seen(self.root))["state"], capture.PASSED)


class ShellTextTests(unittest.TestCase):
    """The hint reads text only, so these need no shell."""

    def hides(self, command):
        from lliki.core.testoutput import hides_failure

        return hides_failure(command)

    def test_text_that_can_hide_a_failure(self):
        for text in ("PYTHONPATH=src t; echo done", "t & wait", "bash -c 't | cat'", "t 2>&1 | tail -3", "t |& tail", "t; echo done", "t\necho done", "t || true", "t || :", "set -e; t | tail",
                     "cd x && t; b", "for f in *; do t $f; done", "t | tee log; exit $?", "a; t; exit $?", "t || (echo no; true)",
                     "set -o pipefail; t | tail; echo done"):
            with self.subTest(text=text):
                self.assertIsNotNone(self.hides(["bash", "-c", text]))
        for command in (["sh", "-lc", "t | tail"], ["dash", "-c", "t; b"], ["/bin/zsh", "-c", "t | tail"], ["bash", "-ec", "t || true"],
                        ["env", "A=1", "bash", "-c", "t | tail"], ["cmd", "/c", "t | more"], ["cmd.exe", "/d", "/s", "/c", "t & b"],
                        ["C:\\Windows\\cmd.exe", "/C", "t || ver"], ["pwsh", "-NoProfile", "-Command", "t | Select-Object -Last 3"],
                        ["powershell.exe", "-c", "t; b"]):
            with self.subTest(command=command):
                self.assertIsNotNone(self.hides(command))

    def test_background_job(self):
        for text in ("t & wait $!", 't & wait "$!"', "t & p=$!; wait $p", "t & wait %1", "t & p=$!; echo started; wait ${p}"):
            with self.subTest(text=text):
                self.assertIsNone(self.hides(["bash", "-c", text]))
        for text in ("t &", "t & wait", "t & b", "t & wait; b", "a & b & wait $!", "t & wait $!; echo done", "t & wait $! || true"):
            with self.subTest(text=text):
                self.assertIsNotNone(self.hides(["bash", "-c", text]))

    def test_powershell_assignment(self):
        for text in ("$ErrorActionPreference= 'Stop'; t", "$x='a' + 'b'; t", "$x = 1; t", "$env:A='x'; t"):
            with self.subTest(text=text):
                self.assertIsNone(self.hides(["pwsh", "-c", text]))
        self.assertIsNotNone(self.hides(["pwsh", "-c", "$x='a' + 'b'; t; b"]))
        self.assertIsNotNone(self.hides(["bash", "-c", "A=1 t; b"]))

    def test_text_that_keeps_the_failure(self):
        for text in ("t", "t 2>&1", "t &> log", "a && t", "t;", 'grep "a|b" f', "grep 'a;b' f", "grep '|' f", "grep a\\|b f",
                     "set -o pipefail; t | tail", "set -euo pipefail; t | tail; b", "set -e\na\nt", "cd x || exit 1; t",
                     "cd x || { echo no; exit 1; }; t", "t || (echo no; exit 1)", "t; exit $?", "t; code=$?; b; exit $code",
                     "t | tee log; exit ${PIPESTATUS[0]}", "export A=1; t", "A=1; t", "[[ a || b ]] && t", "t \"$(a | b)\"",
                     "t # a | b", "if a; then t; fi", "python - <<'EOF'\nprint('a|b'); x\ny\nEOF"):
            with self.subTest(text=text):
                self.assertIsNone(self.hides(["bash", "-c", text]))
        for command in (["bash", "-o", "pipefail", "-c", "t | tail"], ["bash", "-euo", "pipefail", "-c", "t | tail; b"], ["bash", "t.sh"],
                        ["python", "-c", "a|b;c"], ["cmd", "/c", 'findstr "a|b" f'], ["cmd", "/c", "a && t"],
                        ["pwsh", "-Command", "Select-String 'a|b' f"], ["pwsh", "-c", "t | b; exit $LASTEXITCODE"], ["pwsh", "-File", "t.ps1"],
                        ["bash"], ["bash", "-c"]):
            with self.subTest(command=command):
                self.assertIsNone(self.hides(command))


class ShellWarningTests(HiddenCase):
    @needs_bash
    def test_warning_does_not_change_the_result(self):
        data = self.bash("echo ok | cat", code=0)
        self.assertTrue(data["ok"])
        self.assertIn("give the test command itself", " ".join(data["warnings"]))
        for text in ('echo "a|b"', "true && echo ok"):
            self.assertNotIn("can hide", " ".join(self.bash(text, code=0)["warnings"]))


if __name__ == "__main__":
    unittest.main()
