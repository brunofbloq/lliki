"""Change summary, allowed paths and the contrast run (DEC-060, DEC-061)."""
from __future__ import annotations

import json
import os
import runpy
import sys
import unittest
from unittest import mock
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import change, contrast, verify

from test_verify import VerifyCase
from wp03_support import git, mark_private

PY = sys.executable
OLD = "def value():\n    return 1\n"
NEW = "def value():\n    return 2\n\n\ndef added():\n    return 3\n"
TESTS = '''import sys, unittest
sys.path.insert(0, "src")
import mod

class T(unittest.TestCase):
    def test_value(self):
        self.assertEqual(mod.value(), 2)

    def test_type(self):
        """A test with a description."""
        self.assertIsInstance(mod.value(), int)

    def test_added(self):
        self.assertEqual(mod.added(), 3)
'''


class ChangeCase(VerifyCase):
    def setUp(self):
        super().setUp()
        git(self.root, "branch", "-M", "main")
        git(self.root, "checkout", "-qb", "work")
        self.write("src/mod.py", NEW)
        self.write("tests/test_mod.py", TESTS)

    def task_file(self):
        return next((self.root / "wiki" / "tasks").glob("TASK-001*.md"))

    def contrast(self, *argv, code=0):
        out = self.lliki("task", "verify", "contrast", "TASK-001", "--json", "--yes", *argv, code=code)
        return json.loads(out) if code == 0 else None


class SummaryTests(ChangeCase):
    def test_gaps_then_a_recorded_check(self):
        text = self.lliki("task", "summary", "TASK-001")
        self.assertIn("## TASK-001: Do it", text)
        self.assertIn("No check is recorded on this machine", text)
        self.assertIn("2 changed (+", text)
        self.assertNotIn("Outside the paths", text)
        self.suite()
        text = self.lliki("task", "summary", "TASK-001")
        self.assertIn("- valid: `", text)
        self.assertNotIn("Missing or open", text)
        self.write("src/mod.py", OLD)
        text = self.lliki("task", "summary", "TASK-001")
        self.assertIn("- outdated: `", text)
        self.assertIn("passed before the code they read changed", text)

    def test_goal_decisions_and_open_issues(self):
        self.lliki("decisions", "new", "--title", "Two, not one")
        self.lliki("issues", "new", "--title", "Slow start", "--reproduce", "run it")
        self.task_file().write_text(self.task_file().read_text(encoding="utf-8").replace(
            "Do it\n", "# Goal\n\nReturn two.\n\nMore text.\n\n# Context\n\nDEC-001 and KI-001 apply.\n"), encoding="utf-8")
        text = self.lliki("task", "summary", "TASK-001")
        self.assertIn("\n\nReturn two.\n\n**Decisions that apply**\n\n- DEC-001: Two, not one\n", text)
        self.assertNotIn("More text", text)
        self.assertIn("- Open issue KI-001: Slow start", text)
        for name in ("decisions.md", "tasks/known-issues.md"):
            path = self.root / "wiki" / name
            old = path.read_text(encoding="utf-8")
            front, body = old.split("---\n", 2)[1:] if old.startswith("---\n") else ("", old)
            path.write_text(f"---\n{front}private: true\n---\n{body}", encoding="utf-8")
        text = self.lliki("task", "summary", "TASK-001")
        self.assertNotIn("Two, not one", text)
        self.assertNotIn("Slow start", text)

    def test_files_outside_the_allowed_paths(self):
        path = self.task_file()
        path.write_text(path.read_text(encoding="utf-8") + "\n## Allowed Paths\n\n- `src/mod.py` and `tests/`\n", encoding="utf-8")
        self.assertNotIn("Outside the paths", self.lliki("task", "summary", "TASK-001"))
        self.write("src/other.py", "x = 2\n")
        self.write("new.txt", "")
        data = json.loads(self.lliki("task", "summary", "TASK-001", "--json"))
        self.assertEqual(data["outside"], ["new.txt", "src/other.py"])
        self.assertEqual(data["allowed_paths"], ["src/mod.py", "tests/"])

    def test_committed_and_uncommitted_changes_count_the_same(self):
        self.write("deleted.txt", "x\n")
        before = json.loads(self.lliki("task", "summary", "TASK-001", "--json"))["files"]
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "work")
        after = json.loads(self.lliki("task", "summary", "TASK-001", "--json", "--base", "main"))["files"]
        self.assertEqual(before, after)

    def test_summary_runs_nothing_and_fits_on_a_screen(self):
        for number in range(30):
            self.write(f"src/extra{number}.py", "")
        path = self.task_file()
        path.write_text(path.read_text(encoding="utf-8") + "\n## Allowed Paths\n\n- `docs/`\n", encoding="utf-8")
        with mock.patch.object(verify, "execute", side_effect=AssertionError("started")):
            text = self.lliki("task", "summary", "TASK-001")
        self.assertLess(len(text.splitlines()), 45)
        self.assertIn("more", text)

    def test_private_task_and_unknown_base_are_refused(self):
        self.lliki("task", "summary", "TASK-001", "--base", "nope", code=2)
        self.lliki("task", "summary", "TASK-001", "--base=--output=x", code=2)
        self.lliki("task", "new", "x", "--title", "Hidden")
        mark_private(self.root, "wiki/tasks/TASK-002-hidden.md")
        self.lliki("task", "summary", "TASK-002", code=2)


class AllowedPathTests(unittest.TestCase):
    def test_patterns(self):
        for pattern, inside, outside in (
            ("src/auth", ["src/auth", "src/auth/a/b.py"], ["src/authority.py", "x/src/auth"]),
            ("src/auth/", ["src/auth/a.py"], ["src/a.py"]),
            ("src/*.py", ["src/a.py"], ["src/a/b.py", "src/apy"]),
            ("tests/**/*.py", ["tests/a.py", "tests/a/b.py"], ["tests/a.txt"]),
            ("**/x.md", ["x.md", "a/b/x.md"], ["a/xx.md"]),
        ):
            with self.subTest(pattern=pattern):
                self.assertEqual(change.outside(inside + outside, [pattern]), outside)

    def test_record_files_are_always_allowed(self):
        self.assertEqual(change.outside(["wiki/tasks/a.md", "wiki/decisions.md", "wiki/docs/a.md"], ["src"]), ["wiki/docs/a.md"])

    def test_test_files_by_name(self):
        for path in ("tests/data.json", "a/__tests__/x.js", "test_a.py", "a/a_test.go", "src/a.test.ts", "a.spec.js", "src/ATest.java"):
            self.assertTrue(change.is_test(path), path)
        for path in ("src/a.py", "src/contest.py", "latest.py", "docs/testing.md", "src/attest.go"):
            self.assertFalse(change.is_test(path), path)


class ContrastTests(ChangeCase):
    def test_each_new_test_is_tried_on_the_old_code(self):
        self.suite()
        before = {name: (self.root / name).read_bytes() for name in ("src/mod.py", "tests/test_mod.py")}
        index = git(self.root, "status", "--porcelain").stdout
        data = self.contrast()
        self.assertEqual(data["tests"], {
            "tests/test_mod.py::T.test_value": "fails",
            "tests/test_mod.py::T.test_type": "passes",
            "tests/test_mod.py::T.test_added": "inconclusive",
        })
        self.assertEqual({name: (self.root / name).read_bytes() for name in before}, before)
        self.assertEqual(git(self.root, "status", "--porcelain").stdout, index)
        self.assertEqual(len(git(self.root, "worktree", "list").stdout.splitlines()), 1)
        text = self.lliki("task", "summary", "TASK-001")
        self.assertIn("3 new or changed tests on the old code: 1 fail, 1 pass, 1 inconclusive", text)
        self.write("tests/test_mod.py", TESTS + "\n")
        self.suite()
        self.assertIn("outdated: the tests changed since", self.lliki("task", "summary", "TASK-001"))

    def test_new_code_on_the_path_is_not_mistaken_for_the_old_code(self):
        self.write("tests/test_mod.py", TESTS.replace('"src"', repr(str(self.root / "src"))))
        self.suite()
        data = self.contrast()
        self.assertEqual(data["counts"], {"fails": 0, "passes": 0, "inconclusive": 3})
        self.assertIn("read the new code", data["reason"])

    def test_pythonpath_into_the_checkout_points_to_the_old_code(self):
        self.write("tests/test_mod.py", TESTS.replace('sys.path.insert(0, "src")\n', ""))
        with mock.patch.dict(os.environ, {"PYTHONPATH": str(self.root / "src")}):
            self.suite()
            self.assertEqual(self.contrast()["counts"]["fails"], 1)

    def test_tests_the_command_does_not_run_are_only_counted(self):
        self.write("tests/test_more.py", "import unittest\n\nclass M(unittest.TestCase):\n    def test_m(self):\n        pass\n")
        self.suite()
        data = self.contrast()
        self.assertEqual((sum(data["counts"].values()), data["not_run"]), (3, 1))

    def test_module_that_cannot_be_imported_is_inconclusive(self):
        self.write("tests/test_mod.py", TESTS.replace("import mod\n", "import mod\nfrom mod import added\n"))
        self.suite()
        self.assertEqual(self.contrast()["counts"], {"fails": 0, "passes": 0, "inconclusive": 3})

    def test_other_command_is_compared_as_a_whole(self):
        script = "exec(open('tests/check.txt').read())"
        self.write("src/value.txt", "1")
        self.write("tests/check.txt", "assert open('src/value.txt').read()")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "more")
        git(self.root, "branch", "-f", "main")
        self.write("src/value.txt", "2")
        self.write("tests/check.txt", "assert open('src/value.txt').read() == '2'")
        self.record(PY, "-c", script)
        data = self.contrast()
        self.assertFalse(data["per_test"])
        self.assertEqual(data["counts"]["fails"], 1)

    def test_refusals(self):
        self.contrast(code=2)  # no record
        self.suite()
        with mock.patch.object(verify, "execute", side_effect=AssertionError("started without consent")):
            self.lliki("task", "verify", "contrast", "TASK-001", "--json", code=2)
        self.write("src/mod.py", OLD)
        self.contrast(code=2)  # outdated: must pass on the new code first
        self.write("src/mod.py", NEW)
        git(self.root, "checkout", "-q", "main", "--", "tests/test_mod.py")
        self.record(PY, "-c", "open('src/mod.py').read()")
        self.contrast("2", code=2)  # no test file changed

    def test_checkout_hooks_do_not_run(self):
        hook = self.write(".git/hooks/post-checkout", "#!/bin/sh\ntouch hooked\n")
        os.chmod(hook, 0o755)
        self.suite()
        with mock.patch.object(contrast.OldCode, "__exit__", lambda *_: None):
            with contrast.OldCode(self.root, change.find_base(self.root, None)) as old:
                self.assertEqual((old / "src" / "mod.py").read_text(encoding="utf-8").replace("\r\n", "\n"), OLD)
                self.assertFalse((old / "hooked").exists())


class OutputTests(unittest.TestCase):
    def test_pytest_report(self):
        output = ("PASSED tests/test_a.py::test_one\nFAILED tests/test_a.py::test_two - assert 1 == 2\n"
                  "FAILED tests/test_a.py::T::test_three - AttributeError: no g\n"
                  "PASSED tests/test_a.py::test_four[a]\nFAILED tests/test_a.py::test_four[b c] - assert 0\n"
                  "ERROR tests/test_b.py - ImportError: x\n1 failed, 2 passed, 1 error in 0.10s\n")
        tests = [("tests/test_a.py", n) for n in ("test_one", "test_two", "T.test_three", "test_four", "test_gone")] + [("tests/test_b.py", "test_x")]
        states, absent = contrast._states(output, tests, "pytest")
        self.assertEqual(list(states.values()), ["passes", "fails", "inconclusive", "fails", "inconclusive"])
        self.assertEqual(absent, 1)

    def test_unittest_label_of_older_python(self):
        output = ("test_a (tests.test_m.T) ... ok\ntest_b (tests.test_m.T)\nDescription ... FAIL\n\n" + "=" * 70 +
                  "\nFAIL: test_b (tests.test_m.T)\nDescription\n" + "-" * 70 + "\nTraceback\nAssertionError: 1\n\n" + "-" * 70 + "\nRan 2 tests in 0.1s\n")
        self.assertEqual(contrast._states(output, [("tests/test_m.py", "T.test_a"), ("tests/test_m.py", "T.test_b")], "unittest")[0],
                         {"tests/test_m.py::T.test_a": "passes", "tests/test_m.py::T.test_b": "fails"})

    def test_verbose_keeps_the_command(self):
        self.assertEqual(contrast.verbose(["py", "-m", "unittest", "discover", "-s", "t"], "unittest"),
                         ["py", "-m", "unittest", "discover", "-v", "-s", "t"])
        self.assertEqual(contrast.verbose(["py", "-m", "unittest", "t.a"], "unittest"), ["py", "-m", "unittest", "-v", "t.a"])


if __name__ == "__main__":
    unittest.main()
