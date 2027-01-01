"""P0 item 4: concise managed agent maintenance loop (templates, prompt, update)."""
from __future__ import annotations

import io
import json
import os
import re
import runpy
import shlex
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Tuple

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import build_parser, main
from lliki.core.prompts import load_prompts
from lliki.core.resources import read_template, validate_template_pack

REPO = Path(__file__).resolve().parents[1]

MANAGED_TEMPLATES = (
    "CLAUDE.md",
    "integrations/generic/AGENTS.md",
    "integrations/hermes/HERMES.md",
)
REQUIRED_COMMANDS = (
    "lliki task -n",
    "lliki task start",
    "lliki context --task <id> --format json",
    "lliki doc -n",
    "lliki decisions new",
    "lliki lessons new",
    "lliki task append TASK-... --heading Result --file result.md",
    "lliki task verify run <id> --shared --",
    "lliki task verify status <id>",
    "lliki capture -- <command>",
    "--from-capture <n>",
    "lliki task summary <id>",
    'lliki task complete <id> --no-json --not-verified "..."',
    "lliki status --strict --json",
    "lliki status --fix",
    "LLIKI_NO_INPUT=1",
    "--non-interactive",
    "--json",
)
LOOP_HEADING = "## LLIKI Maintenance Loop"
# Agent -> the instruction file it reads. Gemini imports AGENTS.md from its own file.
AGENT_FILES = {
    "claude": "CLAUDE.md", "gemini": "AGENTS.md", "hermes": "AGENTS.md", "codex": "AGENTS.md", "cursor": "AGENTS.md",
    "opencode": "AGENTS.md", "pi": "AGENTS.md", "junie": "AGENTS.md", "copilot": "AGENTS.md",
}


def run(*argv: str) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def loop_of(text: str) -> str:
    body = text[text.index(LOOP_HEADING):]
    return body[:min(position for position in (body.find("\n## ", 1), body.find("\n<!-- lliki:managed:end")) if position != -1)].strip()


def without_loop(text: str) -> str:
    start = text.index(LOOP_HEADING)
    candidates = [
        position
        for position in (text.find("\n## ", start + 1), text.find("\n<!-- lliki:managed:end", start + 1))
        if position != -1
    ]
    end = min(candidates)
    stripped = text[:start].rstrip("\n") + "\n\n" + text[end:].lstrip("\n")
    assert stripped != text, "maintenance loop section not found"
    return stripped


class TemplateContentTests(unittest.TestCase):
    def test_managed_templates_contain_the_maintenance_loop(self):
        for name in MANAGED_TEMPLATES:
            with self.subTest(template=name):
                text = read_template(name)
                self.assertIn("## LLIKI Maintenance Loop", text)
                for command in REQUIRED_COMMANDS:
                    self.assertIn(command, text, command)
                self.assertIn(
                    "Edit ordinary wiki Markdown directly under repository rules; use the `lliki` CLI",
                    text,
                )
                self.assertIn("IDs, records, locks, indexes and validation", text)

    def test_generic_and_hermes_stay_agent_neutral(self):
        for name in ("integrations/generic/AGENTS.md", "integrations/hermes/HERMES.md"):
            self.assertNotIn("CLAUDE", read_template(name))

    def test_the_loop_is_the_same_for_every_agent_and_names_none(self):
        loops = {name: loop_of(read_template(name)) for name in MANAGED_TEMPLATES}
        self.assertEqual(len(set(loops.values())), 1, loops)
        for text in (loops["CLAUDE.md"], load_prompts()["maintenance-loop"].body):
            for agent in AGENT_FILES:
                self.assertNotRegex(text.lower(), rf"\b{agent}\b")

    def test_every_supported_agent_receives_the_loop(self):
        for agent, name in AGENT_FILES.items():
            with self.subTest(agent=agent), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                code, _, err = run("init", "--agent", agent, "--yes", "--root", str(root))
                self.assertEqual(code, 0, err)
                self.assertEqual(loop_of((root / name).read_text(encoding="utf-8")), loop_of(read_template("CLAUDE.md")))
                if agent == "gemini":
                    self.assertIn("@./AGENTS.md", (root / "GEMINI.md").read_text(encoding="utf-8"))

    def test_repository_copies_match_the_managed_templates(self):
        self.assertEqual((REPO / "CLAUDE.md").read_text(encoding="utf-8"), read_template("CLAUDE.md"))
        self.assertEqual(
            (REPO / "wiki/docs/examples/minimal-repo/AGENTS.md").read_text(encoding="utf-8"),
            read_template("integrations/generic/AGENTS.md"),
        )

    def test_built_in_template_pack_validates(self):
        self.assertEqual(validate_template_pack(), [])


class SkillTests(unittest.TestCase):
    """``skills/lliki`` is what other tools install; the built-in copy is the same text."""

    def setUp(self):
        self.text = (REPO / "skills/lliki/SKILL.md").read_text(encoding="utf-8")

    def test_the_repository_skill_is_the_built_in_one(self):
        self.assertEqual(self.text, read_template("integrations/claude/SKILL.md"))

    def test_it_follows_the_agent_skills_format(self):
        head = self.text.split("---\n")[1]
        fields = dict(line.split(": ", 1) for line in head.splitlines())
        self.assertEqual(fields["name"], "lliki")  # must equal the folder name
        self.assertLessEqual(len(fields["description"]), 1024)
        self.assertNotIn(": ", fields["description"])  # plain YAML scalar
        self.assertLessEqual(len(fields["compatibility"]), 500)

    def test_it_names_no_agent(self):
        text = self.text.replace("id=claude-lliki-skill", "").replace("`CLAUDE.md`", "").lower()
        for agent in AGENT_FILES:
            self.assertNotRegex(text, rf"\b{agent}\b")

    def test_every_command_it_names_exists(self):
        parser = build_parser()
        commands = re.findall(r"`lliki ([^`]+)`", self.text)
        self.assertGreater(len(commands), 15)
        for command in commands:
            command = command.replace("<id>", "TASK-001").replace("<n>", "1").split(" -- ")[0]
            if command in ("version", "init", "capture"):
                continue
            with self.subTest(command=command):
                parser.parse_args(shlex.split(command))

    def test_update_refreshes_an_older_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(run("init", "--root", str(root), "--agent", "claude", "--yes")[0], 0)
            path = root / ".claude/skills/lliki/SKILL.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("---\nname: lliki\n---\n\n<!-- lliki:managed:start id=claude-lliki-skill -->\nold\n"
                            "<!-- lliki:managed:end id=claude-lliki-skill -->\n", encoding="utf-8")
            self.assertEqual(run("update", "--root", str(root))[0], 0)
            self.assertIn("lliki capture -- <command>", path.read_text(encoding="utf-8"))


    @unittest.skipIf(os.name == "nt", "creating a link needs a privilege on Windows")
    def test_a_skill_that_another_tool_linked_is_left_alone(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(run("init", "--root", str(root), "--yes")[0], 0)
            copy = root / ".agents/skills/lliki/SKILL.md"
            copy.parent.mkdir(parents=True)
            copy.write_text(self.text.replace("## Finish", "## Older"), encoding="utf-8")
            before = copy.read_bytes()
            (root / ".claude/skills").mkdir(parents=True)
            (root / ".claude/skills/lliki").symlink_to("../../.agents/skills/lliki", target_is_directory=True)
            for command in (("update",), ("integration", "install", "claude", "--capture-hooks"), ("integration", "remove", "claude")):
                code, _, err = run(*command, "--root", str(root))
                self.assertEqual(code, 0, err)
                self.assertEqual(copy.read_bytes(), before)
            self.assertNotIn("claude-command", (root / ".claude/settings.json").read_text(encoding="utf-8"))


class PromptEntryTests(unittest.TestCase):
    def test_maintenance_loop_prompt_lists_the_loop(self):
        prompts = load_prompts()
        self.assertIn("maintenance-loop", prompts)
        body = prompts["maintenance-loop"].body
        for command in REQUIRED_COMMANDS:
            self.assertIn(command, body, command)
        self.assertIn("Edit ordinary wiki Markdown directly under repository rules", body)

    def test_prompt_cli_lists_and_shows_the_loop(self):
        code, out, _ = run("prompt", "list", "--json")
        self.assertEqual(code, 0)
        ids = [item["id"] for item in json.loads(out)["prompts"]]
        self.assertIn("maintenance-loop", ids)

        code, out, _ = run("prompt", "show", "maintenance-loop", "--json")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["id"], "maintenance-loop")
        for command in REQUIRED_COMMANDS:
            self.assertIn(command, payload["body"], command)


class UpdateBehaviourTests(unittest.TestCase):
    def _older_repo(self, root: Path) -> None:
        self.assertEqual(run("init", "--root", str(root), "--agent", "claude", "--yes")[0], 0)
        for name in ("AGENTS.md", "CLAUDE.md"):
            path = root / name
            path.write_text(without_loop(path.read_text(encoding="utf-8")), encoding="utf-8")
        claude = root / "CLAUDE.md"
        claude.write_text("# User rules\n\n" + claude.read_text(encoding="utf-8"), encoding="utf-8")

    def test_update_refreshes_existing_managed_sections(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._older_repo(root)
            self.assertNotIn("## LLIKI Maintenance Loop", (root / "AGENTS.md").read_text(encoding="utf-8"))
            self.assertNotIn("## LLIKI Maintenance Loop", (root / "CLAUDE.md").read_text(encoding="utf-8"))

            code, out, _ = run("templates", "diff", "--root", str(root), "--json")
            self.assertEqual(code, 1)
            statuses = {(item["path"], item["status"]) for item in json.loads(out)}
            self.assertIn(("AGENTS.md", "managed-update-available"), statuses)
            self.assertIn(("CLAUDE.md", "managed-update-available"), statuses)

            self.assertEqual(run("update", "--root", str(root))[0], 0)
            for name in ("AGENTS.md", "CLAUDE.md"):
                text = (root / name).read_text(encoding="utf-8")
                self.assertIn("## LLIKI Maintenance Loop", text, name)
                self.assertIn("lliki task -n", text, name)
                self.assertIn("lliki status --strict --json", text, name)
            self.assertTrue((root / "CLAUDE.md").read_text(encoding="utf-8").startswith("# User rules\n\n"))

            self.assertEqual(run("templates", "diff", "--root", str(root), "--json")[0], 0)
            self.assertEqual(run("doctor", "--root", str(root))[0], 0)

    def test_update_is_idempotent_after_refresh(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._older_repo(root)
            self.assertEqual(run("update", "--root", str(root))[0], 0)
            first = {name: (root / name).read_bytes() for name in ("AGENTS.md", "CLAUDE.md")}
            self.assertEqual(run("update", "--root", str(root))[0], 0)
            second = {name: (root / name).read_bytes() for name in ("AGENTS.md", "CLAUDE.md")}
            self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
