"""The state of a task since its last checkpoint: commits, files, notes and failures (TASK-137)."""
import json
import os
import re
import runpy
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import capture, checkpoint, localstate, takeover, verify
from lliki.core.tasks import find_task

try:  # the module, not the class: unittest would run the tests of an imported class again
    import test_takeover_view as view_tests
    from wp03_support import git, mark_private, next_second, run
except ImportError:
    from tests import test_takeover_view as view_tests
    from tests.wp03_support import git, mark_private, next_second, run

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
        self.assertIn(": none (1 earlier: `git log --oneline`)", self.line("Commits"))
        self.change("src/after.py")
        out = self.view()
        self.assertIn(": 1 (1 earlier: ", out)
        self.assertRegex(out, r"Files: src/after.py\n")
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
        self.assertIn(", and 3 on main or from other branches", self.line("Commits"))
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
            self.assertIn("Files: src/own.py, src/own2.py", out)
            self.assertIn("from other branches", out)
            self.assertNotIn("Git cannot tell", out)

    def test_a_rebase_onto_an_own_commit_keeps_the_work(self):
        self.start_on_branch()
        self.change("src/own2.py")
        self.ok("-c", "sequence.editor=true", "rebase", "-q", "-f", "HEAD~1")
        out = self.view()
        self.assertIn("Files: src/own.py, src/own2.py", out)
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
        self.assertNotIn("earlier", out.replace("earlier: `git log", ""))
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
        self.assertRegex(out, r"(?m)^Commits since .*: 1, and 3 on main or from other branches")
        self.assertRegex(out, r"(?m)^Files: src/own.py$")
        self.assertNotIn("foreign", self.line("Files"))

    def test_a_detached_head(self):
        self.start_on_branch()
        self.ok("checkout", "-q", "main")
        self.change("src/foreign.py")
        self.ok("checkout", "-q", "topic")
        self.ok("rebase", "-q", "main")
        self.ok("checkout", "-q", "--detach")
        work = self.json()["work"]["commits"]
        self.assertEqual((work["other"], work["unsure"]), (2, 1), work)
        self.assertNotIn("foreign", self.line("Files"))
        self.change("src/after.py")
        work = self.json()["work"]["commits"]
        self.assertEqual((work["other"], work["unsure"]), (2, 1), work)

    def test_a_start_commit_that_is_gone(self):
        self.start_on_branch()
        self.write(REL, re.sub(r'base_commit: "[0-9a-f]+"', 'base_commit: "feedfeedfeed"', self.read(REL)))
        self.assertRegex(self.line("Commits"), r", the first with the task file: 1, and 2 on main .* \(the start commit is gone\)")
        self.ok("branch", "-D", "main")
        self.assertIn(", the first with the task file: 3 (2 of them may be other work, Git cannot tell) (the start commit is gone)", self.view())

    def without_start(self, *, branch):
        """Other work, then a task without a start commit whose file is in no commit yet."""
        self.write("seed.txt", "x\n")
        self.ok("add", "seed.txt")
        self.ok("commit", "-qm", "seed")
        if branch:
            self.ok("checkout", "-q", "-b", branch)
        self.make("task", "-n", "Carry on", "--start")
        path = next((self.root / "wiki/tasks").glob("TASK-001-*.md"))
        path.write_bytes(re.sub(rb"base_commit: [^\n]*\n", b"", path.read_bytes()))

    def only(self, name):
        self.write(name, "x\n")
        self.ok("add", name)
        self.ok("commit", "-qm", f"change {name}")

    def test_without_a_start_commit_the_task_file_wins_over_the_branch_point(self):
        self.without_start(branch="topic")
        self.only("src/unrelated.py")
        self.change("src/own.py")  # the first commit with the task file
        self.change("src/more.py")
        first = self.ok("rev-parse", "HEAD~1")[:7]
        line = self.line("Commits")
        self.assertRegex(line, rf"^Commits from {first} on, the first with the task file: 2 \(no start commit was saved\)")
        self.assertNotIn("unrelated", self.view())

    def test_without_the_task_file_in_a_commit_the_start_is_unknown(self):
        self.without_start(branch="topic")
        last_ones = r"^Commits: %d.* \(no start commit was saved, so the start is unknown: these are the last commits of the branch\)"
        self.assertRegex(self.line("Commits"), r"^Commits: none, and 1 on main .*the start is unknown: these are the last")  # no own commit
        self.only("src/own.py")
        self.assertRegex(self.line("Commits"), r"^Commits since the branch point [0-9a-f]+: 1 \(no start commit was saved, so the start is "
                                               r"unknown: this is where the branch left main\)")
        self.ok("branch", "-m", "main", "trunk")
        self.assertRegex(self.line("Commits"), last_ones % 2)
        self.ok("branch", "-m", "topic", "main")  # the work is on main itself
        self.assertRegex(self.line("Commits"), last_ones % 2)
        self.assertNotIn("left main", self.view())

    def test_without_a_reflog_a_line_says_that_git_cannot_tell(self):
        self.start_on_branch()
        clone = self.root.parent / "clone"
        self.ok("clone", "-q", str(self.root), str(clone))
        self.assertIn("(may be other work, Git cannot tell)", self.line("Commits", clone))
        self.assertIn("src/own.py", self.view(root=clone))

    def test_more_commits_than_the_limit_are_a_minimum(self):
        self.start_on_branch()
        for number in range(4):
            self.change(f"src/more{number}.py")
        with mock.patch.object(checkpoint, "MAX_RANGE", 6):
            self.assertRegex(self.line("Commits"), r": 5, and 1 on main")
            self.assertFalse(self.json()["work"]["commits"]["minimum"])
        with mock.patch.object(checkpoint, "MAX_RANGE", 3), mock.patch.object(takeover, "MAX_ITEMS", 2), mock.patch.object(takeover, "MAX_FILES", 1):
            out = self.view()
            self.assertRegex(out, r"(?m)^Commits since the start [0-9a-f]+: at least 3$")
            self.assertIn("- at least 1 more: `git log --oneline`", out)
            self.assertIn("Files: src/more1.py, at least 2 more (`git log --name-only`)", out)
            self.assertTrue(self.json()["work"]["commits"]["minimum"])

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

    def came_later(self, root=None):
        found = re.search(r"may be older than the code, ([^)]*)\)", self.view(root=root))
        return found.group(1) if found else ""

    def write_note(self, text, hours_ago, root=None):
        """A note that was written ``hours_ago``."""
        path = self.write(SCRATCHPAD, NOTE.replace("NEXT-TEXT", text), root) or (root or self.root) / SCRATCHPAD
        then = time.time() - 3600 * hours_ago
        os.utime(path, (then, then))

    def test_a_save_does_not_make_an_old_note_new(self):
        self.start_on_branch()
        self.write_note("OLD-NOTE", 1)
        self.assertEqual(self.came_later(), "1 commit came later")
        for _ in range(2):  # also when the unchanged note is saved again
            self.assertEqual(self.make("task", "standby")[0], 0)
            self.assertEqual(self.make("task", "resume", "TASK-001")[0], 0)
            self.assertIn("since the last save ", self.line("Commits"))
            self.assertEqual(self.came_later(), "1 commit came later")
            self.assertTrue(self.json()["work"]["note_may_be_older"])

    def test_a_note_changed_just_before_the_save_is_current(self):
        self.start_on_branch()
        self.write_note("OLD-NOTE", 1)
        self.make("task", "standby")
        self.make("task", "resume", "TASK-001")
        self.write_note("NEW-NOTE", -0.01)
        self.assertEqual(self.came_later(), "")
        self.make("task", "standby")
        self.make("task", "resume", "TASK-001")
        self.assertIn("NEW-NOTE", self.view())
        self.assertEqual(self.came_later(), "")
        self.assertFalse(self.json()["work"]["note_may_be_older"])

    def test_an_old_note_stays_old_in_another_worktree(self):
        self.start_on_branch()
        self.write_note("OLD-NOTE", 1)
        for command in ("standby", "takeover"):
            with self.subTest(command=command):
                target = self.worktree(command, f"side-{command}")
                if command == "standby":
                    self.assertEqual(self.make("task", "standby")[0], 0)
                    self.assertEqual(run("task", "resume", "TASK-001", "--root", str(target))[0], 0)
                else:
                    self.assertEqual(run("task", "standby", "TASK-001", "--root", str(source))[0], 0)
                    self.assertEqual(run("task", "resume", "TASK-001", "--root", str(source))[0], 0)
                    done = run("task", "resume", "TASK-001", "--from-worktree", str(source), "--root", str(target))
                    self.assertEqual(done[0], 0, done)
                self.assertIn("OLD-NOTE", self.view(root=target))
                self.assertIn("came later", self.came_later(target))
                source = target

    def test_a_deleted_file_may_be_later(self):
        self.start_on_branch()
        self.write("src/sub/gone.py", "x\n")
        self.write("src/sub/other.py", "x\n")
        self.commit("more files")
        self.write_note("NOTE-NOW", -0.01)
        (self.root / "src/sub/gone.py").unlink()
        self.assertEqual(self.came_later(), "")  # its folder did not change after the note
        late = time.time() + 7200
        os.utime(self.root / "src/sub", (late, late))
        self.assertEqual(self.came_later(), "1 deleted file at an unknown time")
        (self.root / "src/sub/other.py").unlink()
        (self.root / "src/sub").rmdir()
        os.utime(self.root / "src", (late, late))
        self.assertEqual(self.came_later(), "2 deleted files at an unknown time")
        self.assertTrue(self.json()["work"]["note_may_be_older"])

    def test_a_task_that_started_before_the_first_commit(self):
        """The common first use: init, a task, then the first commit. All of it on main."""
        self.make("task", "-n", "Carry on", "--start")
        rel = next((self.root / "wiki/tasks").glob("TASK-001-*.md")).relative_to(self.root).as_posix()
        self.change("README.txt", "first")
        text = NOTE.replace(REL, rel)
        self.write(SCRATCHPAD, text)
        then = time.time() - 3600
        os.utime(self.root / SCRATCHPAD, (then, then))
        self.change("src/code.py")
        for branch in ("main", "topic"):
            with self.subTest(branch=branch):
                out = self.view()
                self.assertNotIn("left main", out)
                self.assertNotIn("branch point", out)
                self.assertIn("2 commits came later", self.came_later())
                first = self.ok("rev-list", "--max-parents=0", "HEAD")[:7]
                self.assertRegex(self.line("Commits"), rf"^Commits from {first} on, the first with the task file: (2 \(|none, and 2 on main)")
                self.assertIn("no start commit was saved", self.line("Commits"))
                self.assertEqual(self.json()["work"]["commits"]["checkpoint"], "file")
            self.ok("checkout", "-q", "-B", "topic")
        self.change("src/topic.py")
        self.assertRegex(self.line("Commits"), r"the first with the task file: 1, and 2 on main")
        self.assertIn("3 commits came later", self.came_later())
        for command in (("standby",), ("resume", "TASK-001")):
            self.assertEqual(self.make("task", *command)[0], 0)
        self.assertIn("3 commits came later", self.came_later())

    def test_an_old_note_and_code_that_is_on_main(self):
        self.begin()
        (self.root / "loose.txt").unlink()
        self.write_note("OLD-NOTE", 1)
        self.change("src/on_main.py")
        for command in (("standby",), ("resume", "TASK-001"), ("standby",)):
            self.assertEqual(self.make("task", *command)[0], 0)
        other = self.worktree()
        self.assertEqual(run("task", "resume", "TASK-001", "--root", str(other))[0], 0)
        self.assertIn("OLD-NOTE", self.view(root=other))
        self.assertEqual(self.came_later(other), "1 commit came later")
        self.assertTrue(self.json(root=other)["work"]["note_may_be_older"])

    def test_a_merge_of_work_that_is_older_than_the_note(self):
        self.start_on_branch()
        self.ok("checkout", "-q", "main")
        self.change("src/foreign.py")
        self.ok("checkout", "-q", "topic")
        self.write_note("NOTE-NOW", -0.01)
        self.assertEqual(self.came_later(), "")
        env = {"GIT_COMMITTER_DATE": f"{int(time.time()) + 7200} +0000"}
        with mock.patch.dict(os.environ, env):
            self.ok("merge", "-q", "--no-edit", "main")
        self.assertEqual(self.came_later(), "1 commit came later")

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
        return self.line("Last failure", root)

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
                item.update({"first": moment, "last": moment} if "last" in item else {"recorded": moment})
                item.pop("order", None)  # not there in older records
                item.pop("run", None)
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
        next_second()
        self.assertEqual(self.capture(*self.command), 0)  # a check failed, a capture passed
        self.assertEqual(self.last(), "")
        self.assertIn("Checks: 1 failed", self.view())  # the check itself is not repeated
        self.flag_file.unlink()
        self.assertEqual(self.capture(*self.command), 5)
        self.assertIn("exit 5", self.last())
        self.flag_file.write_bytes(b"")
        next_second()
        self.assertEqual(self.verified(), 0)  # a capture failed, a check passed
        self.assertEqual(self.last(), "")
        self.assertIn("0 failing, 1 passed later", self.make("capture")[1])

    def test_a_pass_that_1_4_0_recorded_in_the_other_source(self):
        self.flag_file.write_bytes(b"")
        self.verified()
        self.flag_file.unlink()
        self.capture(*self.command)
        self.at(verify.VERIFY, "2020-01-01T00:00:09Z", "TASK-001")
        self.at(capture.KIND, OLD)
        self.assertEqual(self.last(), "")
        self.at(verify.VERIFY, NEW, "TASK-001")
        self.assertIn("exit 5", self.last())  # by its length it may have begun in the second of the failure
        self.at(verify.VERIFY, OLD, "TASK-001")
        self.assertIn("exit 5", self.last())  # nobody knows the order: it is shown

    def test_a_failure_before_a_takeover_that_passes_in_the_new_worktree(self):
        other = self.worktree()
        self.record_failure("make it")
        self.make("task", "standby")
        self.assertEqual(run("task", "resume", "TASK-001", "--root", str(other))[0], 0)
        self.assertIn("exit 3", self.last(other))
        self.assertIn("--worktree repo`", self.last(other))
        next_second()
        self.assertEqual(run("capture", "record", "--root", str(other), "--exit-code", "0", "--command", "make it")[0], 0)
        self.assertIn("a pass was reported after it", self.last(other))
        capture.record(other, "make it", 0, known=capture.seen(other))
        self.assertEqual(self.last(other), "")
        self.assertIn("0 failing, 1 passed later", self.make("capture")[1])

    def test_a_pass_for_other_work_elsewhere_does_not_count(self):
        other = self.worktree()
        self.record_failure("make it")
        run("task", "-n", "Second", "--start", "--root", str(other))
        next_second()
        run("capture", "record", "--root", str(other), "--exit-code", "0", "--command", "make it")
        capture.record(other, "make it", 0, known=capture.seen(other))
        self.assertIn("exit 3", self.last())
        self.assertNotIn("reported", self.last())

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
        checks = verify._load(self.root, find_task(self.root, "TASK-001"))  # the page can cut the line before it, when Python has a long path
        self.assertTrue(capture.last_failed(self.root, "TASK-001", checks)["last"]["command"].endswith(" --password [masked]"))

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
        self.assertIn("last failure: unknown, local notes and records do not travel", self.view(root=clone))
        self.assertEqual(run("task", "resume", "TASK-001", "--root", str(clone))[0], 0)
        out = self.view(root=clone)
        self.assertIn("Last failure: unknown, no records on this machine (they do not travel)", out)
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
        self.assertEqual((listed["captures"], listed["counts"]), ([], {"failing": 0, "passed_later": 0, "pass_reported": 0}))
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
        self.assertIn("(not known, recorded before the release of 1.4.0)", self.make("capture")[1])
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

    def test_a_folder_outside_the_repository_is_not_named(self):
        outside = self.root.parent / "somewhere"
        self.record_failure("make it", 3, None, "--cwd", str(outside))
        other = self.worktree()
        shown = run("capture", "show", "1", "--worktree", "repo", "--root", str(other))[1]
        for out in (self.make("capture")[1], run("capture", "--root", str(other))[1], shown, run("capture", "--json", "--root", str(other))[1]):
            self.assertNotIn("somewhere", out)
        self.assertIn("make it (outside the repository)", shown)
        self.assertIsNone(self.data("capture", root=other)["other_worktrees"][0]["captures"][0]["cwd"])
        self.assertEqual(self.data("capture")["captures"][0]["cwd"], str(outside))  # the older key keeps its value

    def test_quotes_do_not_make_two_commands(self):
        self.assertEqual(capture._same('pytest -k "a b"', "."), capture._same("pytest -k 'a b'", "."))
        self.assertNotEqual(capture._same("echo '$X'", "."), capture._same('echo "$X"', "."))
        self.assertNotEqual(capture._same("a && b", "."), capture._same("a '&&' b c", "."))


@without_inherited
class DamagedCaptureTests(Case):
    """Every key of a record: missing or of the wrong type is damaged, never "nothing failed"."""

    WRONG = {"captures": {}, "next": "2", "worktree": 5}
    WRONG_ENTRY = {"number": "1", "command": 5, "cwd": None, "state": "open", "exit_code": "3", "first": 5, "last": "now",
                   "passed": "later", "count": 0, "output": None, "task": 5, "run": "x", "pass_reported": "later"}

    def setUp(self):
        super().setUp()
        self.begin()
        self.record_failure()
        self.path = self.records(capture.KIND)
        self.data = json.loads(self.path.read_bytes())

    def damaged(self, change):
        data = json.loads(json.dumps(self.data))
        change(data)
        self.path.write_bytes(json.dumps(data).encode("utf-8"))
        self.assertIn("Last failure: unknown, some local records cannot be read", self.view())
        for argv in (("capture",), ("capture", "record", "--exit-code", "3", "--command", "make more")):
            before = self.path.read_bytes()
            code, out, err = self.make(*argv)
            self.assertEqual((code, out), (2, ""), argv)
            self.assertIn("damaged", err)
            self.assertNotIn(str(self.root.parent), err)
            self.assertEqual(self.path.read_bytes(), before)

    def test_each_key(self):
        self.assertEqual(set(self.data) - {"schema_version"}, set(self.WRONG))
        self.assertEqual(set(self.data["captures"][0]), set(self.WRONG_ENTRY))
        for key, wrong in self.WRONG.items():
            with self.subTest(wrong=key):
                self.damaged(lambda data: data.update({key: wrong}))
            if key != "worktree":  # older records do not have it
                with self.subTest(missing=key):
                    self.damaged(lambda data: data.pop(key))
        for key, wrong in self.WRONG_ENTRY.items():
            with self.subTest(wrong_entry=key):
                self.damaged(lambda data: data["captures"][0].update({key: wrong}))
            if key not in ("run", "pass_reported"):  # the same
                with self.subTest(missing_entry=key):
                    self.damaged(lambda data: data["captures"][0].pop(key))

    def test_values_that_do_not_fit_together(self):
        for name, change in {
            "only the version": lambda data: [data.pop(key) for key in self.WRONG],
            "failing with exit code 0": lambda data: data["captures"][0].update(exit_code=0),
            "passed without a time": lambda data: data["captures"][0].update(state=capture.PASSED),
            "a number that is given again": lambda data: data.update(next=1),
            "a number twice": lambda data: data["captures"].append(dict(data["captures"][0], command="make two")),
            "an entry that is no object": lambda data: data["captures"].append([]),
        }.items():
            with self.subTest(name):
                self.damaged(change)

    def test_a_record_of_1_4_0(self):
        self.edit(self.path, lambda data: data.pop("worktree"))
        self.assertIn("Last failure (exit 3, ", self.view())
        self.edit(self.path, lambda data: data.update(captures=[], next=7))
        self.record_failure("make more")
        self.assertEqual(json.loads(self.path.read_bytes())["captures"][0]["number"], 7)


@without_inherited
class CutTests(Case):
    """One line says where every shortened text is in full, and that command shows it in full."""

    LONG = "x" * 130

    def cut_line(self, root=None):
        out = self.view(root=root)
        lines = [line for line in out.split("\n") if line.startswith("[cut] in full: ")]
        self.assertEqual(len(lines), 1, out)
        return lines[0]

    def output(self, command):
        done = subprocess.run(command, shell=True, cwd=str(self.root), capture_output=True, text=True, encoding="utf-8", timeout=60,
                              env=dict(os.environ, GIT_PAGER="cat", PYTHONPATH=str(Path(takeover.__file__).resolve().parents[2])))
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def shows(self, name, text, root=None):
        found = re.search(name + r" `([^`]+)`", self.cut_line(root))
        self.assertIsNotNone(found, self.cut_line(root))
        command = re.sub(r"\Alliki", lambda _: '"%s" -m lliki' % sys.executable, found.group(1))
        self.assertIn(text, self.output(command))

    def short(self):
        """A task without anything to cut."""
        self.begin("\n# Goal\n\nShort.\n\n# Acceptance Criteria\n\n- One.\n")
        (self.root / "loose.txt").unlink()

    def test_nothing_is_cut(self):
        self.short()
        self.assertNotIn("[cut]", self.view())

    def test_the_failed_command_and_the_reason(self):
        self.short()
        self.record_failure("make " + self.LONG)
        self.shows("last failure", "make " + self.LONG)

    def test_a_failed_check(self):
        self.short()
        run("task", "verify", "run", "TASK-001", "--root", str(self.root), "--watch", "src", "--", "git", "no-" + self.LONG)
        self.shows("checks", "no-" + self.LONG)
        self.shows("last failure", "no-" + self.LONG)

    def test_a_changed_name(self):
        self.short()
        name = f"src/{self.LONG}.py"
        self.change(name)
        self.assertEqual(run("task", "verify", "run", "TASK-001", "--root", str(self.root), "--watch", "src", "--", "git", "--version")[0], 0)
        self.write(name, "changed\n")
        self.shows("checks", name)

    def test_names_and_subjects(self):
        self.short()
        name = "/".join(["src", *(letter * 75 for letter in "ab"), "end.py"])  # Git for Windows reads no path over 260
        self.write(name, "x\n")
        self.shows("uncommitted", name)
        self.commit("y" * 130)
        self.shows("commits", name)
        self.shows("commits", "y" * 130)

    def test_decisions_and_the_title(self):
        self.short()
        title = "Keep " + "z" * 130
        self.assertEqual(self.make("decisions", "new", "--title", title, "--context", "c", "--decision", "d")[0], 0)
        self.write(REL, self.read(REL).replace("Short.", "Short, see DEC-002.").replace("Carry on", "Carry on " + "w " * 200))
        self.shows("decisions", title)
        self.shows("task", "w " * 199 + "w")

    def test_a_title_in_the_list_of_open_tasks(self):
        self.assertEqual(self.make("task", "-n", "First", "--start")[0], 0)
        path = next((self.root / "wiki/tasks").glob("TASK-001-*.md"))
        path.write_bytes(path.read_bytes().replace(b'"First"', b'"First ' + b"v " * 199 + b'v"'))
        self.assertEqual(self.make("task", "standby")[0], 0)
        self.shows("full:", "v " * 199 + "v")

    def test_a_page_to_read_is_not_cut(self):
        self.short()
        name = "/".join(["docs", *(letter * 90 for letter in "abc"), "end"])
        self.write(f"wiki/{name}.md", "# End\n")
        self.write(REL, self.read(REL).replace("Short.", f"Short, see [[{name}]]."))
        self.assertIn(f"wiki/{name}.md (~", self.view())
        self.assertNotIn("[cut]", self.line("Read:"))


@without_inherited
class NearPathTests(Case):
    """The other worktree is named from the current folder, and the commands run there."""

    def test_the_path_is_relative_and_runs(self):
        self.begin()
        for name in ("other tree", "-dash"):
            with self.subTest(name=name):
                other = self.worktree(name, "side" + name[-4:])
                out = self.view(root=other)
                self.assertNotIn(str(self.root.parent), out)
                self.assertIn(f"--root {os.path.join('..', 'repo')}", out)
                self.run_printed(out.replace("task resume TASK-001`", "task show TASK-001`").replace("task standby", "task show"), other)

    def test_the_source_of_a_takeover(self):
        self.begin()
        other = self.worktree("other tree")
        self.assertEqual(self.make("task", "standby")[0], 0)
        self.assertEqual(run("task", "resume", "TASK-001", "--root", str(other))[0], 0)
        out = self.view()
        self.assertRegex(out, r"--from-worktree ['\"]\.\.[/\\]other tree['\"]")
        self.assertNotIn(str(self.root.parent), out)
        self.run_printed(out, self.root)

    def test_what_is_not_shorter_or_looks_like_an_option(self):
        before = os.getcwd()
        deep = self.root / "a" / "b" / "c"
        for name in ("~tree", "-tree"):
            (deep / name).mkdir(parents=True)
        os.chdir(deep)
        try:
            self.assertEqual(takeover._near(deep.resolve() / "~tree"), os.path.join(".", "~tree"))
            self.assertEqual(takeover._near(deep.resolve() / "-tree"), os.path.join(".", "-tree"))
            top = Path(deep.resolve().anchor)
            self.assertEqual(takeover._near(top), str(top))
            with mock.patch("os.path.relpath", side_effect=ValueError("another drive")):
                self.assertEqual(takeover._near(deep), str(deep))
        finally:
            os.chdir(before)


@without_inherited
class LabelTests(Case):
    """The folder name of a worktree is for the local output only."""

    LABEL = "folder-of-somebody"

    def test_it_reaches_no_tracked_file_and_no_export(self):
        self.begin()
        self.assertEqual(self.make("task", "standby")[0], 0)
        self.commit("on standby")
        tree = self.worktree(self.LABEL)

        def there(*argv, code=0):
            done = run(*argv, "--root", str(tree))
            self.assertEqual(done[0], code, done)
            return done[1] + done[2]

        there("task", "resume", "TASK-001")
        for number, code in (("--version", 0), ("no-such-command", 1)):
            done = run("task", "verify", "run", "TASK-001", "--shared", "--watch", "src", "--root", str(tree), "--", "git", number)
            self.assertEqual(done[0], code, done)
        there("capture", "record", "--exit-code", "3", "--command", "make it")
        self.assertIn(self.LABEL, self.make("capture")[1])  # local output: people know the folder by its name
        texts = [there("context", "--task", "TASK-001", "--format", form) for form in ("json", "markdown")]
        texts += [there("context", "--task", "TASK-001", "--format", "markdown", "--evidence-content"), there("task", "summary", "TASK-001", "--base", "HEAD")]
        there("issues", "new", "--title", "It fails", "--from-capture", "1")
        there("task", "complete", "TASK-001", "--not-verified", "nothing else")
        self.ok("add", "-A", root=tree)
        texts.append(self.ok("grep", "--cached", "-I", "", root=tree))
        self.assertIn("Completion Evidence", texts[-1])
        self.assertIn("no-such-command", texts[-1])
        for text in texts:
            self.assertNotIn(self.LABEL, text)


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
        name = re.search(r"before replacing it, in (lliki/handover/\S*\.json) in the common Git directory", out).group(1)
        self.assertIn("NEXT-TEXT", (self.root / ".git" / name).read_text(encoding="utf-8"))
        self.assertNotIn(str(self.root.parent), out)

    def test_the_json_of_resume_names_it_without_the_home_folder(self):
        self.write(REL, self.read(REL).replace("status: active", "status: standby"))
        code, out, err = self.make("task", "resume", "TASK-001", "--json")
        self.assertEqual(code, 0, err)
        self.assertRegex(json.loads(out)["handover"]["orphan"], r"\Alliki/handover/orphan-[0-9a-f]+\.json\Z")
        self.assertNotIn(json.dumps(str(self.root.parent))[1:-1], out)

    def test_a_note_with_the_id_line_only_is_not_called_nameless(self):
        out = self.view()
        self.assertIn("holds notes and names TASK-001 by the ID line only, without the - **File:** line", out)
        self.assertNotIn("names no task", out)
        self.write(SCRATCHPAD, self.stray.replace("TASK-001", "TASK-009"))
        code, _, err = self.make("task", "standby", "TASK-001")
        self.assertEqual(code, 1)
        self.assertIn("names TASK-009 by the ID line only", err)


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
