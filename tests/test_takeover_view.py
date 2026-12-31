"""Plain ``lliki context``: what is needed to continue the work, in one call (TASK-136)."""
import io
import json
import os
import runpy
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from lliki.core import takeover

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
        code, out, err = run("context", *extra, "--root", str(root or self.root))
        self.assertEqual(code, 0, out + err)
        self.assertTrue(out.strip())
        return out

    def check(self, *command, shared=False):
        extra = ("--shared",) if shared else ()
        return run("task", "verify", "run", "TASK-001", "--root", str(self.root), "--watch", "src/a.py", *extra, "--", *command)[0]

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
        for text in ("TASK-001 Carry on  [active]", "Goal: GOAL-TEXT of the work.\n", "Open criteria: 2 of 3",
                     "- CRITERION-OPEN stays on two lines.", "- CRITERION-PLAIN has no box.",
                     "Next action (private, local note): NEXT-TEXT now.", "Blocker (private, local note): BLOCKER-TEXT here.",
                     " COMMIT-TEXT", "loose.txt", "Checks: 1 failed; 1 outdated", "- failed: git no-such-command",
                     "- outdated: git --version (changed: src/a.py)", "make CAPTURED (`lliki capture show 1`)",
                     "- DEC-001 [Accepted] Keep it", "- DEC-999: not found in wiki/decisions.md",
                     "wiki/docs/focus.md (~103 tokens)", "`lliki decisions --brief`"):
            self.assertIn(text, out)
        self.assertRegex(out, r"Commits since the start commit [0-9a-f]{7}: 1\n")
        self.assertRegex(out, r"Last failed command \(exit 3, \d{4}-\d\d-\d\d \d\d:\d\d UTC\)")
        self.assertNotIn("CRITERION-DONE", out)
        self.assertNotIn(" 0 failed", out)
        self.assertNotIn("reviewed", out)
        self.assertNotIn("[cut]", out)
        self.assertLess(len(out) / 4, 1000)

    def test_a_valid_check_is_not_called_reviewed(self):
        self.begin()
        self.assertEqual(self.check("git", "--version"), 0)
        self.assertIn("Checks: 1 valid (can be skipped; not a review)\n", self.view())

    def test_a_capture_is_shown_until_it_passes(self):
        self.begin()
        self.assertIn("Last failed command: none captured", self.view())
        self.assertEqual(self.make("capture", "record", "--exit-code", "4", "--command", "make older")[0], 0)
        flag = self.root.parent / "pass"
        script = "import os, sys; print('OUTPUT-TEXT'); sys.exit(0 if os.path.exists(%r) else 3)" % str(flag)
        self.assertEqual(self.capture(sys.executable, "-c", script), 3)
        out = self.view()
        self.assertIn("Last failed command (exit 3, ", out)
        self.assertIn("1 more: `lliki capture list`", out)
        self.assertNotIn("\nOUTPUT-TEXT", out)
        flag.write_bytes(b"")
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
        self.assertIn("more: `git status --short`", out)
        blocker = next(line for line in out.split("\n") if line.startswith("Blocker"))
        self.assertTrue(blocker.endswith(" [cut]"), blocker)
        self.assertIn(f"[cut] marks shortened text. In full: `lliki context --task TASK-001` (task), {SCRATCHPAD} (notes)", out)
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
        self.assertIn("1 private file(s)", self.view())
        self.assertIn("- failed: (command not shown: private task)", self.view())

    def test_the_task_of_another_worktree(self):
        self.begin()
        self.assertEqual(self.make("capture", "record", "--exit-code", "3", "--command", "make CAPTURED")[0], 0)
        other = self.root.parent / "other tree"
        self.assertEqual(git(self.root, "worktree", "add", "-q", "-b", "side", str(other)).returncode, 0)
        out = self.view(root=other)
        for text in ("Active in another worktree: ", "NEXT-TEXT", "BLOCKER-TEXT", "loose.txt", "make CAPTURED", " COMMIT-TEXT",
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
        self.assertIn("This task is also active in another worktree: ", out)

    def test_a_clone_shows_the_shared_checks_and_what_is_missing(self):
        self.begin()
        self.check("git", "no-such-command", shared=True)
        self.check("git", "--version", shared=True)
        self.commit("checks")
        clone = self.root.parent / "clone"
        self.assertEqual(git(self.root, "clone", "-q", str(self.root), str(clone)).returncode, 0)
        out = self.view(root=clone)
        for text in ("This is the only task marked active", "local notes do not travel", "none recorded on this machine",
                     "1 passed there and may be outdated", "- failed: git no-such-command (from the task file)",
                     "Last failed command: none captured in this worktree on this machine"):
            self.assertIn(text, out)

    def test_open_tasks_are_named_without_an_active_one(self):
        self.begin()
        self.assertEqual(self.make("task", "standby")[0], 0)
        out = self.view()
        self.assertIn("No active task in this worktree", out)
        self.assertIn("- TASK-001 Carry on  [standby]", out)

    def test_an_unreadable_task_file_is_reported(self):
        self.begin()
        self.write(REL, "no front matter\n")
        self.assertIn("names a task whose file cannot be read", self.view())
        (self.root / REL).write_bytes(b"\xff\xfe\x00")
        self.assertIn("names a task whose file cannot be read", self.view())
        self.view("--json")

    def test_without_commits_and_without_git(self):
        self.assertEqual(self.make("task", "-n", "Carry on")[0], 0)
        self.assertIn("Commits: none yet", self.view())
        self.assertEqual(self.make("task", "start", "TASK-001")[0], 0)
        self.assertIn("(no commit yet)", self.view())
        with mock.patch.dict(os.environ, {"PATH": str(self.root.parent / "empty")}):
            out = self.view()
        self.assertIn("Commits: unknown (not a Git repository, or Git does not answer)", out)
        self.assertIn("Uncommitted files: unknown", out)

    def test_control_characters_do_not_reach_the_terminal(self):
        self.begin("\n# Goal\n\nA\x1b[31mB\x07\n")
        self.write(SCRATCHPAD, NOTE.replace("NEXT-TEXT", "NEXT\x1b]0;x"))
        self.assertNotIn("\x1b", self.view())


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
            takeover._criteria("\n".join(takeover.sections(text).values()) or text)
            takeover._LINK.findall(text)
            takeover._line(text)
            self.assertLess(time.monotonic() - started, 5, text[:8])


if __name__ == "__main__":
    unittest.main()
