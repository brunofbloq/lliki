"""P0-2 / P2-14: explicit --json/--no-json/--pretty precedence before or after a subcommand."""
from __future__ import annotations

import argparse
import io
import json
import os
import runpy
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import build_parser, main
from lliki.core.patching import marker_pair

try:
    from wp03_support import IsolatedHome
except ImportError:
    from tests.wp03_support import IsolatedHome

PROFILE_OFF = {"LLIKI_AGENT": ""}
PROFILE_ON = {"LLIKI_AGENT": "1"}


def run_env(argv, *, env=None):
    """Run main() with an explicit profile environment and captured streams."""
    out, err = io.StringIO(), io.StringIO()
    environment = {"LLIKI_AGENT": "", "LLIKI_NO_INPUT": "", "LLIKI_NO_UPDATE_CHECK": "1"}
    environment.update(env or {})
    with mock.patch.dict(os.environ, environment), mock.patch("sys.stdin", io.StringIO("")), \
            redirect_stdout(out), redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as exc:  # argparse usage errors
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


def with_flags_before(base, *flags):
    """Place flags between the command and everything that follows it."""
    return [base[0], *flags, *base[1:]]


def with_flags_after(base, *flags):
    return [*base, *flags]


def subparsers(parser):
    return next((a for a in parser._actions if isinstance(a, argparse._SubParsersAction)), None)


def unique_parsers(parsers):
    seen, result = set(), []
    for parser in parsers:
        if id(parser) in seen:
            continue
        seen.add(id(parser))
        result.append(parser)
    return result


class OutputFlagDefaultStructureTests(unittest.TestCase):
    def test_only_top_level_command_parsers_supply_output_defaults(self):
        top = subparsers(build_parser())
        for command_parser in unique_parsers(top.choices.values()):
            actions = command_parser._option_string_actions
            if "--json" in actions:
                self.assertIsNone(actions["--json"].default, command_parser.prog)
                if "--pretty" in actions:
                    self.assertIs(actions["--pretty"].default, False, command_parser.prog)
                if "--no-json" in actions:
                    self.assertIsNone(actions["--no-json"].default, command_parser.prog)

            def walk_nested(parser):
                nested = subparsers(parser)
                if nested is None:
                    return
                for child in unique_parsers(nested.choices.values()):
                    for flag in ("--json", "--pretty", "--no-json"):
                        action = child._option_string_actions.get(flag)
                        if action is not None:
                            self.assertEqual(
                                action.default, argparse.SUPPRESS,
                                f"{child.prog} {flag} must not overwrite an explicit parent flag",
                            )
                    walk_nested(child)

            walk_nested(command_parser)


class OutputFlagPrecedenceTests(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        docs = self.root / "wiki" / "docs"
        docs.mkdir(parents=True, exist_ok=True)
        (docs / "probe.md").write_text(
            '---\ntitle: "Probe"\ntype: docs\ntags: []\n---\n\n# Probe\n', encoding="utf-8"
        )
        start, end = marker_pair("lliki-readme")
        (self.root / "README.md").write_text(
            f"# Repo\n\n{start}\n## Project Knowledge Base\n\nold\n{end}\n", encoding="utf-8"
        )
        self.session_source = Path(self._tmp.name) / "session-source"
        self.session_source.mkdir()
        (self.session_source / "session.jsonl").write_text('{"type":"summary"}\n', encoding="utf-8")

    def root_args(self):
        return ["--root", str(self.root)]

    def cases(self):
        r = self.root_args()
        return (
            ("tasks list", ["tasks", "list", *r]),
            ("notes list", ["notes", "list", *r]),
            ("explore list", ["explore", "list", *r]),
            ("decisions list", ["decisions", "list", *r]),
            ("lessons list", ["lessons", "list", *r]),
            ("doc stale", ["doc", "stale", "wiki/docs/probe.md", "--reason", "probe", "--dry-run", *r]),
            ("templates validate", ["templates", "validate", *r]),
            ("config path", ["config", "path"]),
            ("prompt list", ["prompt", "list"]),
            ("sessions import", ["sessions", "import", "--source", str(self.session_source), "--dry-run", *r]),
            ("learning sync", ["learning", "sync", "--dry-run", *r]),
            ("integration status", ["integration", "status", *r]),
            ("readme update", ["readme", "update", "--dry-run", *r]),
            ("append", ["append", "wiki/docs/probe.md", "dry text", "--dry-run", *r]),
            ("update", ["update", "--dry-run", *r]),
            ("cleanup", ["cleanup", "--dry-run", *r]),
            ("check", ["check", *r]),
            ("version", ["version"]),
        )

    def invoke(self, argv, *, env=None):
        return run_env(argv, env=env)

    def assert_compact_json(self, output, label):
        self.assertEqual(len(output.strip().splitlines()), 1, f"{label}: expected compact JSON, got {output!r}")
        return json.loads(output)

    def assert_pretty_json(self, output, compact_data, label):
        self.assertGreater(len(output.strip().splitlines()), 1, f"{label}: expected indented JSON")
        pretty_data = json.loads(output)
        self.assertEqual(pretty_data, compact_data, label)

    def test_explicit_flags_before_and_after_subcommands_match_without_profile(self):
        for name, base in self.cases():
            with self.subTest(command=name):
                human = self.invoke(base, env=PROFILE_OFF)
                self.assertFalse(human[1].lstrip().startswith("{"), f"{name}: expected human output")
                json_before = self.invoke(with_flags_before(base, "--json"), env=PROFILE_OFF)
                json_after = self.invoke(with_flags_after(base, "--json"), env=PROFILE_OFF)
                self.assertEqual(json_before[0], json_after[0], name)
                self.assertEqual(json_before[0], human[0], name)
                self.assertEqual(json_before[1], json_after[1], f"{name}: JSON output differs by flag position")
                compact = self.assert_compact_json(json_before[1], name)

                pretty_before = self.invoke(with_flags_before(base, "--json", "--pretty"), env=PROFILE_OFF)
                pretty_after = self.invoke(with_flags_after(base, "--json", "--pretty"), env=PROFILE_OFF)
                self.assertEqual(pretty_before[0], pretty_after[0], name)
                self.assertEqual(pretty_before[0], json_before[0], name)
                self.assertEqual(pretty_before[1], pretty_after[1], f"{name}: pretty output differs by flag position")
                self.assert_pretty_json(pretty_before[1], compact, name)

                no_json_before = self.invoke(with_flags_before(base, "--no-json"), env=PROFILE_OFF)
                no_json_after = self.invoke(with_flags_after(base, "--no-json"), env=PROFILE_OFF)
                self.assertEqual(no_json_before, human, f"{name}: --no-json before subcommand changed human output")
                self.assertEqual(no_json_after, human, f"{name}: --no-json after subcommand changed human output")

    def test_profile_defaults_and_override_flags_match_in_both_positions(self):
        for name, base in self.cases():
            with self.subTest(command=name):
                human = self.invoke(base, env=PROFILE_OFF)
                default = self.invoke(base, env=PROFILE_ON)
                self.assertEqual(default[0], human[0], name)
                compact = self.assert_compact_json(default[1], f"{name} (profile default)")

                json_before = self.invoke(with_flags_before(base, "--json"), env=PROFILE_ON)
                json_after = self.invoke(with_flags_after(base, "--json"), env=PROFILE_ON)
                self.assertEqual(json_before, default, name)
                self.assertEqual(json_after, default, name)

                pretty_before = self.invoke(with_flags_before(base, "--pretty"), env=PROFILE_ON)
                pretty_after = self.invoke(with_flags_after(base, "--pretty"), env=PROFILE_ON)
                self.assertEqual(pretty_before[0], default[0], name)
                self.assertEqual(pretty_after[0], default[0], name)
                self.assertEqual(pretty_before[1], pretty_after[1], f"{name}: pretty output differs by flag position")
                self.assert_pretty_json(pretty_before[1], compact, f"{name} (profile + --pretty)")

                no_json_before = self.invoke(with_flags_before(base, "--no-json"), env=PROFILE_ON)
                no_json_after = self.invoke(with_flags_after(base, "--no-json"), env=PROFILE_ON)
                self.assertEqual(no_json_before, human, f"{name}: --no-json before subcommand ignored under LLIKI_AGENT")
                self.assertEqual(no_json_after, human, f"{name}: --no-json after subcommand ignored under LLIKI_AGENT")


if __name__ == "__main__":
    unittest.main()
