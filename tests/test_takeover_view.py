"""Plain ``lliki context``: what is needed to continue the work, in one call (TASK-136)."""
import io
import json
import os
import re
import runpy
import stat
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

import lliki
from lliki.cli import main
from lliki.core import criteria, takeover

try:
    from wp03_support import IsolatedHome, git, run, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, git, run, snapshot

REL = "wiki/tasks/TASK-001-carry-on.md"
SCRATCHPAD = "wiki/tasks/scratchpad.md"
BODY = """
# Goal

GOAL-TEXT of the work.

A second paragraph.

# Acceptance Criteria

- [ ] CRITERION-OPEN stays
  on two lines.
- [x] CRITERION-DONE.
- CRITERION-PLAIN has no box.

# Context

Follows DEC-001 and DEC-999, see [[docs/focus]].
"""
NOTE = ("# Active Task Scratchpad\n\n## Task\n\n- **File:** `%s`\n- **ID:** TASK-001\n\n## Current State\n\nX.\n\n"
        "## Next Action\n\nNEXT-TEXT now.\n\n## Blocker\n\n- BLOCKER-TEXT here.\n" % REL)


class View(IsolatedHome):
    use_git = True

    def write(self, relative, text, root=None):
        path = (root or self.root) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def commit(self, message, root=None):
        self.assertEqual(git(root or self.root, "add", "-A").returncode, 0)
        self.assertEqual(git(root or self.root, "commit", "-qm", message).returncode, 0)

    def begin(self, body=BODY):
        """One task that is started, with its note, one commit and one uncommitted file."""
        self.assertEqual(self.make("task", "-n", "Carry on")[0], 0)
        front = self.read(REL).split("\n---\n", 1)[0] + "\n---\n"
        self.write(REL, front + body)
        self.write("wiki/docs/focus.md", "# Focus\n\n" + "word " * 80)
        self.write("src/a.py", "A = 1\n")
        self.assertEqual(self.make("decisions", "new", "--title", "Keep it", "--context", "c", "--decision", "d")[0], 0)
        self.commit("seed")
        self.assertEqual(self.make("task", "start", "TASK-001")[0], 0)
        self.write(SCRATCHPAD, NOTE)
        self.commit("COMMIT-TEXT")
        self.write("loose.txt", "x\n")

    def view(self, *extra, root=None):
        """The output of ``lliki context`` started in ``root``, as an agent does."""
        before = os.getcwd()
        os.chdir(root or self.root)
        try:
            code, out, err = run("context", *extra)
        finally:
            os.chdir(before)
        self.assertEqual(code, 0, out + err)
        self.assertTrue(out.strip())
        return out

    def json(self, root=None):
        return json.loads(self.view("--json", root=root))

    def run_printed(self, out, cwd):
        """Every command between backticks runs in ``cwd`` as it is printed. Returns the commands."""
        env = dict(os.environ, PYTHONPATH=str(Path(lliki.__file__).resolve().parents[1]), GIT_PAGER="cat")
        commands = re.findall(r"`((?:lliki|git) [^`]+)`", out)
        for command in commands:
            typed = re.sub(r"\Alliki", lambda _: '"%s" -m lliki' % sys.executable, command)
            done = subprocess.run(typed, shell=True, cwd=str(cwd), env=env, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=60, stdin=subprocess.DEVNULL)
            self.assertEqual(done.returncode, 0, command + "\n" + done.stdout + done.stderr)
        return commands

    def flag(self, relative, *lines):
        """Front matter lines added to a document, as older versions or an editor wrote them."""
        self.write(relative, self.read(relative).replace("\n---\n", "\n" + "\n".join(lines) + "\n---\n", 1))

    def check(self, *command, shared=False, watch="src/a.py"):
        extra = ("--shared",) if shared else ()
        return run("task", "verify", "run", "TASK-001", "--root", str(self.root), "--watch", watch, *extra, "--", *command)[0]

    def capture(self, *command):
        """``lliki capture -- COMMAND``, which copies bytes to standard output."""
        with mock.patch("sys.stdout", io.TextIOWrapper(io.BytesIO(), encoding="utf-8")):
            return main(["capture", "--root", str(self.root), "--", *command])

    def test_all_facts_in_one_call(self):
        self.begin()
        self.assertEqual(self.check("git", "--version"), 0)
        self.write("src/a.py", "A = 2\n")
        self.assertEqual(self.check("git", "no-such-command"), 1)
        self.assertEqual(self.make("capture", "record", "--exit-code", "3", "--command", "make CAPTURED")[0], 0)
        before = snapshot(self.root)
        out = self.view()
        self.assertEqual(snapshot(self.root), before, "the view wrote something")
        for text in ("TASK-001 Carry on [active]", "Goal: GOAL-TEXT of the work. [cut]\n", "Open criteria: 2 of 3",
                     "- CRITERION-OPEN stays on two lines.", "- CRITERION-PLAIN has no box.",
                     "Next action (private, local): NEXT-TEXT now.", "Blocker (private, local): BLOCKER-TEXT here.",
                     " COMMIT-TEXT", "loose.txt", "Checks: 1 failed, 1 outdated", "- failed: git no-such-command",
                     "- outdated: git --version (changed: src/a.py)", "`lliki capture show 1`): make CAPTURED",
                     "- DEC-001 [Accepted] Keep it", "- DEC-999: not found in wiki/decisions.md",
                     "wiki/docs/focus.md (~103)", "`lliki decisions --brief`"):
            self.assertIn(text, out)
        self.assertRegex(out, r"Commits since the start [0-9a-f]{7}: 1\n")
        self.assertRegex(out, r"Last failure \(exit 3, \d{4}-\d\d-\d\d \d\d:\d\d UTC, ")
        self.assertNotIn("CRITERION-DONE", out)
        self.assertNotIn(" 0 failed", out)
        self.assertNotIn("reviewed", out)
        self.assertLess(len(out) / 4, 1000)

    def test_a_valid_check_is_not_called_reviewed(self):
        self.begin()
        self.assertEqual(self.check("git", "--version"), 0)
        self.assertIn("Checks: 1 valid (need no rerun; not a review)\n", self.view())

    def test_a_capture_is_shown_until_it_passes(self):
        self.begin()
        self.assertIn("Last failure: unknown, no records on this machine (they do not travel)", self.view())
        self.assertEqual(self.make("capture", "record", "--exit-code", "4", "--command", "make older")[0], 0)
        flag = self.root.parent / "pass"
        script = "import os, sys; print('OUTPUT-TEXT'); sys.exit(0 if os.path.exists(%r) else 3)" % str(flag)
        self.assertEqual(self.capture(sys.executable, "-c", script), 3)
        out = self.view()
        self.assertIn("Last failure (exit 3, ", out)
        self.assertIn("- 1 more: `lliki capture list`", out)
        self.assertNotIn("\nOUTPUT-TEXT", out)
        flag.write_bytes(b"")
        time.sleep(1.01 - time.time() % 1)  # in the second of the failure it stays (DEC-086)
        self.assertEqual(self.capture(sys.executable, "-c", script), 0)
        out = self.view()
        self.assertIn("(exit 4, ", out)
        self.assertNotIn("(exit 3, ", out)

    def test_cut_text_names_the_command_that_shows_it(self):
        criteria = "\n".join(f"- [ ] number {number} " + "long " * 60 for number in range(9))
        self.begin(f"\n# Goal\n\n{'goal ' * 200}\n\n# Acceptance Criteria\n\n{criteria}\n")
        self.write(SCRATCHPAD, NOTE.replace("BLOCKER-TEXT", "BLOCKER-TEXT " + "wait " * 300))
        for number in range(7):
            self.check("git", f"no-such-{number}")
            self.write(f"more-{number}.txt", "x\n")
            self.write(f"other-{number}.txt", "x\n")
        out = self.view()
        self.assertIn("- 4 more: `lliki context --task TASK-001`", out)
        self.assertIn("Checks: 7 failed", out)
        self.assertIn("- 2 more: failed or outdated, see `lliki task verify status TASK-001`", out)
        self.assertIn("more: `git status --short -uall`", out)
        blocker = next(line for line in out.split("\n") if line.startswith("Blocker"))
        self.assertTrue(blocker.endswith(" [cut]"), blocker)
        self.assertIn(f"[cut] in full: task `lliki context --task TASK-001`, notes {SCRATCHPAD}", out)
        self.assertLess(len(out) / 4, 2000)

    def test_exports_and_json_hold_no_private_note(self):
        self.begin()
        for extra in (("--json",), ("--task", "TASK-001"), ("--format", "json"), ("--format", "markdown")):
            out = self.view(*extra)
            self.assertNotIn("NEXT-TEXT", out, extra)
            self.assertNotIn("BLOCKER-TEXT", out, extra)
        work = json.loads(self.view("--json"))["work"]
        self.assertEqual((work["next_action"], work["blocker"]), ({"written": True}, {"written": True}))

    def test_json_keeps_the_keys_and_values_of_1_4_0(self):
        self.begin()
        folders = {name: f"wiki/{name}/{name}-index.md" for name in ("docs", "exploratory", "notes", "tasks")}
        expected = {"mode": "resume", "entry": "wiki/wiki-index.md", "scratchpad": SCRATCHPAD, "active_task": REL,
                    "decisions": "wiki/decisions.md", "lessons": "wiki/lessons_learned.md", "collections": folders, **folders}
        data = json.loads(self.view("--json"))
        self.assertEqual(set(data) - set(expected), {"work"})
        self.assertEqual({key: data[key] for key in expected}, expected)
        self.assertEqual(self.make("task", "standby")[0], 0)
        self.assertEqual(json.loads(self.view("--json")), {**expected, "mode": "new-work", "active_task": None})

    def test_a_private_task_is_not_named(self):
        self.begin("\n# Goal\n\nHIDDEN-GOAL\n\n# Acceptance Criteria\n\n- HIDDEN-CRITERION\n")
        self.write(REL, self.read(REL).replace("\n---\n", "\nprivate: true\n---\n", 1))
        self.check("git", "HIDDEN-COMMAND")
        for out in (self.view(), self.view("--json")):
            self.assertIn("TASK-001", out)
            for text in ("Carry on", "carry-on", "HIDDEN"):
                self.assertNotIn(text, out)
        self.assertIn("Uncommitted: 2 file(s)", self.view())
        self.assertIn("- failed: (command not shown: private task)", self.view())

    def test_the_task_of_another_worktree(self):
        self.begin()
        self.assertEqual(self.make("capture", "record", "--exit-code", "3", "--command", "make CAPTURED")[0], 0)
        other = self.root.parent / "other tree"
        self.assertEqual(git(self.root, "worktree", "add", "-q", "-b", "side", str(other)).returncode, 0)
        out = self.view(root=other)
        for text in ("Active in another worktree, ", "NEXT-TEXT", "BLOCKER-TEXT", "loose.txt", "make CAPTURED", " COMMIT-TEXT",
                     "`lliki task standby TASK-001 --root "):  # the main checkout is no source for --from-worktree
            self.assertIn(text, out)
        data = json.loads(self.view("--json", root=other))
        self.assertEqual((data["mode"], data["active_task"], data["work"]["source"]), ("new-work", None, "other-worktree"))
        # The printed commands work, and then the state is here.
        self.assertEqual(run("task", "standby", "TASK-001", "--root", str(self.root))[0], 0)
        self.assertEqual(run("task", "resume", "TASK-001", "--root", str(other))[0], 0)
        self.assertIn("NEXT-TEXT", self.view(root=other))
        self.write("wip.txt", "x\n", other)
        # Now the first worktree sees the linked one, which --from-worktree accepts.
        out = self.view()
        self.assertIn("`lliki task resume TASK-001 --from-worktree ", out)
        self.assertIn("wip.txt", out)
        self.assertEqual(self.make("task", "resume", "TASK-001", "--from-worktree", str(other))[0], 0)
        out = self.view()
        self.assertIn("NEXT-TEXT", out)
        self.assertIn("Also active in another worktree: ", out)

    def test_a_clone_shows_the_shared_checks_and_what_is_missing(self):
        self.begin()
        self.check("git", "no-such-command", shared=True)
        self.check("git", "--version", shared=True)
        self.commit("checks")
        clone = self.root.parent / "clone"
        self.assertEqual(git(self.root, "clone", "-q", str(self.root), str(clone)).returncode, 0)
        out = self.view(root=clone)
        for text in ("this is the only one marked active", "local notes and records do not travel", "none recorded on this machine",
                     "1 passed elsewhere by the task file and may be outdated", "- failed: git no-such-command (from the task file)",
                     "blocker, last failure: unknown"):
            self.assertIn(text, out)

    def test_open_tasks_are_named_without_an_active_one(self):
        self.begin()
        self.assertEqual(self.make("task", "standby")[0], 0)
        out = self.view()
        self.assertIn("No active task in this worktree", out)
        self.assertIn("- TASK-001 Carry on [standby]", out)

    def test_an_unreadable_task_file_is_reported(self):
        self.begin()
        self.write(REL, "no front matter\n")
        self.assertIn("the task file wiki/tasks/TASK-001-carry-on.md cannot be read as a task", self.view())
        (self.root / REL).write_bytes(b"\xff\xfe\x00")
        self.assertIn("cannot be read as a task", self.view())
        self.view("--json")

    def test_without_commits_and_without_git(self):
        self.assertEqual(self.make("task", "-n", "Carry on")[0], 0)
        self.assertIn("Commits: none yet", self.view())
        self.assertEqual(self.make("task", "start", "TASK-001")[0], 0)
        self.assertIn("(no commit yet)", self.view())
        with mock.patch.dict(os.environ, {"PATH": str(self.root.parent / "empty")}):
            out = self.view()
        self.assertIn("Commits: unknown (not a Git repository, or Git does not answer)", out)
        self.assertIn("Uncommitted: unknown", out)

    def test_control_characters_do_not_reach_the_terminal(self):
        self.begin("\n# Goal\n\nA\x1b[31mB\x07\n")
        self.write(SCRATCHPAD, NOTE.replace("NEXT-TEXT", "NEXT\x1b]0;x"))
        self.assertNotIn("\x1b", self.view())


    # ---------------------------------------------------- corrections of the first review

    def test_a_private_task_shows_no_reason_and_only_counts(self):
        self.begin()
        self.flag(REL, "private: true", 'status_reason: "HIDDEN-REASON"')
        self.make("capture", "record", "--exit-code", "3", "--command", "make HIDDEN-COMMAND")
        for out in (self.view(), self.view("--json")):
            for text in ("HIDDEN", "Carry on", "carry-on", "GOAL-TEXT", "COMMIT-TEXT", "loose.txt"):
                self.assertNotIn(text, out)
        self.assertIn("NEXT-TEXT", self.view())

    def test_private_paths_are_counted_also_when_deleted(self):
        self.begin()
        private = "---\nprivate: true\n---\n# X\n"
        self.write("wiki/notes/hidden-note.md", "# No mark\n")
        self.write("wiki/docs/hidden-doc.md", private)
        self.write("wiki/docs/hidden-index.md", private)
        self.write("wiki/docs/open-doc.md", "# Open\n")
        self.assertEqual(git(self.root, "add", "-f", "wiki/notes/hidden-note.md", "wiki/docs").returncode, 0)
        self.assertEqual(git(self.root, "reset", "-q", "--", "wiki/docs/hidden-index.md").returncode, 0)
        self.assertEqual(git(self.root, "commit", "-qm", "docs").returncode, 0)
        self.assertEqual(git(self.root, "add", "-f", "wiki/docs/hidden-index.md").returncode, 0)  # only in the index
        for name in ("wiki/notes/hidden-note.md", "wiki/docs/hidden-doc.md", "wiki/docs/hidden-index.md", "wiki/docs/open-doc.md"):
            (self.root / name).unlink()
        self.write("wiki/notes/hidden-new.md", "# New\n")
        self.write("wiki/raw/hidden-raw.txt", "x\n")
        self.assertEqual(git(self.root, "add", "-f", "wiki/raw/hidden-raw.txt").returncode, 0)
        self.assertEqual(self.json()["work"]["uncommitted"]["private"], 5)
        for out in (self.view(), self.view("--json")):
            self.assertNotIn("hidden", out)
            self.assertIn("wiki/docs/open-doc.md", out)
        with mock.patch.object(takeover, "run_git", return_value=None):  # Git cannot show the old version
            self.assertNotIn("open-doc", self.view())

    def test_a_deleted_private_file_of_a_check_is_not_named(self):
        self.begin()
        self.write("wiki/docs/hidden-doc.md", "---\nprivate: true\n---\n# X\n")
        self.assertEqual(git(self.root, "add", "-f", "wiki/docs/hidden-doc.md").returncode, 0)
        self.commit("doc")
        self.assertEqual(run("task", "verify", "run", "TASK-001", "--root", str(self.root), "--watch", "wiki/docs", "--",
                             "git", "--version")[0], 0)
        (self.root / "wiki/docs/hidden-doc.md").unlink()
        out = self.view()
        self.assertIn("- outdated: git --version", out)
        self.assertNotIn("hidden", out)

    def test_an_unreadable_scratchpad_is_said_and_no_task_is_called_active(self):
        self.begin()
        path = self.root / SCRATCHPAD

        def problem(expected):
            out = self.view()
            self.assertIn(expected, out)
            for text in ("GOAL-TEXT", "only one marked active", "No scratchpad names", "No active task"):
                self.assertNotIn(text, out)
            self.assertIn("- TASK-001 Carry on [active]", out)
            data = self.json()
            self.assertNotIn("work", data)
            self.assertTrue(any(expected in item for item in data["warnings"]), data)

        path.write_bytes(b"\xff\xfe\x00")
        problem("scratchpad.md cannot be read")
        other = "wiki/tasks/TASK-002-other.md"
        self.assertEqual(self.make("task", "-n", "Other")[0], 0)
        self.write(SCRATCHPAD, NOTE.replace("- **ID:**", f"- **File:** `{other}`\n- **ID:**"))
        problem("names more than one task")
        self.write("wiki/other.md", self.read(REL))
        self.write(SCRATCHPAD, NOTE.replace(REL, "wiki/tasks/../other.md"))
        problem("names a file that is not a task here")
        self.write(SCRATCHPAD, NOTE)
        if os.name == "posix" and os.geteuid() != 0:
            path.chmod(0)
            try:
                problem("scratchpad.md cannot be read")
            finally:
                path.chmod(stat.S_IRUSR | stat.S_IWUSR)
        if hasattr(os, "mkfifo"):
            path.unlink()
            os.mkfifo(path)
            problem("is not a regular file")
            path.unlink()
            path.symlink_to("nowhere")
            problem("scratchpad.md cannot be read")

    def test_two_active_tasks_are_said(self):
        self.begin()
        self.assertEqual(self.make("task", "-n", "Second")[0], 0)
        second = "wiki/tasks/TASK-002-second.md"
        self.write(second, self.read(second).replace("status: planned", "status: active"))
        (self.root / SCRATCHPAD).unlink()
        said = "2 tasks are marked active, none is named in the scratchpad"
        out = self.view()
        self.assertIn(said, out)
        self.assertNotIn("No active task", out)
        self.assertEqual(self.json()["warnings"], [said])
        for ident in ("TASK-001", "TASK-002"):  # the user picks one of them
            line = next(line for line in out.split("\n") if line.startswith(f"- {ident} "))
            self.assertEqual(self.run_printed(line, self.root), [f"lliki task resume {ident}"])
            (self.root / SCRATCHPAD).unlink()

    def test_every_printed_command_runs(self):
        long = "wait " * 300
        self.begin("\n# Goal\n\n" + "goal " * 200 + "\n\n# Acceptance Criteria\n\n" + "- [ ] one " * 90 + "\n- two" * 9
                   + "\n\n# Context\n\n" + " ".join(f"DEC-{number:03d}" for number in range(1, 9)) + "\n")
        self.write(SCRATCHPAD, NOTE.replace("BLOCKER-TEXT", long))
        for number in range(7):
            self.check("git", f"no-such-{number}")
            self.make("capture", "record", "--exit-code", "3", "--command", f"make {number}")
            self.write(f"src/{number}.py", "x\n")
            self.commit(f"commit {number}")
        for number in range(12):
            self.write(f"new-{number}.txt", "x\n")
        commands = self.run_printed(self.view(), self.root)
        for part in ("context --task", "decisions show DEC-001", "decisions --brief", "verify status", "capture show", "capture list",
                     "log --oneline", "status --short"):
            self.assertTrue(any(part in command for command in commands), (part, commands))
        other = self.root.parent / "other tree"
        self.assertEqual(git(self.root, "worktree", "add", "-q", "-b", "side", str(other)).returncode, 0)
        out = self.view(root=other)
        self.assertIn("notes ../repo/wiki/tasks/scratchpad.md", out.replace(os.sep, "/"))  # not the one here
        self.run_printed(out, other)
        self.run_printed(self.view(root=other), other)  # taken over
        # Started elsewhere, the commands name the repository.
        elsewhere = self.root.parent / "elsewhere"
        elsewhere.mkdir()
        before = os.getcwd()
        os.chdir(elsewhere)
        try:
            out = run("context", "--root", str(other))[1]
        finally:
            os.chdir(before)
        self.assertIn("--root", out)
        self.run_printed(out, elsewhere)

    def test_every_printed_command_runs_for_a_private_task(self):
        self.begin()
        self.check("git", "no-such-command")
        self.make("capture", "record", "--exit-code", "3", "--command", "make x")
        self.flag(REL, "private: true")
        self.assertTrue(any("--include-private" in command for command in self.run_printed(self.view(), self.root)))
        self.write(REL, re.sub(r'\nid: [^\n]*', "", self.read(REL), count=1))  # known by its file name only
        out = self.view()
        self.assertNotIn("carry", out.lower())
        self.run_printed(out, self.root)

    def test_every_printed_command_runs_without_an_active_task(self):
        self.begin()
        self.make("task", "standby")
        self.assertTrue(any("resume TASK-001" in command for command in self.run_printed(self.view(), self.root)))

    def test_the_default_next_action_is_not_written(self):
        self.assertEqual(self.make("task", "-n", "Carry on", "--start")[0], 0)
        self.assertIn("Next action, blocker (private, local): not written, still the default text\n", self.view())
        self.assertEqual(self.json()["work"]["next_action"], {"written": False})

    def test_a_goal_with_more_paragraphs_is_marked(self):
        self.begin()
        out = self.view()
        self.assertIn("Goal: GOAL-TEXT of the work. [cut]\n", out)
        self.assertIn("[cut] in full: task `lliki context --task TASK-001`", out)

    def test_a_goal_that_is_not_written_is_not_cut(self):
        self.assertEqual(self.make("task", "-n", "Carry on", "--start")[0], 0)
        front = self.read(REL).split("\n---\n", 1)[0] + "\n---\n"
        for body in (None, "\n# Goal\n", "\n# Goal\n\n \n\n\n# Context\n\nX\n", "\n# Goal\n\n<!-- What? -->\n\n<!-- Why? -->\n", "\nNo heading.\n"):
            for flag in ("", "private: true\n"):
                if body is not None:
                    self.write(REL, front[:-4] + flag + "---\n" + body)
                with self.subTest(body=body, flag=flag):
                    out = self.view()
                    self.assertNotIn("[cut]", out)
                    if not flag or body is None:
                        self.assertIn("Goal: none written\n", out)
                    self.assertEqual(self.json()["work"]["goal"], "")

    def test_the_file_to_repair_is_the_one_that_is_broken(self):
        self.begin()
        text = self.read(REL)
        scratchpad = "Repair the scratchpad first"

        def broken(name):
            out = self.view()
            self.assertIn(f"Repair the task file {name} first", out)
            self.assertNotIn(scratchpad, out)
            self.assertTrue(any(f"the task file {name} cannot be read" in item for item in self.json()["warnings"]))
            return out

        self.write(REL, "no front matter\n")
        broken(REL)
        self.write(REL, "---\nprivate: true\n")  # never closed, so no task, but private
        self.assertNotIn("carry-on", broken("TASK-001"))
        if hasattr(os, "mkfifo"):
            (self.root / REL).unlink()
            os.mkfifo(self.root / REL)
            self.assertNotIn("carry-on", broken("TASK-001"))  # its mark cannot be read
            (self.root / REL).unlink()
        self.write(REL, text)
        (self.root / SCRATCHPAD).write_bytes(b"\xff\xfe\x00")
        self.assertIn(scratchpad, self.view())

    def test_a_file_renamed_from_a_private_place_is_counted(self):
        self.begin()
        long = "".join(f"line {number}\n" for number in range(40))
        self.write("wiki/notes/note.md", long + "note\n")
        self.write("wiki/docs/marked.md", "---\nprivate: true\n---\n" + long)
        self.write("wiki/docs/open.md", "# Open\n" + long * 2)
        self.assertEqual(git(self.root, "add", "-f", "wiki").returncode, 0)
        self.assertEqual(git(self.root, "commit", "-qm", "docs").returncode, 0)
        self.check("git", "--version", watch="src")
        for old, new in (("wiki/notes/note.md", "src/hidden-1.txt"), ("wiki/docs/marked.md", "src/hidden-2.txt"),
                         ("wiki/docs/open.md", "src/shown.txt")):
            self.assertEqual(git(self.root, "mv", old, new).returncode, 0)
        for renames in ("true", "false"):
            self.assertEqual(git(self.root, "config", "status.renames", renames).returncode, 0)
            for out in (self.view(), self.view("--json")):
                self.assertNotIn("hidden", out)
                self.assertIn("src/shown.txt", out)
        self.assertIn("- outdated: git --version", self.view())

    def test_duplicate_markers_give_a_view_with_a_warning(self):
        self.begin()
        self.check("git", "--version", shared=True)
        text = self.read(REL)
        self.write(REL, text + text[text.index("<!-- lliki:managed:task-checks"):] if "<!-- lliki:managed:task-checks" in text
                   else text + "\n".join(line for line in text.split("\n") if "task-checks" in line) + "\n")
        out = self.view()
        self.assertIn("GOAL-TEXT", out)
        self.assertRegex(out, r"Warning: in the task file the lliki markers are damaged: line \d+: task-checks begins a second time")
        self.assertTrue(any("markers are damaged" in item for item in self.json()["warnings"]))

    def test_json_names_the_folder_of_the_other_worktree_only(self):
        self.begin()
        other = self.root.parent / "other"
        self.assertEqual(git(self.root, "worktree", "add", "-q", "-b", "side", str(other)).returncode, 0)
        data = self.json(root=other)
        self.assertEqual(data["work"]["worktree"], self.root.name)
        self.assertNotIn(json.dumps(str(self.root))[1:-1], json.dumps(data))
        self.assertNotIn("this worktree", self.view(root=other))

    @unittest.skipIf(os.name == "nt", "Windows has no such folder names")
    def test_a_worktree_with_control_characters_in_its_name(self):
        self.begin()
        other = self.root.parent / "od\x1b[31md"
        self.assertEqual(git(self.root, "worktree", "add", "-q", "-b", "side", str(other)).returncode, 0)
        self.assertEqual(self.make("task", "standby")[0], 0)
        self.assertEqual(run("task", "resume", "TASK-001", "--root", str(other))[0], 0)
        out = self.view()
        self.assertNotIn("\x1b", out)
        self.assertNotIn("--from-worktree", out)
        self.assertIn("control characters", out)

    def test_an_unreadable_task_file_is_a_warning_in_json(self):
        self.begin()
        self.write(REL, "no front matter\n")
        self.assertTrue(any("cannot be read as a task" in item for item in self.json()["warnings"]))


class Text(unittest.TestCase):
    def test_sections(self):
        found = takeover.sections("---\nid: X\n---\n# Goal\n<!-- hint -->\n## Part\ntext\n```\n# Goal\n```\n# Next\n\n# next\nlate\n")
        self.assertEqual(found["goal"], "## Part\ntext\n```\n# Goal\n```")
        self.assertEqual(found["next"], "late")

    def test_malformed_text_takes_linear_time(self):
        size = 200000
        for text in ("<!--" * size, "# " + " " * size + "x", "#" * size, "- " * size, "[[" * size, "[[a" * size, "- [ ]" + " " * size,
                     "# a\n" * (size // 4)):
            started = time.monotonic()
            criteria.parse("\n".join(takeover.sections(text).values()) or text)
            takeover._LINK.findall(text)
            takeover._line(text)
            self.assertLess(time.monotonic() - started, 5, text[:8])


if __name__ == "__main__":
    unittest.main()
