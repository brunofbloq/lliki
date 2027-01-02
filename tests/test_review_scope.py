"""What a reviewer sees: the work of one task, and what no check covers (TASK-139, KI-010)."""
import json
import os
import re
import runpy
import sys
import unittest
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import capture, changesummary, checkpoint, localstate

try:  # the module, not the class: unittest would run the tests of an imported class again
    import test_checkpoint as base_tests
    from wp03_support import mark_private, run
except ImportError:
    from tests import test_checkpoint as base_tests
    from tests.wp03_support import mark_private, run

REL = base_tests.REL
TEST = "import sys, unittest\nsys.path.insert(0, 'src')\nimport own\n\nclass T(unittest.TestCase):\n    def test_own(self):\n        pass\n"


@base_tests.without_inherited
class Case(base_tests.Case):
    def summary(self, *extra, task="TASK-001", root=None, code=0):
        got, out, err = run("task", "summary", task, "--root", str(root or self.root), *extra)
        self.assertEqual(got, code, out + err)
        return out if code == 0 else err

    def data(self, *extra, **options):
        return json.loads(self.summary("--json", *extra, **options))

    def names(self, *extra, **options):
        """Changed files that are no task or record file."""
        return [item["path"] for item in self.data(*extra, **options)["changed_files"] if not item["path"].startswith(("wiki/tasks/", "wiki/decisions"))]

    def complete(self, *extra, task="TASK-001", root=None):
        code, out, err = run("task", "complete", task, "--root", str(root or self.root), *extra)
        self.assertEqual(code, 0, out + err)
        return out

    def foreign_on_main(self, *names):
        self.ok("checkout", "-q", "main")
        for name in names or ("src/foreign.py",):
            self.change(name)
        self.ok("checkout", "-q", "topic")

    def documents(self):
        """One document for each file. Made before the task, so they are no work of it."""
        for name in ("own", "foreign", "earlier"):
            self.write(f"wiki/docs/about-{name}.md", f"# {name}\n\nSee `src/{name}.py`.\n")

    def noted(self, out):
        return sorted(re.findall(r"about-(\w+)\.md names src/", out))


@base_tests.without_inherited
class HistoryTests(Case):
    """The files of the task in every shape of history, in the summary, the evidence and the notes."""

    def setUp(self):
        super().setUp()
        self.documents()
        self.start_on_branch()

    def assert_own(self, names=("src/own.py",), notes=("own",)):
        self.assertEqual(self.names(), list(names))
        out = self.complete()
        self.assertEqual(self.noted(out), list(notes))
        evidence = re.findall(r"^  - `([^`]+)` @", self.read(REL), re.MULTILINE)
        self.assertEqual(sorted(evidence), sorted(names))
        self.assertEqual(self.names(), list(names))  # the same once it is completed
        self.commit("complete")
        self.assertEqual(self.names(), list(names))
        return out

    def test_a_merge_of_main(self):
        self.foreign_on_main()
        self.ok("merge", "-q", "--no-edit", "main")
        self.change("src/second.py")
        data = self.data()
        self.assertEqual((data["scope"]["commits"], data["scope"]["between"], data["scope"]["unsure"]), (3, 1, 0), data["scope"])
        line = "2 commits on main or from other branches not counted (1 in this range), `--base COMMIT` counts them"
        self.assertIn(f"- {line}\n", self.summary())
        out = self.assert_own(("src/own.py", "src/second.py"))
        self.assertIn(f"  - {line}\n", out)
        self.assertIn(line, self.read(REL))

    def test_a_file_that_other_work_changed_too(self):
        self.ok("checkout", "-q", "main")
        self.write("src/a.py", "A = 1\nB = 2\n")
        self.commit("theirs")
        self.ok("checkout", "-q", "topic")
        self.write("src/a.py", "# mine\nA = 1\n")
        self.commit("mine")
        done = base_tests.git(self.root, "merge", "-q", "--no-edit", "main")
        if done.returncode:
            self.write("src/a.py", "# mine\nA = 1\nB = 2\n")
            self.commit("merged")
        self.assertEqual(self.data()["scope"]["mixed_files"], ["src/a.py"])
        self.assertIn("other work changed these files too, and their line counts include it: `src/a.py`", self.summary())

    def test_a_rebase_onto_other_work(self):
        self.foreign_on_main("src/foreign.py", "src/foreign2.py")
        self.ok("rebase", "-q", "main")
        scope = self.data()["scope"]
        self.assertEqual(scope["start"], self.ok("rev-parse", "main"))
        self.assertEqual((scope["commits"], scope["between"]), (1, 0))
        self.assert_own()

    def test_a_rebase_after_the_completion(self):
        self.complete()
        self.commit("complete")
        self.foreign_on_main()
        self.ok("rebase", "-q", "main")
        self.assertEqual(self.names(), ["src/own.py"])
        self.change("src/next.py")
        self.assertEqual(self.names(), ["src/own.py"])
        self.assertIn("1 commit after the end of the task not counted: `lliki task summary TASK-001 --since ", self.summary())

    def test_a_squash_into_main(self):
        self.complete()
        self.commit("complete")
        self.foreign_on_main()
        self.ok("checkout", "-q", "main")
        self.ok("merge", "-q", "--squash", "topic")
        self.ok("commit", "-qm", "squashed")
        self.assertIn("src/own.py", self.names())
        # Both commits were made on main here, so only the evidence tells them apart.
        self.assertEqual(self.data()["scope"]["not_in_evidence"], ["src/foreign.py"])
        self.assertIn("may be other work, because the completion evidence does not list them: `src/foreign.py`", self.summary())

    def test_a_start_commit_that_is_gone(self):
        self.write(REL, re.sub(r'base_commit: "[0-9a-f]+"', 'base_commit: "feedfeedfeed"', self.read(REL)))
        self.commit("gone")
        self.assertIn("the start commit is gone, so the work is counted from the first commit with the task file", self.summary())
        self.assert_own()

    def test_a_branch_with_commits_before_the_task_and_a_second_task(self):
        """KI-010: a comparison with main names the files of the first task for the second one."""
        self.complete()
        self.commit("complete the first")
        self.assertEqual(self.make("task", "-n", "Next one", "--start")[0], 0)
        self.commit("start the second")
        self.change("src/second.py")
        self.assertEqual(self.names(task="TASK-002"), ["src/second.py"])
        self.assertEqual(self.names(), ["src/own.py"])
        self.assertEqual(self.noted(self.complete(task="TASK-002")), [])
        self.assertIn("src/own.py", self.names("--base", "main", task="TASK-002"))  # as before

    def test_work_that_main_took_over(self):
        self.ok("checkout", "-q", "main")
        self.ok("merge", "-q", "--ff-only", "topic")
        self.ok("checkout", "-q", "topic")
        self.assert_own()

    def test_a_finished_task_on_a_branch_that_took_it_by_fast_forward(self):
        self.complete()
        self.commit("complete")
        self.ok("checkout", "-q", "main")
        self.ok("merge", "-q", "--ff-only", "topic")
        self.change("src/foreign.py")
        self.assertEqual(self.names(), ["src/own.py"])

    def test_a_clone_says_that_git_cannot_tell(self):
        self.foreign_on_main()
        self.ok("merge", "-q", "--no-edit", "main")
        self.complete()
        self.commit("complete")
        clone = self.root.parent / "clone"
        self.ok("clone", "-q", "-b", "topic", str(self.root), str(clone))
        self.assertIn("src/own.py", self.names(root=clone))
        self.assertIn("Git cannot tell whether these commits are other work, so their files are listed", self.summary(root=clone))

    def test_an_unfinished_merge_is_said(self):
        self.ok("checkout", "-q", "main")
        self.change("src/foreign.py")
        self.ok("checkout", "-q", "topic")
        self.ok("merge", "-q", "--no-commit", "--no-ff", "main")
        self.assertIn("a merge is not finished, so the uncommitted changes include the merged work", self.summary())

    def test_a_document_of_other_work_gets_no_note(self):
        self.foreign_on_main()
        for action in (("merge", "-q", "--no-edit", "main"), ("rebase", "-q", "main")):
            with self.subTest(action=action[0]):
                head = self.ok("rev-parse", "HEAD")
                self.ok(*action)
                self.assertEqual(self.noted(self.complete()), ["own"])
                self.ok("reset", "-q", "--hard", head)


@base_tests.without_inherited
class NeighbourTests(Case):
    """Two tasks on one branch, and work of the task that is not on the branch itself."""

    def setUp(self):
        super().setUp()
        self.documents()
        self.start_on_branch()

    def second(self):
        """The first task pauses, a second one starts and changes a file that a document names."""
        self.assertEqual(self.make("task", "standby", "TASK-001")[0], 0)
        self.assertEqual(self.make("task", "-n", "Next one", "--start")[0], 0)
        self.change("src/foreign.py")

    def test_two_open_tasks_get_a_line_in_every_view(self):
        self.second()
        line = "commits of TASK-002 on this branch may be in here"
        self.assertIn(f"- {line}\n", self.summary())
        self.assertIn("src/foreign.py", self.names())
        out = self.complete()
        self.assertIn(f"  - {line}\n", out)
        self.assertIn(line, self.read(REL))
        self.assertIn("about-foreign.md names src/foreign.py, which this task may have changed", out)

    def assert_line(self, *tasks, task="TASK-001"):
        """The tasks that the summary of a completed task names, in its text and in JSON."""
        out = self.summary(task=task)
        found = re.findall(r"(?m)^- commits of ([^\n]*) on this branch may be in here$", out)
        self.assertEqual(found, [", ".join(tasks)] if tasks else [])
        self.assertEqual(self.data(task=task)["scope"]["mixed_tasks"], list(tasks))
        return out

    def test_interleaved_commits_stay_and_all_views_agree(self):
        self.second()
        self.make("task", "standby", "TASK-002")
        self.make("task", "resume", "TASK-001")
        self.change("src/mine.py")
        self.make("task", "standby", "TASK-001")
        self.make("task", "resume", "TASK-002")
        self.change("src/two.py")
        self.complete(task="TASK-002")
        self.commit("complete the second")
        every = ["src/foreign.py", "src/mine.py", "src/own.py", "src/two.py"]
        self.assert_line("TASK-002")
        self.assertEqual(self.names(), every)
        out = self.complete()
        self.assertIn("  - commits of TASK-002 on this branch may be in here\n", out)
        self.assertIn("commits of TASK-002 on this branch may be in here", self.read(REL))
        self.assert_line("TASK-002")
        self.assertEqual(self.names(), every)
        self.assertNotIn("TASK-001", "".join(re.findall(r"commits of [^\n]* may be in here", self.summary(task="TASK-002"))))

    def test_a_task_file_that_is_not_tracked(self):
        self.make("task", "standby", "TASK-001")
        self.make("task", "-n", "Next one", "--start")
        self.write("src/foreign.py", "x\n")
        self.ok("add", "src/foreign.py")
        self.ok("commit", "-qm", "foreign work")
        self.assert_line("TASK-002")
        self.assertIn("commits of TASK-002 on this branch may be in here", self.complete())
        self.assertIn("commits of TASK-002 on this branch may be in here", self.read(REL))
        self.assert_line("TASK-002")
        self.commit("the task files")  # the start of the second is committed after the end of the first
        self.assert_line("TASK-002")
        self.complete(task="TASK-002")
        self.commit("complete the second")
        self.assert_line("TASK-002")

    def test_a_task_that_starts_after_the_end_is_not_named(self):
        self.make("task", "-n", "Planned next")
        self.change("src/more.py")  # the file of the planned task is in this commit
        self.assert_line()
        self.complete()
        self.assert_line()
        self.make("task", "start", "TASK-002")  # at the commit where the first one ended
        self.change("src/foreign.py")
        self.assert_line()
        self.complete(task="TASK-002")
        self.commit("complete the second")
        self.assert_line()
        self.assert_line(task="TASK-002")  # the first one was over before

    def test_a_task_without_a_commit_is_not_named(self):
        self.make("task", "standby", "TASK-001")
        self.make("task", "-n", "Next one", "--start")
        self.assert_line()
        self.complete(task="TASK-002")
        self.write("src/more.py", "x\n")
        self.assertNotIn("may be in here", self.complete())
        self.commit("both")

    def test_a_start_that_a_rebase_replaced_is_not_named(self):
        self.second()
        self.assert_line("TASK-002")
        self.foreign_on_main("src/trunk.py")
        self.ok("rebase", "-q", "main")
        self.assert_line()
        self.assertEqual(self.names(), ["src/foreign.py", "src/own.py"])

    def test_a_task_of_another_branch_that_left_in_the_middle_is_not_named(self):
        self.ok("checkout", "-q", "-b", "elsewhere")
        self.make("task", "standby", "TASK-001")
        self.make("task", "-n", "Next one", "--start")
        self.change("src/foreign.py")
        self.ok("checkout", "-q", "topic")
        self.change("src/more.py")
        self.complete()
        self.commit("complete")
        self.ok("merge", "-q", "--no-edit", "-X", "ours", "elsewhere")
        self.assertIn("base_commit", self.read("wiki/tasks/TASK-002-next-one.md"))
        self.assert_line()
        self.assertEqual(self.names(), ["src/more.py", "src/own.py"])

    def test_a_range_that_the_other_task_recorded_counts(self):
        self.make("task", "standby", "TASK-001")
        self.make("task", "-n", "Next one", "--start")
        self.change("src/more.py")
        self.assert_line("TASK-002")
        self.complete()
        self.commit("complete")
        later = self.ok("rev-parse", "HEAD")
        self.change("src/foreign.py")
        self.complete("--base", later, task="TASK-002")
        self.commit("complete the second")
        self.assert_line()

    def test_a_task_that_never_started_names_no_task(self):
        self.make("task", "-n", "Planned next")
        self.commit("plan")
        self.make("task", "standby", "TASK-001")
        self.make("task", "-n", "Third one", "--start")
        self.change("src/third.py")
        self.assert_line(task="TASK-002")

    def test_commits_before_the_recorded_range_name_no_task(self):
        self.second()
        self.change("src/more.py")
        self.complete("--base", "HEAD~1")
        self.commit("complete")
        self.assert_line()
        self.assertIn("2 commits between `task start` and this range not counted", self.summary())

    def test_an_open_task_of_a_merged_branch_is_no_neighbour(self):
        self.ok("checkout", "-q", "-b", "elsewhere", "main")
        self.make("task", "-n", "Next one", "--start")
        self.change("src/foreign.py")
        self.ok("checkout", "-q", "topic")
        self.ok("merge", "-q", "--no-edit", "elsewhere")
        self.assertNotIn("TASK-002 on this branch", self.summary())

    def test_work_on_main_before_the_branch_has_a_line_in_every_view(self):
        self.ok("checkout", "-q", "main")
        self.change("src/early.py")
        self.ok("checkout", "-q", "-b", "late")
        self.change("src/late.py")
        line = r"2 commits on main or from other branches not counted, `--base COMMIT` counts them"
        self.assertEqual(self.names(), ["src/late.py"])
        self.assertRegex(self.summary(), line)
        out = self.complete()
        self.assertRegex(out.split("For the reviewer")[1], line)
        self.assertRegex(self.read(REL), line)
        self.commit("complete")
        self.assertRegex(self.summary(), line)
        clone = self.root.parent / "clone"
        self.ok("clone", "-q", "-b", "late", str(self.root), str(clone))
        self.assertRegex(self.summary(root=clone), r"2 commits (on main|between `task start`)[^\n]* not counted, `--base COMMIT` counts them")

    def test_a_later_start_named_by_the_author_has_a_line(self):
        self.change("src/second.py")
        self.complete("--base", "HEAD~1")
        self.commit("complete")
        self.assertEqual(self.names(), ["src/second.py"])
        self.assertIn("1 commit between `task start` and this range not counted, `--base COMMIT` counts them", self.summary())

    def test_damaged_evidence_is_not_missing_evidence(self):
        self.complete()
        good = self.read(REL)
        self.commit("complete")
        for wrong in (re.sub(r"- Commits: [^\n]*", "- Commits: abc..def", good), good.replace("lliki:managed:end id=task-completion", "gone")):
            with self.subTest(wrong=wrong[-60:]):
                self.write(REL, wrong)
                out = run("task", "summary", "TASK-001", "--root", str(self.root))
                self.assertNotIn("has no completion evidence", out[1] + out[2])
                if out[0] == 0:
                    self.assertIn("the completion evidence cannot be read, so later work counts too", out[1])

    def test_many_later_commits_are_counted_exactly(self):
        self.complete()
        self.commit("complete")
        self.change("src/later.py")
        for number in range(4):
            self.write("wiki/tasks/other.md", f"{number}\n")
            self.commit("records")
        with mock.patch.object(checkpoint, "MAX_RANGE", 2):
            self.assertIn("6 commits after the end of the task not counted", self.summary())

    def test_a_submodule_has_its_commit_in_the_evidence(self):
        sub = self.root.parent / "sub"
        sub.mkdir()
        self.ok("init", "-q", root=sub)
        self.ok("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "sub", root=sub)
        self.ok("-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(sub), "libs/sub")
        self.commit("submodule")
        self.complete()
        self.assertIn(f"`libs/sub` @ `{self.ok('rev-parse', 'HEAD', root=sub)[:12]}`", self.read(REL))
        code, out, _ = self.make("task", "verify", "status", "TASK-001", "--json")
        self.assertEqual(json.loads(out)["evidence"], {"files": 3, "listed": 3, "changed": []})

        def state():
            return json.loads(self.make("task", "verify", "status", "TASK-001", "--json")[1])["checks"][0]["state"]

        self.make("task", "reopen", "TASK-001")
        code, out, err = run("task", "verify", "run", "TASK-001", "--root", str(self.root), "--watch", "libs/sub", "--", "git", "--version")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(state(), "valid")
        self.ok("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "next", root=self.root / "libs/sub")
        self.assertEqual(state(), "outdated")


@base_tests.without_inherited
class NewRepositoryTests(Case):
    def test_a_repository_without_a_commit_at_the_start(self):
        self.assertEqual(self.make("task", "-n", "Carry on", "--start")[0], 0)
        self.assertIn("needs a Git repository with a commit", self.summary(code=2))
        self.write("src/own.py", "x\n")
        self.commit("first")
        self.change("src/second.py")
        names = self.names()
        self.assertTrue({"src/own.py", "src/second.py"} <= set(names), names)
        out = self.complete()
        self.assertRegex(self.read(REL), r"- Commits: every commit up to `[0-9a-f]{12}` \(no start commit was saved")
        self.assertRegex(out, r"(?m)^- Commits: `[0-9a-f]{12}` \(2 commits, ")
        self.commit("complete")
        self.change("src/later.py")
        self.assertNotIn("src/later.py", self.names())

    def test_an_unknown_start_lists_only_uncommitted_changes(self):
        self.without_start(branch="topic")
        self.ok("branch", "-m", "main", "trunk")
        self.only("src/before.py")
        self.write("src/now.py", "x\n")
        self.assertIn("src/now.py", self.names())
        self.assertNotIn("src/before.py", self.names())
        self.assertIn("the start of the task is unknown and only uncommitted changes are listed: name the start with --base", self.summary())

    without_start, only = base_tests.CommitTests.without_start, base_tests.CommitTests.only


@base_tests.without_inherited
class SinceTests(Case):
    def setUp(self):
        super().setUp()
        self.start_on_branch()
        self.seen = self.ok("rev-parse", "HEAD")

    def test_only_later_changes(self):
        self.assertEqual(self.names("--since", self.seen), [])
        self.change("src/fix.py")
        self.write("src/open.py", "x\n")
        self.assertEqual(self.names("--since", self.seen), ["src/fix.py", "src/open.py"])
        self.assertIn(f"**Later commits:** `{self.seen[:12]}..", self.summary("--since", self.seen[:10]))
        self.assertIn(f"**Later commits:** none after `{self.ok('rev-parse', 'HEAD')[:12]}`", self.summary("--since", "HEAD"))

    def test_other_work_that_came_later(self):
        self.foreign_on_main()
        self.ok("merge", "-q", "--no-edit", "main")
        self.change("src/fix.py")
        self.assertEqual(self.names("--since", self.seen), ["src/fix.py"])

    def test_a_rebase_since_then(self):
        self.change("src/fix.py")
        self.foreign_on_main()
        self.ok("rebase", "-q", "main")
        self.assertEqual(self.names("--since", self.seen), ["src/fix.py"])
        self.assertIn("the commit of --since was rewritten", self.summary("--since", self.seen))

    def test_after_the_completion(self):
        self.complete()
        self.commit("complete")
        self.change("src/fix.py")
        self.assertEqual(self.names(), ["src/own.py"])
        self.assertEqual(self.names("--since", self.seen), ["src/fix.py"])
        self.assertIn("the task is completed, and changes after its end are listed too", self.summary("--since", self.seen))

    def test_a_completed_task_has_one_true_note(self):
        note = "the task is completed, and changes after its end are listed too"
        self.change("src/more.py")
        self.complete()
        self.commit("complete")
        self.assertNotIn(note, self.summary("--since", self.seen))  # nothing is later than the end but records
        middle = self.ok("rev-parse", "HEAD")
        self.make("task", "-n", "Next one", "--start")
        self.change("src/foreign.py")
        self.complete(task="TASK-002")
        self.commit("complete the second")
        for since in (self.seen, middle):
            out = self.summary("--since", since)
            self.assertEqual(re.findall(r"(?m)^- .*(?:TASK-002|task is|task ended).*$", out.split("**Files:**")[0].split("**Later commits:**")[1]), [f"- {note}"])
            self.assertIn("src/foreign.py", self.names("--since", since))

    def test_a_commit_before_the_start_does_not_add_older_work(self):
        self.complete()
        self.commit("complete")
        self.make("task", "-n", "Next one", "--start")
        self.commit("start")
        self.change("src/second.py")
        self.assertEqual(self.names("--since", self.seen, task="TASK-002"), ["src/second.py"])

    def test_wrong_values(self):
        for value in ("nope", "--output=x", "HEAD:src"):
            with self.subTest(value=value):
                self.assertIn("No such commit", self.summary(f"--since={value}", code=2))
        with self.assertRaises(SystemExit) as stop, mock.patch("sys.stderr"):
            run("task", "summary", "TASK-001", "--since", "HEAD", "--base", "main", "--root", str(self.root))
        self.assertEqual(stop.exception.code, 2)


@base_tests.without_inherited
class CheckTests(Case):
    def setUp(self):
        super().setUp()
        self.start_on_branch()
        self.write("src/own.py", "x = 1\n")
        self.write("tests/test_own.py", TEST)
        self.commit("tested")
        self.suite = (sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests")

    def recorded(self, *command, code=0):
        self.assertEqual(run("task", "verify", "run", "TASK-001", "--root", str(self.root), "--", *command)[0], code)

    def test_a_new_broken_test_file(self):
        self.recorded(*self.suite)
        self.assertNotIn("src/own.py", self.data()["unwatched"])
        self.write("tests/test_broken.py", "import nothing_like_this\n")
        data = self.data()
        self.assertEqual([check["state"] for check in data["checks"]], ["valid"])
        self.assertEqual(data["unwatched"], ["tests/test_broken.py"])
        self.assertIn("**Not watched by a valid check**\n\n- `tests/test_broken.py`\n", self.summary())
        self.assertIn("- repeat all: `lliki task verify rerun TASK-001 --all`", self.summary())

    def test_an_outdated_check_watches_nothing(self):
        self.recorded(*self.suite)
        self.write("src/own.py", "x = 2\n")
        data = self.data()
        self.assertIn("src/own.py", data["unwatched"])
        self.assertEqual(data["repeat"]["numbers"], [1])
        self.assertIn("no valid check ran its tests", self.summary())

    def test_skipped_tests_watch_nothing(self):
        self.write("tests/test_own.py", TEST.replace("    def", "    @unittest.skip('later')\n    def"))
        self.recorded(*self.suite)
        data = self.data()
        self.assertEqual(data["checks"][0]["state"], "valid")
        self.assertIn("src/own.py", data["unwatched"])
        self.assertIn("the tests or checks in them were skipped", " ".join(data["missing"]))

    def test_failed_and_outdated_checks_are_never_cut(self):
        self.recorded(*self.suite)
        path = self.records("verify", "TASK-001")

        def many(data):
            first = data["checks"][0]
            kinds = ["passed"] * 12 + ["failed"] * 11
            data["checks"] = [{**first, "number": number, "command": ["tool", f"n{number:02d}"], "result": kind}
                              for number, kind in enumerate(kinds, 1)]
            data["checks"][0]["files"] = {"src/own.py": "0" * 40}
        self.edit(path, many)
        out = self.summary()
        self.assertEqual(len(re.findall(r"(?m)^- failed: ", out)), 11)
        self.assertEqual(len(re.findall(r"(?m)^- outdated: ", out)), 1)
        self.assertEqual(len(re.findall(r"(?m)^- valid: ", out)), 1)
        self.assertIn("- and 10 more\n", out)
        self.assertIn("lists that are cut here: `lliki task summary TASK-001 --json`", out)

    def test_valid_is_never_called_reviewed(self):
        self.recorded(*self.suite)
        out = self.summary() + self.complete()
        self.assertNotIn("reviewed", out.lower())
        self.assertIn("so it can be skipped", out)

    def test_a_clone_shows_the_lines_of_the_task_file(self):
        for command, code in (("import sys; sys.exit(3)", 1), ("pass", 0)):
            self.assertEqual(run("task", "verify", "run", "TASK-001", "--root", str(self.root), "--shared", "--", sys.executable, "-c", command)[0], code)
        self.commit("shared")
        clone = self.root.parent / "clone"
        self.ok("clone", "-q", "-b", "topic", str(self.root), str(clone))
        out = self.summary(root=clone)
        self.assertIn("1 check(s) failed according to the task file", out)
        self.assertEqual(out.count("no record on this machine, the task file says"), 2)

    def test_damaged_checks_do_not_stop_the_completion(self):
        self.recorded(*self.suite)
        self.records("verify", "TASK-001").write_bytes(b"{")
        out = self.complete()
        self.assertIn("  - the recorded checks cannot be read", out)
        block = out.split("For the reviewer")[1]
        self.assertNotIn("no check is recorded", block.lower())
        self.assertNotIn("no valid check watched", block)
        self.assertIn("so nobody can tell which changed files they watched", block)
        self.assertEqual(set(re.findall(r"`(lliki task verify[^`]*)`", out)), {"lliki task verify status TASK-001"})
        self.assertIn("are damaged", run("task", "verify", "status", "TASK-001", "--root", str(self.root))[2])
        self.assertNotIn(str(self.root.parent), out)


@base_tests.without_inherited
class FailureTests(Case):
    def setUp(self):
        super().setUp()
        self.start_on_branch()

    def test_each_failure_that_never_passed(self):
        self.record_failure("make one", 3)
        self.record_failure("make two", 4)
        self.record_failure("make two", 0)  # only reported: nobody knows the order
        self.assertEqual([(item["command_text"], item["pass_reported"]) for item in self.data()["failures"]["never_passed"]], [("make one", False), ("make two", True)])
        self.assertRegex(self.summary(), r"(?m)^- `make two`: exit 4, .*; a pass was reported after it, the order is not known$")
        capture.record(self.root, "make two", 0, known=capture.seen(self.root))
        found = self.data()["failures"]
        self.assertEqual([(item["command_text"], item["exit_code"]) for item in found["never_passed"]], [("make one", 3)])
        self.assertRegex(self.summary(), r"(?m)^- `make one`: exit 3, \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_the_completion_counts_reported_passes_apart(self):
        for command, code in (("make one", 3), ("make two", 4), ("make two", 0)):
            self.record_failure(command, code)
        out = self.complete()
        self.assertIn("1 captured failure that never passed", out)
        self.assertIn("1 captured failure with a later reported pass, the order is not known", out)

    def test_none(self):
        self.assertIn("that never passed:** none is recorded on this machine", self.summary())

    def test_failures_without_a_task_are_counted(self):
        self.record_failure("make loose", 3)
        self.edit(self.records(capture.KIND), lambda data: data["captures"][0].update(task=None))
        out = self.summary()
        self.assertIn("- 1 more captured without a task", out)
        self.assertNotIn("make loose", out)

    def test_no_output_no_outside_folder_and_no_worktree_name(self):
        side = self.worktree("secret-worktree")
        self.record_failure("make far", 3, side)
        self.record_failure("make near", 3)
        for root, place in ((self.root, str(self.root.parent / "elsewhere")), (side, "src")):
            self.edit(self.records(capture.KIND, root=root), lambda data, place=place: data["captures"][0].update(
                cwd=place, output="OUTPUT-TEXT", task="TASK-001"))
        out = self.summary() + self.summary("--json") + self.complete()
        self.assertIn("make near`: exit 3, ", out)
        self.assertIn(", outside the repository", out)
        self.assertRegex(out, r"make far`: exit 3, .*, in `src`, in another worktree")
        for text in ("OUTPUT-TEXT", "elsewhere", "secret-worktree"):
            self.assertNotIn(text, out)

    def test_damaged_records_are_not_none(self):
        self.record_failure("make one", 3)
        self.records(capture.KIND).write_bytes(b"{")
        out = self.summary()
        self.assertIn("the captured commands of 1 worktree cannot be read", out)
        self.assertNotIn("none is recorded", out)
        self.assertIn("captured commands on this machine cannot be read", self.complete())


@base_tests.without_inherited
class BlockTests(Case):
    def setUp(self):
        super().setUp()
        self.start_on_branch()

    def block(self, out):
        return out.split("For the reviewer, to copy:", 1)[1]

    def test_the_range_exists_and_the_command_runs(self):
        self.record_failure("make it", 3)
        block = self.block(self.complete("--not-verified", "Windows"))
        first, last = re.search(r"`([0-9a-f]{12})\.\.([0-9a-f]{12})` \(1 commit, 1 file\)", block).groups()
        self.assertEqual(self.ok("rev-list", "--count", f"{first}..{last}"), "1")
        for text in ("no check is recorded", "1 captured failure that never passed", "not verified: Windows", "1 changed file that no valid check"):
            self.assertIn(text, block)
        self.assertEqual(self.run_printed(block, self.root), ["lliki task summary TASK-001"])

    def test_the_files_are_those_of_the_range(self):
        for committed in (1, 0):
            with self.subTest(committed=committed):
                start = self.ok("rev-parse", "HEAD~1" if committed else "HEAD")
                self.write("src/open1.py", "x\n")
                self.write("src/open2.py", "x\n")
                self.write(REL, re.sub(r'base_commit: "[0-9a-f]+"', f'base_commit: "{start[:12]}"', self.read(REL)))
                block = self.block(self.complete())
                if committed:
                    count = len(self.ok("diff", "--name-only", f"{start}..HEAD").split())
                    self.assertIn(f"- Commits: `{start[:12]}..{self.ok('rev-parse', 'HEAD')[:12]}` (1 commit, {count} file)\n", block)
                else:
                    self.assertIn(f"- Commits: none after `{start[:12]}`\n", block)
                self.assertIn("  - 2 uncommitted files are not in this range: commit them first\n", block)
                self.make("task", "reopen", "TASK-001")

    def test_the_index_of_the_notes_is_not_private(self):
        self.assertEqual(self.make("note", "-n", "SECRET words", "--title", "Hidden")[0], 0)
        self.write("wiki/notes/notes-index.md", "# Index\n")
        self.ok("add", "-f", "wiki/notes/notes-index.md")
        self.ok("commit", "-qm", "index")
        data = self.data()
        self.assertEqual(data["files"]["private"], 0)
        self.assertIn("wiki/notes/notes-index.md", [item["path"] for item in data["changed_files"]])
        self.assertNotIn("idden", self.summary())

    def test_uncommitted_work_and_a_given_base(self):
        self.write("src/open.py", "x\n")
        block = self.block(self.complete("--base", "main"))
        self.assertIn("1 uncommitted file is not in this range: commit it first", block)
        self.assertEqual(self.run_printed(block, self.root), [f"lliki task summary TASK-001 --base {self.ok('rev-parse', 'main')[:12]}"])
        self.commit("the rest")
        self.assertEqual(self.names(), ["src/open.py", "src/own.py"])

    def test_json_is_one_document_and_a_repeat_has_no_block(self):
        data = json.loads(self.complete("--json"))
        self.assertEqual(data["review"]["command"], "lliki task summary TASK-001")
        self.assertEqual((data["review"]["commits"], data["review"]["files"], data["completion"]["files"]), (1, 1, 1))
        self.assertNotIn("review", json.loads(self.complete("--json")))
        self.assertNotIn("review", json.loads(self.make("task", "reopen", "TASK-001", "--json")[1]))
        self.assertNotIn("review", json.loads(self.complete("--dry-run", "--json")))

    def test_private_files_are_counted_and_a_private_task_has_no_block(self):
        self.write("wiki/docs/secret-plan.md", "---\nprivate: true\n---\n# Secret plan\n")
        self.write("wiki/docs/secret-gone.md", "---\nprivate: true\n---\n# Secret gone\n")
        self.commit("both")
        self.ok("rm", "-q", "wiki/docs/secret-gone.md")
        self.ok("commit", "-qm", "gone")
        self.ok("mv", "wiki/docs/secret-plan.md", "wiki/docs/secret-moved.md")
        out = self.summary() + self.summary("--json") + self.complete() + self.read(REL)
        self.assertNotIn("secret-", out)
        self.assertEqual(self.data()["files"]["private"], 1)  # the other one came and went
        self.make("task", "-n", "Hidden words", "--start")
        mark_private(self.root, "wiki/tasks/TASK-002-hidden-words.md")
        out = self.complete(task="TASK-002")
        self.assertNotIn("For the reviewer", out)
        self.assertNotIn("idden", out)


if __name__ == "__main__":
    unittest.main()
