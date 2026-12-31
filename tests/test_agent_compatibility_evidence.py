"""LLIKI-067: published agent compatibility claims are tied to documented evidence.

These tests do not run any agent harness. They check that the evidence table in
wiki/docs/AGENT_INTEGRATIONS.md is complete and consistent with what Lliki
selects, generates, reports and removes.
"""
from __future__ import annotations

import io
import json
import re
import runpy
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Dict, List, Tuple

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import build_parser, main
from lliki.core.agents import (
    CONTRACTS,
    NATIVE_READERS,
    PARTIAL_NATIVE,
    agent_proposals,
    agent_report,
)
from lliki.core.resources import read_template

DOC = Path(__file__).resolve().parents[1] / "wiki" / "docs" / "AGENT_INTEGRATIONS.md"
REVIEW_DATE = "2026-12-19"
TIERS = {"native", "partial", "adapter", "unmanaged"}
TARGETS = {  # table row label -> expected tier prefix
    "Claude Code": "adapter",
    "Codex": "native",
    "GitHub Copilot": "partial",
    "Cursor": "native",
    "OpenCode": "native",
    "Gemini CLI": "adapter",
    "JetBrains Junie": "native",
    "JetBrains AI Assistant (chat)": "unmanaged",
    "Pi": "native",
    "Hermes": "native",
}


def run(*argv: str) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def init(root: Path, *extra: str) -> Tuple[int, str, str]:
    return run("init", "--root", str(root), "--yes", *extra)


def snapshot(root: Path) -> Dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def doc_rows() -> Dict[str, List[str]]:
    rows: Dict[str, List[str]] = {}
    for line in DOC.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| ") or line.startswith("| ---") or line.startswith("| Agent"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        rows[cells[0]] = cells
    return rows


class EvidenceTableTests(unittest.TestCase):
    def test_every_target_has_a_tier_source_url_and_the_review_date_is_recorded(self):
        text = DOC.read_text(encoding="utf-8")
        self.assertIn(REVIEW_DATE, text)
        self.assertIn("No harness was\nexecuted", text)
        rows = doc_rows()
        self.assertEqual(set(rows), set(TARGETS))
        for name, cells in rows.items():
            self.assertEqual(len(cells), 5, name)
            tier, source = cells[1], cells[4]
            self.assertIn(tier.split()[0], TIERS, name)
            self.assertTrue(tier.startswith(TARGETS[name]), f"{name}: {tier}")
            urls = re.findall(r"https://\S+", source)
            self.assertTrue(urls, name)
            self.assertTrue(all(url.rstrip(";") for url in urls), name)

    def test_unverified_items_are_marked_not_asserted(self):
        text = DOC.read_text(encoding="utf-8")
        self.assertIn("### Unknown / Needs Validation", text)
        for item in ("Junie IDE plugin", "Pi (hosted docs)", "OpenCode", "Cursor"):
            self.assertIn(item, text.split("### Unknown / Needs Validation", 1)[1])
        self.assertGreaterEqual(text.count("Needs validation"), 4)


class DocMatchesBehaviorTests(unittest.TestCase):
    def test_adapter_targets_have_contract_files_and_native_targets_do_not(self):
        rows = doc_rows()
        for label, agent in (("Claude Code", "claude"), ("Gemini CLI", "gemini")):
            self.assertTrue(rows[label][1].startswith("adapter"))
            self.assertIn(agent, CONTRACTS)
        for label, agent in (("Codex", "codex"), ("Cursor", "cursor"), ("OpenCode", "opencode"),
                             ("Pi", "pi"), ("JetBrains Junie", "junie"), ("Hermes", "hermes"),
                             ("GitHub Copilot", "copilot")):
            self.assertIn(agent, NATIVE_READERS, label)
        self.assertEqual(set(PARTIAL_NATIVE), {"copilot"})  # only Copilot is documented as partial

    def test_report_marks_only_copilot_as_partial_with_an_accurate_note(self):
        with tempfile.TemporaryDirectory() as temp:
            report = agent_report(Path(temp))
        for name in ("codex", "cursor", "opencode", "pi", "junie", "jetbrains"):
            self.assertEqual(report[name]["support"], "full", name)
            self.assertIn("reads AGENTS.md per its documentation", report[name]["note"])
        copilot = report["copilot"]
        self.assertEqual((copilot["support"], copilot["kind"], copilot["files"]), ("partial", "native-agents-md", ["AGENTS.md"]))
        for surface in ("cloud agent", "CLI", "VS Code", "copilot-instructions.md", "does not generate"):
            self.assertIn(surface, copilot["note"])
        self.assertEqual(report["jetbrains-ai-assistant"]["kind"], "unsupported-manual")

    def test_status_and_install_messages_do_not_overclaim_copilot(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            code, out, _ = run("integration", "status", "--root", str(root))
            self.assertEqual(code, 0)
            lines = {line.split(":", 1)[0]: line for line in out.splitlines() if ":" in line}
            self.assertIn("[partial", lines["copilot"])
            self.assertNotIn("[partial", lines["cursor"])
            code, out, _ = run("integration", "install", "copilot", "--root", str(root), "--json")
            message = json.loads(out)[0]["message"]
            self.assertIn("only", message)
            self.assertIn("copilot-instructions.md", message)
            code, out, _ = run("integration", "install", "cursor", "--root", str(root), "--json")
            self.assertNotIn("copilot-instructions.md", json.loads(out)[0]["message"])

    def test_help_text_lists_copilot_as_partial_not_as_universal_native(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer), self.assertRaises(SystemExit):
            build_parser().parse_args(["init", "--help"])
        text = " ".join(buffer.getvalue().split())
        native_clause = text.split("read AGENTS.md natively", 1)[0]
        self.assertNotIn("copilot,", native_clause.split("GEMINI.md (imports AGENTS.md).", 1)[1])
        self.assertIn("copilot reads AGENTS.md on cloud agent, CLI and VS Code chat only", text)

    def test_copilot_selection_generates_only_agents_md_and_never_touches_copilot_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            instructions = root / ".github" / "copilot-instructions.md"
            instructions.parent.mkdir()
            instructions.write_bytes(b"# mine\r\n")
            self.assertEqual(init(root, "--agent", "copilot")[0], 0)
            self.assertEqual(instructions.read_bytes(), b"# mine\r\n")
            self.assertEqual({p.name for p in root.iterdir() if p.is_file()} - {".gitignore"}, {"AGENTS.md"})
            self.assertEqual(sorted(p.name for p in instructions.parent.iterdir()), ["copilot-instructions.md"])
            proposals = " | ".join(agent_proposals(root))
            self.assertIn(".github/copilot-instructions.md is not managed by lliki", proposals)
            self.assertEqual(run("update", "--root", str(root))[0], 0)
            self.assertEqual(instructions.read_bytes(), b"# mine\r\n")

    def test_unmanaged_claude_and_gemini_proposals_state_why_agents_md_is_not_enough(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "CLAUDE.md").write_text("# plain\n", encoding="utf-8")
            (root / "GEMINI.md").write_text("# plain\n", encoding="utf-8")
            init(root)
            proposals = {line.split(":", 1)[0]: line for line in agent_proposals(root)}
            self.assertIn("reads CLAUDE.md instead of AGENTS.md when a CLAUDE.md exists", proposals["claude"])
            self.assertIn("context.fileName", proposals["gemini"])
            self.assertIn("lliki init --agent claude", proposals["claude"])
            self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8"), "# plain\n")

    def test_hermes_note_states_the_first_match_precedence(self):
        with tempfile.TemporaryDirectory() as temp:
            note = agent_report(Path(temp))["hermes"]["note"]
        self.assertIn("first match", note)
        self.assertIn(".hermes.md hides AGENTS.md", note)

    def test_claude_note_states_claude_md_hides_agents_md(self):
        with tempfile.TemporaryDirectory() as temp:
            note = agent_report(Path(temp))["claude"]["note"]
        self.assertIn("v2.1.277", note)
        self.assertIn("hides it", note)


class AdapterContractTests(unittest.TestCase):
    """Generation and removal against the documented harness contracts."""

    def test_claude_and_hermes_adapters_carry_the_full_contract_because_they_hide_agents_md(self):
        for template in ("CLAUDE.md", "integrations/hermes/HERMES.md"):
            text = read_template(template)
            self.assertIn("wiki/tasks/scratchpad.md", text, template)
            self.assertIn("wiki/wiki-index.md", text, template)
            self.assertNotIn("@./AGENTS.md", text, template)

    def test_gemini_adapter_imports_agents_md_with_the_documented_syntax(self):
        text = read_template("integrations/gemini/GEMINI.md")
        self.assertRegex(text, r"(?m)^@\./AGENTS\.md$")
        self.assertNotIn("fileName", text)  # the global context.fileName setting is never written

    def test_generation_and_removal_preserve_user_content_and_leave_agents_md(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "CLAUDE.md").write_text("# mine\n\nkeep me\n", encoding="utf-8")
            (root / "GEMINI.md").write_text("# mine too\n", encoding="utf-8")
            self.assertEqual(init(root, "--agent", "claude,gemini")[0], 0)
            self.assertIn("keep me", (root / "CLAUDE.md").read_text(encoding="utf-8"))
            self.assertIn("@./AGENTS.md", (root / "GEMINI.md").read_text(encoding="utf-8"))
            self.assertFalse((root / ".gemini").exists())  # no global/harness settings written
            for agent in ("claude", "gemini"):
                self.assertEqual(run("integration", "remove", agent, "--root", str(root))[0], 0)
            self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8").strip(), "# mine\n\nkeep me".strip())
            self.assertEqual((root / "GEMINI.md").read_text(encoding="utf-8").strip(), "# mine too")
            self.assertTrue((root / "AGENTS.md").is_file())


if __name__ == "__main__":
    unittest.main()
