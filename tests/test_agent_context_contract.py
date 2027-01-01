"""TASK-138: the agent instructions take over work with one `lliki context` call."""
from __future__ import annotations

import io
import re
import runpy
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from lliki.core.resources import read_template

REPO = Path(__file__).resolve().parents[1]
TAKE_OVER = "`lliki context --no-json`"

# The four managed contracts and the repository copies of them.
CONTRACT_TEMPLATES = (
    "CLAUDE.md",
    "integrations/generic/AGENTS.md",
    "integrations/hermes/HERMES.md",
    "integrations/claude/SKILL.md",
)
REPOSITORY_COPIES = (
    (REPO / "CLAUDE.md", "CLAUDE.md"),
    (REPO / "skills/lliki/SKILL.md", "integrations/claude/SKILL.md"),
    (REPO / "wiki/docs/examples/minimal-repo/AGENTS.md", "integrations/generic/AGENTS.md"),
    (REPO / "wiki/wiki-rules.md", "wiki/wiki-rules.md"),
)
CONTRACT_COPIES = REPOSITORY_COPIES[:3]
PROMPTS = (
    "complete-task", "explore-impact", "initialize-project",
    "maintenance-loop", "migrate-legacy", "review-wiki",
)
# Bytes of the templates at 8c7993e (the 1.4.0 head): the 1.5.0 contract may not grow.
CAPS_AT_8C7993E = {
    "CLAUDE.md": 6688,
    "integrations/generic/AGENTS.md": 2613,
    "integrations/hermes/HERMES.md": 2576,
    "integrations/claude/SKILL.md": 4362,
}
GIT_IDENTITY = ("-c", "user.name=lliki test", "-c", "user.email=test@example.invalid")


def run(*argv: str):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def take_over_segment(text: str) -> str:
    """The part of a contract that says how to take over work."""
    for heading in ("## Context Routing", "## Start or resume"):
        if heading in text:
            return text[text.index(heading):]
    if "## LLIKI Maintenance Loop" in text:
        return text[:text.index("## LLIKI Maintenance Loop")]
    return text


def first_lliki_command(text: str) -> str:
    match = re.search(r"`lliki ([^`]+)`", text)
    return match.group(1) if match else ""


class TakeOverInstructionTests(unittest.TestCase):
    def _contracts(self):
        """Every contract a coding agent reads, template and repository copy."""
        for name in CONTRACT_TEMPLATES:
            yield name, read_template(name)
        for path, _template in CONTRACT_COPIES:
            yield path.relative_to(REPO).as_posix(), path.read_text(encoding="utf-8")
        for name in PROMPTS:
            yield "prompts/%s.md" % name, read_template("prompts/%s.md" % name)

    def test_every_contract_takes_over_work_with_the_context_view_first(self):
        for name, text in self._contracts():
            with self.subTest(contract=name):
                self.assertNotIn("focus file", text.lower())
                self.assertIn(TAKE_OVER, text)
                lines = [line for line in text.splitlines()
                         if "take over" in line.lower() or "taking over" in line.lower()]
                self.assertTrue(lines, name)
                self.assertIn(TAKE_OVER, lines[0], name)
                self.assertTrue(first_lliki_command(lines[0]).startswith("context"), name)

    def test_the_repository_agent_pointer_names_the_context_view(self):
        text = (REPO / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn(TAKE_OVER, take_over_segment(text))
        self.assertTrue(first_lliki_command(text).startswith("context"))
        self.assertNotIn("focus file", text.lower())

    def test_the_contracts_stay_within_the_1_4_0_bytes(self):
        for name, cap in CAPS_AT_8C7993E.items():
            with self.subTest(template=name):
                self.assertLessEqual(len(read_template(name).encode("utf-8")), cap, name)

    def test_repository_copies_equal_their_templates(self):
        for path, template in REPOSITORY_COPIES:
            with self.subTest(path=path.relative_to(REPO).as_posix()):
                self.assertEqual(path.read_text(encoding="utf-8"), read_template(template))

    def test_the_skill_and_the_loop_name_only_commands_that_exist(self):
        from lliki.cli import build_parser
        import shlex
        parser = build_parser()
        text = read_template("integrations/claude/SKILL.md")
        commands = re.findall(r"`lliki ([^`]+)`", text)
        self.assertGreater(len(commands), 15)
        for command in commands:
            command = command.replace("<id>", "TASK-001").replace("<n>", "1").split(" -- ")[0]
            if command in ("version", "init", "capture"):
                continue
            with self.subTest(command=command):
                parser.parse_args(shlex.split(command))


class FinishSectionTests(unittest.TestCase):
    def test_finish_a_task_is_one_section_that_stands_alone(self):
        for path in (REPO / "wiki/wiki-rules.md", REPO / "src/lliki/templates/wiki/wiki-rules.md"):
            text = path.read_text(encoding="utf-8")
            self.assertEqual(text.count("## Finish a task"), 1, path)
            start = text.index("## Finish a task")
            following = text.find("\n## ", start + 1)
            section = text[start:following if following != -1 else len(text)]
            self.assertIn("it needs no other part of this file", section)
            for needed in ("lliki task verify run", "lliki task verify status", "lliki task complete",
                           "lliki task standby", "lliki doc append", "lliki status --strict --json",
                           "never left out", "scratchpad"):
                self.assertIn(needed, section, needed)
            self.assertRegex(section, r"(?i)valid means the check can be\s+skipped, never that someone reviewed")

    def test_the_contracts_name_the_finish_section(self):
        for name in ("CLAUDE.md", "integrations/generic/AGENTS.md", "integrations/hermes/HERMES.md",
                     "integrations/claude/SKILL.md", "prompts/complete-task.md"):
            with self.subTest(contract=name):
                self.assertIn("Finish a task", read_template(name))


class UpgradeToTheNewInstructionsTests(unittest.TestCase):
    """A repository made with 1.3.0 and 1.4.0 gets the new text and keeps the user's own text."""

    OLD_FILES = (
        ("src/lliki/templates/CLAUDE.md", "CLAUDE.md"),
        ("src/lliki/templates/integrations/generic/AGENTS.md", "AGENTS.md"),
        ("src/lliki/templates/integrations/claude/SKILL.md", ".claude/skills/lliki/SKILL.md"),
        ("src/lliki/templates/wiki/wiki-rules.md", "wiki/wiki-rules.md"),
    )

    @staticmethod
    def _old(ref: str, relative: str) -> str:
        result = subprocess.run(
            ["git", *GIT_IDENTITY, "-C", str(REPO), "show", "%s:%s" % (ref, relative)],
            capture_output=True, timeout=60,
        )
        if result.returncode != 0:
            raise unittest.SkipTest("commit %s is not in this clone" % ref)
        return result.stdout.decode("utf-8")

    def _check_upgrade(self, ref: str) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(run("init", "--root", str(root), "--agent", "claude", "--yes")[0], 0)
            for relative, target in self.OLD_FILES:
                old = self._old(ref, relative)
                path = root / target
                path.parent.mkdir(parents=True, exist_ok=True)
                if target == "CLAUDE.md":
                    path.write_bytes(("# My rules\n\n" + old + "\nMy own tail\n").encode("utf-8"))
                elif target == "AGENTS.md":
                    path.write_bytes(("# House\n\n" + old + "\nMy own tail\n").encode("utf-8"))
                else:
                    path.write_bytes((old + "\nMy own tail\n").encode("utf-8"))
            code, out, err = run("update", "--root", str(root))
            self.assertEqual(code, 0, out + err)
            claude = (root / "CLAUDE.md").read_text(encoding="utf-8")
            self.assertIn("# My rules", claude)
            self.assertIn("My own tail", claude)
            self.assertIn(TAKE_OVER, claude)
            self.assertIn("## LLIKI Maintenance Loop", claude)
            self.assertIn("lliki status --strict --json", claude)
            agents = (root / "AGENTS.md").read_text(encoding="utf-8")
            self.assertIn("# House", agents)
            self.assertIn(TAKE_OVER, agents)
            skill = (root / ".claude/skills/lliki/SKILL.md").read_text(encoding="utf-8")
            self.assertIn(TAKE_OVER, skill)
            self.assertIn("My own tail", skill)
            rules = (root / "wiki/wiki-rules.md").read_text(encoding="utf-8")
            self.assertIn("## Finish a task", rules)
            self.assertIn("My own tail", rules)

    def test_upgrade_from_1_4_0_brings_the_new_text_and_keeps_user_text(self):
        self._check_upgrade("8c7993e")

    def test_upgrade_from_1_3_0_brings_the_new_text_and_keeps_user_text(self):
        self._check_upgrade("v1.3.0")


if __name__ == "__main__":
    unittest.main()
