"""Commands that failed: ``lliki capture``, its hooks and the known issues made from it (DEC-064)."""
from __future__ import annotations

import io
import json
import os
import runpy
import shlex
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from lliki.core import capture

from wp03_support import mark_private, next_second

SRC = str(Path(__file__).resolve().parents[1] / "src")


def cli(*argv: str, stdin: str = ""):
    out, err = io.StringIO(), io.StringIO()
    source = io.TextIOWrapper(io.BytesIO(stdin.encode("utf-8")), encoding="utf-8")
    with redirect_stdout(out), redirect_stderr(err), mock.patch("sys.stdin", source):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CaptureCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.assertEqual(self.lliki("init", "--yes")[0], 0)

    def lliki(self, *argv: str, stdin: str = ""):
        return cli(*argv, "--root", str(self.root), stdin=stdin)

    def data(self, *argv: str, stdin: str = ""):
        code, out, err = self.lliki(*argv, "--json", stdin=stdin)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def record(self, command: str, code: int, output: str = "", *extra: str):
        return self.data("capture", "record", "--command", command, "--exit-code", str(code), "--stdin", *extra, stdin=output)["capture"]

    def passes(self, command: str, folder: str = "."):
        """A run of lliki itself that passes: it knows when it began."""
        return capture.record(self.root, command, 0, cwd=self.root / folder, known=capture.seen(self.root))

    def captures(self):
        return self.data("capture", "list")["captures"]

    def start_task(self) -> None:
        self.assertEqual(self.lliki("task", "-n", "Alpha")[0], 0)
        self.assertEqual(self.lliki("task", "start", "TASK-001")[0], 0)

    def run_capture(self, *command: str, options=()):
        env = {**os.environ, "PYTHONPATH": SRC}
        return subprocess.run([sys.executable, "-m", "lliki", "capture", *options, "--", *command], cwd=self.root,
                              env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


class RunTests(CaptureCase):
    def test_long_log_after_failure_does_not_close_capture(self):
        command = (sys.executable, "-c", "import os; print('FAILED (failures=1)'); "
                   "print('x' * 70000); raise SystemExit(0 if os.path.exists('ok') else 1)")
        self.assertEqual(self.run_capture(*command).returncode, 1)
        (self.root / "ok").touch()
        next_second()
        self.assertEqual(self.run_capture(*command).returncode, 0)
        self.assertEqual(self.captures()[0]["state"], "failing")


    def test_a_failure_is_kept_and_the_exit_code_and_output_pass_through(self):
        self.start_task()
        command = (sys.executable, "-c", "import os,sys; print('out'); print('bad --json', file=sys.stderr); sys.exit(0 if os.path.exists('ok') else 3)")
        done = self.run_capture(*command)
        self.assertEqual(done.returncode, 3)
        self.assertIn(b"out", done.stdout)
        self.assertIn(b"bad --json", done.stdout)
        entry = self.data("capture", "show", "1")["capture"]
        self.assertEqual((entry["state"], entry["exit_code"], entry["task"], entry["cwd"]), ("failing", 3, "TASK-001", "."))
        self.assertIn("bad --json", entry["output"])

        self.run_capture(*command)
        self.assertEqual([e["count"] for e in self.captures()], [2])
        (self.root / "ok").touch()
        next_second()
        done = self.run_capture(*command, options=("--json",))
        self.assertEqual(done.returncode, 0)
        self.assertEqual(json.loads(done.stdout)["capture"]["state"], "passed later")
        self.assertIn(b"out", done.stderr)

    def test_a_command_that_passes_leaves_nothing(self):
        self.assertEqual(self.run_capture(sys.executable, "-c", "pass").returncode, 0)
        self.assertFalse(capture.exists(self.root))

    def test_a_command_that_cannot_start(self):
        done = self.run_capture("no-such-program-lliki")
        self.assertEqual(done.returncode, 127)
        self.assertIn(b"Cannot start", done.stdout)
        self.assertEqual(self.captures()[0]["exit_code"], 127)

    def test_usage_errors(self):
        self.assertEqual(self.lliki("capture", "drop")[0], 2)
        self.assertEqual(self.lliki("capture", "drop", "4")[0], 2)
        self.assertEqual(self.lliki("capture", "show", "4")[0], 2)
        self.assertEqual(self.run_capture().returncode, 2)
        self.assertEqual(cli("capture", "list", "--", "x")[0], 2)


class StoreTests(CaptureCase):
    def test_nothing_is_written_to_the_working_tree(self):
        def tree():
            return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file() and ".git" not in p.parts}
        before = tree()
        self.record("npm test", 1, "boom")
        self.assertEqual(tree(), before)

    def test_the_same_command_in_another_folder_is_another_entry(self):
        (self.root / "web").mkdir()
        self.record("npm test", 1)
        self.record("npm test", 1, "", "--cwd", str(self.root / "web"))
        self.passes("npm test", "web")
        self.assertEqual([(e["cwd"], e["state"]) for e in self.captures()], [(".", "failing"), ("web", "passed later")])

    def test_a_command_that_fails_again_is_failing_again(self):
        for code in (1, 0, 2):
            self.record("make", code)
            next_second()
        self.assertEqual([(e["state"], e["exit_code"], e["count"]) for e in self.captures()], [("failing", 2, 2)])

    def test_the_list_is_bounded_and_drops_passed_ones_first(self):
        with mock.patch.object(capture, "LIMIT", 3):
            for name in "abc":
                self.record(f"make {name}", 2)
            next_second()
            self.record("make b", 0)
            self.record("make d", 2)
            self.assertEqual([e["command"] for e in self.captures()], ["make a", "make c", "make d"])
            self.record("make e", 2)
        self.assertEqual([e["command"] for e in self.captures()], ["make c", "make d", "make e"])

    def test_output_and_command_are_bounded(self):
        entry = self.record("x" * 5000, 1, "y" * 200000)
        self.assertLess(len(entry["command"]), 2100)
        self.assertLessEqual(len(entry["output"]), 4000)
        next_second()
        self.assertEqual(self.passes("x" * 5000)["state"], "passed later")

    def test_recognizable_secrets_are_masked(self):
        private = "-----BEGIN RSA PRIVATE KEY-----\nMIIabc\n-----END RSA PRIVATE KEY-----"
        for text, secret in (
            ("API_KEY=abc123 failed", "abc123"), ('{"password": "p4ss word"}', "p4ss word"), ("--token s3cr3t x", "s3cr3t"),
            ("Authorization: Bearer abc.def", "abc.def"), ("https://user:pw@host/x", "user:pw"),
            ("ghp_abcdefghijklmnopqrst", "ghp_abc"), ("AKIAABCDEFGHIJKLMNOP", "AKIAABC"), (private, "MIIabc"),
            ("MIIabc\n-----END PRIVATE KEY-----\nnext", "MIIabc"),
        ):
            with self.subTest(text=text):
                self.assertNotIn(secret, capture.mask(text))
        entry = self.record("deploy --password hunter2", 1, "token: abcdef")
        self.assertNotIn("hunter2", json.dumps(entry))
        self.assertNotIn("abcdef", json.dumps(entry))
        for text in ("unexpected token in line 3", "SyntaxError: invalid syntax", "secret santa"):
            self.assertEqual(capture.mask(text), text)

    def test_failures_that_mean_nothing_are_left_out(self):
        for command, code in (("grep x a.py", 1), ("cat a | grep x", 1), ("cd web && rg x", 1), ("git diff --quiet", 1),
                              ("ls missing", 2), ("X=1 test -f a", 1), ("make", 130), ("lliki doctor", 2),
                              ("lliki capture -- npm test", 1), ("lliki doctor | tail -1", 1), ("", 1),
                              ("pytest; cat a", 1), ("pytest || cat a", 1), ("pytest | grep x", 1), ("ls a && cat b;", 2)):
            with self.subTest(command=command):
                self.assertFalse(capture.worth_keeping(command, code))
        for command, code in (("grep x a.py", 2), ("npm test", 1), ("X=1 npm test", 1), ("grep x a && make", 2),
                              ("git push", 1), ("python -c 'print(1", 1), ("npm test 2>&1", 1),
                              # && stops at the first failure, so the last command may not have run
                              ("python -m pytest && cat report.txt", 1), ("make && ls out", 2), ("lliki index && npm test", 1),
                              ("cat a | pytest && cat b", 1), ("(pytest; cat a)", 1), ("set -e; pytest; cat a", 1)):
            with self.subTest(command=command):
                self.assertTrue(capture.worth_keeping(command, code))

    def test_masking_a_long_line_stays_fast(self):
        # Growth, not seconds: a fixed limit depends on the machine. Four times the text
        # takes about 4 times as long, and 16 times when the search is quadratic.
        def best(text: str) -> float:
            times = []
            for _ in range(3):
                started = time.perf_counter()
                capture.mask(text)
                times.append(time.perf_counter() - started)
            return min(times)

        for part in ("y", "token", "-", "a:", "eyJ", " "):
            with self.subTest(part=part):
                short, long = (best(part * (size // len(part))) for size in (2048, 8192))
                self.assertLess(long, short * 10 + 0.05)

    def test_drop(self):
        for name in "abc":
            self.record(f"make {name}", 2)
        self.assertEqual(self.data("capture", "drop", "1", "3")["dropped"], [1, 3])
        self.assertEqual(self.data("capture", "drop", "--all")["dropped"], [2])
        self.assertEqual(self.record("make d", 2)["number"], 4)


class FollowUpTests(CaptureCase):
    def test_an_issue_from_a_capture(self):
        self.start_task()
        self.record("npm test", 1, "line\nError: no lockfile\n1 total")
        code, out, _ = self.lliki("issues", "new", "--title", "Tests fail", "--from-capture", "1", "--dry-run")
        self.assertEqual(code, 0)
        self.assertNotIn("lockfile", out)  # output is private unless asked for
        self.assertEqual(len(self.captures()), 1)
        self.data("issues", "new", "--title", "Tests fail", "--from-capture", "1", "--include-error")
        text = (self.root / "wiki/tasks/known-issues.md").read_text(encoding="utf-8")
        self.assertIn("**Reproduce:** `npm test` exits with 1: `Error: no lockfile`", text)
        self.assertIn("[[tasks/TASK-001-alpha]]", text)
        self.assertEqual(self.captures(), [])

    def test_an_issue_is_refused_when_it_cannot_be_written_safely(self):
        self.record("make a", 2, "Error: password=x")
        self.record("echo `x`", 2)
        self.record("make b", 2)
        self.passes("make b")
        for number, extra in ((1, ("--include-error",)), (2, ()), (3, ())):
            self.assertEqual(self.lliki("issues", "new", "--title", "T", "--from-capture", str(number), *extra)[0], 2)
        self.assertEqual(self.lliki("issues", "new", "--title", "T", "--include-error", "--reproduce", "x")[0], 2)
        self.assertEqual(len(self.captures()), 3)

    def test_a_private_task_is_not_named(self):
        self.start_task()
        mark_private(self.root, "wiki/tasks/TASK-001-alpha.md")
        self.assertEqual(self.record("make", 2)["task"], "TASK-001")
        self.data("issues", "new", "--title", "T", "--from-capture", "1")
        self.assertNotIn("TASK-001", (self.root / "wiki/tasks/known-issues.md").read_text(encoding="utf-8"))

    def test_completion_names_what_still_fails(self):
        self.start_task()
        self.record("make a", 2)
        self.record("make b", 2)
        next_second()
        self.record("make b", 0)
        notes = " ".join(self.data("task", "complete", "TASK-001")["advisories"])
        self.assertIn("1 captured command(s)", notes)
        self.assertIn("make a", notes)
        self.assertNotIn("make b", notes)


class HookTests(CaptureCase):
    def hook(self, event: str, command: str = "npm test", **fields):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.root), **fields}
        code, out, _ = self.lliki("integration", "hook", event, stdin=json.dumps(payload))
        self.assertEqual((code, out), (0, ""))

    def test_failure_then_success(self):
        self.hook("claude-command-failed", error="Exit code 1\nboom")
        self.assertEqual(self.data("capture", "show", "1")["capture"]["output"], "boom")
        self.hook("claude-command-passed", tool_response={"backgroundTaskId": "b1"})
        self.assertEqual(self.captures()[0]["state"], "failing")
        self.assertIsNone(self.captures()[0]["pass_reported"])
        self.hook("claude-command-passed", tool_response={"stdout": ""})
        self.assertEqual(self.captures()[0]["state"], "failing")  # a hook does not know when the run began
        self.assertIsNotNone(self.captures()[0]["pass_reported"])

    def test_what_is_not_a_result_is_skipped(self):
        self.hook("claude-command-failed", error="Exit code 1\nx", is_interrupt=True)
        self.hook("claude-command-failed", error="Permission denied")
        self.hook("claude-command-failed", error="Exit code 1\nx", tool_name="Read")
        self.hook("claude-command-failed", command="grep a b", error="Exit code 1")
        for text in ("", "[]", '{"tool_name": "Bash", "tool_input": 3}'):
            self.assertEqual(self.lliki("integration", "hook", "claude-command-failed", stdin=text)[0], 0)
        self.assertFalse(capture.exists(self.root))

    def test_install_is_opt_in_and_remove_takes_the_hooks_out(self):
        path = self.root / ".claude/settings.json"
        path.parent.mkdir(exist_ok=True)
        mine = {"hooks": {"PostToolUse": [{"matcher": "Edit", "hooks": [{"type": "command", "command": "fmt"}]}]}}
        path.write_text(json.dumps(mine), encoding="utf-8")
        self.assertEqual(self.lliki("integration", "install", "claude", "--claude-hooks")[0], 0)
        self.assertNotIn("claude-command", path.read_text(encoding="utf-8"))
        self.assertEqual(self.lliki("integration", "install", "claude", "--capture-hooks")[0], 0)
        installed = path.read_bytes()
        failed = json.loads(installed)["hooks"]["PostToolUseFailure"]
        self.assertEqual(failed, [{"matcher": "Bash", "hooks": [{
            "type": "command", "command": "lliki integration hook claude-command-failed", "timeout": 10, "async": True}]}])
        self.lliki("integration", "install", "claude", "--capture-hooks")
        self.assertEqual(path.read_bytes(), installed)
        self.assertEqual(self.lliki("integration", "remove", "claude")[0], 0)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), mine)
        self.assertEqual(self.lliki("integration", "install", "generic", "--capture-hooks")[0], 2)

    def test_the_wrapper_and_the_hook_name_a_command_the_same_way(self):
        self.record("npm run 'a b'", 1)
        next_second()
        self.hook("claude-command-passed", command=shlex.join(["npm", "run", "a b"]))
        self.assertIsNotNone(self.captures()[0]["pass_reported"])

    def test_reports_in_another_order_hide_no_failure(self):
        """The run that passed was the first one; its report comes last (fifth review of TASK-152)."""
        self.start_task()
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "start"], check=True)
        self.record("make a", 1)
        self.record("make b", 1)
        words = "a pass was reported after it, the order is not known"
        said = self.lliki("capture", "record", "--command", "make a", "--exit-code", "0")[1]
        self.assertIn(f"capture 1 stays failing: {words}. A pass of `lliki capture -- COMMAND`", said)
        before = self.captures()
        self.record("make a", 0)  # another report changes nothing
        self.assertEqual(self.captures(), before)
        self.assertEqual([(entry["command"], entry["state"], bool(entry["pass_reported"])) for entry in before], [("make b", "failing", False), ("make a", "failing", True)])
        text = self.lliki("capture")[1]
        self.assertRegex(text, rf"(?s)make b\n.*make a  \({words}\)\n2 failing \(1 with a reported pass, order not known\), 0 passed later")
        self.assertIn("make b", self.lliki("context", "--no-json")[1].partition("Last failure")[2].partition("\n")[0])
        summary = self.data("task", "summary", "TASK-001", "--base", "HEAD")["failures"]["never_passed"]
        self.assertEqual([(item["command_text"], item["pass_reported"]) for item in summary], [("make b", False), ("make a", True)])
        self.assertIn(f"; {words}", self.lliki("task", "summary", "TASK-001", "--base", "HEAD")[1])
        self.passes("make b")
        line = self.lliki("context", "--no-json")[1].partition("Last failure")[2].partition("\n")[0]  # now nothing else is open
        self.assertIn(f"{words}): make a", line)
        self.assertIn(words, " ".join(self.data("task", "complete", "TASK-001")["advisories"]))
        self.record("make a", 1)  # a new failure: the report was about the one before
        self.assertIsNone(self.captures()[-1]["pass_reported"])
        self.record("make a", 0)
        self.passes("make a")
        self.assertEqual([(entry["state"], entry["pass_reported"]) for entry in self.captures()], [("passed later", None)] * 2)


if __name__ == "__main__":
    unittest.main()
