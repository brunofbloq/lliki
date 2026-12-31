"""TASK-122 (DEC-069): the optional task id, plain ``lliki`` and the short help."""
from __future__ import annotations

import io
import json
import os
import re
import runpy
import shlex
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Dict, Tuple
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import COMMAND_GROUPS, EVERYDAY_GROUPS, main

EVERYDAY = ["init", "update", "integration", "tasks", "context", "capture", "search", "check"]
SCRATCHPAD = "wiki/tasks/scratchpad.md"
ACTIVE = "wiki/tasks/TASK-001-parser.md"
PASS = [sys.executable, "-c", "print('ok')"]
FAIL = [sys.executable, "-c", "raise SystemExit(3)"]


def pad(*files: str) -> str:
    return "# Scratchpad\n\n## Task\n\n" + "".join(f"- **File:** `{name}`\n" for name in files) + "\n## Next Action\n\nGo.\n"


class Case(unittest.TestCase):
    git = True

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        if self.git:
            subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.write("wiki/wiki-index.md", "# Index\n")
        self.task("TASK-001-parser", "Fix the parser", "active")
        self.task("TASK-002-docs", "Write the docs", "active")
        self.write(SCRATCHPAD, pad(ACTIVE))

    def write(self, name: str, text: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def task(self, stem: str, title: str, status: str) -> None:
        self.write(f"wiki/tasks/{stem}.md",
                   f"---\nid: {stem[:8]}\ntitle: {title}\nstatus: {status}\n---\n# {title}\n\n## Goal\n\n{title}.\n")

    def commit(self) -> None:
        """Only ``summary`` needs one; every other test also covers a repository without commits."""
        for argv in (["symbolic-ref", "HEAD", "refs/heads/main"], ["add", "-A"],
                     ["-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "base"]):
            subprocess.run(["git", "-C", str(self.root), *argv], check=True)

    def cli(self, *argv: str, agent: bool = False) -> Tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        env = {"LLIKI_AGENT": "1" if agent else "", "LLIKI_NO_INPUT": "", "LLIKI_NO_UPDATE_CHECK": "1"}
        before = os.getcwd()
        os.chdir(self.root)
        try:
            with mock.patch.dict(os.environ, env), redirect_stdout(out), redirect_stderr(err):
                try:
                    code = main(list(argv))
                except SystemExit as exc:
                    code = int(exc.code or 0)
        finally:
            os.chdir(before)
        return code, out.getvalue(), err.getvalue()

    def snapshot(self) -> Dict[str, Tuple[int, bytes]]:
        return {path.relative_to(self.root).as_posix(): (path.stat().st_mtime_ns, path.read_bytes())
                for path in self.root.rglob("*") if path.is_file()}


class OptionalTaskTests(Case):
    def test_every_form_uses_the_active_task_and_names_it(self):
        self.commit()
        for argv in (
            ("verify", "run", "--", *PASS), ("verify", "status"), ("verify", "status", "--check"),
            ("verify", "rerun", "--all", "--yes"), ("summary",),
        ):
            with self.subTest(argv=argv[:2]):
                code, out, err = self.cli("task", *argv)
                self.assertEqual(code, 0, err)
                self.assertIn("Active task: TASK-001  Fix the parser", err)
                self.assertNotIn("Active task", out)  # a redirected result stays clean

    def test_json_stays_one_document_and_names_the_task(self):
        self.commit()
        for argv in (("verify", "run", "--json", "--", *PASS), ("verify", "status", "--json"),
                     ("verify", "rerun", "--json"), ("summary", "--json")):
            with self.subTest(argv=argv[:2]):
                code, out, err = self.cli("task", *argv)
                self.assertEqual(code, 0, err)
                self.assertIn("TASK-001", json.dumps(json.loads(out)["task"]))
                self.assertNotIn("Active task", err)

    def test_contrast_reaches_the_check_of_the_active_task(self):
        self.cli("task", "verify", "run", "--", *PASS)
        code, _, err = self.cli("task", "verify", "contrast")
        self.assertEqual(code, 2)  # no terminal and no --yes
        self.assertIn("Active task: TASK-001", err)
        self.assertIn("add --yes", err)

    def test_the_active_task_is_never_guessed_from_the_status(self):
        cases = {
            "names no task": "# Scratchpad\n\n## Task\n\nNo active task.\n",
            "names more than one task": pad(ACTIVE, "wiki/tasks/TASK-002-docs.md"),
            "names a file that is not a task here": pad("wiki/tasks/TASK-404-gone.md"),
            "cannot be read as a task": pad("wiki/tasks/tasks-index.md"),
        }
        self.write("wiki/tasks/tasks-index.md", "# Tasks\n")
        self.write("wiki/other.md", "---\nid: TASK-009\n---\n")
        cases_outside = pad("wiki/tasks/../other.md")
        for expected, text in [*cases.items(), ("names a file that is not a task here", cases_outside)]:
            with self.subTest(expected=expected):
                self.write(SCRATCHPAD, text)
                self.assert_refused(expected)

    def test_a_second_task_section_is_ambiguous(self):
        self.write(SCRATCHPAD, pad(ACTIVE) + "\n" + pad("wiki/tasks/TASK-002-docs.md"))
        self.assert_refused("names more than one task")
        self.write(SCRATCHPAD, pad(ACTIVE, ACTIVE))  # the same task twice is not
        self.assertEqual(self.cli("task", "verify", "status")[0], 0)

    def test_missing_and_unreadable_scratchpad(self):
        (self.root / SCRATCHPAD).write_bytes(b"\xff\xfe## Task\n")
        self.assert_refused("cannot be read")
        (self.root / SCRATCHPAD).unlink()
        self.assert_refused("does not exist")
        (self.root / SCRATCHPAD).mkdir()
        self.assert_refused("not a regular file but a folder")

    def assert_refused(self, expected: str) -> None:
        marker = self.root / "ran"
        run = ("verify", "run", "--", sys.executable, "-c", f"open({str(marker)!r}, 'w')")
        for argv in (run, ("verify", "status"), ("verify", "rerun"), ("verify", "contrast"), ("summary",)):
            code, out, err = self.cli("task", *argv)
            self.assertEqual((code, out), (2, ""), argv)
            self.assertIn("No active task", err)
            self.assertIn(expected, err)
            self.assertIn("Marked active: TASK-001, TASK-002", err)
            self.assertNotIn("wiki/tasks/TASK", err)  # a file name repeats the title, which can be private
        self.assertFalse(marker.exists())
        code, out, err = self.cli("task", "verify", "status", "--json")
        self.assertEqual((code, out, json.loads(err)["code"]), (2, "", "no-active-task"))
        code, out, _ = self.cli()
        self.assertEqual(code, 0)
        self.assertIn(expected, out)
        self.assertIn("Marked active: TASK-001, TASK-002", out)
        self.assertTrue(re.search(r"^Next: lliki tasks$", out, re.MULTILINE), out)

    def test_a_finished_task_is_not_used_without_its_id(self):
        self.commit()
        self.cli("task", "verify", "run", "--watch", "wiki/wiki-index.md", "--", *PASS)
        marker = self.root / "ran"
        run = [sys.executable, "-c", f"open({str(marker)!r}, 'w')"]
        for status, shown in (("completed", "completed"), ("done", "completed"), ("cancelled", "cancelled")):
            self.task("TASK-001-parser", "Fix the parser", status)
            before = self.snapshot()
            for argv, form in (
                (("verify", "run", "--watch", "wiki/wiki-index.md", "--", *run), "verify run TASK-001 -- COMMAND"),
                (("verify", "status"), "verify status TASK-001"), (("summary",), "summary TASK-001"),
                (("verify", "rerun", "--all", "--yes"), "verify rerun TASK-001"),
                (("verify", "contrast", "--yes"), "verify contrast TASK-001"),
            ):
                with self.subTest(status=status, argv=argv[:2]):
                    code, out, err = self.cli("task", *argv)
                    self.assertEqual((code, out), (2, ""))
                    self.assertIn(f"names TASK-001, which is {shown}", err)
                    self.assertIn(f"`lliki task {form}`", err)
            code, out, err = self.cli("task", "verify", "status", "--json")
            self.assertEqual((code, out, json.loads(err)["code"]), (2, "", "no-active-task"))
            self.assertFalse(marker.exists())
            self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.cli("task", "verify", "rerun", "TASK-001", "--all", "--yes")[0], 0)
        self.assertEqual(self.cli("task", "verify", "run", "TASK-001", "--watch", "wiki/wiki-index.md", "--", *run)[0], 0)
        self.assertEqual(self.cli("task", "summary", "TASK-001")[0], 0)

    def test_the_announced_name_of_a_private_task_has_no_title(self):
        self.write(ACTIVE, "---\nid: TASK-001\ntitle: SECRET\nstatus: active\nprivate: true\n---\n# SECRET\n")
        self.assertIn("Active task: TASK-001  [private]\n", self.cli("task", "verify", "status")[2])

    def test_an_empty_id_is_not_a_missing_id(self):
        code, _, err = self.cli("task", "verify", "status", "")  # an unset shell variable
        self.assertEqual(code, 2)
        self.assertIn("Give a task id", err)

    def test_a_bare_check_number_is_explained(self):
        self.cli("task", "verify", "run", "--", *PASS)
        for argv in (("rerun", "1"), ("rerun", "1", "2", "--yes"), ("rerun", "--yes", "1"), ("contrast", "1")):
            with self.subTest(argv=argv):
                code, _, err = self.cli("task", "verify", *argv)
                self.assertEqual(code, 2)
                self.assertIn("1 is not a task id", err)
                self.assertIn(f"lliki task verify {argv[0]} TASK 1", err)
                self.assertNotIn("No such task", err)
        self.assertEqual(self.cli("task", "verify", "rerun", "TASK-001", "1", "--yes")[0], 0)

    def test_a_task_whose_id_is_a_number_still_works(self):
        self.write("wiki/tasks/7.md", "---\nid: 7\ntitle: Seven\n---\n# Seven\n")
        self.cli("task", "verify", "run", "7", "--", *PASS)
        code, _, err = self.cli("task", "verify", "rerun", "7", "1", "--yes")
        self.assertEqual(code, 0, err)
        self.assertNotIn("Active task", err)

    def test_forget_still_needs_the_id(self):
        self.cli("task", "verify", "run", "--", *PASS)
        for argv in ((), ("1",)):
            code, _, err = self.cli("task", "verify", "forget", *argv)
            self.assertEqual(code, 2)
            self.assertIn("the following arguments are required", err)
        self.assertEqual(self.cli("task", "verify", "forget", "TASK-001", "1")[0], 0)

    def test_forms_with_an_id_say_nothing_new(self):
        for argv in (
            ("verify", "run", "TASK-002", "--watch", "wiki/wiki-index.md", "--", *PASS),
            ("verify", "run", "--timeout", "60", "TASK-002", "--", *PASS),
            ("verify", "status", "TASK-002", "--check"), ("verify", "status", "--check", "TASK-002"),
            ("verify", "rerun", "TASK-002", "1", "--yes"), ("verify", "rerun", "--yes", "--all", "TASK-002"),
            ("summary", "TASK-002", "--base", "HEAD"), ("summary", "--base", "HEAD", "TASK-002"),
        ):
            with self.subTest(argv=argv[:4]):
                _, out, err = self.cli("task", *argv)
                self.assertNotIn("Active task", out + err)
                self.assertNotIn("TASK-001", out + err)
                self.assertNotIn("usage:", err)


class PlainTests(Case):
    def next_command(self) -> str:
        code, out, err = self.cli()
        self.assertEqual((code, err), (0, ""), out)
        return next(line[len("Next: "):] for line in out.splitlines() if line.startswith("Next: "))

    def run_next(self, *more: str, agent: bool = False) -> Tuple[int, str, str]:
        """Run the suggestion exactly as printed, with only the capitals filled in."""
        words = shlex.split(self.next_command(), comments=True)
        self.assertEqual(words[0], "lliki")
        self.assertFalse(set("()<>;&|`$") & set(self.next_command()))
        argv = []
        for word in words[1:]:
            argv.extend(PASS if word == "COMMAND" else ["wiki/wiki-index.md"] if word == "PATH" else [word])
        return self.cli(*argv, *more, agent=agent)

    def test_every_suggestion_runs_as_printed(self):
        self.assertEqual(self.run_next()[0], 0)  # verify run
        self.assertEqual(len(json.loads(self.cli("task", "verify", "status", "--json")[1])["checks"]), 1)
        self.cli("task", "verify", "run", "--watch", "wiki/wiki-index.md", "--", *PASS)
        self.write("wiki/wiki-index.md", "# Changed\n")
        self.assertEqual(self.next_command(), "lliki task verify rerun")
        code, _, err = self.run_next(agent=True)  # the confirmation stays, and the overview says so
        self.assertEqual((code, json.loads(err.splitlines()[-1])["code"]), (2, "confirmation-required"))
        self.assertIn("add --yes", self.cli()[1])
        self.assertEqual(self.run_next("--yes")[0], 0)
        for status in ("planned", "blocked"):
            self.task("TASK-001-parser", "Fix the parser", status)
            self.assertEqual(self.run_next()[0], 0, status)
        self.cli("task", "standby")
        self.write(SCRATCHPAD, pad(ACTIVE))
        self.assertEqual(self.next_command(), "lliki task resume TASK-001")
        self.assertEqual(self.run_next()[0], 0)
        self.write(SCRATCHPAD, pad(ACTIVE))
        self.assertEqual(self.next_command(), "lliki task complete")
        self.assertIn("Next: lliki task complete\n  Only when", self.cli()[1])
        code, out, err = self.run_next(*(() if self.git else ("--not-verified", "all")))
        self.assertEqual(code, 0, err)
        self.write(SCRATCHPAD, pad(ACTIVE))
        self.assertEqual(self.next_command(), "lliki tasks")
        self.assertEqual(self.run_next()[0], 0)

    PRIVATE = ("private: true", "private: 'yes'", "private: true  # note", "private:", "private: maybe", "private: 'false", "private: false\"", "private: 'false\"", "private: ''false''",
               "private: false\nprivate: true", "Private: true", '"private": true')

    def test_a_private_task_shows_its_id_and_states_only(self):
        for index, flag in enumerate(self.PRIVATE):
            with self.subTest(flag=flag):
                self.write(ACTIVE, f"---\nid: TASK-001\ntitle: SECRET\nstatus: active\n{flag}\n---\n# SECRET\n")
                if not index:
                    self.cli("task", "verify", "run", "--watch", "wiki/wiki-index.md", "--", *FAIL, "SECRET-ARGUMENT")
                for agent in (False, True):
                    code, out, err = self.cli(agent=agent)
                    self.assertEqual((code, err), (0, ""))
                    self.assertIn("Active task: TASK-001  [private]\n", out)
                    self.assertRegex(out, r"(?m)^  1  failed$")
                    self.assertNotIn("SECRET", out)
        self.assertIn("SECRET-ARGUMENT", self.cli("task", "verify", "status")[1])  # an explicit question is answered
        for flag in ("private: false", "private: no", "private: 'false'", 'private: "off"', "private: 0", "tags: []"):
            self.write(ACTIVE, f"---\nid: TASK-001\ntitle: Open\nstatus: active\n{flag}\n---\n# Open\n")
            self.assertIn("TASK-001  Open\n", self.cli()[1])

    def test_a_private_task_without_an_id_does_not_show_its_file_name(self):
        name = "wiki/tasks/TASK-007-secret-plan.md"
        self.write(name, "---\ntitle: SECRET\nstatus: active\nprivate: true\n---\n# SECRET\n")
        for text in (pad(name), pad(name, ACTIVE), pad(), pad("wiki/tasks/TASK-008-secret-gone.md")):
            self.write(SCRATCHPAD, text)
            out = self.cli()[1]
            self.assertNotIn("secret", out.lower())
            self.assertIn("TASK-007", out)

    def test_a_private_task_without_an_id_gets_a_suggestion_that_runs(self):
        name = "wiki/tasks/TASK-007-secret-plan.md"
        self.write(SCRATCHPAD, pad(name))
        for status in ("planned", "standby", "blocked"):
            self.write(name, f"---\ntitle: SECRET\nstatus: {status}\nprivate: true\n---\n# SECRET\n")
            self.assertEqual(self.next_command(), "lliki tasks")
            self.assertEqual(self.run_next()[0], 0)
        self.write(name, "---\ntitle: SECRET\nstatus: active\nprivate: true\n---\n# SECRET\n")
        with mock.patch("lliki.core.overview.verify.status", side_effect=ValueError("damaged")):
            self.assertEqual(self.next_command(), "lliki tasks")

    def test_active_task_checks_and_next_command(self):
        self.assertEqual(self.next_command(), "lliki task verify run -- COMMAND" if self.git
                         else "lliki task verify run --watch PATH -- COMMAND")
        self.write("code.txt", "one\n")
        self.cli("task", "verify", "run", "--watch", "code.txt", "--", *PASS)
        self.assertEqual(self.next_command(), "lliki task complete")
        self.cli("task", "verify", "run", "--watch", "wiki/wiki-index.md", "--", *FAIL)
        self.write("code.txt", "two\n")
        _, out, _ = self.cli()
        self.assertIn("Active task: TASK-001  Fix the parser\n", out)
        self.assertIn("Checks: 2 recorded, 2 failed or outdated", out)
        self.assertRegex(out, r"(?m)^  1  outdated  ")
        self.assertRegex(out, r"(?m)^  2  failed    ")
        self.assertEqual(self.next_command(), "lliki task verify rerun")

    def test_the_next_command_follows_the_task_status(self):
        for status, expected in (("planned", "lliki task start TASK-001"), ("standby", "lliki task resume TASK-001"),
                                 ("blocked", "lliki task resume TASK-001"), ("completed", "lliki tasks")):
            self.task("TASK-001-parser", "Fix the parser", status)
            self.assertEqual(self.next_command(), expected)
            self.assertIn(f"[{status}]", self.cli()[1])

    def test_the_list_of_checks_is_bounded(self):
        for number in range(7):
            self.cli("task", "verify", "run", "--watch", "wiki/wiki-index.md", "--",
                     sys.executable, "-c", f"raise SystemExit({number + 1})  # {'x' * 300}")
        _, out, _ = self.cli()
        self.assertEqual(len(re.findall(r"(?m)^  \d  failed", out)), 5)
        self.assertIn("and 2 more", out)
        self.assertLess(max(len(line) for line in out.splitlines()), 160)

    def test_it_writes_nothing_and_never_asks_the_network(self):
        self.cli("task", "verify", "run", "--watch", "wiki/wiki-index.md", "--", *PASS)
        before = self.snapshot()
        with mock.patch("lliki.cli.update_notice", side_effect=AssertionError("network")) as notice, \
                mock.patch("sys.stdout.isatty", return_value=True, create=True):
            self.assertEqual(self.cli()[0], 0)
        notice.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def test_damaged_records_do_not_break_it(self):
        self.cli("task", "verify", "run", "--watch", "wiki/wiki-index.md", "--", *PASS)
        records = [path for path in self.root.rglob("*.json") if path.parent.name == "verify"]
        self.assertTrue(records)
        for path in records:
            path.write_text("{", encoding="utf-8")
        self.assertEqual(self.next_command(), "lliki task show TASK-001")
        self.assertIn("Checks: unknown", self.cli()[1])

    def test_the_agent_profile_prints_the_same_text(self):
        self.assertEqual(self.cli(agent=True), self.cli())
        self.assertEqual(self.cli("--json")[0], 2)  # there is no JSON form

    def test_the_scratchpad_text_is_not_shown(self):
        self.write(SCRATCHPAD, pad(ACTIVE).replace("Go.", "PRIVATE-NOTE"))
        self.assertNotIn("PRIVATE-NOTE", self.cli()[1])


class PlainOutsideGitTests(PlainTests):
    git = False


class NoWikiTests(unittest.TestCase):
    def test_a_folder_without_a_wiki(self):
        for git in (False, True):
            with self.subTest(git=git), tempfile.TemporaryDirectory() as temp:
                if git:
                    subprocess.run(["git", "init", "-q", temp], check=True)
                before = sorted(os.listdir(temp))
                cwd, out = os.getcwd(), io.StringIO()
                os.chdir(temp)
                try:
                    with redirect_stdout(out):
                        self.assertEqual(main([]), 0)
                finally:
                    os.chdir(cwd)
                self.assertIn("No lliki wiki in this folder.\nNext: lliki init\n", out.getvalue())
                self.assertIn("lliki --help", out.getvalue())
                self.assertEqual(sorted(os.listdir(temp)), before)


class ShortHelpTests(Case):
    def test_the_everyday_commands_are_listed_with_their_usual_summaries(self):
        code, out, _ = self.cli("--help")
        self.assertEqual(code, 0)
        rows = dict(re.findall(r"(?m)^  ([a-z]+) {2,}(.+)$", out))
        self.assertEqual(list(rows), EVERYDAY)
        self.assertEqual([name for _, names in EVERYDAY_GROUPS for name in names], EVERYDAY)
        summaries = {name: text for _, members in COMMAND_GROUPS for name, text in members}
        for name, text in rows.items():
            self.assertTrue(text.startswith(summaries[name]))
        self.assertTrue(out.rstrip().endswith("`lliki --help --all` for every command."))
        self.assertEqual(self.cli("-h")[1], out)

    def test_all_works_on_both_sides_and_alone_is_still_an_error(self):
        full = self.cli("--help", "--all")
        self.assertEqual(full[0], 0)
        for argv in (("-h", "--all"), ("--all", "--help"), ("--all", "-h")):
            self.assertEqual(self.cli(*argv), full)
        for argv in (("--all",), ("--all", "tasks")):
            self.assertEqual(self.cli(*argv)[0], 2)
        self.assertNotEqual(self.cli("--help")[1], full[1])  # nothing is remembered between calls


if __name__ == "__main__":
    unittest.main()
