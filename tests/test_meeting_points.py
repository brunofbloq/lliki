"""Where the record of checks, the captures, the views and the summary meet (TASK-152, DEC-086)."""
import json
import os
import re
import runpy
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

import lliki
from lliki.core import capture, localstate, verify
from lliki.core.tasks import find_task

try:  # the module, not the class: unittest would run the tests of an imported class again
    import test_checkpoint as point_tests
    from wp03_support import next_second, run
except ImportError:
    from tests import test_checkpoint as point_tests
    from tests.wp03_support import next_second, run

REL = point_tests.REL
SECRET, OTHER = "DEMO-ONE-51", "DEMO-TWO-52"
LATER = "2999-01-01T00:00:00Z"


@point_tests.without_inherited
class Case(point_tests.Case):
    """A started task on a branch."""

    def setUp(self):
        super().setUp()
        self.start_on_branch()

    def verified(self, *command, extra=()):
        return run("task", "verify", "run", "TASK-001", "--root", str(self.root), "--watch", "src/a.py", *extra, "--", *command)

    def record(self, command, code):
        return self.make("capture", "record", "--exit-code", str(code), "--command", command)

    def passes(self, command):
        """A run of lliki itself that passes: it knows when it began."""
        return capture.record(self.root, command, 0, known=capture.seen(self.root))

    def checks(self):
        return json.loads(self.records(verify.VERIFY, "TASK-001").read_bytes())["checks"]

    def captures(self):
        return json.loads(self.records(capture.KIND).read_bytes())["captures"]

    def summary(self, *extra):
        code, out, err = self.make("task", "summary", "TASK-001", *extra)
        self.assertEqual(code, 0, out + err)
        return out

    def shared_lines(self):
        return [line for line in self.read(REL).split("\n") if line.startswith("- `")]


@point_tests.without_inherited
class DuplicateNumberTests(Case):
    def test_a_number_that_is_there_twice_is_damage_and_nothing_writes(self):
        self.verified("git", "no-such-command")
        self.verified("git", "--version")
        path = self.records(verify.VERIFY, "TASK-001")
        self.edit(path, lambda data: data["checks"][1].update(number=1))
        before = path.read_bytes()
        for command in (("status",), ("forget",), ("rerun", "--all", "--yes"), ("run", "--", "git", "--version")):
            name, rest = command[0], command[1:]
            argv = ["task", "verify", name, "TASK-001", *(["1"] if name == "forget" else []), "--root", str(self.root), *rest]
            code, out, err = run(*argv)
            self.assertEqual(code, 2, (command, out, err))
            self.assertIn("check 1 is there twice", err)
            self.assertEqual(path.read_bytes(), before)
        self.assertIn("the local records cannot be read", self.view())


@point_tests.without_inherited
class DisplayTests(Case):
    def test_a_secret_and_a_home_folder_are_in_no_shared_output(self):
        home = "/home/demo/private"
        self.verified("git", "no-such-command", f"--token={SECRET}", "--password", OTHER, home, extra=("--shared",))
        shared = [self.view(), self.view("--json"), self.summary("--base", "HEAD"), self.summary("--base", "HEAD", "--json"),
                  self.read(REL), self.make("status", "--json")[1], self.make("status")[1],
                  self.make("context", "--task", "TASK-001", "--include-private", "--format", "json")[1]]
        for text in shared:
            self.assertIn("[masked]", text)
            for hidden in (SECRET, OTHER, "/home/demo"):
                self.assertNotIn(hidden, text)
        self.assertIn("git no-such-command --token=[masked] --password [masked] ~/private", self.summary("--base", "HEAD"))
        words = json.loads(self.summary("--base", "HEAD", "--json"))["checks"][0]["command"]
        self.assertEqual(words, ["git", "no-such-command", "--token=[masked]", "--password", "[masked]", "~/private"])

    def test_the_owner_sees_what_runs_again(self):
        self.verified("git", "no-such-command", f"--token={SECRET}")
        self.assertIn(SECRET, self.make("task", "verify", "status", "TASK-001")[1])
        self.assertIn(SECRET, self.make("task", "verify", "rerun", "TASK-001", "--yes")[2])
        self.assertEqual(self.checks()[0]["command"][-1], f"--token={SECRET}")

    def test_a_captured_command_in_a_known_issue_has_no_home_folder(self):
        self.record("make -C /home/demo/x all", 2)
        self.assertEqual(self.make("issues", "new", "--title", "T", "--from-capture", "1")[0], 0)
        self.assertIn("`make -C ~/x all` exits with 2", self.read("wiki/tasks/known-issues.md"))

    def test_what_is_shortened_and_what_is_not(self):
        for text, shown in (
                ("cc -I/home/demo/x a.c", "cc -I~/x a.c"), ("run --out=/Users/demo/x", "run --out=~/x"),
                (r"run C:\Users\demo\x", r"run ~\x"), ("open file:///home/demo/x", "open file://~/x"),
                ("docker -v /home/demo/x:/data", "docker -v ~/x:/data"), ("cat /home/demo", "cat ~"),
                ("cat tests/home/demo/x", None), ("cat /mnt/home/demo", None), ("curl https://example.com/home/page", None)):
            with self.subTest(text=text):
                self.assertEqual(capture.shown(text), shown or text)
        with mock.patch.dict(os.environ, {"HOME": "/srv/people/demo", "USERPROFILE": "/srv/people/demo"}):
            self.assertEqual(capture.shown(["cat", "/srv/people/demo/a b", "/srv/people/demo2"]), "cat '~/a b' /srv/people/demo2")
        self.assertEqual(capture.shown(["sh", "-c", "TOKEN='a b' run"]), "sh -c 'TOKEN=[masked] run'")


@point_tests.without_inherited
class SharedFolderTests(Case):
    COMMAND = (sys.executable, "-c", "import os, sys; sys.exit(0 if os.path.exists('src') else 1)")

    def forget(self, number):
        self.assertEqual(self.make("task", "verify", "forget", "TASK-001", str(number))[0], 0)

    def test_a_pass_in_one_folder_does_not_hide_the_failure_in_another(self):
        self.assertEqual(self.verified(*self.COMMAND, extra=("--shared", "--cwd", "wiki"))[0], 1)
        self.assertEqual(self.verified(*self.COMMAND)[0], 0)
        self.forget(1)  # as on a machine that has only the other record
        self.assertIn("1 check(s) failed according to the task file", self.summary("--base", "HEAD"))
        self.assertRegex(self.summary("--base", "HEAD"), r"the task file says: `.*` in `wiki`: failed")
        self.assertRegex(self.view(), r"- failed: .* \(in wiki\) \(from the task file\)")
        self.assertEqual(self.verified(*self.COMMAND, extra=("--shared",))[0], 0)
        lines = self.shared_lines()
        self.assertEqual(len(lines), 2)
        self.assertRegex(lines[0], r": failed.* in `wiki`, id [0-9a-f]{8}$")
        self.assertRegex(lines[1], r": passed.* in `\.`, id [0-9a-f]{8}$")
        self.verified(*self.COMMAND, extra=("--shared",))
        self.assertEqual(len(self.shared_lines()), 2)

    def as_1_4_0(self):
        """The lines as older versions wrote them: without a folder, and with the whole command, home folder included."""
        text = re.sub(r"\) in `[^`]*`, id \w{8}$", ")", self.read(REL), flags=re.MULTILINE)
        for check in self.checks():
            text = text.replace(f"- `{capture.shown(check['command'])}`: ", f"- `{verify.command_text(check['command'])}`: ")
        self.write(REL, text)
        self.edit(self.records(verify.VERIFY, "TASK-001"),
                  lambda data: [check.pop(name, None) for check in data["checks"] for name in ("share", "line", "published")])

    def test_a_line_of_1_4_0_stays_while_its_folder_is_not_clear(self):
        self.verified(*self.COMMAND, extra=("--shared", "--cwd", "wiki"))
        self.as_1_4_0()
        self.assertNotIn("the task file says", self.summary("--base", "HEAD"))  # the very line of the local record
        self.forget(1)
        code, _, err = self.verified(*self.COMMAND, extra=("--shared",))
        self.assertEqual(code, 0)
        self.assertIn("keeps 1 failed line(s) that look like this check", err)
        self.assertEqual(len(self.shared_lines()), 2)
        self.assertIn("surely the same", self.summary("--base", "HEAD"))
        self.assertIn("(from the task file)", self.view())

    def test_a_line_of_1_4_0_is_replaced_when_it_passed_and_kept_when_it_failed(self):
        flag = self.root / "flag"
        command = (sys.executable, "-c", "import os, sys; sys.exit(0 if os.path.exists('flag') else 1)")
        self.verified(*command, extra=("--shared",))
        self.as_1_4_0()
        flag.write_bytes(b"")
        code, _, err = self.verified(*command, extra=("--shared",))
        self.assertEqual(code, 0)
        self.assertIn("delete them by hand", err)  # nobody can tell its folder
        self.assertEqual([": failed" in line for line in self.shared_lines()], [True, False])
        self.write(REL, self.read(REL).replace(self.shared_lines()[0] + "\n", ""))
        self.as_1_4_0()
        self.assertNotIn("by hand", self.verified(*command, extra=("--shared",))[2])
        self.assertEqual(len(self.shared_lines()), 1)

    def test_two_commands_with_another_secret_have_two_lines(self):
        for secret in (SECRET, OTHER, SECRET):
            self.verified("git", "no-such-command", f"--token={secret}", extra=("--shared",))
        self.assertEqual(len(self.shared_lines()), 2)
        self.assertEqual(len(self.checks()), 2)


    def files_of_two_accounts(self, secret=""):
        """The same shown command twice: the first fails, the second passes."""
        code = "import sys; sys.exit(0 if 'second' in sys.argv[1] else 1)"
        return [(sys.executable, "-c", code, f"/home/{name}/file{secret}") for name in ("first", "second one")]

    def test_a_shown_command_with_a_shortened_home_folder_joins_nothing(self):
        failing, passing = self.files_of_two_accounts()
        self.assertEqual(capture.shown(failing), capture.shown(passing))
        self.assertEqual(self.verified(*failing, extra=("--shared",))[0], 1)
        self.assertEqual(self.verified(*passing, extra=("--shared",))[0], 0)
        self.assertEqual([": failed" in line for line in self.shared_lines()], [True, False])
        self.assertNotRegex(self.read(REL), "first|second one")
        self.forget(1)  # as in another clone: only the line in the task file tells of the failure
        self.verified(*passing, extra=("--shared",))
        self.assertEqual([": failed" in line for line in self.shared_lines()], [True, False])
        self.assertIn("1 check(s) failed according to the task file", self.summary("--base", "HEAD"))
        self.assertIn("(from the task file)", self.view())

    def test_a_record_replaces_such_a_line_only_when_it_wrote_it(self):
        command = self.files_of_two_accounts()[0]
        for options in (("--shared",), (), ("--shared",)):  # one that is not shared does not forget the line
            self.verified(*command, extra=options)
            self.assertEqual(len(self.shared_lines()), 1)
        self.forget(1)
        for count in (2, 2):
            self.verified(*command, extra=("--shared",))
            self.assertEqual(len(self.shared_lines()), count)

    def test_a_failure_of_another_worktree_or_a_copied_line_stays(self):
        flag = self.root / "flag"
        commands = [(sys.executable, "-c", "import os, sys; sys.exit(0 if os.path.exists('flag') else 1)", f"--token={secret}") for secret in "ab"]
        other = self.worktree()
        self.verified(*commands[0], extra=("--shared",))
        run("task", "verify", "run", "TASK-001", "--root", str(other), "--watch", "src/a.py", "--shared", "--", *commands[1])
        flag.write_bytes(b"")
        self.verified(*commands[1], extra=("--shared",))
        self.assertEqual([": failed" in line for line in self.shared_lines()], [True, False])
        # The same line twice, as after a merge, and one with its id that says something else.
        line = self.shared_lines()[0]
        strange = line.replace("(", "(maybe ", 1)
        self.write(REL, self.read(REL).replace(line, f"{line}\n{line}\n{strange}"))
        self.assertIn("1 check(s) failed according to the task file", self.summary("--base", "HEAD"))
        code, _, err = self.verified(*commands[0], extra=("--shared",))
        self.assertEqual(code, 0)
        self.assertIn("edited since, so it stays", err)
        self.assertEqual([line for line in self.shared_lines() if ": failed" in line], [strange])
        self.assertIn("1 check(s) failed according to the task file", self.summary("--base", "HEAD"))

    FLAG = ("git", "hash-object", "flag")  # passes when the file is there; the path of a Python can hold a home folder

    def another_clone(self):
        """From here on as in another clone: the same task file, and no record."""
        self.records(verify.VERIFY, "TASK-001").unlink()

    def test_a_pass_in_another_clone_replaces_the_failure_it_found(self):
        self.verified(*self.FLAG, extra=("--shared",))
        line = self.shared_lines()[0]
        self.write(REL, self.read(REL).replace(line, f"{line}\n{line}"))  # also when a merge left it twice
        self.another_clone()
        self.verified(*self.FLAG, extra=("--shared",))
        self.assertEqual(len(self.shared_lines()), 3)  # a failure replaces no line of somebody else
        self.write("flag", "")
        code, _, err = self.verified(*self.FLAG, extra=("--shared",))
        self.assertEqual((code, [": passed" in line for line in self.shared_lines()]), (0, [True]))
        self.assertNotIn("by hand", err)

    def test_an_earlier_pass_does_not_hide_the_failure_of_another_clone(self):
        self.verified(*self.FLAG, extra=("--shared",))
        foreign = self.read(REL)
        self.another_clone()
        self.write("flag", "")
        self.verified(*self.FLAG, extra=("--shared",))
        self.write(REL, foreign)
        for _ in range(2):  # a pass that is not shared writes nothing, so the line is as it was
            self.assertIn("1 check(s) failed according to the task file", self.summary("--base", "HEAD"))
            self.assertEqual(["failed" in item["result"] for item in json.loads(self.summary("--base", "HEAD", "--json"))["shared_checks"]], [True])
            self.assertIn("(from the task file)", self.view())
            self.verified(*self.FLAG)

    def test_a_failure_that_came_while_the_check_ran_stays(self):
        self.verified(*self.FLAG, extra=("--shared",))
        line = self.shared_lines()[0]
        self.write(REL, self.read(REL).replace(line + "\n", ""))
        self.another_clone()
        self.write("flag", "")
        self.verified(*self.FLAG, extra=("--shared",))
        execute = verify.execute_watched

        def merged(*args, **kwargs):
            self.write(REL, self.read(REL).replace(self.shared_lines()[0], f"{line}\n{self.shared_lines()[0]}"))
            return execute(*args, **kwargs)

        with mock.patch.object(verify, "execute_watched", merged):
            _, _, err = self.verified(*self.FLAG, extra=("--shared",))
        self.assertIn("keeps 1 failed line(s)", err)
        self.assertEqual([": failed" in line for line in self.shared_lines()], [True, False])

    def test_a_line_that_somebody_edited_belongs_to_nobody(self):
        self.write("flag", "")
        self.verified(*self.FLAG, extra=("--shared",))
        line, check = self.shared_lines()[0], self.checks()[0]
        self.assertTrue(verify.belongs(line, check))
        for old, new in (("object flag", "object other"), (": passed", ": failed"), ("in `.`", "in `src`"), (", id ", ", id 0")):
            self.assertIn(old, line)
            edited = line.replace(old, new)
            self.assertFalse(verify.belongs(edited, check) or verify.belongs(edited, check, ever=True), edited)
        edited = line.replace("flag", "NEW").replace(": passed", ": failed")
        self.write(REL, self.read(REL).replace(line, edited))
        self.assertIn("1 check(s) failed according to the task file", self.summary("--base", "HEAD"))
        _, _, err = self.verified(*self.FLAG, extra=("--shared",))
        self.assertRegex(err, r"the line `.*NEW.*: failed.*edited since, so it stays")
        self.assertNotIn(check["line"], err)
        self.assertEqual(len(self.shared_lines()), 2)
        self.assertIn(edited, self.shared_lines())

    def test_a_run_that_is_not_the_latest_any_more_writes_no_line(self):
        self.write("flag", "")
        store = verify._store

        def newer(root, record, check, seen):
            found = store(root, record, check, seen)
            store(root, record, {**check, "result": "failed", "exit_code": 1}, seen)
            return found

        with mock.patch.object(verify, "_store", newer):
            _, _, err = self.verified(*self.FLAG, extra=("--shared",))
        self.assertIn("another run of this check was recorded meanwhile", err)
        self.assertEqual(self.shared_lines(), [])

    def test_a_run_changes_no_other_byte_of_the_section(self):
        self.verified("git", "no-such-command", extra=("--shared",))
        self.verified(*self.FLAG, extra=("--shared",))
        path = self.root / REL
        for newline in ("\n", "\r\n"):
            failed, own = self.shared_lines()
            edited = ["", "### Recorded checks, renamed  ", "", "Text of a person.", own, "  - a note about it", failed.replace("- `", "* `", 1),
                      "\t- [ ] a box", "", "1. one\u2028two\x0b", "", "last words  "]
            head, _, rest = self.read(REL).partition("id=task-checks -->")
            tail = rest.partition("<!-- lliki:managed:end id=task-checks")[2]
            text = (head + "id=task-checks -->" + "\n".join(edited) + "\n  <!-- lliki:managed:end id=task-checks" + tail).replace("\r\n", "\n").replace("\n", newline)
            path.write_bytes(text.encode("utf-8"))
            self.verified("git", "--version", extra=("--shared",))  # another check: its line comes last
            new = self.shared_lines()[-1].rstrip("\r")
            text = text.replace("  <!-- lliki:managed:end id=task-checks", "<!-- lliki:managed:end id=task-checks")  # back at the margin
            self.assertEqual(path.read_bytes().decode("utf-8"), text.replace("last words  " + newline, "last words  " + newline + new + newline))
            self.write("flag", "")
            self.verified(*self.FLAG, extra=("--shared",))  # its own line: in the same place
            found = path.read_bytes().decode("utf-8")
            line = next(line for line in found.split(newline) if "hash-object" in line)
            self.assertIn(": passed", line)
            self.assertEqual(found.replace(line, own), text.replace("last words  " + newline, "last words  " + newline + new + newline))
            self.assertRegex(self.summary("--base", "HEAD"), r"a line that cannot be read in the task file: .*no-such-command")
            self.assertRegex(self.view(), r"- cannot be read: \* .*no-such-command.* \(from the task file\)")
            self.records(verify.VERIFY, "TASK-001").unlink()
            (self.root / "flag").unlink()
            path.write_bytes(re.sub(r"(?s)<!-- lliki:managed:start id=task-checks.*?end id=task-checks -->", "", text).encode("utf-8"))
            self.verified("git", "no-such-command", extra=("--shared",))
            self.verified(*self.FLAG, extra=("--shared",))

    def test_every_changed_character_of_a_failed_line_leaves_it_visible(self):
        self.verified("git", "no-such-command", extra=("--shared",))
        line, text = self.shared_lines()[0], self.read(REL)
        record = find_task(self.root, "TASK-001")
        self.records(verify.VERIFY, "TASK-001").unlink()  # as another clone sees it
        for legacy in (False, True):
            old = re.sub(r" in `\.`, id \w{8}$", "", line) if legacy else line
            for place in range(len(old)):
                for edited in (old[:place] + old[place + 1:], old[:place] + "x" + old[place:], old[:place] + "\n" + old[place:]):
                    found = verify.shared_elsewhere(self.root, record, text.replace(line, edited))
                    self.assertTrue(found and not all(item.passed for item in found), edited)
        joined = verify.shared_elsewhere(self.root, record, text.replace(line, line.replace(": failed", ": passed") + line))
        self.assertEqual([item.result for item in joined], [verify.UNREADABLE])  # a deleted line end: not "passed"
        for harmless in ("Text of a person.", "  - a note", "", "### Recorded checks"):
            self.assertEqual(verify.shared_elsewhere(self.root, record, text.replace(line, harmless)), [])

    def test_a_line_is_read_only_when_writing_it_again_gives_the_same_line(self):
        outcome = {"commit": "0123456789ab", "uncommitted": False, "recorded": "2027-01-31T12:00:00Z"}
        problem = "exit code 0, but the test summary reports 1 failure and 2 errors"
        for place in ("", " in `src`, id 0123abcd"):
            for facts in ({"result": "passed"}, {"result": "passed", "tests": 1}, {"result": "passed", "tests": 0, "reason": "3 skipped"}, {"result": "timeout", "tests": 12},
                          {"result": "passed", "skip_hint": "yes"}, {"result": "failed", "tests": 3, "reason": problem}, {"result": "not-started", "reason": f"no /home/{SECRET}"},
                          {"result": "failed", "tests": 0, "reason": "exit code 0, but the test summary says that no test ran"}, {"result": "failed", "commit": None, "uncommitted": True}):
                line = verify._line("make it", {**outcome, **facts}, place)
                item = verify._read_line(line)
                self.assertEqual((item.command, item.passed, item.id), ("make it", facts["result"] == "passed", place[-8:] or None), line)
                self.assertNotIn(SECRET, line)
                result = facts["result"]
                for edited in (line.replace(f": {result}", f": {result} failed", 1), line.replace(f": {result}", f": {result}, but slow", 1), line.replace(" at `", " (all good) at `"),
                               line.replace(f": {result}", f": {result}, 1 tests", 1), line.replace(f": {result}", f": {result}, 07 tests", 1), line.replace("2027-01-31", "2027-02-31"),
                               line.replace(" at `", " at  `"), line + " ", line.replace(" at `", " (exit code 0, but all is good) at `"), line.replace(" at `", " at `main "),
                               line.replace(": passed", ": passed (exit code 0, but the test summary reports a failure)")):
                    if edited != line:
                        self.assertEqual(verify._read_line(edited).result, verify.UNREADABLE, edited)

    def test_a_contradictory_line_is_never_removed(self):
        self.verified("git", "--version", extra=("--shared",))
        for place in ("", " in `.`, id 0123abcd"):
            line = f"- `git no-such-command`: passed failed at `abcd` (2027-01-01){place}"
            text = self.read(REL).replace(self.shared_lines()[0], self.shared_lines()[0] + "\n" + line)
            self.write(REL, text)
            for command in (("git", "no-such-command"), ("git", "--version")):
                self.verified(*command, extra=("--shared",))
                self.assertIn(line, self.shared_lines())
            self.assertIn("a line that cannot be read in the task file", self.summary("--base", "HEAD"))

    def test_the_context_and_the_summary_read_the_same_line(self):
        self.verified("git", "no-such-command", extra=("--shared",))
        line, path = self.shared_lines()[0], self.root / REL
        path.write_bytes(path.read_bytes().replace(line.encode("utf-8"), b"\r" + line.encode("utf-8")))  # a deleted half of a line end
        self.assertIn("a line that cannot be read in the task file", self.summary("--base", "HEAD"))
        self.assertIn("- cannot be read: ", self.view())

    def test_damaged_markers_stop_the_writing_and_not_the_check(self):
        self.verified("git", "no-such-command", extra=("--shared",))
        good, end = self.read(REL), "<!-- lliki:managed:end id=task-checks -->"
        for bad in (good.replace(end, ""), good.replace(end, end + "\n" + end), good.replace("start id=task-checks", "strt id=task-checks")):
            self.write(REL, bad)
            code, _, err = self.verified("git", "--version", extra=("--shared",))
            self.assertEqual((code, self.read(REL)), (0, bad))
            self.assertIn(f"no line was written to the task file: {REL}: the lliki markers are damaged: line ", err)
            self.records(verify.VERIFY, "TASK-001").unlink()  # as another clone sees it
            page = self.summary("--base", "HEAD")
            self.assertIn("In the task file the lliki markers are damaged: line ", page)
            self.assertIn("1 check(s) failed according to the task file", page)

    def test_the_id_of_a_line_is_in_no_output(self):
        self.verified(*self.files_of_two_accounts()[0], extra=("--shared",))
        ident = self.checks()[0]["line"]
        self.assertTrue(self.shared_lines()[0].endswith(f", id {ident}"))
        for _ in range(2):  # with the record, and with the line alone
            for text in (self.view(), self.view("--json"), self.summary("--base", "HEAD"), self.summary("--base", "HEAD", "--json"),
                         *self.make("task", "verify", "status", "TASK-001", "--json"), *self.make("status", "--json")):
                self.assertNotIn(ident, str(text))
            self.make("task", "verify", "forget", "TASK-001", "1")
        self.verified("git", "--version", extra=("--shared",))
        for name, wrong in (("line", "x"), ("line", "ABCDEF12"), ("line", 7), ("line", None), ("published", []), ("published", "0" * 16), ("published", ["x"])):
            self.edit(self.records(verify.VERIFY, "TASK-001"), lambda data: data["checks"][0].update(line="12345678", published=["0" * 16]) or data["checks"][0].update({name: wrong}))
            self.assertEqual(self.make("task", "verify", "status", "TASK-001")[0], 2, wrong)

    def test_what_a_shown_command_can_stand_for(self):
        for text, lossy in (("cat ~/file", True), ("cat ~", True), ("cat '~/a b'", True), ("run --token=[masked]", True),
                            ("git diff 'HEAD~1'", False), ("make all", False)):
            self.assertEqual(capture.lossy(text), lossy, text)


@point_tests.without_inherited
class MaskedIdentityTests(Case):
    def test_a_pass_with_another_secret_hides_nothing(self):
        for failed in (lambda: self.verified("git", "no-such-command", f"--token={SECRET}"),
                       lambda: self.record(f"git no-such-command --token={SECRET}", 1)):
            failed()
            next_second()
            self.record(f"git no-such-command --token={OTHER}", 0)
            self.passes(f"git no-such-command --token={OTHER}")
            self.assertIn("Last failure (exit 1,", self.view())
        self.assertNotIn("passed_later", self.checks()[0])
        self.passes(f"git no-such-command --token={SECRET}")
        self.assertNotIn("Last failure (exit", self.view())
        self.assertEqual(self.captures()[0]["state"], capture.PASSED)
        self.assertIn("passed_later", self.checks()[0])

    def test_two_failures_are_two_entries_and_the_secret_is_in_no_file(self):
        for secret in (SECRET, OTHER, SECRET):
            self.record(f"deploy --token={secret}", 2)
        self.assertEqual([entry["count"] for entry in self.captures()], [1, 2])
        for path in self.records(capture.KIND).parent.iterdir():
            for secret in (SECRET, OTHER):
                self.assertNotIn(secret.encode(), path.read_bytes())
        for command in (("list",), ("show", "1")):
            self.assertNotIn('"id"', self.make("capture", *command, "--json")[1])

    def test_a_secret_with_spaces_is_masked_as_a_whole(self):
        script = f"TOKEN='{SECRET} {OTHER}' no-such-command-lliki"
        self.assertNotEqual(super().capture("sh", "-c", script), 0)
        entry = self.captures()[0]
        self.assertEqual(entry["command"], "sh -c 'TOKEN=[masked] no-such-command-lliki'")
        for secret in (SECRET, OTHER):
            self.assertNotIn(secret, entry["command"])
        self.assertIn("id", entry)

    def test_a_capture_of_1_4_0_with_a_masked_part_is_joined_with_nothing(self):
        self.record(f"deploy --token={SECRET}", 2)
        self.edit(self.records(capture.KIND), lambda data: data["captures"][0].pop("id"))
        next_second()
        self.record(f"deploy --token={SECRET}", 0)
        self.assertEqual(self.captures()[0]["state"], capture.FAILING)

    def test_a_salt_that_cannot_be_read_joins_nothing(self):
        self.record(f"deploy --token={SECRET}", 2)
        self.records(capture.KIND, "salt").write_bytes(b"{")
        next_second()
        self.assertEqual(self.record(f"deploy --token={SECRET}", 0)[0], 0)
        self.assertIn("Last failure (exit 2,", self.view())


@point_tests.without_inherited
class OrderTests(Case):
    def same(self):
        return capture.check_identity(self.root, self.checks()[0])

    def test_a_pass_says_nothing_about_a_failure_that_came_after_its_run_began(self):
        before = capture.seen(self.root)
        self.verified("git", "no-such-command")
        self.record("git no-such-command", 1)
        for known in (frozenset(), before):  # an empty one: nothing could be read then
            capture.note_pass(self.root, self.same(), "TASK-001", LATER, known)
            self.assertEqual((self.checks()[0].get("passed_later"), self.captures()[0]["state"]), (None, capture.FAILING))
        capture.note_pass(self.root, self.same(), "TASK-001", LATER, capture.seen(self.root))
        self.assertEqual((self.checks()[0]["passed_later"], self.captures()[0]["state"]), (LATER, capture.PASSED))

    EARLY = "2020-01-01T00:00:00Z"

    def test_no_clock_decides_whether_a_pass_counts(self):
        """Fail, pass, fail, pass with each tool, while the clock stands still, runs or goes back."""
        command = (sys.executable, "-c", "import os, sys; sys.exit(0 if os.path.exists('flag') else 1)")
        flag, before = self.root / "flag", os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, before)
        tools = {"capture": lambda: self.capture(*command), "verify": lambda: self.verified(*command, extra=("--shared",))[0],
                 "hook": lambda: capture.record(self.root, verify.command_text(command), 0 if flag.exists() else 1) and None}
        for number, (first, second) in enumerate((a, b) for a in tools for b in tools):
            times = (("2027-01-01T00:00:00Z",) * 4, (LATER, self.EARLY, LATER, self.EARLY), (self.EARLY, LATER, self.EARLY, LATER))[number % 3]
            with self.subTest(first=first, second=second, times=times):
                for moment, passes, tool in zip(times, (False, True, False, True), (first, second, second, first)):
                    flag.write_bytes(b"") if passes else flag.unlink() if flag.exists() else None
                    with mock.patch.object(verify, "stamp", lambda *args: moment):
                        tools[tool]()
                        view = self.view()
                        self.assertEqual("Last failure (exit 1" in view, not passes or tool == "hook", (tool, moment))
                        self.assertEqual("a pass was reported after it" in view, passes and tool == "hook", (tool, moment))
                self.make("capture", "drop", "--all")
                self.make("task", "verify", "forget", "TASK-001", "1")

    def racing(self, moments, **options):
        """A pass during which the same check fails, each with its own clock."""
        real, flag = verify.execute_watched, self.root / "raceflag"
        command, (outer, inner) = ["git", "hash-object", "raceflag"], moments
        flag.write_bytes(b"")

        def during(*args, **kwargs):
            done = real(*args, **kwargs)
            flag.unlink()
            with mock.patch.object(verify, "execute_watched", real), mock.patch.object(verify, "stamp", lambda *a: inner):
                self.assertFalse(verify.run(self.root, self.task(), command, watch=["src/a.py"], **options)["ok"])
            return done

        with mock.patch.object(verify, "execute_watched", during), mock.patch.object(verify, "stamp", lambda *a: outer):
            return verify.run(self.root, self.task(), command, watch=["src/a.py"], **options)

    def test_a_failure_stored_while_the_same_check_ran_stays_whatever_the_clocks_say(self):
        for moments in (("2030-01-01T00:00:00Z", "2028-01-01T00:00:00Z"), ("2028-01-01T00:00:00Z", "2030-01-01T00:00:00Z"), ("2028-01-01T00:00:00Z",) * 2):
            for shared in (True, False):
                with self.subTest(moments=moments, shared=shared):
                    found = self.racing(moments, shared=shared)
                    self.assertEqual((found["ok"], found["shared"], found["check"]["result"]), (False, False, "failed"))
                    self.assertIn("failed while it ran, so the record stays failed: run it once more", " ".join(found["warnings"]))
                    self.assertEqual([check["result"] for check in self.checks()], ["failed"])
                    self.assertEqual([": failed" in line for line in self.shared_lines()], [True] if shared else [])
                    (self.root / "raceflag").write_bytes(b"")
                    self.assertEqual(self.verified("git", "hash-object", "raceflag", extra=("--shared",) * shared)[0], 0)
                    self.assertEqual([": failed" in line for line in self.shared_lines()], [False] if shared else [])
                    self.make("task", "verify", "forget", "TASK-001", "1")
                    self.write(REL, "\n".join(line for line in self.read(REL).split("\n") if line not in self.shared_lines()))

    def test_a_capture_that_failed_while_the_same_command_ran_stays(self):
        known, notes = capture.seen(self.root), []
        self.record("make it", 2)
        with mock.patch.object(verify, "stamp", lambda *args: LATER):
            capture.record(self.root, "make it", 0, known=known, notes=notes)
        self.assertEqual(self.captures()[0]["state"], capture.FAILING)
        self.assertIn("capture 1 failed while it ran", notes[0])
        self.passes("make it")
        self.assertEqual(self.captures()[0]["state"], capture.PASSED)

    def test_a_pass_closes_only_the_results_that_its_run_saw(self):
        """The same check fails again, or its record is forgotten, damaged or restored, while the run goes on."""
        command = "git no-such-command"
        check, entry = self.records(verify.VERIFY, "TASK-001"), self.records(capture.KIND)

        def fail():
            self.verified(*command.split())
            self.record(command, 1)

        def reset():
            check.unlink()
            entry.unlink()

        def restored(older):
            for path, content in zip((check, entry), older):
                path.write_bytes(content)

        def without(name):
            self.edit(check, lambda data: data["checks"][0].pop(name))
            self.edit(entry, lambda data: data["captures"][0].pop(name, None))

        fail()
        older = check.read_bytes(), entry.read_bytes()
        fail()
        for name, change in {"fails again": fail, "no files": lambda: (reset(), fail()), "restored": lambda: (restored(older), fail()),
                             "the one before": lambda: restored(older), "no id": lambda: without("run"),
                             "forgotten": lambda: (self.make("task", "verify", "forget", "TASK-001", "1"), self.make("capture", "drop", "--all"), fail())}.items():
            with self.subTest(name), mock.patch.object(verify, "stamp", lambda *args: "2030-01-01T00:00:00Z"):
                reset()
                fail()
                known = capture.seen(self.root)
                change()
                capture.record(self.root, command, 0, known=known)
                self.assertEqual((self.checks()[0].get("passed_later"), self.captures()[0]["state"]), (None, capture.FAILING))
                self.assertEqual(verify._store(self.root, self.task(), {**self.checks()[0], "result": "passed"}, known)["result"], "failed")
                self.passes(command)  # the next one saw it
                self.assertEqual((bool(self.checks()[0]["passed_later"]), self.captures()[0]["state"]), (True, capture.PASSED))

    def test_the_order_of_checks_only_says_what_to_show(self):
        self.verified("git", "no-such-command")
        self.verified("git", "other-no-such-command")
        self.edit(self.records(verify.VERIFY, "TASK-001"), lambda data: (data["checks"][0].update(order=9), data["checks"][1].pop("order")))
        self.assertIn("): git no-such-command", self.view())
        before = self.checks()
        self.passes("git no-such-command")
        self.assertEqual([bool(item.get("passed_later")) for item in self.checks()], [True, False])
        self.assertEqual(len(self.checks()), len(before))

    def test_every_whole_number_is_read_the_same_way(self):
        self.verified("git", "no-such-command")
        self.record("make it", 2)
        check, entry = self.records(verify.VERIFY, "TASK-001"), self.records(capture.KIND)
        for path, kind, names in ((check, "checks", ("number", "order", "exit_code", "tests")), (entry, "captures", ("number", "count", "exit_code"))):
            for name in names:
                for wrong in (False, True, 0.0, 1.0, "1"):
                    with self.subTest(name=name, wrong=wrong):
                        before = path.read_bytes()
                        self.edit(path, lambda data: data[kind][0].update({name: wrong}))
                        with self.assertRaises(ValueError):
                            verify._load(self.root, self.task()) if kind == "checks" else capture._load(self.root)
                        path.write_bytes(before)

    def test_a_record_of_1_4_0_is_older_than_every_new_run(self):
        self.verified("git", "--version")
        self.record("git --version", 2)
        self.edit(self.records(verify.VERIFY, "TASK-001"), lambda data: (data["checks"][0].pop("run"), data["checks"][0].pop("order"),
                                                                         data["checks"][0].update(result="failed", exit_code=1, recorded=LATER)))
        self.edit(self.records(capture.KIND), lambda data: (data["captures"][0].pop("run"), data["captures"][0].update(last=LATER)))
        self.assertIn("Last failure (exit 2", self.view())
        known = capture.seen(self.root)
        self.record("git --version", 3)  # written again: another result, with an id of its own
        capture.record(self.root, "git --version", 0, known=known)
        self.assertEqual(self.captures()[0]["state"], capture.FAILING)
        self.assertEqual(self.verified("git", "--version")[0], 0)
        self.assertEqual((self.checks()[0]["result"], self.captures()[0]["state"]), ("passed", capture.PASSED))

    def test_a_time_is_exact_or_the_record_is_damaged(self):
        self.verified("git", "no-such-command")
        self.record("make it", 2)
        wrong = ("yesterday", "", "2999", "2999-02-30T00:00:00Z", "2999-01-01 00:00:00", "2999-01-01T00:00:00+00:00", "2999-1-1T0:0:0Z",
                 "2999-01-01T00:00:00.5Z", "2999-01-01T00:00:00Z\n", 7, True, [])
        cases = [(verify.VERIFY, {name: value}) for name in ("recorded", "passed_later") for value in wrong]
        cases += [(verify.VERIFY, {"seconds": -9.0}),
                  (verify.VERIFY, {"result": "passed", "passed_later": LATER})]
        passed = {"state": capture.PASSED, "passed": LATER}
        cases += [(capture.KIND, {**passed, name: value}) for name in ("first", "last", "passed") for value in wrong]
        cases += [(capture.KIND, {"id": "x"}), (capture.KIND, {"run": "x"}), (verify.VERIFY, {"run": "x"}), (verify.VERIFY, {"order": 0}), (verify.VERIFY, {"pass_reported": "x"})]
        for kind, change in cases:
            with self.subTest(kind=kind, change=change):
                path = self.records(kind, "TASK-001" if kind == verify.VERIFY else None)
                before = path.read_bytes()
                self.edit(path, lambda data: data["checks" if kind == verify.VERIFY else "captures"][0].update(change))
                damaged = path.read_bytes()
                with self.assertRaises(ValueError):
                    verify._load(self.root, self.task()) if kind == verify.VERIFY else capture._load(self.root)
                capture.note_pass(self.root, ("git no-such-command", "."), "TASK-001", LATER, capture.seen(self.root))
                self.assertEqual(path.read_bytes(), damaged)
                path.write_bytes(before)
                for other, key in ((verify.VERIFY, "TASK-001"), (capture.KIND, None)):
                    self.edit(self.records(other, key), lambda data: [item.pop("passed_later", None) for item in data.get("checks", ())])
        self.edit(self.records(verify.VERIFY, "TASK-001"), lambda data: data["checks"][0].update(passed_later="yesterday"))
        self.assertIn("cannot be read", self.view())
        self.assertEqual(self.make("task", "verify", "status", "TASK-001")[0], 2)

    def test_the_last_failure_of_a_store_is_the_one_stored_last(self):
        self.record("make first", 2)
        with mock.patch.object(verify, "stamp", lambda *args: self.EARLY):
            self.record("make second", 3)
        self.assertIn("Last failure (exit 3", self.view())

    def test_a_failure_recorded_while_the_same_check_ran_stays(self):
        real = verify.execute_watched

        def slow(*args, **kwargs):
            done = real(*args, **kwargs)
            with mock.patch.object(verify, "execute_watched", lambda *a, **k: (done[0]._replace(result="failed", exit_code=7), done[1])):
                verify.run(self.root, self.task(), ["git", "--version"], watch=["src/a.py"])
            return done

        with mock.patch.object(verify, "execute_watched", slow):
            result = verify.run(self.root, self.task(), ["git", "--version"], watch=["src/a.py"])
        self.assertFalse(result["ok"])
        self.assertIn("stays failed: run it once more", " ".join(result["warnings"]))
        self.assertEqual(self.checks()[0]["exit_code"], 7)
        self.assertEqual(self.verified("git", "--version")[0], 0)
        self.assertEqual(self.checks()[0]["result"], "passed")

    def task(self):
        from lliki.core.tasks import find_task

        return find_task(self.root, "TASK-001")


@point_tests.without_inherited
class LinkedCriteriaTests(Case):
    """The links of TASK-141 follow the same rules for display, folders and order."""

    def setUp(self):
        super().setUp()
        path = self.root / REL
        text = self.read(REL)
        head, _, rest = text.partition("# Acceptance Criteria\n")
        self.assertTrue(rest)
        path.write_text(head + "# Acceptance Criteria\n\n- One.\n- Two.\n\n" + rest[max(rest.find("\n# ") + 1, 0):], encoding="utf-8")

    def linked_lines(self):
        return [line for line in self.summary().split("\n") if "linked by the author" in line]

    def test_the_summary_names_the_folder_and_no_secret(self):
        self.verified("git", "--version", "--token=" + "q7" * 12, extra=("--for", "1", "--cwd", "src"))
        (line,) = self.linked_lines()
        self.assertIn(" in `src`", line)
        self.assertNotIn("q7q7", self.summary() + self.view())

    def test_a_link_given_to_a_run_that_is_not_stored_is_kept(self):
        from lliki.core.tasks import find_task

        real, task, command = verify.execute_watched, find_task(self.root, "TASK-001"), ["git", "--version"]

        def slow(*args, **kwargs):
            done = real(*args, **kwargs)
            with mock.patch.object(verify, "execute_watched", lambda *a, **k: (done[0]._replace(result="failed", exit_code=7), done[1])):
                verify.run(self.root, task, command, watch=["src/a.py"], linked=[1])
            return done

        with mock.patch.object(verify, "execute_watched", slow):
            result = verify.run(self.root, task, command, watch=["src/a.py"], linked=[2])
        self.assertFalse(result["ok"])
        self.assertEqual(result["check"]["criteria"], [2])
        (line,) = self.linked_lines()
        self.assertIn("check failed: 2. Two.", line)


@point_tests.without_inherited
class ShallowTests(Case):
    """A clone with ``--depth``: Git shows its oldest commit as if it had created every file."""

    def setUp(self):
        super().setUp()
        for number in range(3):
            self.change(f"new-{number}.py", f"WORK-{number}")

    def clone(self, depth):
        target = self.root.parent / f"depth-{depth}"
        self.ok("clone", "-q", "--no-local", "--depth", str(depth), self.root.as_uri(), str(target))
        return target

    def page(self, root, *extra):
        code, out, err = run("task", "summary", "TASK-001", "--root", str(root), *extra)
        self.assertEqual(code, 0, out + err)
        return out

    def test_the_cut_commit_did_not_create_its_files(self):
        root = self.clone(1)
        out = self.page(root)
        self.assertIn("git fetch --unshallow", out)
        self.assertIn("**Files:** 0 changed", out)
        self.assertEqual(run("task", "resume", "TASK-001", "--root", str(root))[0], 0)
        out = self.view(root=root)
        self.assertIn("git fetch --unshallow", out)
        self.assertNotIn("the first with the task file", out)
        self.assertNotIn("src/a.py", re.search(r"^Files:.*$|\Z", out, re.MULTILINE).group())

    def test_what_is_after_the_cut_is_complete(self):
        root = self.clone(3)
        out = self.page(root, "--since", "HEAD~2")
        self.assertIn("(2 commits)", out)
        self.assertIn("**Files:** 2 changed", out)
        self.assertNotIn("--unshallow", out)

    def test_a_range_that_is_complete_is_as_in_a_full_clone(self):
        self.make("task", "standby")
        self.assertEqual(self.make("task", "-n", "Second", "--start")[0], 0)
        self.commit("the second task")
        for number in range(2):
            self.change(f"second-{number}.py", f"SECOND-{number}")
        pages = []
        for root in (self.root, self.clone(4)):  # the start commit is the one at the cut
            code, out, err = run("task", "summary", "TASK-002", "--root", str(root))
            self.assertEqual(code, 0, out + err)
            pages.append(re.search(r"\*\*Files:\*\* .*", out).group())
            self.assertNotIn("--unshallow", out)
        self.assertEqual(*pages)
        self.assertNotIn("** 0 changed", pages[0])

    def test_a_base_that_is_not_here_names_the_cut(self):
        root = self.clone(1)
        for option in ("--base", "--since"):
            code, _, err = run("task", "summary", "TASK-001", "--root", str(root), option, "HEAD~1")
            self.assertEqual(code, 2)
            self.assertIn("git fetch --unshallow", err)

    def test_a_completed_task_does_not_end_at_the_cut(self):
        self.make("task", "complete", "TASK-001")
        self.change("more.py", "LATER")
        root = self.clone(1)
        self.assertIn("**Files:** 0 changed", self.page(root))
        self.assertIn("git fetch --unshallow", self.page(root))


@point_tests.without_inherited
class UnreadableStoreTests(Case):
    def lliki(self, *args, root=None):
        env = dict(os.environ, PATH=str(self.root.parent / "no-programs"), PYTHONUTF8="1",
                   PYTHONPATH=str(Path(lliki.__file__).resolve().parents[1]))
        return subprocess.run([sys.executable, "-m", "lliki", *args], cwd=str(root or self.root), env=env, capture_output=True,
                              text=True, encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL)

    def test_a_git_that_does_not_answer_is_not_a_project_without_records(self):
        self.verified("git", "no-such-command")
        for args in (("status",), ("context",), ("task", "verify", "status"), ("capture", "list"), ("task", "standby"),
                     ("task", "verify", "run", "--watch", "src/a.py", "--", sys.executable, "-c", "")):
            with self.subTest(args=args):
                done = self.lliki(*args)
                self.assertNotIn("none recorded", done.stdout)
                self.assertNotIn("no recorded checks", done.stdout)
                self.assertNotIn("Traceback", done.stderr)
                if args not in (("status",), ("context",)):
                    self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                    self.assertIn("Git does not answer (the program git cannot be started)", done.stderr)
        self.assertFalse((self.root / ".lliki-state").exists())
        self.assertIn("Active task: TASK-001", self.make("task", "verify", "status")[2])  # standby changed nothing

    def test_a_project_without_git_works_as_before(self):
        plain = self.root.parent / "plain"
        plain.mkdir()
        with mock.patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": str(self.root.parent)}):
            self.assertEqual(run("init", "--yes", "--root", str(plain))[0], 0)
            self.assertEqual(run("task", "-n", "Carry on", "--start", "--root", str(plain))[0], 0)
            for command in (("status",), ("capture", "record", "--exit-code", "2", "--command", "make it")):
                done = self.lliki(*command, root=plain)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue((plain / ".lliki-state/capture").is_dir())

    def test_a_folder_named_git_that_is_no_repository_is_as_before(self):
        plain = self.root.parent / "plain"
        (plain / ".git").mkdir(parents=True)
        self.assertEqual(localstate.state_base(plain), plain / ".lliki-state")
        (plain / ".git/lliki").mkdir()  # it was one
        with self.assertRaises(localstate.Unavailable):
            localstate.state_base(plain)

    def test_a_file_in_the_place_of_the_folder_is_not_empty(self):
        self.verified("git", "no-such-command")
        self.record("make it", 2)
        for kind, key in ((verify.VERIFY, "TASK-001"), (capture.KIND, None)):
            folder = self.records(kind, key).parent
            folder.rename(folder.with_name("saved"))
            folder.write_bytes(b"damaged")
            self.assertIn("cannot be read", self.view())
            if kind == verify.VERIFY:
                self.assertIn("Checks: unknown", self.make("status")[1])
                self.assertEqual(self.make("task", "verify", "status", "TASK-001")[0], 2)
            folder.unlink()
            folder.with_name("saved").rename(folder)

    def test_a_list_of_issues_or_a_save_that_cannot_be_read_is_named(self):
        self.write(REL, self.read(REL) + "\n- See KI-001.\n")
        self.make("task", "standby")
        (self.root / "wiki/tasks/known-issues.md").write_bytes(b"\xff\xfe\xff bad")
        self.records(localstate.HANDOVER, "TASK-001").write_bytes(b"bad")
        self.assertIn("known-issues.md cannot be read", self.summary("--base", "HEAD"))
        out = self.make("context", "--task", "TASK-001", "--include-private")[1]
        self.assertIn("known-issues.md cannot be read", out)
        self.assertNotIn("resolved, or a wrong number", out)
        self.assertIn("the last handover save cannot be read", out)
        self.assertNotIn("known-issue-missing", self.make("doctor")[1])


@point_tests.without_inherited
class EndingTests(Case):
    PRIVATE = "---\nprivate: true\n---\n# CLASSIFIED\n"

    def test_a_tracked_private_file_is_found_with_any_ending(self):
        for number, ending in enumerate(("MD", "Md", "mD")):  # names that differ only in case are one file on Windows and macOS
            name = f"wiki/docs/probe-{number}.{ending}"
            self.write(name, self.PRIVATE)
            self.ok("add", "-f", name)
            code, out, _ = self.make("doctor", "--strict", "--json")
            self.assertEqual(code, 2)
            self.assertIn(name, [issue["path"] for issue in json.loads(out)["issues"] if issue["code"] == "private-document-tracked"])
            self.assertNotIn(name, self.summary("--base", "HEAD"))
            self.assertNotIn(name, self.view())

    def test_every_scan_finds_it(self):
        self.write("wiki/docs/big-letters.MD", "# Big letters\n\nneedle-word\n")
        self.assertEqual(self.make("status", "--fix")[0], 0)
        self.assertIn("[[docs/big-letters", self.read("wiki/docs/docs-index.md"))
        self.assertIn("indexes are current; no broken knowledge links.", self.make("status")[1])
        self.assertIn("big-letters.MD", self.make("search", "needle-word")[1])
        self.assertEqual(self.make("doc", "append", "big-letters", "more text")[0], 0)
        self.assertIn("more text", self.read("wiki/docs/big-letters.MD"))

    def test_a_task_file_keeps_its_number(self):
        text = self.read(REL).replace("TASK-001", "TASK-007")
        self.write("wiki/tasks/TASK-007-big.MD", text)
        self.make("task", "-n", "Next one")
        self.assertTrue(list((self.root / "wiki/tasks").glob("TASK-008*")))
        self.assertIn("TASK-007", self.make("task", "list")[1])


if __name__ == "__main__":
    unittest.main()
