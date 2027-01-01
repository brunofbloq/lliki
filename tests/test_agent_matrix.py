"""WP02: target-agent matrix (selection, aliases, status, adapters) without runtime claims."""
from __future__ import annotations

import io
import json
import runpy
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Dict, Tuple
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import _interactive_config, build_parser, main
from lliki.core.agents import CHOICES, NATIVE_READERS, established_agents, parse_agents, resolve_agents
from lliki.core.patching import locate_section
from lliki.core.resources import export_built_in_templates, read_template, validate_template_pack

GEMINI_START = "<!-- lliki:managed:start id=gemini-agent-contract -->"
NATIVE = ("codex", "cursor", "copilot", "opencode", "hermes", "pi", "junie", "jetbrains")


def run(*argv: str) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def init(root: Path, *extra: str) -> Tuple[int, str, str]:
    return run("init", "--root", str(root), "--yes", *extra)


def snapshot(root: Path) -> Dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def stable(root: Path) -> Dict[str, bytes]:
    return {k: v for k, v in snapshot(root).items() if ".backup" not in k and "/lliki/" not in k}


def root_files(root: Path) -> set:
    return {p.name for p in root.iterdir() if p.is_file()} - {".gitignore"}


class SelectionTests(unittest.TestCase):
    def test_choices_cover_the_documented_targets(self):
        for name in ("auto", "none", "generic", "claude", "gemini", *NATIVE):
            self.assertIn(name, CHOICES)

    def test_native_readers_alias_to_the_generic_contract(self):
        for name in NATIVE:
            self.assertEqual(parse_agents([name.upper()]), ("generic",), name)
        self.assertEqual(parse_agents(["cursor,copilot", "pi", "junie"]), ("generic",))
        self.assertEqual(parse_agents(["gemini", "jetbrains"]), ("gemini", "generic"))
        for bad in (["aider"], ["none,gemini"], ["jetbrains-ai-assistant"]):
            with self.assertRaises(ValueError):
                parse_agents(bad)

    def test_resolve_agents_always_includes_generic(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(resolve_agents(root, ("gemini",)), {"generic", "gemini"})
            self.assertEqual(resolve_agents(root, ("generic",), integrations=("cursor", "gemini")), {"generic", "gemini"})
            self.assertEqual(resolve_agents(root, ("none",)), {"generic"})

    def test_native_agents_generate_only_agents_md(self):
        for name in NATIVE:
            with self.subTest(name), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                (root / "CLAUDE.md").write_text("# plain\n", encoding="utf-8")
                self.assertEqual(init(root, "--agent", name)[0], 0)
                self.assertEqual(root_files(root), {"AGENTS.md", "CLAUDE.md"})
                self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8"), "# plain\n")
                self.assertFalse((root / ".aiassistant").exists())
                self.assertFalse((root / ".cursor").exists())
                self.assertFalse((root / ".github").exists())

    def test_explicit_selection_never_touches_unmanaged_claude_or_gemini(self):
        for name in ("auto", "none", "generic", "gemini", *NATIVE):
            with self.subTest(name), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                (root / "CLAUDE.md").write_bytes(b"# claude \r\nmine  \r\n")
                other = b"# gemini mine\n" if name != "gemini" else None
                if other:
                    (root / "GEMINI.md").write_bytes(other)
                self.assertEqual(init(root, "--agent", name)[0], 0)
                self.assertEqual(run("update", "--root", str(root))[0], 0)
                self.assertEqual((root / "CLAUDE.md").read_bytes(), b"# claude \r\nmine  \r\n")
                if other:
                    self.assertEqual((root / "GEMINI.md").read_bytes(), other)


class GeminiAdapterTests(unittest.TestCase):
    def test_gemini_adapter_imports_agents_md(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(init(root, "--agent", "gemini")[0], 0)
            text = (root / "GEMINI.md").read_text(encoding="utf-8")
            self.assertIn(GEMINI_START, text)
            self.assertIn("\n@./AGENTS.md\n", text)
            self.assertNotIn("CLAUDE", text)
            self.assertTrue((root / "AGENTS.md").exists())
            self.assertFalse((root / "CLAUDE.md").exists())
            self.assertFalse((root / ".gemini").exists())  # no config of any kind is written
            self.assertEqual(run("doctor", "--root", str(root))[0], 0)

    def test_unmanaged_gemini_is_adopted_only_when_selected_and_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = b"# My Gemini rules\r\n\r\nKeep.   \r\n"
            (root / "GEMINI.md").write_bytes(original)
            init(root)  # default: untouched
            self.assertEqual((root / "GEMINI.md").read_bytes(), original)
            self.assertEqual(established_agents(root), {"generic"})
            self.assertEqual(init(root, "--agent", "gemini")[0], 0)
            data = (root / "GEMINI.md").read_bytes()
            self.assertTrue(data.startswith(original))
            text = data.decode("utf-8")
            self.assertEqual(text.count(GEMINI_START), 1)
            self.assertNotIn("\n", text.replace("\r\n", ""))  # CRLF kept
            self.assertEqual(established_agents(root), {"generic", "gemini"})

    def test_established_gemini_is_maintained_and_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root, "--agent", "gemini")
            path = root / "GEMINI.md"
            path.write_text(path.read_text(encoding="utf-8").replace("Gemini CLI Repository", "Stale"), encoding="utf-8")
            self.assertEqual(run("update", "--root", str(root))[0], 0)
            self.assertIn("Gemini CLI Repository Instructions", path.read_text(encoding="utf-8"))
            first = stable(root)
            self.assertEqual(run("update", "--root", str(root))[0], 0)
            self.assertEqual(stable(root), first)

    def test_malformed_gemini_is_refused_without_writing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            section = read_template("integrations/gemini/GEMINI.md")
            bad = f"mine\n{section}\nmore\n{section}\n".encode("utf-8")
            (root / "GEMINI.md").write_bytes(bad)
            self.assertEqual(init(root, "--agent", "gemini")[0], 2)
            self.assertEqual((root / "GEMINI.md").read_bytes(), bad)
            self.assertEqual(run("integration", "remove", "gemini", "--root", str(root))[0], 2)
            self.assertEqual((root / "GEMINI.md").read_bytes(), bad)

    def test_install_remove_gemini_repeatedly(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "GEMINI.md").write_text("# mine\n", encoding="utf-8")
            args = ("integration", "install", "gemini", "--root", str(root))
            self.assertEqual(run(*args)[0], 0)
            first = stable(root)
            self.assertEqual(run(*args)[0], 0)
            self.assertEqual(stable(root), first)
            self.assertEqual(run("integration", "remove", "gemini", "--root", str(root))[0], 0)
            self.assertEqual((root / "GEMINI.md").read_text(encoding="utf-8"), "# mine\n")
            self.assertEqual(run("integration", "remove", "gemini", "--root", str(root))[0], 0)  # repeat is a no-op
            self.assertEqual((root / "GEMINI.md").read_text(encoding="utf-8"), "# mine\n")
            (root / "GEMINI.md").unlink()
            run(*args)
            self.assertEqual(run("integration", "remove", "gemini", "--root", str(root))[0], 0)
            self.assertFalse((root / "GEMINI.md").exists())  # held only lliki content

    def test_custom_pack_without_gemini_entry_warns_and_creates_nothing(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            export_built_in_templates(base / "t")
            pack = base / "t" / "template-pack.json"
            data = json.loads(pack.read_text(encoding="utf-8"))
            data["files"] = [i for i in data["files"] if i["target"] != "GEMINI.md"]
            pack.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(validate_template_pack(base / "t"), [])
            root = base / "repo"
            root.mkdir()
            with mock.patch.dict("os.environ", {"LLIKI_TEMPLATE_DIR": str(base / "t")}):
                code, out, _ = init(root, "--agent", "gemini")
            self.assertEqual(code, 0)
            self.assertFalse((root / "GEMINI.md").exists())
            self.assertIn("GEMINI.md entry", out)


class NativeIntegrationTests(unittest.TestCase):
    def test_install_native_reports_no_adapter_instead_of_error(self):
        for name in NATIVE:
            if name == "hermes":
                continue  # legacy adapter path is covered separately
            with self.subTest(name), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                args = ("integration", "install", name, "--root", str(root))
                code, out, _ = run(*args)
                self.assertEqual(code, 0)
                self.assertIn("native, no adapter", out)
                self.assertEqual(root_files(root), {"AGENTS.md"})
                first = stable(root)
                self.assertEqual(run(*args)[0], 0)  # repeated install
                self.assertEqual(stable(root), first)
                code, out, _ = run("integration", "remove", name, "--root", str(root))
                self.assertEqual(code, 0)
                self.assertIn("no adapter to remove", out)
                self.assertTrue((root / "AGENTS.md").exists())  # shared contract is not removed by a native reader

    def test_install_native_json_and_init_integrate(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            code, out, _ = run("integration", "install", "cursor", "pi", "--json", "--root", str(root))
            data = json.loads(out)
            self.assertEqual(code, 0)
            self.assertEqual([d["status"] for d in data], ["native", "native"])
            self.assertEqual(init(root, "--custom", "--integrate", "copilot,junie")[0], 0)
            self.assertEqual(root_files(root), {"AGENTS.md"})

    def test_remove_generic_leaves_user_agents_content(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "AGENTS.md").write_text("# house\n", encoding="utf-8")
            run("integration", "install", "codex", "--root", str(root))
            self.assertIsNotNone(locate_section((root / "AGENTS.md").read_text(encoding="utf-8"), "generic-agent-contract"))
            run("integration", "remove", "generic", "--root", str(root))
            self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), "# house\n")


class StatusMatrixTests(unittest.TestCase):
    def status(self, root: Path) -> dict:
        code, out, _ = run("integration", "status", "--root", str(root), "--json")
        self.assertEqual(code, 0)
        return json.loads(out)

    def test_status_distinguishes_detected_selected_managed_unmanaged(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "CLAUDE.md").write_text("# plain\n", encoding="utf-8")
            (root / "GEMINI.md").write_text("# plain\n", encoding="utf-8")
            (root / ".aiassistant/rules").mkdir(parents=True)
            agents = self.status(root)["agents"]
            for name in ("claude", "gemini"):  # present but unmanaged: detected, not selected
                self.assertEqual((agents[name]["state"], agents[name]["detected"], agents[name]["selected"]),
                                 ("unmanaged", True, False), name)
            self.assertEqual(agents["generic"]["state"], "absent")
            self.assertTrue(agents["generic"]["selected"])
            for name in ("codex", "cursor", "copilot", "opencode", "pi", "junie", "jetbrains"):
                self.assertEqual((agents[name]["kind"], agents[name]["state"], agents[name]["detected"]),
                                 ("native-agents-md", "native", False), name)
                self.assertEqual(agents[name]["files"], ["AGENTS.md"])
            chat = agents["jetbrains-ai-assistant"]
            self.assertEqual((chat["kind"], chat["detected"], chat["selected"]), ("unsupported-manual", True, False))
            init(root, "--agent", "gemini")
            run("update", "--root", str(root))
            agents = self.status(root)["agents"]
            self.assertEqual((agents["gemini"]["state"], agents["gemini"]["selected"]), ("managed", True))
            self.assertEqual((agents["claude"]["state"], agents["claude"]["selected"]), ("unmanaged", False))
            self.assertEqual(agents["generic"]["state"], "managed")
            self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8"), "# plain\n")
            self.assertEqual(sorted(p.name for p in (root / ".aiassistant/rules").iterdir()), [])  # untouched

    def test_legacy_string_keys_and_text_output_remain(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            status = self.status(root)
            self.assertEqual(status["claude"], "not installed")
            for name in ("generic", "hermes", "gemini", "codex", "cursor", "copilot", "opencode", "pi", "junie"):
                self.assertIsInstance(status[name], str, name)
            for name in ("codex", "cursor", "copilot", "opencode", "pi", "junie"):
                self.assertIn("no adapter", status[name])
            self.assertIn("separate from Junie", status["jetbrains-ai-assistant"])
            code, out, _ = run("integration", "status", "--root", str(root))
            self.assertEqual(code, 0)
            self.assertIn("cursor: native (reads AGENTS.md; no adapter)", out)
            self.assertNotIn('"agents"', out)

    def test_status_is_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root, "--agent", "gemini")
            before = snapshot(root)
            self.status(root)
            self.assertEqual(snapshot(root), before)

    def test_status_reports_malformed_gemini(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "GEMINI.md").write_text(f"{GEMINI_START}\nno end\n", encoding="utf-8")
            status = self.status(root)
            self.assertIn("malformed", status["gemini"])
            self.assertEqual(status["agents"]["gemini"]["state"], "malformed")
            self.assertFalse(status["agents"]["gemini"]["selected"])


class HelpAndPromptTests(unittest.TestCase):
    def test_init_help_explains_agents_md_is_always_created(self):
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit):
            build_parser().parse_args(["init", "--help"])
        text = " ".join(out.getvalue().split())
        self.assertIn("AGENTS.md is ALWAYS created", text)
        for name in ("gemini", "cursor", "copilot", "junie", "jetbrains", "pi", "codex"):
            self.assertIn(name, text)
        self.assertIn(".aiassistant/rules", text)

    def test_interactive_default_label_and_agent_prompt_explain_agents_md(self):
        out = io.StringIO()
        with redirect_stdout(out), tempfile.TemporaryDirectory() as temp:
            answers = iter(["1"])
            with mock.patch("builtins.input", lambda prompt="": next(answers)):
                _interactive_config(Path(temp), None, False)
            answers = iter(["", "n"])  # agent menu (Enter), README
            with mock.patch("builtins.input", lambda prompt="": next(answers)):
                _interactive_config(Path(temp), "custom", False)
        text = out.getvalue()
        self.assertIn("AGENTS.md (always created", text)
        self.assertIn("AGENTS.md is always created", text)
        self.assertIn("GEMINI.md", text)


class TemplatePackTests(unittest.TestCase):
    def test_built_in_pack_validates_and_lists_gemini_adapter(self):
        self.assertEqual(validate_template_pack(), [])
        self.assertIn("@./AGENTS.md", read_template("integrations/gemini/GEMINI.md"))


if __name__ == "__main__":
    unittest.main()