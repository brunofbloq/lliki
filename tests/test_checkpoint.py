"""The state of a task since its last checkpoint: commits, files, notes and failures (TASK-137)."""
import json
import os
import re
import runpy
import sys
import time
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import capture, checkpoint, localstate, verify
from lliki.core.tasks import find_task

try:  # the module, not the class: unittest would run the tests of an imported class again
    import test_takeover_view as view_tests
    from wp03_support import git, mark_private, run
except ImportError:
    from tests import test_takeover_view as view_tests
    from tests.wp03_support import git, mark_private, run

NOTE, REL, SCRATCHPAD = view_tests.NOTE, view_tests.REL, view_tests.SCRATCHPAD
OLD, NEW = "2020-01-01T00:00:00Z", "2020-01-01T00:00:01Z"


def without_inherited(case):
    """``View`` brings its own tests; they run in their own module."""
    for name in dir(view_tests.View):
        if name.startswith("test_") and name not in vars(case):
            setattr(case, name, None)
    return case


@without_inherited
class Case(view_tests.View):
    """The fixture of the view, without running its tests again."""

    def setUp(self):
        super().setUp()
        self.ok("branch", "-M", "main")

    def ok(self, *args, root=None):
        done = git(root or self.root, *args)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def change(self, name, message=None, root=None):
        self.write(name, f"{name}\n", root)
        self.commit(message or f"change {name}", root)

    def start_on_branch(self):
        """Other work on main, a task that starts on a branch and has one commit."""
        self.begin()
        (self.root / "loose.txt").unlink()
        self.ok("checkout", "-q", "-b", "topic")
        self.change("src/own.py")

    def line(self, start, root=None):
        return next((line for line in self.view(root=root).split("\n") if line.startswith(start)), "")

    def worktree(self, name="other", branch="side"):
        path = self.root.parent / name
        self.ok("worktree", "add", "-q", "-b", branch, str(path))
        return path

    def record_failure(self, command="make it", code=3, root=None, *extra):
        self.assertEqual(run("capture", "record", "--root", str(root or self.root), "--exit-code", str(code), "--command", command, *extra)[0], 0)

    def records(self, kind, key=None, root=None):
        return localstate.state_path(root or self.root, kind, key or capture.worktree_id(root or self.root))

    def edit(self, path, change):
        data = json.loads(path.read_bytes())
        change(data)
        path.write_bytes(json.dumps(data).encode("utf-8"))


@without_inherited
class CommitTests(Case):
    def test_the_last_save_is_the_checkpoint(self):
        self.start_on_branch()
        self.assertIn("since the start ", self.line("Commits"))
        self.assertEqual(self.make("task", "standby")[0], 0)
        self.assertEqual(self.make("task", "resume", "TASK-001")[0], 0)
        self.assertIn("since the last save ", self.line("Commits"))
        self.assertIn(": none (earlier ones: `git log --oneline`)", self.line("Commits"))
        self.change("src/after.py")
        out = self.view()
        self.assertIn(": 1 (earlier ones", out)
        self.assertRegex(out, r"Files in them: src/after.py\n")
        self.assertNotIn("src/own.py", out)
        self.assertEqual(self.json()["work"]["commits"]["checkpoint"], "save")

    def test_a_save_of_1_4_0_names_no_commit(self):
        self.start_on_branch()
        self.make("task", "standby")
        path = self.records(localstate.HANDOVER, "TASK-001")
        self.edit(path, lambda data: data.pop("commit"))
        self.make("task", "resume", "TASK-001")
        self.assertRegex(self.line("Commits"), r"since the start .*\(the last save names no commit\)")
        path.write_bytes(b"{")
        self.assertIn("(the last handover save cannot be read)", self.line("Commits"))
        self.edit_base("f" * 40, path)
        self.assertIn("(the commit of the last save is gone)", self.line("Commits"))

    def edit_base(self, commit, path):
        path.write_bytes(json.dumps({"schema_version": 1, "task_id": "TASK-001", "commit": commit}).encode())

    def test_merged_work_is_counted_and_not_listed(self):
        self.start_on_branch()
        self.ok("checkout", "-q", "main")
        self.change("src/foreign.py")
        self.change("src/foreign2.py")
        self.ok("checkout", "-q", "topic")
        self.ok("merge", "-q", "--no-edit", "main")
        out = self.view()
        self.assertIn(", and 3 on main or from other branches, not listed", self.line("Commits"))
        self.assertIn("src/own.py", out)
        self.assertNotIn("foreign", out)
        self.assertNotIn("Git cannot tell", out)

    def test_a_merge_from_a_branch_that_is_not_main(self):
        self.start_on_branch()
        self.ok("checkout", "-q", "-b", "elsewhere", "main")
        self.change("src/foreign.py")
        self.ok("checkout", "-q", "topic")
        self.ok("merge", "-q", "--no-edit", "elsewhere")
        self.ok("branch", "-D", "elsewhere")
        out = self.view()
        self.assertNotIn("foreign", out)
        self.assertIn("2 on main or from other branches", out)
        self.assertIn("src/own.py", out)

    def test_work_that_a_fast_forward_brought_in(self):
        self.begin()
        self.ok("checkout", "-q", "-b", "topic")
        self.ok("checkout", "-q", "-b", "elsewhere")
        self.change("src/foreign.py")
        self.ok("checkout", "-q", "topic")
        self.ok("merge", "-q", "--ff-only", "elsewhere")
        self.change("src/own.py")
        out = self.view()
        self.assertNotIn("foreign", out)
        self.assertIn("src/own.py", out)
        self.assertNotIn("Git cannot tell", out)

    def test_a_rebase_onto_other_work(self):
        self.start_on_branch()
        self.change("src/own2.py")
        for base in ("main", "integration"):
            self.ok("checkout", "-q", *(("main",) if base == "main" else ("-b", base, "main")))
            self.change(f"src/foreign-{base}.py")
            self.ok("checkout", "-q", "topic")
            self.ok("rebase", "-q", base)
            out = self.view()
            self.assertNotIn("foreign", out)
            self.assertIn("Files in them: src/own.py, src/own2.py", out)
            self.assertIn("from other branches", out)
            self.assertNotIn("Git cannot tell", out)

    def test_a_rebase_onto_an_own_commit_keeps_the_work(self):
        self.start_on_branch()
        self.change("src/own2.py")
        self.ok("-c", "sequence.editor=true", "rebase", "-q", "-f", "HEAD~1")
        out = self.view()
        self.assertIn("Files in them: src/own.py, src/own2.py", out)
        self.assertRegex(out, r"(?m)^Commits since .*: 2, and 1 on main")  # the one before the branch

    def test_a_start_commit_that_a_rebase_rewrote(self):
        self.begin()
        (self.root / "loose.txt").unlink()
        self.ok("checkout", "-q", "-b", "topic")
        self.change("src/earlier.py", "earlier task")
        front = re.sub(r'base_commit: "[0-9a-f]+"', f'base_commit: "{self.ok("rev-parse", "HEAD")[:12]}"', self.read(REL))
        self.write(REL, front)
        self.commit("start")
        self.change("src/own.py")
        self.ok("checkout", "-q", "main")
        self.change("src/foreign.py")
        self.ok("checkout", "-q", "topic")
        self.ok("rebase", "-q", "main")
        out = self.view()
        self.assertIn("the start commit was rewritten or is on another branch", out)
        self.assertIn("src/own.py", out)
        self.assertNotIn("earlier", out.replace("earlier ones", ""))
        self.assertNotIn("foreign", out)

    def test_a_rebase_that_has_not_finished(self):
        self.start_on_branch()
        self.change("src/second.py")
        self.ok("checkout", "-q", "main")
        self.change("src/foreign.py")
        self.write("src/second.py", "theirs\n")
        self.commit("the same file")
        self.ok("checkout", "-q", "topic")
        self.assertNotEqual(git(self.root, "rebase", "main").returncode, 0)
        out = self.view()
        self.assertRegex(out, r"(?m)^Commits since .*: 1, and 3 on main or from other branches, not listed")
        self.assertRegex(out, r"(?m)^Files in them: src/own.py$")
        self.assertNotIn("foreign", self.line("Files in them"))

    def test_a_detached_head(self):
        self.start_on_branch()
        self.ok("checkout", "-q", "main")
        self.change("src/foreign.py")
        self.ok("checkout", "-q", "topic")
        self.ok("rebase", "-q", "main")
        self.ok("checkout", "-q", "--detach")
        work = self.json()["work"]["commits"]
        self.assertEqual((work["other"], work["unsure"]), (2, 1), work)
        self.assertNotIn("foreign", self.line("Files in them"))
        self.change("src/after.py")
        work = self.json()["work"]["commits"]
        self.assertEqual((work["other"], work["unsure"]), (2, 1), work)

    def test_a_start_commit_that_is_gone(self):
        self.start_on_branch()
        self.write(REL, re.sub(r'base_commit: "[0-9a-f]+"', 'base_commit: "feedfeedfeed"', self.read(REL)))
        out = self.view()
        self.assertIn("since the branch point ", out)
        self.assertIn("the start commit is gone, so this is where the branch left main", out)
        self.ok("branch", "-D", "main")
        self.assertIn("so these are the last commits of the branch", self.view())

    def test_without_a_reflog_a_line_says_that_git_cannot_tell(self):
        self.start_on_branch()
        clone = self.root.parent / "clone"
        self.ok("clone", "-q", str(self.root), str(clone))
        self.assertIn("(they may be other work, Git cannot tell)", self.line("Commits", clone))
        self.assertIn("src/own.py", self.view(root=clone))

    def test_private_files_of_the_commits_are_counted(self):
        self.start_on_branch()
        self.write("wiki/notes/hidden-a.md", "# A\n" + "line\n" * 30)
        self.write("wiki/docs/hidden-b.md", "---\nprivate: true\n---\n# B\n" + "text\n" * 30)
        self.write("wiki/docs/open-doc.md", "# Open\n" + "word\n" * 30)
        self.ok("add", "-f", "wiki")
        self.ok("commit", "-qm", "docs")
        self.ok("mv", "wiki/notes/hidden-a.md", "src/hidden-c.txt")
        self.ok("rm", "-q", "wiki/docs/hidden-b.md", "wiki/docs/open-doc.md")
        self.ok("commit", "-qm", "moved")
        for out in (self.view(), self.view("--json")):
            self.assertNotIn("hidden", out)
            self.assertIn("wiki/docs/open-doc.md", out)
        self.assertEqual(self.json()["work"]["commits"]["files"]["private"], 3)

    def test_the_edit_of_a_merge_is_work_of_the_task(self):
        self.start_on_branch()
        self.write("src/both.py", "topic\n")
        self.commit("topic")
        self.ok("checkout", "-q", "main")
        self.write("src/both.py", "main\n")
        self.write("src/foreign.py", "x\n")
        self.commit("main side")
        self.ok("checkout", "-q", "topic")
        self.assertNotEqual(git(self.root, "merge", "main").returncode, 0)
        self.write("src/both.py", "both\n")
        self.commit("merge")
        merge = self.ok("rev-parse", "HEAD")
        self.assertEqual(checkpoint.files(self.root, [merge]), ["src/both.py"])

    def test_long_subjects_take_linear_time(self):
        started = time.monotonic()
        for text in ("rebase" * 50000, "pull " * 50000, "rebase (finish): " + " onto " * 50000, "merge " + "a: " * 50000):
            for pattern in (checkpoint._MADE, checkpoint._ONTO, checkpoint._FORWARD):
                pattern.match(text)
        self.assertLess(time.monotonic() - started, 5)


@without_inherited
class NoteTests(Case):
    def age(self, seconds):
        """The note was written ``seconds`` ago."""
        moment = time.time() - seconds
        os.utime(self.root / SCRATCHPAD, (moment, moment))

    def test_a_note_older_than_a_commit_or_an_edit(self):
        self.start_on_branch()
        self.write(SCRATCHPAD, NOTE)
        self.assertNotIn("may be older", self.view())
        self.age(3600)
        self.assertIn("may be older than the code, 1 commit came later): NEXT-TEXT", self.line("Next action"))
        self.write("src/own.py", "edited\n")
        self.assertIn("1 commit and 1 edited file came later", self.line("Next action"))
        self.assertTrue(self.json()["work"]["note_may_be_older"])

    def test_a_commit_in_the_same_second_or_of_records_only(self):
        self.start_on_branch()
        self.write(SCRATCHPAD, NOTE)
        self.write("wiki/tasks/extra.txt", "x\n")
        self.commit("records")
        self.assertNotIn("may be older", self.view())
        self.change("src/now.py")
        self.assertIn("may be older", self.view())

    def test_a_restored_note_keeps_its_age(self):
        self.start_on_branch()
        self.age(3600)
        self.make("task", "standby")
        self.make("task", "resume", "TASK-001")
        self.change("src/after.py")
        self.assertIn("may be older", self.view())

    def test_no_note_and_no_blocker_are_different(self):
        self.start_on_branch()
        self.write(SCRATCHPAD, NOTE.replace("- BLOCKER-TEXT here.", "- None."))
        self.assertEqual(self.line("Blocker"), "Blocker (private, local): none")
        self.write(SCRATCHPAD, NOTE.split("## Blocker")[0])
        self.assertEqual(self.line("Blocker"), "Blocker (private, local): not written")
        self.write(SCRATCHPAD, NOTE.replace("NEXT-TEXT now.", ""))
        self.assertEqual(self.line("Next action"), "Next action (private, local): not written")
        self.assertIn("BLOCKER-TEXT", self.line("Blocker"))


@without_inherited
class FailureTests(Case):
    """Both sources, in one worktree and in two."""

    def setUp(self):
        super().setUp()
        self.start_on_branch()
        self.flag_file = self.root.parent / "pass"
        script = "import os, sys; sys.exit(0 if os.path.exists(%r) else 5)" % str(self.flag_file)
        self.command = (sys.executable, "-c", script)

    def last(self, root=None):
        return self.line("Last failed command", root)

    def capture(self, *command):
        """In the folder of the repository: the folder is a part of what makes two commands the same."""
        before = os.getcwd()
        os.chdir(self.root)
        try:
            return super().capture(*command)
        finally:
            os.chdir(before)

    def verified(self, root=None, *command):
        return run("task", "verify", "run", "TASK-001", "--root", str(root or self.root), "--watch", "src/a.py", "--",
                   *(command or self.command))[0]

    def at(self, kind, moment, key=None, root=None):
        def change(data):
            for item in data.get("captures", []) + data.get("checks", []):
                item.update({"last": moment} if "last" in item else {"recorded": moment})
        self.edit(self.records(kind, key, root), change)

    def test_a_failed_check_alone(self):
        self.assertEqual(self.verified(), 1)
        self.assertRegex(self.last(), r"\(exit 5, \d{4}-\d\d-\d\d \d\d:\d\d UTC, check 1\): .*python")
        self.flag_file.write_bytes(b"")
        self.assertEqual(self.verified(), 0)
        self.assertEqual(self.last(), "")

    def test_the_latest_of_two_sources_and_the_same_second(self):
        self.verified()
        self.record_failure("make CAPTURED")
        for check, captured, expected in ((OLD, NEW, "make CAPTURED"), (NEW, OLD, "check 1"), (OLD, OLD, "make CAPTURED")):
            with self.subTest(check=check, captured=captured):
                self.at(verify.VERIFY, check, "TASK-001")
                self.at(capture.KIND, captured)
                self.assertIn(expected, self.last())
        self.at(verify.VERIFY, NEW, "TASK-001")
        self.assertIn("- 1 more: `lliki capture list`", self.view())

    def test_one_command_in_both_sources_is_one_entry(self):
        self.verified()
        self.assertEqual(self.capture(*self.command), 5)
        state = capture.last_failed(self.root, "TASK-001", verify._load(self.root, find_task(self.root, "TASK-001")))
        self.assertEqual((state["last"]["source"], state["more"]), ("capture", 0))
        self.at(capture.KIND, OLD)  # now the check is the latest: as two entries, one more would be counted
        state = capture.last_failed(self.root, "TASK-001", verify._load(self.root, find_task(self.root, "TASK-001")))
        self.assertEqual((state["last"]["source"], state["more"]), ("check", 0))

    def test_a_pass_in_the_other_source(self):
        self.verified()
        self.flag_file.write_bytes(b"")
        self.assertEqual(self.capture(*self.command), 0)  # a check failed, a capture passed
        self.assertEqual(self.last(), "")
        self.assertIn("Checks: 1 failed", self.view())  # the check itself is not repeated
        self.flag_file.unlink()
        self.assertEqual(self.capture(*self.command), 5)
        self.assertIn("exit 5", self.last())
        self.flag_file.write_bytes(b"")
        self.assertEqual(self.verified(), 0)  # a capture failed, a check passed
        self.assertEqual(self.last(), "")
        self.assertIn("0 failing, 1 passed later", self.make("capture")[1])

    def test_a_pass_that_1_4_0_recorded_in_the_other_source(self):
        self.flag_file.write_bytes(b"")
        self.verified()
        self.flag_file.unlink()
        self.capture(*self.command)
        self.at(verify.VERIFY, NEW, "TASK-001")
        self.at(capture.KIND, OLD)
        self.assertEqual(self.last(), "")
        self.at(verify.VERIFY, OLD, "TASK-001")
        self.assertIn("exit 5", self.last())  # nobody knows the order: it is shown

    def test_a_failure_before_a_takeover_that_passes_in_the_new_worktree(self):
        other = self.worktree()
        self.record_failure("make it")
        self.make("task", "standby")
        self.assertEqual(run("task", "resume", "TASK-001", "--root", str(other))[0], 0)
        self.assertIn("exit 3", self.last(other))
        self.assertIn("--worktree repo`", self.last(other))
        self.assertEqual(run("capture", "record", "--root", str(other), "--exit-code", "0", "--command", "make it")[0], 0)
        self.assertEqual(self.last(other), "")
        self.assertIn("0 failing, 1 passed later", self.make("capture")[1])

    def test_a_pass_for_other_work_elsewhere_does_not_count(self):
        other = self.worktree()
        self.record_failure("make it")
        run("task", "-n", "Second", "--start", "--root", str(other))
        run("capture", "record", "--root", str(other), "--exit-code", "0", "--command", "make it")
        self.assertIn("exit 3", self.last())

    def test_a_failure_of_another_task_elsewhere_is_counted(self):
        other = self.worktree()
        run("task", "-n", "Second", "--start", "--root", str(other))
        self.record_failure("make OTHER", root=other)
        out = self.view()
        self.assertNotIn("make OTHER", out)
        self.assertIn("- 1 more: failed in other worktrees for other tasks, `lliki capture list`", out)

    def test_the_command_is_masked_and_has_no_output(self):
        self.assertEqual(self.verified(None, sys.executable, "-c", "print('OUTPUT-TEXT'); raise SystemExit(4)", "--password", "hunter2"), 1)
        for out in (self.view(), self.view("--json")):
            self.assertNotIn("hunter2", out)
            self.assertNotIn("OUTPUT-TEXT\n", out)
        self.assertIn("[masked]", self.last())

    def test_the_reason_without_a_failing_exit_code(self):
        self.verified(None, sys.executable, "-c", "print('Ran 1 test in 0.1s\\n\\nFAILED (failures=1)')")
        self.assertIn("(exit code 0, but ", self.last())
        run("task", "verify", "run", "TASK-001", "--root", str(self.root), "--timeout", "0.2", "--watch", "src", "--",
            sys.executable, "-c", "import time; time.sleep(9)")
        self.assertIn("(timeout, ", self.last())

    def test_a_private_task_is_not_named_by_its_failure(self):
        self.make("task", "-n", "Secret plan")
        mark_private(self.root, "wiki/tasks/TASK-002-secret-plan.md")
        self.record_failure("make HIDDEN")
        self.edit(self.records(capture.KIND), lambda data: data["captures"][0].update(task="TASK-002"))
        out = self.view()
        self.assertIn("not in this task", out)
        for text in ("TASK-002", "ecret", "HIDDEN"):
            self.assertNotIn(text, out)

    def test_a_clone_says_that_no_record_is_here(self):
        run("task", "verify", "run", "TASK-001", "--shared", "--root", str(self.root), "--watch", "src", "--", "git", "no-such-command")
        self.commit("check")
        clone = self.root.parent / "clone"
        self.ok("clone", "-q", str(self.root), str(clone))
        self.assertIn("last failed command: unknown, local notes and records do not travel", self.view(root=clone))
        self.assertEqual(run("task", "resume", "TASK-001", "--root", str(clone))[0], 0)
        out = self.view(root=clone)
        self.assertIn("Last failed command: unknown, no local records here, and they do not travel between machines", out)
        self.assertIn("- failed: git no-such-command (from the task file)", out)

    def test_damaged_captures_are_never_no_failure(self):
        other = self.worktree()
        self.record_failure(root=other)
        self.record_failure("make here")
        here, there = self.records(capture.KIND), self.records(capture.KIND, root=other)
        good = here.read_bytes()
        bad = [b"{", b"[]", b"[" * 200000, good.replace(b'"failing"', b'"maybe"'), good.replace(b'"count": 1', b'"count": "x"'),
               good.replace(b'"captures": [', b'"captures": [3, ')]
        for data in bad:
            with self.subTest(data=data[:20]):
                here.write_bytes(data)
                self.assertIn("some local records cannot be read", self.view())
                self.assertFalse(self.json()["work"]["failures"]["readable"])
                code, out, err = self.make("capture")
                self.assertEqual(code, 2, out)
                self.assertNotIn(str(self.root.parent), out + err)
                self.assertIn("lliki/capture/", err)
                notes = self.make("task", "complete", "TASK-001", "--dry-run", "--json")
                self.assertEqual(notes[0], 0)
        here.write_bytes(good)
        there.write_bytes(b"{")
        out = self.view()
        self.assertIn("make here", out)
        self.assertIn("- some local records cannot be read, so a later failure may be missing", out)
        code, out, _ = self.make("capture")
        self.assertEqual(code, 0)
        self.assertIn("WARNING: worktree other: ", out)
        self.assertNotIn(str(self.root.parent), out)
        here.unlink()
        here.mkdir()
        self.assertIn("some local records cannot be read", self.view())


@without_inherited
class WorktreeListTests(Case):
    def data(self, *argv, root=None):
        code, out, err = run(*argv, "--json", "--root", str(root or self.root))
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_ki_011_a_failure_is_listed_in_the_other_worktree(self):
        self.commit("seed")
        self.record_failure("make it")
        other = self.worktree()
        out = run("capture", "--root", str(other))[1]
        self.assertIn("0 failing, 0 passed later\nWorktree repo: 1 failing", out)
        self.assertIn("make it", out)
        self.assertNotIn(str(self.root.parent), out)
        listed = self.data("capture", root=other)
        self.assertEqual((listed["captures"], listed["counts"]), ([], {"failing": 0, "passed_later": 0}))
        self.assertEqual(listed["other_worktrees"][0]["captures"][0]["command"], "make it")
        self.assertEqual(self.data("capture", "show", "1", "--worktree", "repo", root=other)["capture"]["number"], 1)
        self.assertEqual(run("capture", "show", "1", "--worktree", "nope", "--root", str(other))[0], 2)
        self.assertEqual(self.data("capture", "drop", "1", "--worktree", "repo", root=other)["dropped"], [1])
        self.assertEqual(self.data("capture")["captures"], [])

    def test_records_of_1_4_0_get_the_label_of_a_worktree_that_exists(self):
        self.commit("seed")
        other = self.worktree()
        self.record_failure("make it", root=other)
        path = self.records(capture.KIND, root=other)
        self.assertEqual(json.loads(path.read_bytes())["worktree"], "other")
        self.edit(path, lambda data: data.pop("worktree"))
        found = self.data("capture")["other_worktrees"][0]
        self.assertEqual((found["worktree"], found["known"]), ("other", True))
        self.ok("worktree", "remove", "--force", str(other))
        found = self.data("capture")["other_worktrees"][0]
        self.assertEqual((found["worktree"], found["known"]), (f"unknown-{path.stem[:4]}", False))
        self.assertIn("(not known, recorded before 1.5.0)", self.make("capture")[1])
        self.assertEqual(self.data("capture", "drop", "--all", "--worktree", found["worktree"])["dropped"], [1])

    def test_two_worktrees_with_one_folder_name(self):
        self.commit("seed")
        for number in "12":
            (self.root.parent / number).mkdir()
            self.record_failure(f"make {number}", root=self.worktree(f"{number}/same", f"b{number}"))
        names = [item["worktree"] for item in self.data("capture")["other_worktrees"]]
        self.assertEqual(len(set(names)), 2)
        self.assertEqual(self.data("capture", "show", "1", "--worktree", names[0])["capture"]["number"], 1)

    def test_a_check_stores_its_worktree_without_a_path(self):
        self.begin()
        self.check("git", "--version")
        check = json.loads(self.records(verify.VERIFY, "TASK-001").read_bytes())["checks"][0]
        self.assertEqual(check["worktree"], {"id": capture.worktree_id(self.root), "name": "repo"})

    def test_quotes_do_not_make_two_commands(self):
        self.assertEqual(capture._same('pytest -k "a b"', "."), capture._same("pytest -k 'a b'", "."))
        self.assertNotEqual(capture._same("echo '$X'", "."), capture._same('echo "$X"', "."))
        self.assertNotEqual(capture._same("a && b", "."), capture._same("a '&&' b c", "."))


@without_inherited
class StrayNoteTests(Case):
    """KI-001: a scratchpad without its file line."""

    def setUp(self):
        super().setUp()
        self.begin()
        self.stray = re.sub(r"- \*\*File:\*\*[^\n]*\n", "", NOTE)
        self.write(SCRATCHPAD, self.stray)

    def test_standby_keeps_the_note_and_resume_restores_it(self):
        code, out, err = self.make("task", "standby", "TASK-001")
        self.assertEqual(code, 0, err)
        self.assertNotIn("NEXT-TEXT", self.read(SCRATCHPAD))
        self.assertEqual(self.make("task", "resume", "TASK-001")[0], 0)
        self.assertIn("NEXT-TEXT", self.read(SCRATCHPAD))
        self.assertIn(f"- **File:** `{REL}`", self.read(SCRATCHPAD))

    def test_standby_refuses_a_note_of_an_unknown_task(self):
        text = self.stray.replace("- **ID:** TASK-001\n", "")
        self.write(SCRATCHPAD, text)
        before = self.read(REL)
        code, _, err = self.make("task", "standby", "TASK-001")
        self.assertEqual(code, 1)
        self.assertIn("holds notes but names no task", err)
        self.assertEqual((self.read(SCRATCHPAD), self.read(REL)), (text, before))
        self.assertIn("holds notes but names no task", self.view())

    def test_resume_names_the_file_that_holds_the_note(self):
        self.write(REL, self.read(REL).replace("status: active", "status: standby"))
        code, out, _ = self.make("task", "resume", "TASK-001")
        self.assertEqual(code, 0)
        name = re.search(r"before replacing it, in (.*\.json)", out).group(1)
        self.assertIn("NEXT-TEXT", Path(name).read_text(encoding="utf-8"))


@without_inherited
class PathLeakTests(Case):
    """Messages that are made to be shared hold no absolute path (the home folder's name)."""

    def clean(self, *argv, code=0):
        for extra in ((), ("--json",)) if "--format" not in argv else ((),):
            with self.subTest(argv=argv, extra=extra):
                found, out, err = self.make(*argv, *extra)
                self.assertEqual(found, code, out + err)
                self.assertNotIn(str(self.root.parent), out + err)
                self.assertNotIn("Traceback", out + err)
                yield out + err

    def test_a_damaged_evidence_record(self):
        self.begin()
        path = localstate.state_path(self.root, localstate.EVIDENCE, "TASK-001")
        path.parent.mkdir(parents=True, exist_ok=True)
        for data in (b"{", b"[" * 200000, b'{"schema_version": 1, "task_id": "TASK-001", "references": 3}'):
            path.write_bytes(data)
            for form in ("json", "markdown"):
                for text in self.clean("context", "--task", "TASK-001", "--format", form):
                    self.assertIn("lliki/evidence/TASK-001.json", text)
            list(self.clean("task", "show", "TASK-001"))

    def test_a_damaged_capture_record_at_completion(self):
        self.begin()
        self.record_failure()
        self.records(capture.KIND).write_bytes(b"{")
        code, out, err = self.make("task", "complete", "TASK-001", "--json")
        self.assertEqual(code, 0, err)
        notes = " ".join(json.loads(out)["advisories"])
        self.assertIn("the captured commands could not be read", notes)
        self.assertNotIn(str(self.root.parent), out)

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0), "needs file permissions")
    def test_an_unreadable_task_file(self):
        self.begin()
        (self.root / REL).chmod(0)
        try:
            for argv in (("task", "show", "TASK-001"), ("context", "--task", "TASK-001", "--format", "json"),
                         ("context", "--task", "TASK-001", "--format", "markdown")):
                for text in self.clean(*argv, code=2):
                    self.assertIn("Permission denied", text)
                    self.assertIn("wiki/tasks/TASK-001", text)
        finally:
            (self.root / REL).chmod(0o644)

    def test_deep_json_and_a_folder_in_place_of_the_checks(self):
        self.begin()
        self.check("git", "--version")
        path = self.records(verify.VERIFY, "TASK-001")
        for folder in (False, True):
            path.unlink()
            path.mkdir() if folder else path.write_bytes(b"[" * 200000)
            out = self.view()
            self.assertIn("the local records cannot be read", out)
            self.assertNotIn("none recorded", out)
            for text in self.clean("task", "verify", "status", "TASK-001", code=2):
                self.assertIn("are damaged", text)
            for text in self.clean("context", "--task", "TASK-001", "--format", "markdown"):
                self.assertIn("- the recorded checks cannot be read; ", text)


if __name__ == "__main__":
    unittest.main()
