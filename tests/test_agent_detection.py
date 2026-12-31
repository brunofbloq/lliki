"""WP02: read-only repo-local agent detection, reporting and conservative selection."""
from __future__ import annotations

import io
import json
import runpy
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Dict, Tuple

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from lliki.core.agents import agent_proposals, agent_report, detect_signals, established_agents

CLAUDE_START = "<!-- lliki:managed:start id=lliki-contract -->"
LOCAL_SIGNALS = {
    "CLAUDE.md": "# my claude\n",
    "GEMINI.md": "# my gemini\n",
    ".hermes.md": "# my hermes\n",
    "HERMES.md": "# my HERMES\n",
    ".github/copilot-instructions.md": "# copilot\n",
    ".cursorrules": "cursor legacy\n",
    ".cursor/rules/style.mdc": "cursor rule\n",
    ".codex/config.toml": "# codex\n",
    ".pi/settings.json": "{}\n",
    ".aiassistant/rules/team.md": "# chat rules\n",
    ".gemini/settings.json": "{}\n",
    ".claude/settings.json": "{}\n",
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


def populate(root: Path) -> Dict[str, bytes]:
    for rel, text in LOCAL_SIGNALS.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    return snapshot(root)


def untouched(root: Path, original: Dict[str, bytes], skip=()) -> bool:
    now = snapshot(root)
    return all(now.get(rel) == data for rel, data in original.items() if rel not in skip)


class DetectionSignalsTests(unittest.TestCase):
    def test_each_concrete_signal_maps_to_its_agent(self):
        expected = {
            "AGENTS.md": ("generic", "AGENTS.md"),
            "CLAUDE.md": ("claude", "CLAUDE.md"),
            ".claude/skills/lliki/SKILL.md": ("claude", ".claude/skills/lliki/SKILL.md"),
            ".claude/settings.json": ("claude", ".claude/settings.json"),
            "GEMINI.md": ("gemini", "GEMINI.md"),
            ".gemini/settings.json": ("gemini", ".gemini/settings.json"),
            ".github/copilot-instructions.md": ("copilot", ".github/copilot-instructions.md"),
            ".cursorrules": ("cursor", ".cursorrules"),
            ".cursor/rules/a.mdc": ("cursor", ".cursor/rules/"),
            ".codex/config.toml": ("codex", ".codex/"),
            ".pi/x.json": ("pi", ".pi/"),
            ".hermes.md": ("hermes", ".hermes.md"),
            "HERMES.md": ("hermes", "HERMES.md"),
            ".aiassistant/rules/r.md": ("jetbrains-ai-assistant", ".aiassistant/rules/"),
        }
        for rel, (agent, evidence) in expected.items():
            with self.subTest(rel), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("x", encoding="utf-8")
                found = detect_signals(root)
                self.assertEqual(list(found), [agent])
                self.assertIn(evidence, found[agent])

    def test_agents_md_alone_is_not_evidence_for_a_specific_reader(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "AGENTS.md").write_text("# rules\n", encoding="utf-8")
            report = agent_report(root)
            self.assertTrue(report["generic"]["detected"])
            for name in ("codex", "cursor", "copilot", "opencode", "pi", "junie", "jetbrains"):
                self.assertFalse(report[name]["detected"], name)
                self.assertEqual(report[name]["evidence"], [], name)

    def test_files_where_directories_are_expected_do_not_count(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for rel in (".codex", ".pi", ".cursor", ".claude"):
                (root / rel).write_text("a file, not a directory", encoding="utf-8")
            self.assertEqual(detect_signals(root), {})

    def test_detection_is_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before = populate(root)
            detect_signals(root)
            agent_report(root)
            agent_proposals(root)
            run("integration", "status", "--root", str(root), "--json")
            run("integration", "status", "--root", str(root))
            self.assertEqual(snapshot(root), before)
            self.assertFalse((root / "AGENTS.md").exists())
            self.assertFalse((root / "wiki").exists())


class ReportFieldsTests(unittest.TestCase):
    def test_detected_selected_state_adapter_are_distinct(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            populate(root)
            report = json.loads(run("integration", "status", "--root", str(root), "--json")[1])["agents"]
            for name in ("claude", "gemini"):
                info = report[name]
                self.assertEqual((info["state"], info["detected"], info["selected"], info["adapter_required"]),
                                 ("unmanaged", True, False, True), name)
            self.assertEqual(report["claude"]["adapter"], "CLAUDE.md")
            self.assertEqual(report["gemini"]["adapter"], "GEMINI.md")
            hermes = report["hermes"]
            self.assertEqual((hermes["state"], hermes["detected"], hermes["selected"], hermes["adapter_required"]),
                             ("unmanaged", True, False, False))
            self.assertEqual(hermes["evidence"], [".hermes.md", "HERMES.md"])
            for name, evidence in (("copilot", [".github/copilot-instructions.md"]), ("cursor", [".cursor/rules/", ".cursorrules"]),
                                   ("codex", [".codex/"]), ("pi", [".pi/"])):
                info = report[name]
                self.assertEqual((info["kind"], info["state"], info["detected"], info["selected"]),
                                 ("native-agents-md", "native", True, True), name)
                self.assertEqual(info["evidence"], evidence, name)
                self.assertEqual((info["adapter"], info["adapter_required"]), (None, False), name)
            for name in ("opencode", "junie", "jetbrains"):  # no concrete local signal defined
                self.assertFalse(report[name]["detected"], name)
            chat = report["jetbrains-ai-assistant"]
            self.assertEqual((chat["detected"], chat["selected"], chat["kind"]), (True, False, "unsupported-manual"))
            self.assertEqual(report["generic"]["state"], "absent")
            self.assertTrue(report["generic"]["selected"])

    def test_proposals_are_actionable_and_text_status_lists_them(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            populate(root)
            lines = " | ".join(agent_proposals(root))
            self.assertIn("lliki init --agent claude", lines)
            self.assertIn("lliki init --agent gemini", lines)
            self.assertIn("lliki integration install hermes", lines)
            self.assertIn(".aiassistant/rules", lines)
            self.assertNotIn("codex", lines)  # native readers need no action
            code, out, _ = run("integration", "status", "--root", str(root))
            self.assertEqual(code, 0)
            self.assertIn("Proposals (nothing was changed)", out)
            self.assertIn("lliki init --agent claude", out)

    def test_managed_state_selects_and_malformed_asks_for_manual_fix(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root, "--agent", "claude,gemini")
            report = agent_report(root)
            for name in ("claude", "gemini"):
                self.assertEqual((report[name]["state"], report[name]["selected"], report[name]["proposal"]),
                                 ("managed", True, None), name)
            (root / "GEMINI.md").write_text(f"{CLAUDE_START.replace('lliki-contract', 'gemini-agent-contract')}\nno end\n", encoding="utf-8")
            info = agent_report(root)["gemini"]
            self.assertEqual((info["state"], info["selected"]), ("malformed", False))
            self.assertIn("fix them manually", info["proposal"])

    def test_hooks_only_claude_is_established_and_selected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".claude").mkdir()
            hook = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "lliki integration hook claude-stop"}]}]}}
            (root / ".claude/settings.json").write_text(json.dumps(hook), encoding="utf-8")
            info = agent_report(root)["claude"]
            self.assertTrue(info["selected"] and info["detected"])
            self.assertIn(".claude/settings.json", info["evidence"])
            self.assertEqual(established_agents(root), {"claude"})


class ConservativeSelectionTests(unittest.TestCase):
    def test_default_auto_and_native_selection_never_adopt_detected_config(self):
        for extra in ((), ("--agent", "auto"), ("--agent", "cursor"), ("--agent", "codex,copilot,pi"), ("--agent", "none")):
            with self.subTest(extra), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                original = populate(root)
                code, out, _ = init(root, *extra)
                self.assertEqual(code, 0)
                self.assertTrue(untouched(root, original), "detected agent configuration was modified")
                self.assertIn("AGENTS.md", snapshot(root))
                self.assertEqual(run("update", "--root", str(root))[0], 0)
                self.assertTrue(untouched(root, original))
                self.assertIn("Detected agent files left untouched", out)
                self.assertIn("lliki init --agent claude", out)

    def test_explicit_selection_adopts_only_what_was_named(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = populate(root)
            self.assertEqual(init(root, "--agent", "claude")[0], 0)
            self.assertTrue((root / "CLAUDE.md").read_bytes().startswith(original["CLAUDE.md"]))
            self.assertIn(CLAUDE_START.encode("utf-8"), (root / "CLAUDE.md").read_bytes())
            self.assertTrue(untouched(root, original, skip=("CLAUDE.md",)))
            self.assertEqual(init(root, "--agent", "gemini")[0], 0)
            self.assertIn(b"gemini-agent-contract", (root / "GEMINI.md").read_bytes())
            self.assertTrue(untouched(root, original, skip=("CLAUDE.md", "GEMINI.md")))

    def test_claude_without_the_skill_gets_one_hint(self):
        hint = "lliki integration install claude"
        skill = ".claude/skills/lliki/SKILL.md"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            code, out, _ = init(root, "--agent", "claude", "--dry-run")
            self.assertEqual((code, out.count(hint)), (0, 1))
            self.assertEqual(snapshot(root), {})
            for extra in ((), ("--agent", "gemini"), ("--agent", "none"), ("--agent", "auto")):
                self.assertNotIn(hint, init(root, *extra)[1], extra)  # Claude Code is not set up
            code, out, _ = init(root, "--agent", "claude")
            self.assertEqual((code, out.count(hint)), (0, 1))
            self.assertFalse((root / skill).exists())  # said, not done
            self.assertEqual(init(root, "--agent", "auto")[1].count(hint), 1)
            self.assertNotIn(hint, init(root)[1])
            code, out, _ = init(root, "--agent", "claude", "--json")
            self.assertEqual((code, [hint in line for line in json.loads(out)["warnings"]]), (0, [True]))
            self.assertEqual(run(*hint.split()[1:], "--root", str(root))[0], 0)
            self.assertTrue((root / skill).is_file())
            self.assertNotIn(hint, init(root, "--agent", "claude")[1])
        with tempfile.TemporaryDirectory() as temp:
            for extra in (("--dry-run",), ()):
                self.assertNotIn(hint, init(Path(temp), "--agent", "claude", "--integrate", "claude", *extra)[1])

    def test_explicit_none_takes_precedence_over_established_auto(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root, "--agent", "claude")
            path = root / "CLAUDE.md"
            tampered = path.read_text(encoding="utf-8").replace("Repository Agent Contract", "Stale")
            path.write_text(tampered, encoding="utf-8")
            self.assertEqual(init(root, "--agent", "none")[0], 0)
            self.assertEqual(path.read_text(encoding="utf-8"), tampered)  # explicit none: Claude not maintained
            self.assertEqual(init(root, "--agent", "auto")[0], 0)
            self.assertIn("Repository Agent Contract", path.read_text(encoding="utf-8"))  # auto: lliki-managed only
            path.write_text(tampered, encoding="utf-8")
            self.assertEqual(init(root)[0], 0)  # default behaves like auto for managed files
            self.assertIn("Repository Agent Contract", path.read_text(encoding="utf-8"))

    def test_neutral_agents_md_is_always_maintained(self):
        for extra in ((), ("--agent", "none"), ("--agent", "auto"), ("--agent", "gemini")):
            with self.subTest(extra), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                (root / "CLAUDE.md").write_text("# mine\n", encoding="utf-8")
                self.assertEqual(init(root, *extra)[0], 0)
                self.assertIn(b"generic-agent-contract", (root / "AGENTS.md").read_bytes())
                self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8"), "# mine\n")

    def test_init_dry_run_reports_proposals_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = populate(root)
            code, out, _ = init(root, "--dry-run")
            self.assertEqual(code, 0)
            self.assertEqual(snapshot(root), original)
            self.assertIn("lliki init --agent gemini", out)


if __name__ == "__main__":
    unittest.main()