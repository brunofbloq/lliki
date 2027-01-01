"""LLIKI-093 package 2: the grouped top-level help (BF07), printed by ``lliki --help --all``
since DEC-069. The short ``lliki --help`` is tested in ``test_everyday_commands.py``."""
from __future__ import annotations

import argparse
import io
import os
import re
import runpy
import unittest
from contextlib import redirect_stderr, redirect_stdout
from typing import Tuple
from unittest import mock
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import COMMAND_GROUPS, HIDDEN_COMMANDS, _GroupedHelpParser, build_parser, main


def cli(*argv: str) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as exc:  # argparse --help / usage errors
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


def full_help() -> str:
    parser = build_parser()
    parser.show_all = True
    return parser.format_help()


EXPECTED_HELP = """\
usage: lliki [-h] [--version] COMMAND ...

Bootstrap and maintain a local repository wiki.

Setup:
  init         Create or repair the wiki
  update       Update an existing wiki
  doctor       Run structural and compatibility checks
  status       Show the short status and validate wiki and indexes (--fix refreshes indexes first)
  cleanup      Remove expired backups and temporary files

Knowledge:
  tasks        Manage task lifecycle and indexes (alias: task)
  notes        Capture and list notes (alias: note)
  sessions     Import agent sessions into wiki/raw/sessions/
  explore      Manage exploratory documents (alias: exploratory)
  decisions    Record and list architecture decisions (alias: decision)
  lessons      Record and list lessons learned (alias: lesson)
  issues       Record, list and resolve known issues (alias: issue)
  capture      Keep commands that failed until they pass or become a known issue
  learning     Sync approved lessons to the configured local folder

Maintain:
  search       Search repository knowledge
  doc          Create maintained docs, add text to a wiki document or mark documents stale, revision-needed or reviewed
  context      Show routing state or export task context

Config:
  config       Manage and validate config.json
  templates    Manage user and repository templates
  integration  Manage repository-local agent integrations
  readme       Maintain the managed README section
  prompt       Show recommended prompts and token estimates
  version      Show installed version or check for updates

options:
  -h, --help   Show this help message and exit
  --version    Show the installed version and exit
"""


class GroupedHelpTests(unittest.TestCase):
    def subparsers(self, parser):
        return next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))

    def test_top_level_help_matches_the_target_layout_exactly(self):
        code, out, _ = cli("--help", "--all")
        self.assertEqual(code, 0)
        self.assertEqual(out, EXPECTED_HELP)
        self.assertEqual(full_help(), EXPECTED_HELP)
        self.assertEqual(cli("-h", "--all")[1], EXPECTED_HELP)

    def test_help_does_not_depend_on_the_terminal_width(self):
        for columns in ("20", "60", "200"):
            with mock.patch.dict(os.environ, {"COLUMNS": columns}):
                self.assertEqual(full_help(), EXPECTED_HELP)

    def test_every_registered_command_appears_exactly_once(self):
        subparsers = self.subparsers(build_parser())
        primary = [action.dest for action in subparsers._choices_actions if action.dest not in HIDDEN_COMMANDS]
        self.assertGreaterEqual(len(primary), 17)
        listed = re.findall(r"^  (\S+)\s{2,}", EXPECTED_HELP.split("options:")[0], re.MULTILINE)
        text = full_help().split("options:")[0]
        rows = re.findall(r"^  (\S+)\s{2,}", text, re.MULTILINE)
        self.assertEqual(sorted(rows), sorted(primary))
        self.assertEqual(len(rows), len(set(rows)))
        self.assertEqual(sorted(listed), sorted(primary))
        grouped = [name for _, members in COMMAND_GROUPS for name, _ in members]
        self.assertEqual(sorted(grouped), sorted(primary))  # the group table cannot drift from the parser
        # TASK-149 (DEC-081): both are registered commands, older names of `status` and `doc append`.
        self.assertEqual(HIDDEN_COMMANDS, frozenset({"index", "append"}))
        self.assertTrue(HIDDEN_COMMANDS <= {action.dest for action in subparsers._choices_actions})
        for name in HIDDEN_COMMANDS:
            self.assertNotRegex(text, rf"(?m)^  {name}\s")

    def test_index_and_append_leave_the_help_lists_name_the_new_form_and_still_run(self):
        text = full_help()
        knowledge, rest = text.split("Knowledge:")[1].split("Maintain:")
        maintain, config = rest.split("Config:")
        for hidden in ("index", "append"):
            self.assertNotRegex(text, rf"(?m)^  {hidden}\s")
            self.assertNotIn(hidden, " ".join(row.split()[0] for row in maintain.splitlines() if row.startswith("  ")))
        self.assertNotIn("index", " ".join(row.split()[0] for row in knowledge.splitlines() if row.startswith("  ")))
        # Both still run and their own --help names the new form in one line.
        code, index_help, err = cli("index", "--help")
        self.assertEqual(code, 0, err)
        self.assertIn("Older name of `lliki status --fix`", index_help)
        self.assertIn("`lliki status` (`--check`", index_help)
        code, append_help, err = cli("append", "--help")
        self.assertEqual(code, 0, err)
        self.assertIn("Older name of `lliki doc append`", append_help)
        code, doc_append_help, err = cli("doc", "append", "--help")
        self.assertEqual(code, 0, err)
        self.assertIn("exact name in wiki/docs wins", " ".join(doc_append_help.split()))
        subparsers = self.subparsers(build_parser())
        self.assertIn("index", subparsers.choices)
        self.assertIn("append", subparsers.choices)

    def test_aliases_are_shown_inline_and_not_as_separate_entries(self):
        subparsers = self.subparsers(build_parser())
        aliases = {name for name in subparsers.choices if name not in {a.dest for a in subparsers._choices_actions}}
        shown = {"task", "note", "exploratory", "decision", "lesson", "issue"}
        self.assertEqual(aliases, shown | {"check"})  # check is the older name of status, hidden from help
        text = full_help()
        for alias in shown:
            self.assertEqual(len(re.findall(rf"^  {alias}\s", text, re.MULTILINE)), 0)
            self.assertIn(f"(alias: {alias})", text)
            self.assertEqual(cli(alias, "--help")[0], 0)
        self.assertEqual(len(re.findall(r"^  check\s", text, re.MULTILINE)), 0)
        self.assertNotIn("alias: check", text)
        self.assertEqual(cli("check", "--help")[0], 0)

    def test_a_command_missing_from_the_groups_is_still_listed(self):
        parser = _GroupedHelpParser(prog="lliki", usage="lliki COMMAND ...", description="d", add_help=False)
        parser.command_groups = (("Setup", (("known", "Known command"),)),)
        sub = parser.add_subparsers(dest="command", metavar="COMMAND", prog="lliki")
        sub.add_parser("known", help="ignored here")
        sub.add_parser("newcomer", help="Added later")
        text = parser.format_help()
        self.assertIn("Setup:\n  known", text)
        self.assertIn("Other:\n  newcomer", text)

    def test_command_specific_help_is_still_available_and_unchanged_in_meaning(self):
        for argv, expected in (
            (("tasks", "--help"), "usage: lliki tasks"),
            (("task", "--help"), "usage: lliki tasks"),  # an alias shows its command's own usage
            (("notes", "list", "--help"), "usage: lliki notes list"),
            (("note", "list", "--help"), "usage: lliki notes list"),
            (("init", "--help"), "usage: lliki init"),
            (("integration", "--help"), "usage: lliki integration"),
            (("doctor", "--help"), "usage: lliki doctor"),
            (("sessions", "import", "--help"), "usage: lliki sessions import"),
        ):
            code, out, _ = cli(*argv)
            self.assertEqual(code, 0, argv)
            self.assertTrue(out.startswith(expected), (argv, out[:80]))
            self.assertNotIn("COMMAND", out.splitlines()[0])  # no parent usage leaks into sub-command usage
        for name in ("tasks", "notes", "integration", "templates", "explore"):  # long help stays available as the description
            self.assertIn("\n\n", cli(name, "--help")[1])
        self.assertIn("task lifecycle", " ".join(cli("tasks", "--help")[1].split()).lower())
        self.assertIn("Exit codes", " ".join(cli("init", "--help")[1].split()))

    def test_every_command_help_exits_zero(self):
        subparsers = self.subparsers(build_parser())
        for name in subparsers.choices:
            code, out, err = cli(name, "--help")
            self.assertEqual(code, 0, (name, err))
            self.assertTrue(out.startswith("usage: lliki "), name)
            self.assertNotIn("COMMAND", out.splitlines()[0], name)

    def test_unknown_command(self):
        code, _, err = cli("bogus")
        self.assertEqual(code, 2)
        self.assertIn("usage: lliki [-h] [--version] COMMAND ...", err)


if __name__ == "__main__":
    unittest.main()
