"""WP02: agent independence (F01), onboarding checks (F13) and opt-in README (F08)."""
from __future__ import annotations

import io
import json
import runpy
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Dict, List, Tuple

from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import _interactive_config, main
from lliki.core.agents import established_agents, parse_agents, resolve_agents
from lliki.core.bootstrap import initialize_repository
from lliki.core.models import SetupConfig
from lliki.core.readme import SECTION_ID, remove_readme_section, update_readme
from lliki.core.resources import export_built_in_templates, read_template, validate_template_pack

CLAUDE_MARKER = "lliki:managed:start id=lliki-contract"
AGENTS_MARKER = "lliki:managed:start id=generic-agent-contract"
README_START = f"<!-- lliki:managed:start id={SECTION_ID} -->"


def run(*argv: str) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def snapshot(root: Path) -> Dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def init(root: Path, *extra: str) -> Tuple[int, str, str]:
    return run("init", "--root", str(root), "--yes", *extra)


class DefaultNeutralTests(unittest.TestCase):
    def test_default_setup_is_agent_neutral(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            code, _, _ = init(root)
            self.assertEqual(code, 0)
            self.assertIn(AGENTS_MARKER, (root / "AGENTS.md").read_text(encoding="utf-8"))
            self.assertFalse((root / "CLAUDE.md").exists())
            self.assertFalse((root / ".claude").exists())
            self.assertFalse((root / ".hermes.md").exists())
            self.assertFalse((root / "README.md").exists())  # README is opt-in

    def test_generic_and_hermes_templates_do_not_mention_claude(self):
        for name in ("integrations/generic/AGENTS.md", "integrations/hermes/HERMES.md"):
            self.assertNotIn("CLAUDE", read_template(name))

    def test_unmanaged_claude_md_is_not_touched_by_default_setup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = "# My Claude rules\n\nKeep exactly.\n"
            (root / "CLAUDE.md").write_text(original, encoding="utf-8")
            self.assertEqual(init(root)[0], 0)
            self.assertEqual(run("update", "--root", str(root))[0], 0)
            self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8"), original)
            self.assertTrue((root / "AGENTS.md").exists())
            self.assertEqual(established_agents(root), {"generic"})

    def test_existing_unmanaged_agents_md_is_adopted_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "AGENTS.md").write_text("# House rules\n\nKeep me.\n", encoding="utf-8")
            init(root)
            text = (root / "AGENTS.md").read_text(encoding="utf-8")
            self.assertIn("Keep me.", text)
            self.assertEqual(text.count(AGENTS_MARKER), 1)

    def test_no_hooks_without_explicit_opt_in(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root, "--agent", "claude", "--custom", "--integrate", "claude")
            self.assertTrue((root / ".claude/skills/lliki/SKILL.md").exists())
            self.assertFalse((root / ".claude/settings.json").exists())


class ClaudePreservedTests(unittest.TestCase):
    def test_explicit_claude_creates_and_preserves_content(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "CLAUDE.md").write_text("# Mine\n\nKeep.\n", encoding="utf-8")
            code, _, _ = init(root, "--agent", "claude")
            self.assertEqual(code, 0)
            text = (root / "CLAUDE.md").read_text(encoding="utf-8")
            self.assertIn("Keep.", text)
            self.assertEqual(text.count(CLAUDE_MARKER), 1)
            self.assertIn(AGENTS_MARKER, (root / "AGENTS.md").read_text(encoding="utf-8"))  # neutral core always present
            init(root, "--agent", "claude")
            self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8").count(CLAUDE_MARKER), 1)

    def test_established_managed_claude_keeps_updating(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            initialize_repository(root, SetupConfig(agents=("claude",)), interactive=False, yes=True)
            path = root / "CLAUDE.md"
            path.write_text(path.read_text(encoding="utf-8").replace("Repository Agent Contract", "Stale"), encoding="utf-8")
            self.assertEqual(run("update", "--root", str(root))[0], 0)
            self.assertIn("Repository Agent Contract", path.read_text(encoding="utf-8"))
            self.assertIn(AGENTS_MARKER, (root / "AGENTS.md").read_text(encoding="utf-8"))  # shared contract added
            self.assertEqual(run("doctor", "--root", str(root))[0], 0)

    def test_default_setup_on_established_claude_repo_updates_it(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            initialize_repository(root, SetupConfig(agents=("claude",)), interactive=False, yes=True)
            path = root / "CLAUDE.md"
            path.write_text(path.read_text(encoding="utf-8").replace("Repository Agent Contract", "Stale"), encoding="utf-8")
            init(root)
            self.assertIn("Repository Agent Contract", path.read_text(encoding="utf-8"))
            self.assertTrue((root / "AGENTS.md").exists())

    def test_legacy_integrate_claude_flow(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            code, _, _ = init(root, "--custom", "--integrate", "claude", "--claude-hooks")
            self.assertEqual(code, 0)
            self.assertIn(CLAUDE_MARKER, (root / "CLAUDE.md").read_text(encoding="utf-8"))
            settings = json.loads((root / ".claude/settings.json").read_text(encoding="utf-8"))
            self.assertEqual(set(settings["hooks"]), {"SessionStart", "TaskCompleted", "Stop"})


class AgentFlagTests(unittest.TestCase):
    def test_parse_agents(self):
        self.assertEqual(parse_agents(["codex,opencode"]), ("generic",))
        self.assertEqual(parse_agents(["claude", "Hermes"]), ("claude", "generic"))  # Hermes reads AGENTS.md
        self.assertEqual(parse_agents(["none"]), ("none",))
        for bad in (["aider"], ["none,claude"]):
            with self.assertRaises(ValueError):
                parse_agents(bad)

    def test_agent_none_means_neutral_contract_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "CLAUDE.md").write_text("# plain\n", encoding="utf-8")
            self.assertEqual(init(root, "--agent", "none")[0], 0)
            self.assertTrue((root / "wiki/wiki-index.md").exists())
            self.assertTrue((root / "AGENTS.md").exists())
            self.assertFalse((root / ".hermes.md").exists())
            self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8"), "# plain\n")

    def test_agent_codex_and_opencode_use_agents_md_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(init(root, "--agent", "codex", "--agent", "opencode")[0], 0)
            self.assertTrue((root / "AGENTS.md").exists())
            self.assertEqual(sorted(p.name for p in root.iterdir() if p.is_file() and p.suffix == ".md"), ["AGENTS.md"])

    def test_agent_hermes_is_native_but_legacy_integrate_still_writes_adapter(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(init(root, "--agent", "hermes,generic")[0], 0)
            self.assertTrue((root / "AGENTS.md").exists())
            self.assertFalse((root / ".hermes.md").exists())  # Hermes reads AGENTS.md: no redundant adapter
            self.assertFalse((root / "CLAUDE.md").exists())
            self.assertEqual(init(root, "--custom", "--integrate", "hermes")[0], 0)  # legacy flag unchanged
            self.assertIn("hermes-agent-contract", (root / ".hermes.md").read_text(encoding="utf-8"))

    def test_agent_auto_is_conservative(self):
        with tempfile.TemporaryDirectory() as temp:
            fresh = Path(temp) / "fresh"
            fresh.mkdir()
            self.assertEqual(init(fresh, "--agent", "auto")[0], 0)
            self.assertTrue((fresh / "AGENTS.md").exists())
            established = Path(temp) / "est"
            established.mkdir()
            initialize_repository(established, SetupConfig(agents=("claude",)), interactive=False, yes=True)
            self.assertEqual(init(established, "--agent", "auto")[0], 0)
            self.assertTrue((established / "AGENTS.md").exists())
            self.assertIn(CLAUDE_MARKER, (established / "CLAUDE.md").read_text(encoding="utf-8"))
            unmanaged = Path(temp) / "unm"
            unmanaged.mkdir()
            (unmanaged / "CLAUDE.md").write_text("# plain\n", encoding="utf-8")
            init(unmanaged, "--agent", "auto")
            self.assertEqual((unmanaged / "CLAUDE.md").read_text(encoding="utf-8"), "# plain\n")

    def test_invalid_agent_combinations_exit_2(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(init(root, "--agent", "aider")[0], 2)
            self.assertEqual(init(root, "--agent", "none", "--custom", "--integrate", "claude")[0], 2)
            self.assertFalse((root / "wiki").exists())


class IntegrationManagementTests(unittest.TestCase):
    def test_install_and_remove_preserve_user_content(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "AGENTS.md").write_text("# House\n\nKeep.\n", encoding="utf-8")
            self.assertEqual(run("integration", "install", "generic", "hermes", "--root", str(root))[0], 0)
            self.assertIn(AGENTS_MARKER, (root / "AGENTS.md").read_text(encoding="utf-8"))
            self.assertTrue((root / ".hermes.md").exists())
            code, out, _ = run("integration", "remove", "generic", "hermes", "--root", str(root), "--json")
            self.assertEqual(code, 0)
            self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), "# House\n\nKeep.\n")
            self.assertFalse((root / ".hermes.md").exists())  # held only lliki content
            status = json.loads(run("integration", "status", "--root", str(root), "--json")[1])
            self.assertEqual(status["hermes"], "not installed")

    def test_remove_claude_only_removes_lliki_entries(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".claude").mkdir()
            user_hook = {"type": "command", "command": "echo mine", "timeout": 5}
            (root / ".claude/settings.json").write_text(
                json.dumps({"model": "x", "hooks": {"Stop": [{"matcher": "", "hooks": [user_hook]}]}}),
                encoding="utf-8",
            )
            (root / "CLAUDE.md").write_text("# Mine\n\nKeep.\n", encoding="utf-8")
            init(root, "--agent", "claude", "--custom", "--integrate", "claude", "--claude-hooks")
            self.assertEqual(run("integration", "remove", "claude", "--root", str(root))[0], 0)
            settings = json.loads((root / ".claude/settings.json").read_text(encoding="utf-8"))
            self.assertEqual(settings["model"], "x")
            self.assertEqual(settings["hooks"], {"Stop": [{"matcher": "", "hooks": [user_hook]}]})
            self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8"), "# Mine\n\nKeep.\n")
            self.assertFalse((root / ".claude/skills").exists())

    def test_remove_refuses_ambiguous_markers(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            section = read_template("integrations/generic/AGENTS.md")
            (root / "AGENTS.md").write_text(section + "\n" + section, encoding="utf-8")
            before = snapshot(root)
            self.assertEqual(run("integration", "remove", "generic", "--root", str(root))[0], 2)
            self.assertEqual(snapshot(root), before)

    def test_install_hooks_requires_claude(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(run("integration", "install", "generic", "--claude-hooks", "--root", str(root))[0], 2)


class IndexCheckTests(unittest.TestCase):
    def test_check_is_read_only_and_reports_staleness(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root)
            before = snapshot(root)
            self.assertEqual(run("index", "--check", "--root", str(root))[0], 0)
            self.assertEqual(snapshot(root), before)

            (root / "wiki/docs/new-page.md").write_text("# New page\n", encoding="utf-8")
            (root / "wiki/notes/notes-index.md").unlink()
            before = snapshot(root)
            code, out, _ = run("index", "--check", "--root", str(root))
            self.assertEqual(code, 1)
            self.assertIn("stale: wiki/docs/docs-index.md", out)
            self.assertIn("missing: wiki/notes/notes-index.md", out)
            self.assertEqual(snapshot(root), before)  # nothing written, nothing created

            code, out, _ = run("index", "--check", "--json", "--root", str(root))
            data = json.loads(out)
            self.assertEqual(code, 1)
            self.assertFalse(data["ok"])
            self.assertIn("wiki/docs/docs-index.md", data["stale"])
            self.assertEqual(snapshot(root), before)

            self.assertEqual(run("index", "--root", str(root))[0], 0)  # normal refresh still works
            self.assertEqual(run("index", "--check", "--root", str(root))[0], 0)

    def test_check_without_wiki_fails_without_creating_it(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(run("index", "--check", "--root", str(root))[0], 1)
            self.assertEqual(list(root.iterdir()), [])


class DoctorStrictTests(unittest.TestCase):
    def test_strict_fails_on_warnings_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root)  # fresh templates carry needs-context warnings
            code, out, _ = run("doctor", "--root", str(root), "--json")
            data = json.loads(out)
            self.assertEqual(code, 0)
            self.assertTrue(data["ok"])
            self.assertGreater(data["summary"]["warnings"], 0)
            self.assertEqual(data["summary"]["errors"], 0)
            code, out, _ = run("doctor", "--root", str(root), "--json", "--strict")
            data = json.loads(out)
            self.assertEqual(code, 2)
            self.assertFalse(data["ok"])
            self.assertTrue(data["strict"])
            self.assertIn("needs-context", {i["code"] for i in data["issues"]})  # codes unchanged

    def test_doctor_expects_agents_md_by_default_not_claude(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root)
            (root / "AGENTS.md").unlink()
            report = json.loads(run("doctor", "--root", str(root), "--json")[1])
            missing = {i["path"] for i in report["issues"] if i["code"] == "missing-file"}
            self.assertEqual(missing, {"AGENTS.md"})


class ReadmeTests(unittest.TestCase):
    def test_init_readme_is_opt_in_and_preserves_content(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = "# Project\r\n\r\nIntro text.\r\n"
            (root / "README.md").write_bytes(original.encode("utf-8"))
            init(root)
            self.assertEqual((root / "README.md").read_bytes(), original.encode("utf-8"))
            self.assertEqual(init(root, "--readme")[0], 0)
            data = (root / "README.md").read_bytes().decode("utf-8")
            self.assertTrue(data.startswith(original.rstrip()))
            self.assertEqual(data.count(README_START), 1)
            self.assertNotIn("\n", data.replace("\r\n", ""))  # CRLF kept, no mixed endings
            init(root, "--readme")  # idempotent
            self.assertEqual((root / "README.md").read_bytes().decode("utf-8"), data)

    def test_init_readme_creates_when_absent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(init(root, "--readme")[0], 0)
            self.assertIn(README_START, (root / "README.md").read_text(encoding="utf-8"))

    def test_update_refreshes_only_established_section(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "README.md").write_text("# P\n\nAbove.\n", encoding="utf-8")
            before = snapshot(root)
            code, _, err = run("readme", "update", "--root", str(root))
            self.assertEqual(code, 1)
            self.assertIn("init --readme", err)
            self.assertEqual(snapshot(root), before)  # not established: nothing written

            init(root, "--readme")
            path = root / "README.md"
            text = path.read_text(encoding="utf-8")
            path.write_text(text.replace("local wiki", "TAMPERED") + "\nBelow.\n", encoding="utf-8")
            self.assertEqual(run("readme", "update", "--root", str(root))[0], 0)
            fixed = path.read_text(encoding="utf-8")
            self.assertNotIn("TAMPERED", fixed)
            self.assertIn("Above.", fixed)
            self.assertTrue(fixed.rstrip().endswith("Below."))

    def _readme_links(self, text):
        import re
        return re.findall(r"^- \[([^\]]+)\]\(([^)]+)\)$", text, re.MULTILINE)

    def test_section_has_f08_heading_and_all_links_at_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root)
            (root / "wiki/knowledge").mkdir()
            (root / "wiki/knowledge/knowledge-index.md").write_text("# Knowledge Index\n", encoding="utf-8")
            (root / "README.md").write_text("# P\n\nIntro.\n", encoding="utf-8")
            self.assertEqual(init(root, "--readme")[0], 0)
            text = (root / "README.md").read_text(encoding="utf-8")
            self.assertEqual(text.count("## Project Knowledge Base"), 1)
            self.assertNotIn("## Project knowledge\n", text)
            self.assertEqual(
                self._readme_links(text),
                [
                    ("Knowledge base", "wiki/wiki-index.md"),
                    ("Knowledge index", "wiki/knowledge/knowledge-index.md"),
                    ("Documentation", "wiki/docs/docs-index.md"),
                    ("Technical decisions", "wiki/decisions.md"),
                    ("Lessons learned", "wiki/lessons_learned.md"),
                    ("Development tasks", "wiki/tasks/tasks-index.md"),
                ],
            )
            for _, href in self._readme_links(text):
                self.assertTrue((root / href).is_file(), href)
            self.assertTrue(text.startswith("# P\n\nIntro.\n"))

    def test_section_links_only_existing_resources(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root, "--readme")  # no knowledge folder in a default wiki
            (root / "wiki/lessons_learned.md").unlink()
            self.assertEqual(run("readme", "update", "--root", str(root))[0], 0)
            labels = [label for label, _ in self._readme_links((root / "README.md").read_text(encoding="utf-8"))]
            self.assertEqual(
                labels, ["Knowledge base", "Documentation", "Technical decisions", "Development tasks"]
            )

    def test_nested_readme_links_are_relative_and_valid(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root)
            self.assertEqual(init(root, "--readme", "--readme-path", "packages/app/README.md")[0], 0)
            readme = root / "packages/app/README.md"
            links = self._readme_links(readme.read_text(encoding="utf-8"))
            self.assertEqual(len(links), 5)  # default wiki has no knowledge index
            for _, href in links:
                self.assertTrue(href.startswith("../../wiki/"), href)
                self.assertTrue((readme.parent / href).resolve().is_file(), href)

    def test_repeated_update_is_idempotent_and_remove_preserves_text(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = "# P\n\nBefore.\n\n## Usage\n\nKeep me.\n"
            (root / "README.md").write_text(original, encoding="utf-8")
            init(root, "--readme")
            first = (root / "README.md").read_bytes()
            for _ in range(2):
                self.assertEqual(run("readme", "update", "--root", str(root))[0], 0)
                self.assertEqual((root / "README.md").read_bytes(), first)
            text = first.decode("utf-8").replace("\r\n", "\n")  # write_text uses CRLF on Windows
            self.assertEqual(text.count(README_START), 1)
            self.assertEqual(text.count("## Project Knowledge Base"), 1)
            self.assertTrue(text.startswith(original.rstrip()))
            self.assertEqual(run("readme", "remove", "--root", str(root))[0], 0)
            self.assertEqual((root / "README.md").read_text(encoding="utf-8"), original)

    def test_lliki_update_maintains_established_readme_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "README.md").write_text("# P\n", encoding="utf-8")
            init(root)
            run("update", "--root", str(root))
            self.assertEqual((root / "README.md").read_text(encoding="utf-8"), "# P\n")
            init(root, "--readme")
            path = root / "README.md"
            path.write_text(path.read_text(encoding="utf-8").replace("local wiki", "TAMPERED"), encoding="utf-8")
            run("update", "--root", str(root))
            self.assertNotIn("TAMPERED", path.read_text(encoding="utf-8"))

    def test_remove_restores_original_and_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = "# P\n\nBody.\n"
            (root / "README.md").write_text(original, encoding="utf-8")
            init(root, "--readme")
            before = snapshot(root)
            code, out, _ = run("readme", "remove", "--dry-run", "--root", str(root))
            self.assertEqual((code, "removed" in out, "dry run" in out), (0, True, True))
            self.assertEqual(snapshot(root), before)
            self.assertEqual(run("readme", "remove", "--root", str(root))[0], 0)
            self.assertEqual((root / "README.md").read_text(encoding="utf-8"), original)
            code, out, _ = run("readme", "remove", "--root", str(root))
            self.assertEqual((code, out.startswith("absent")), (0, True))

    def test_init_dry_run_readme_writes_nothing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "README.md").write_text("# P\n", encoding="utf-8")
            before = snapshot(root)
            self.assertEqual(init(root, "--readme", "--dry-run")[0], 0)
            self.assertEqual(snapshot(root), before)

    def test_refuses_ambiguous_candidates_before_any_write(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "README.md").write_text("# a\n", encoding="utf-8")
            (root / "README.markdown").write_text("# b\n", encoding="utf-8")
            before = snapshot(root)
            self.assertEqual(init(root, "--readme")[0], 2)
            self.assertEqual(snapshot(root), before)  # validated before the wiki was created
            # nothing is established, so there is nothing to remove or maintain (no error)
            self.assertEqual(run("readme", "remove", "--root", str(root))[0], 0)
            self.assertEqual(run("readme", "update", "--root", str(root))[0], 1)
            # plain init / update do not touch READMEs and are not blocked by the ambiguity
            self.assertEqual(init(root)[0], 0)
            self.assertEqual(run("update", "--root", str(root))[0], 0)
            self.assertEqual((root / "README.md").read_text(encoding="utf-8"), "# a\n")

    def test_refuses_duplicate_unbalanced_or_reversed_markers(self):
        end = f"<!-- lliki:managed:end id={SECTION_ID} -->"
        cases: List[str] = [
            f"# P\n{README_START}\nx\n{end}\n{README_START}\ny\n{end}\n",  # duplicated
            f"# P\n{README_START}\nx\n",                                  # unbalanced
            f"# P\n{end}\nx\n{README_START}\n",                            # reversed
        ]
        for content in cases:
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                (root / "README.md").write_text(content, encoding="utf-8")
                for call in (lambda: update_readme(root), lambda: update_readme(root, create=True),
                             lambda: remove_readme_section(root)):
                    with self.assertRaises(ValueError):
                        call()
                self.assertEqual((root / "README.md").read_text(encoding="utf-8"), content)
                self.assertEqual(run("readme", "update", "--root", str(root))[0], 2)

class ResolveAgentsTests(unittest.TestCase):
    def test_generic_always_selected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for requested in (None, ("none",), ("auto",), ("claude",), ("hermes",)):
                self.assertIn("generic", resolve_agents(root, requested), requested)
            self.assertEqual(resolve_agents(root, ("none",)), {"generic"})
            self.assertEqual(resolve_agents(root, ("claude",)), {"generic", "claude"})

    def test_detection_recognises_managed_state_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "CLAUDE.md").write_text("# plain\n", encoding="utf-8")
            (root / ".claude").mkdir()
            self.assertEqual(established_agents(root), set())
            (root / ".claude/settings.json").write_text('{"hooks": {"Stop": [{"hooks": [{"command": "lliki integration hook claude-stop"}]}]}}', encoding="utf-8")
            self.assertEqual(established_agents(root), {"claude"})


class MigrationTests(unittest.TestCase):
    def _claude_centric(self, root: Path) -> None:
        initialize_repository(
            root,
            SetupConfig(setup_mode="custom", integrations=("claude",), claude_hooks=True, agents=("none",)),
            interactive=False,
            yes=True,
        )
        (root / "AGENTS.md").unlink()  # the pre-WP02 layout had no AGENTS.md
        # bytes: keep LF on every platform so the managed section equals the template
        (root / "CLAUDE.md").write_bytes(b"# My own rules\n\nKeep.\n\n" + (root / "CLAUDE.md").read_bytes())

    def test_update_adds_agents_md_and_preserves_claude_assets(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._claude_centric(root)
            claude_files = (".claude/skills/lliki/SKILL.md", ".claude/settings.json", "CLAUDE.md")
            before = {name: (root / name).read_bytes() for name in claude_files}
            self.assertEqual(run("doctor", "--root", str(root))[0], 0)  # AGENTS.md absence is only a warning
            code, out, _ = run("update", "--root", str(root), "--json")
            self.assertEqual(code, 0)
            self.assertIn("AGENTS.md", json.loads(out)["actions"]["created"])
            self.assertIn(AGENTS_MARKER, (root / "AGENTS.md").read_text(encoding="utf-8"))
            for name in claude_files:
                self.assertEqual((root / name).read_bytes(), before[name], name)
            self.assertNotIn("CLAUDE", (root / "AGENTS.md").read_text(encoding="utf-8"))
            skill = (root / ".claude/skills/lliki/SKILL.md").read_text(encoding="utf-8")
            self.assertIn("CLAUDE.md", skill)  # native Claude content stays Claude-specific

    def test_migration_is_idempotent_and_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._claude_centric(root)
            before = snapshot(root)
            self.assertEqual(run("update", "--root", str(root), "--dry-run")[0], 0)
            self.assertEqual(snapshot(root), before)
            self.assertEqual(run("update", "--root", str(root))[0], 0)
            migrated = snapshot(root)
            self.assertEqual(run("update", "--root", str(root))[0], 0)
            after = {k: v for k, v in snapshot(root).items() if ".backup" not in k}
            self.assertEqual(after, {k: v for k, v in migrated.items() if ".backup" not in k})

    def test_old_generic_text_is_refreshed_without_claude_reference(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root)
            path = root / "AGENTS.md"
            path.write_text(path.read_text(encoding="utf-8").replace(
                "This section is the stable repository-wide contract for coding agents.",
                "Read and follow `CLAUDE.md` as the stable repository contract."), encoding="utf-8")
            codes = {i["code"] for i in json.loads(run("doctor", "--root", str(root), "--json")[1])["issues"]}
            self.assertIn("agent-contract-stale-reference", codes)
            run("update", "--root", str(root))
            self.assertNotIn("CLAUDE", path.read_text(encoding="utf-8"))

    def test_initialize_prompt_is_agent_neutral(self):
        self.assertNotIn("CLAUDE", read_template("prompts/initialize-project.md"))


class _TTY(io.StringIO):
    def isatty(self) -> bool:
        return True


class InteractiveSetupTests(unittest.TestCase):
    def _answers(self, *answers: str):
        """A terminal that types these answers as lines; a read past them is Ctrl+D."""
        return mock.patch("sys.stdin", _TTY("".join(answer + "\n" for answer in answers)))

    def test_custom_mode_asks_agents_and_readme(self):
        with tempfile.TemporaryDirectory() as temp, redirect_stdout(io.StringIO()):
            # one numbered agent menu (1=claude, 3=hermes), claude hooks, readme
            with self._answers("1, 3", "n", "y"):
                config = _interactive_config(Path(temp), "custom", False)
            self.assertEqual(config.integrations, ("claude", "hermes"))
            self.assertIsNone(config.agents)  # contract files follow the integrations (resolve_agents)
            self.assertFalse(config.claude_hooks)
            self.assertTrue(config.readme)
            with self._answers("", ""):  # Enter = AGENTS.md only, then the README question
                config = _interactive_config(Path(temp), "custom", False)
            self.assertEqual(config.integrations, ())
            self.assertIsNone(config.agents)
            self.assertFalse(config.readme)

    def test_flags_suppress_their_prompts_and_default_mode_asks_nothing(self):
        with tempfile.TemporaryDirectory() as temp, redirect_stdout(io.StringIO()):
            with self._answers(""):  # only the integrations prompt remains
                config = _interactive_config(Path(temp), "custom", False, ask_agents=False, ask_readme=False)
            self.assertIsNone(config.agents)
            with self._answers():  # any input() call would raise StopIteration
                config = _interactive_config(Path(temp), "default", False)
            self.assertEqual((config.agents, config.readme), (None, False))

    def test_noninteractive_never_prompts(self):
        with tempfile.TemporaryDirectory() as temp:
            with mock.patch("builtins.input", side_effect=AssertionError("prompted")):
                self.assertEqual(init(Path(temp), "--custom", "--readme")[0], 0)
                self.assertEqual(init(Path(temp), "--default")[0], 0)
            self.assertEqual(init(Path(temp), "--readme-path", "README.md")[0], 2)  # requires --readme


class StatusAndRepeatedInstallTests(unittest.TestCase):
    def test_status_reports_native_agents_and_unmanaged_state(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "CLAUDE.md").write_text("# plain\n", encoding="utf-8")
            (root / "AGENTS.md").write_text("# plain\n", encoding="utf-8")
            status = json.loads(run("integration", "status", "--root", str(root), "--json")[1])
            self.assertIn("unmanaged", status["generic"])
            self.assertIn("unmanaged CLAUDE.md", status["claude"])
            for native in ("codex", "opencode"):
                self.assertIn("no adapter", status[native])
            init(root)
            status = json.loads(run("integration", "status", "--root", str(root), "--json")[1])
            self.assertIn("managed section present", status["generic"])
            self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8"), "# plain\n")

    def test_repeated_install_is_idempotent_and_hooks_are_not_duplicated(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            args = ("integration", "install", "generic", "claude", "hermes", "--claude-hooks", "--root", str(root))
            self.assertEqual(run(*args)[0], 0)
            first = {k: v for k, v in snapshot(root).items() if ".backup" not in k and "/lliki/" not in k}
            self.assertEqual(run(*args)[0], 0)
            second = {k: v for k, v in snapshot(root).items() if ".backup" not in k and "/lliki/" not in k}
            self.assertEqual(first, second)
            settings = json.loads((root / ".claude/settings.json").read_text(encoding="utf-8"))
            self.assertEqual(sum(len(g) for g in settings["hooks"].values()), 3)

    def test_malformed_settings_json_is_never_rewritten(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".claude").mkdir()
            (root / ".claude/settings.json").write_text("{ not json", encoding="utf-8")
            before = snapshot(root)
            self.assertEqual(run("integration", "install", "claude", "--claude-hooks", "--root", str(root))[0], 2)
            self.assertEqual((root / ".claude/settings.json").read_text(encoding="utf-8"), "{ not json")
            self.assertEqual(run("integration", "remove", "claude", "--root", str(root))[0], 2)
            self.assertEqual((root / ".claude/settings.json").read_text(encoding="utf-8"), "{ not json")

    def test_remove_hermes_keeps_user_content_and_agents_md(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".hermes.md").write_text("# mine\n", encoding="utf-8")
            init(root, "--agent", "hermes")
            self.assertEqual(run("integration", "remove", "hermes", "--root", str(root))[0], 0)
            self.assertEqual((root / ".hermes.md").read_text(encoding="utf-8"), "# mine\n")
            self.assertTrue((root / "AGENTS.md").exists())


class TemplatePackCompatTests(unittest.TestCase):
    def test_sync_never_creates_unselected_claude(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root)
            self.assertEqual(run("templates", "sync", "--root", str(root), "--yes")[0], 0)
            self.assertFalse((root / "CLAUDE.md").exists())
            self.assertFalse((root / ".hermes.md").exists())

    def test_old_pack_without_agent_field_stays_compatible(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            export_built_in_templates(base / "t")
            pack = base / "t" / "template-pack.json"
            data = json.loads(pack.read_text(encoding="utf-8"))
            for item in data["files"]:
                item.pop("agent", None)
            pack.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(validate_template_pack(base / "t"), [])
            root = base / "repo"
            root.mkdir()
            with mock.patch.dict("os.environ", {"LLIKI_TEMPLATE_DIR": str(base / "t")}):
                initialize_repository(root, SetupConfig(), interactive=False, yes=True)
            self.assertTrue((root / "AGENTS.md").exists())
            self.assertFalse((root / "CLAUDE.md").exists())

    def test_pack_without_agents_entry_gets_actionable_validation_and_warning(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            export_built_in_templates(base / "t")
            pack = base / "t" / "template-pack.json"
            data = json.loads(pack.read_text(encoding="utf-8"))
            data["files"] = [i for i in data["files"] if i["target"] != "AGENTS.md"]
            pack.write_text(json.dumps(data), encoding="utf-8")
            errors = validate_template_pack(base / "t")
            self.assertTrue(any("AGENTS.md" in e and "add" in e for e in errors))
            root = base / "repo"
            root.mkdir()
            with mock.patch.dict("os.environ", {"LLIKI_TEMPLATE_DIR": str(base / "t")}):
                result = initialize_repository(root, SetupConfig(), interactive=False, yes=True)["result"]
            self.assertTrue(any("AGENTS.md" in w for w in result.warnings))


class DoctorAgentChecksTests(unittest.TestCase):
    def test_doctor_is_read_only_and_flags_malformed_markers(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root, "--agent", "claude")
            path = root / "CLAUDE.md"
            path.write_text(path.read_text(encoding="utf-8") + "\n" + CLAUDE_MARKER.join(["<!-- ", " -->\n"]), encoding="utf-8")
            before = snapshot(root)
            report = json.loads(run("doctor", "--root", str(root), "--json")[1])
            self.assertEqual(snapshot(root), before)
            issue = next(i for i in report["issues"] if i["code"] == "agent-markers-malformed")
            self.assertEqual(issue["path"], "CLAUDE.md")
            self.assertEqual(run("doctor", "--root", str(root), "--strict")[0], 2)

    def test_established_claude_missing_contract_is_an_error(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root, "--custom", "--integrate", "claude")
            (root / "CLAUDE.md").unlink()
            report = json.loads(run("doctor", "--root", str(root), "--json")[1])
            self.assertIn(("missing-file", "CLAUDE.md", "error"),
                          {(i["code"], i["path"], i["severity"]) for i in report["issues"]})


class IndexCheckParityTests(unittest.TestCase):
    def test_check_matches_what_refresh_would_change(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root)
            run("tasks", "new", "Parity task", "--root", str(root))
            (root / "wiki/docs/extra.md").write_text("# Extra\n", encoding="utf-8")
            (root / "wiki/exploratory/exploratory-index.md").unlink()
            before = snapshot(root)
            checked = json.loads(run("index", "--check", "--json", "--root", str(root))[1])
            self.assertEqual(snapshot(root), before)
            refreshed = json.loads(run("index", "--json", "--root", str(root))[1])
            self.assertEqual(sorted(checked["stale"]), sorted(refreshed["created"] + refreshed["refreshed"]))
            self.assertEqual(run("index", "--check", "--root", str(root))[0], 0)

    def test_check_unknown_folder_fails_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root)
            before = snapshot(root)
            self.assertEqual(run("index", "nope", "--check", "--root", str(root))[0], 1)
            self.assertEqual(snapshot(root), before)


class ReadmeSafetyTests(unittest.TestCase):
    def test_links_are_relative_to_readme_and_public_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "my repo ü"
            root.mkdir()
            init(root, "--readme")
            text = (root / "README.md").read_text(encoding="utf-8")
            self.assertIn("(wiki/wiki-index.md)", text)
            self.assertIn("(wiki/docs/docs-index.md)", text)
            self.assertIn("(wiki/tasks/tasks-index.md)", text)  # F08: development tasks index is linked
            for private in ("scratchpad", "notes", "exploratory"):
                self.assertNotIn(private, text)
            (root / "docs sub").mkdir()
            (root / "docs sub/README.md").write_text("# Sub\n", encoding="utf-8")
            self.assertEqual(init(root, "--readme", "--readme-path", "docs sub/README.md")[0], 0)
            sub = (root / "docs sub/README.md").read_text(encoding="utf-8")
            self.assertIn("(../wiki/wiki-index.md)", sub)
            self.assertEqual(run("readme", "update", "--path", "docs sub/README.md", "--root", str(root))[0], 0)

    def test_missing_wiki_resources_are_not_linked(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "README.md").write_text("# P\n", encoding="utf-8")
            update_readme(root, create=True)
            text = (root / "README.md").read_text(encoding="utf-8")
            self.assertIn(README_START, text)
            self.assertNotIn("](", text)
            (root / "wiki").mkdir()
            (root / "wiki/wiki-index.md").write_text("# W\n", encoding="utf-8")
            update_readme(root)
            text = (root / "README.md").read_text(encoding="utf-8")
            self.assertIn("(wiki/wiki-index.md)", text)
            self.assertNotIn("docs-index", text)

    def test_explicit_path_disambiguates_candidates(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "README.md").write_text("# a\n", encoding="utf-8")
            (root / "README.markdown").write_text("# b\n", encoding="utf-8")
            self.assertEqual(init(root, "--readme")[0], 2)
            self.assertEqual(init(root, "--readme", "--readme-path", "README.markdown")[0], 0)
            self.assertIn(README_START, (root / "README.markdown").read_text(encoding="utf-8"))
            self.assertEqual((root / "README.md").read_text(encoding="utf-8"), "# a\n")
            self.assertEqual(run("readme", "remove", "--path", "README.markdown", "--root", str(root))[0], 0)
            self.assertEqual((root / "README.markdown").read_text(encoding="utf-8"), "# b\n")

    def test_unsafe_explicit_paths_are_refused_without_side_effects(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "repo"
            root.mkdir()
            (base / "outside.md").write_text("# out\n", encoding="utf-8")
            for bad in ("../outside.md", str(base / "outside.md"), "notes.txt", "wiki/../../outside.md"):
                before = snapshot(root)
                self.assertEqual(init(root, "--readme", "--readme-path", bad)[0], 2, bad)
                self.assertEqual(snapshot(root), before, bad)
            self.assertEqual((base / "outside.md").read_text(encoding="utf-8"), "# out\n")

    def test_symlinked_readme_and_symlinked_path_are_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "repo"
            root.mkdir()
            (base / "real.md").write_text("# real\n", encoding="utf-8")
            try:
                (root / "README.md").symlink_to(base / "real.md")
                (root / "linked").symlink_to(base, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            before = snapshot(root)
            self.assertEqual(init(root, "--readme")[0], 2)
            self.assertEqual(init(root, "--readme", "--readme-path", "linked/real.md")[0], 2)
            self.assertEqual(snapshot(root), before)
            self.assertEqual((base / "real.md").read_text(encoding="utf-8"), "# real\n")

    def test_write_failure_keeps_original_readme(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = "# P\n\nBody.\n"
            (root / "README.md").write_text(original, encoding="utf-8")
            with mock.patch("lliki.core.fsutil.os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    update_readme(root, create=True)
            self.assertEqual((root / "README.md").read_text(encoding="utf-8"), original)
            leftovers = [p.name for p in root.iterdir() if p.name.endswith(".tmp")]
            self.assertEqual(leftovers, [])
            update_readme(root, create=True)  # recovers cleanly afterwards
            self.assertIn(README_START, (root / "README.md").read_text(encoding="utf-8"))

    def test_malformed_markers_block_init_before_any_write(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "README.md").write_text(f"# P\n{README_START}\nno end\n", encoding="utf-8")
            before = snapshot(root)
            self.assertEqual(init(root, "--readme")[0], 2)
            self.assertEqual(snapshot(root), before)
            self.assertFalse((root / "wiki").exists())


if __name__ == "__main__":
    unittest.main()
