"""P2 item 14: output-aware agent environment profile (``LLIKI_AGENT=1``).

The profile is a pure environment switch: it enables the non-interactive guard
(as ``LLIKI_NO_INPUT=1``), defaults every command that accepts ``--json`` to
compact JSON, and leaves the documented context budget/config precedence in
place. Explicit CLI flags win and human behavior is unchanged when it is unset.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import runpy
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

import lliki
from lliki.cli import build_parser, main
from lliki.core import interaction

try:
    from wp03_support import IsolatedHome, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, snapshot

AGENT_ENV = {"LLIKI_AGENT": "1"}
PROFILE_OFF = {"LLIKI_AGENT": ""}

TASK = """---
id: TASK-001
type: task
title: "Budget test"
status: active
priority: normal
created: "2026-01-01"
updated: "2026-01-01"
tags: ["budget"]
---

# Goal

Read [[docs/big-doc]].
"""

BIG = "word " * 6000  # ~7500 estimated tokens, above the default 6000


def doc(title: str, body: str) -> str:
    return f'---\ntitle: "{title}"\ntype: docs\ntags: []\n---\n\n# {title}\n\n{body}\n'


class FakeTTY(io.StringIO):
    def isatty(self) -> bool:
        return True


def lines(text: str) -> list:
    return [line for line in text.strip().splitlines() if line]


def run_env(argv, *, env=None, tty=False, answers=""):
    """Run ``main`` with an explicit profile environment and optional terminal."""
    out = FakeTTY() if tty else io.StringIO()
    err = io.StringIO()
    stdin = FakeTTY(answers) if tty else io.StringIO(answers)
    environment = {"LLIKI_AGENT": "", "LLIKI_NO_INPUT": "", "LLIKI_NO_UPDATE_CHECK": "1"}
    environment.update(env or {})
    with mock.patch.dict(os.environ, environment), mock.patch("sys.stdin", stdin), \
            redirect_stdout(out), redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as exc:  # argparse usage errors
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue(), stdin


class ProfileBaselineTests(IsolatedHome):
    use_git = True

    def cli(self, *argv, env=None, tty=False, answers=""):
        return run_env([*argv, "--root", str(self.root)], env=env, tty=tty, answers=answers)

    def test_profile_off_keeps_existing_defaults_and_explicit_json(self):
        code, out, err, _ = self.cli("task", "list", env=PROFILE_OFF)
        self.assertEqual(code, 0, err)
        self.assertNotIn("{", out)
        self.assertIn("task(s)", out)

        code, out, err, _ = self.cli("task", "list", "--json", env=PROFILE_OFF)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(lines(out)), 1)
        self.assertEqual(json.loads(out)["count"], 0)

        code, out, err, _ = self.cli("task", "list", "--json", "--pretty", env=PROFILE_OFF)
        self.assertEqual(code, 0, err)
        self.assertGreater(len(lines(out)), 1)
        self.assertIn('\n  "', out)

        # --no-json is accepted everywhere --json is and keeps the human default.
        code, out, err, _ = self.cli("task", "list", "--no-json", env=PROFILE_OFF)
        self.assertEqual(code, 0, err)
        self.assertIn("task(s)", out)

        # The routing view keeps its human mapping without the profile.
        code, out, err, _ = self.cli("context", env=PROFILE_OFF)
        self.assertEqual(code, 0, err)
        self.assertIn("mode:", out)
        self.assertFalse(out.lstrip().startswith("{"))

    def test_every_json_parser_accepts_no_json(self):
        def walk(parser):
            options = {o for action in parser._actions for o in action.option_strings}
            if "--json" in options:
                self.assertIn("--no-json", options, parser.prog)
            for action in parser._actions:
                if isinstance(action, argparse._SubParsersAction):
                    for child in action.choices.values():
                        walk(child)

        walk(build_parser())


class ProfileDefaultTests(IsolatedHome):
    use_git = True

    def cli(self, *argv, env=None, tty=False, answers=""):
        return run_env([*argv, "--root", str(self.root)], env=env, tty=tty, answers=answers)

    def test_profile_on_defaults_to_compact_json(self):
        code, out, err, _ = self.cli("task", "list", env=AGENT_ENV)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(lines(out)), 1)
        self.assertEqual(json.loads(out)["count"], 0)

        code, out, err, _ = self.cli("doctor", env=AGENT_ENV)
        self.assertIn(code, (0, 2), err)
        self.assertEqual(len(lines(out)), 1)
        self.assertIn("schema_version", json.loads(out))

        # A command without a --root still follows the profile.
        code, out, err, _ = run_env(["config", "show"], env=AGENT_ENV)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(lines(out)), 1)
        self.assertIn("config", json.loads(out))

    def test_profile_on_applies_to_version_without_a_root(self):
        human = f"lliki {lliki.__version__}"
        code, out, err, _ = run_env(["version"], env=PROFILE_OFF)
        self.assertEqual((code, out.strip()), (0, human))
        code, out, err, _ = run_env(["version"], env=AGENT_ENV)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(lines(out)), 1)
        data = json.loads(out)
        self.assertEqual(data["version"], lliki.__version__)
        self.assertIn("schema_version", data)
        code, explicit, err, _ = run_env(["version", "--json"], env=PROFILE_OFF)
        self.assertEqual((code, out), (0, explicit))
        code, pretty, err, _ = run_env(["version", "--pretty"], env=AGENT_ENV)
        self.assertEqual(code, 0, err)
        self.assertGreater(len(lines(pretty)), 1)
        self.assertEqual(json.loads(pretty), data)
        code, no_json, err, _ = run_env(["version", "--no-json"], env=AGENT_ENV)
        self.assertEqual((code, no_json.strip()), (0, human))

    def test_explicit_flags_override_the_profile_json_default(self):
        code, out, err, _ = self.cli("task", "list", "--no-json", env=AGENT_ENV)
        self.assertEqual(code, 0, err)
        self.assertIn("task(s)", out)
        self.assertFalse(out.lstrip().startswith("{"))

        code, out, err, _ = self.cli("task", "list", "--json", env=AGENT_ENV)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["count"], 0)

        code, out, err, _ = self.cli("task", "list", "--pretty", env=AGENT_ENV)
        self.assertEqual(code, 0, err)
        self.assertGreater(len(lines(out)), 1)
        self.assertIn('\n  "', out)

    def test_profile_values_and_falsey_values(self):
        for value in ("1", "true", "TRUE", "yes", "on"):
            with self.subTest(value=value):
                code, out, err, _ = self.cli("task", "list", env={"LLIKI_AGENT": value})
                self.assertEqual(code, 0, err)
                self.assertEqual(json.loads(out)["count"], 0)
        for value in ("", "0", "false", "no", "off"):
            with self.subTest(value=value):
                code, out, err, _ = self.cli("task", "list", env={"LLIKI_AGENT": value})
                self.assertEqual(code, 0, err)
                self.assertIn("task(s)", out)
                self.assertFalse(out.lstrip().startswith("{"))

    def test_profile_structured_errors_and_profile_off_human_errors(self):
        code, out, err, _ = self.cli("task", "show", "NOPE-999", env=AGENT_ENV)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(json.loads(err)["code"], "task-not-found")

        code, out, err, _ = self.cli("task", "show", "NOPE-999", env=PROFILE_OFF)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("ERROR:"))


class ProfileGuardTests(IsolatedHome):
    use_git = True

    def cli(self, *argv, env=None, tty=False, answers=""):
        return run_env([*argv, "--root", str(self.root)], env=env, tty=tty, answers=answers)

    def test_profile_enables_the_non_interactive_guard(self):
        with mock.patch.dict(os.environ, {"LLIKI_AGENT": "1", "LLIKI_NO_INPUT": ""}):
            self.assertTrue(interaction.agent_profile_active())
            self.assertTrue(interaction.env_guard_active())
            self.assertTrue(interaction.guard_active())
            with self.assertRaises(ValueError) as caught:
                interaction.ensure_prompt_allowed("a prompt", "Pass --file.")
            self.assertIn("LLIKI_AGENT=1", str(caught.exception))

    def test_prompt_capable_commands_fail_fast_without_reading_stdin(self):
        for argv in (("note", "-n"), ("task", "new"), ("explore", "-n")):
            with self.subTest(argv=argv):
                before = snapshot(self.root)
                code, out, err, stream = self.cli(
                    *argv, env=AGENT_ENV, tty=True, answers="SHOULD NOT BE READ\n"
                )
                self.assertEqual(code, 2, out + err)
                self.assertIn("LLIKI_AGENT=1", err)
                self.assertIn("--file", err)
                self.assertIn("--stdin", err)
                self.assertEqual(stream.tell(), 0)
                self.assertEqual(snapshot(self.root), before)

    def test_explicit_input_works_under_the_profile(self):
        code, out, err, stream = self.cli(
            "note", "-n", "# Agent inline\nInline body", env=AGENT_ENV, tty=True
        )
        self.assertEqual(code, 0, out + err)
        self.assertEqual(stream.tell(), 0)
        created = json.loads(out)
        self.assertTrue(created["ok"])
        self.assertIn("Inline body", self.read(created["path"]))

        source = self.root.parent / "profile-source.md"
        source.write_text("# Agent file\nFile body\n", encoding="utf-8")
        code, out, err, _ = self.cli(
            "task", "new", "--file", str(source), env=AGENT_ENV, tty=True
        )
        self.assertEqual(code, 0, out + err)
        self.assertIn("File body", self.read(json.loads(out)["path"]))

    def test_profile_skips_the_interactive_update_check(self):
        before = snapshot(self.root)
        with mock.patch("lliki.cli.update_notice", return_value=None) as notice:
            code, out, err, _ = self.cli(
                "task", "list", env={**AGENT_ENV, "LLIKI_NO_UPDATE_CHECK": ""}, tty=True
            )
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["count"], 0)
        notice.assert_not_called()
        self.assertEqual(snapshot(self.root), before)


class ProfileContextBudgetTests(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        wiki = self.root / "wiki"
        (wiki / "tasks" / "TASK-001-budget-test.md").write_text(TASK, encoding="utf-8")
        (wiki / "docs" / "big-doc.md").write_text(doc("Big doc", BIG), encoding="utf-8")

    def cli(self, *argv, env=None):
        return run_env([*argv, "--root", str(self.root)], env=env)

    def export_data(self, *extra, env=AGENT_ENV):
        code, out, err, _ = self.cli("context", "--task", "TASK-001", *extra, env=env)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(lines(out)), 1)
        return json.loads(out)

    def test_profile_uses_default_budget_and_json_export_without_format(self):
        data = self.export_data()
        self.assertEqual(data["budget"]["max_tokens"], 6000)
        self.assertTrue(data["budget"]["truncated"] or any(
            o["reason"] == "token-budget" for o in data["omitted"]))

    def test_profile_keeps_budget_and_format_precedence(self):
        code, out, err, _ = run_env(
            ["config", "set", "context.max_tokens", "1200"], env=AGENT_ENV
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["value"], 1200)
        self.assertEqual(self.export_data()["budget"]["max_tokens"], 1200)

        self.assertEqual(
            self.export_data(env={**AGENT_ENV, "LLIKI_CONTEXT_MAX_TOKENS": "2500"})["budget"]["max_tokens"],
            2500,
        )
        self.assertEqual(
            self.export_data("--max-tokens", "900", env={**AGENT_ENV, "LLIKI_CONTEXT_MAX_TOKENS": "2500"})["budget"]["max_tokens"],
            900,
        )

        # Explicit --format markdown overrides the profile's JSON default.
        code, out, err, _ = self.cli(
            "context", "--task", "TASK-001", "--format", "markdown", env=AGENT_ENV
        )
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("# Lliki context export"))

        # Explicit --no-json disables the JSON export default.
        code, out, err, _ = self.cli("context", "--task", "TASK-001", "--no-json", env=AGENT_ENV)
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("# Lliki context export"))

        # The routing view also defaults to JSON under the profile.
        code, out, err, _ = self.cli("context", env=AGENT_ENV)
        self.assertEqual(code, 0, err)
        self.assertIn("mode", json.loads(out))


if __name__ == "__main__":
    unittest.main()
