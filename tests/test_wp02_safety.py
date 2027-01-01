"""WP02 safety regressions: ambiguous markers, newline/outside-content preservation,
malformed hook settings, robust integration status and README lifecycle."""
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

from lliki.cli import main
from lliki.core.agents import established_agents
from lliki.core.patching import append_section, locate_section, replace_section
from lliki.core.readme import SECTION_ID, discover_established
from lliki.core.resources import read_template

CLAUDE_START = "<!-- lliki:managed:start id=lliki-contract -->"
CLAUDE_END = "<!-- lliki:managed:end id=lliki-contract -->"
README_START = f"<!-- lliki:managed:start id={SECTION_ID} -->"
README_END = f"<!-- lliki:managed:end id={SECTION_ID} -->"


def run(*argv: str) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def init(root: Path, *extra: str) -> Tuple[int, str, str]:
    return run("init", "--root", str(root), "--yes", *extra)


def snapshot(root: Path) -> Dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def crlf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\n", "\r\n")


CLAUDE_TEMPLATE = read_template("CLAUDE.md")


class PatchingTests(unittest.TestCase):
    def test_replace_section_refuses_duplicated_unbalanced_and_reversed(self):
        section = CLAUDE_TEMPLATE
        cases = {
            "duplicated": f"user A\n{section}\nmiddle user text\n{section}\nuser B\n",
            "unbalanced-start": f"user A\n{CLAUDE_START}\nuser text that must survive\n",
            "unbalanced-end": f"user A\nuser text that must survive\n{CLAUDE_END}\n",
            "reversed": f"{CLAUDE_END}\nuser text\n{CLAUDE_START}\n",
        }
        for name, existing in cases.items():
            with self.assertRaises(ValueError, msg=name) as ctx:
                replace_section(existing, CLAUDE_TEMPLATE, "lliki-contract")
            self.assertIn("nothing was changed", str(ctx.exception), name)

    def test_no_section_keeps_legacy_unchanged_result(self):
        self.assertEqual(replace_section("plain\n", CLAUDE_TEMPLATE, "lliki-contract"), ("plain\n", False))

    def test_quoted_and_fenced_markers_are_not_markers(self):
        fenced = f"Example:\n\n```\n{CLAUDE_START}\nx\n{CLAUDE_END}\n```\n"
        inline = f"Use `{CLAUDE_START}` and `{CLAUDE_END}` markers.\n"
        for text in (fenced, inline):
            self.assertIsNone(locate_section(text, "lliki-contract"))
            self.assertEqual(replace_section(text, CLAUDE_TEMPLATE, "lliki-contract"), (text, False))
            appended = append_section(text, CLAUDE_TEMPLATE, "lliki-contract")
            self.assertTrue(appended.startswith(text))
            self.assertIsNotNone(locate_section(appended, "lliki-contract"))

    def test_append_refuses_inside_unclosed_fence(self):
        with self.assertRaises(ValueError):
            append_section("text\n```\nunclosed code\n", CLAUDE_TEMPLATE, "lliki-contract")

    def test_append_preserves_every_existing_byte(self):
        for existing in ("", "no newline", "trailing spaces   \n", "blank lines\n\n\n", "  \t\n", "# T\r\n\r\nbody  \r\n"):
            result = append_section(existing, CLAUDE_TEMPLATE, "lliki-contract")
            self.assertTrue(result.startswith(existing), repr(existing))
            self.assertEqual(result.count(CLAUDE_START), 1)
        crlf_result = append_section("# T\r\n\r\nbody\r\n", CLAUDE_TEMPLATE, "lliki-contract")
        self.assertNotIn("\n", crlf_result.replace("\r\n", ""))  # section follows the file's CRLF

    def test_replace_normalizes_to_existing_newline_style(self):
        existing = crlf(f"user\n\n{CLAUDE_TEMPLATE}\ntail\n")
        updated, changed = replace_section(existing, CLAUDE_TEMPLATE, "lliki-contract")
        self.assertFalse(changed)  # CRLF section equals the template: no rewrite
        self.assertEqual(updated, existing)
        tampered = existing.replace("Repository Agent Contract", "Stale")
        updated, changed = replace_section(tampered, CLAUDE_TEMPLATE, "lliki-contract")
        self.assertTrue(changed)
        self.assertEqual(updated, existing)
        self.assertNotIn("\n", updated.replace("\r\n", ""))


class ContractFileSafetyTests(unittest.TestCase):
    def test_init_and_update_refuse_malformed_claude_without_writing_it(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bad = f"# Mine\n\n{CLAUDE_TEMPLATE}\nuser middle\n{CLAUDE_TEMPLATE}\n"
            (root / "CLAUDE.md").write_bytes(bad.encode("utf-8"))
            self.assertEqual(init(root, "--agent", "claude")[0], 2)
            self.assertEqual((root / "CLAUDE.md").read_bytes(), bad.encode("utf-8"))
            self.assertEqual(run("integration", "install", "claude", "--root", str(root))[0], 0)  # skill only
            self.assertEqual((root / "CLAUDE.md").read_bytes(), bad.encode("utf-8"))

    def test_malformed_agents_md_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            section = read_template("integrations/generic/AGENTS.md")
            bad = f"mine\n{section}\nmore mine\n{section}\n"
            (root / "AGENTS.md").write_bytes(bad.encode("utf-8"))
            self.assertEqual(init(root)[0], 2)
            self.assertEqual((root / "AGENTS.md").read_bytes(), bad.encode("utf-8"))
            self.assertEqual(run("integration", "install", "generic", "--root", str(root))[0], 2)
            self.assertEqual((root / "AGENTS.md").read_bytes(), bad.encode("utf-8"))
            self.assertEqual(run("integration", "remove", "generic", "--root", str(root))[0], 2)
            self.assertEqual((root / "AGENTS.md").read_bytes(), bad.encode("utf-8"))

    def test_crlf_claude_is_preserved_exactly_by_update(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            content = crlf(f"# Mine\n\nKeep.   \n\n{CLAUDE_TEMPLATE}\n")
            (root / "CLAUDE.md").write_bytes(content.encode("utf-8"))
            (root / ".claude/skills/lliki").mkdir(parents=True)  # established Claude via skill dir file
            (root / ".claude/skills/lliki/SKILL.md").write_text("x", encoding="utf-8")
            self.assertEqual(run("update", "--root", str(root))[0], 0)
            self.assertEqual((root / "CLAUDE.md").read_bytes(), content.encode("utf-8"))

    def test_unmanaged_trailing_whitespace_survives_adoption(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = b"# Mine\r\n\r\nKeep.   \r\n\r\n  \r\n"
            (root / "CLAUDE.md").write_bytes(original)
            self.assertEqual(init(root, "--agent", "claude")[0], 0)
            data = (root / "CLAUDE.md").read_bytes()
            self.assertTrue(data.startswith(original))
            self.assertEqual(data.decode("utf-8").count(CLAUDE_START), 1)
            self.assertNotIn("\n", data.decode("utf-8").replace("\r\n", ""))

    def test_fenced_example_does_not_make_agents_md_managed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            start = "<!-- lliki:managed:start id=generic-agent-contract -->"
            original = f"# Docs\n\n```\n{start}\n```\n"
            (root / "AGENTS.md").write_text(original, encoding="utf-8")
            status = json.loads(run("integration", "status", "--root", str(root), "--json")[1])
            self.assertIn("unmanaged", status["generic"])
            init(root)
            data = (root / "AGENTS.md").read_text(encoding="utf-8")
            self.assertTrue(data.startswith(original))
            self.assertIsNotNone(locate_section(data, "generic-agent-contract"))


class StatusRobustnessTests(unittest.TestCase):
    def test_status_survives_non_utf8_skill_and_reports_malformed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".claude/skills/lliki").mkdir(parents=True)
            (root / ".claude/skills/lliki/SKILL.md").write_bytes(b"\xff\xfe\x00bad")
            code, out, _ = run("integration", "status", "--root", str(root), "--json")
            self.assertEqual(code, 0)
            self.assertIn("unmanaged", json.loads(out)["claude"])
            (root / "AGENTS.md").write_text(f"{CLAUDE_START}\nonly start\n".replace("lliki-contract", "generic-agent-contract"), encoding="utf-8")
            status = json.loads(run("integration", "status", "--root", str(root), "--json")[1])
            self.assertIn("malformed", status["generic"])

    def test_malformed_contract_is_not_established(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "CLAUDE.md").write_text(f"{CLAUDE_START}\nno end\n", encoding="utf-8")
            self.assertEqual(established_agents(root), set())

    def test_hook_detection_requires_exact_lliki_command(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".claude").mkdir()
            settings = root / ".claude/settings.json"
            settings.write_text(json.dumps({"note": "lliki integration hook claude-stop"}), encoding="utf-8")
            self.assertEqual(established_agents(root), set())
            settings.write_text("{bad json lliki integration hook claude-stop", encoding="utf-8")
            self.assertEqual(established_agents(root), set())
            hook = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "lliki integration hook claude-stop"}]}]}}
            settings.write_bytes(b"\xef\xbb\xbf" + json.dumps(hook).encode("utf-8"))
            self.assertEqual(established_agents(root), {"claude"})


class HookSettingsTests(unittest.TestCase):
    BAD_SHAPES = {
        "top-level-list": "[]",
        "hooks-string": '{"hooks": "nope"}',
        "hooks-null": '{"hooks": null}',
        "event-dict": '{"hooks": {"Stop": {}}}',
        "event-null": '{"hooks": {"Stop": null}}',
        "group-not-object": '{"hooks": {"SessionStart": ["x"]}}',
        "group-hooks-string": '{"hooks": {"TaskCompleted": [{"hooks": "x"}]}}',
        "handler-not-object": '{"hooks": {"Stop": [{"hooks": ["x"]}]}}',
    }

    def test_malformed_shapes_are_refused_with_bytes_unchanged(self):
        for name, content in self.BAD_SHAPES.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                (root / ".claude").mkdir()
                path = root / ".claude/settings.json"
                path.write_bytes(content.encode("utf-8"))
                code, _, err = run("integration", "install", "claude", "--claude-hooks", "--root", str(root))
                self.assertEqual(code, 2)
                self.assertIn("Claude hooks", err)  # actionable message
                self.assertEqual(path.read_bytes(), content.encode("utf-8"))
                code, _, _ = run("integration", "remove", "claude", "--root", str(root))
                self.assertEqual(code, 2)
                self.assertEqual(path.read_bytes(), content.encode("utf-8"))

    def test_unrelated_settings_and_hooks_survive_merge_and_bom_is_kept(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".claude").mkdir()
            path = root / ".claude/settings.json"
            user = {"type": "command", "command": "echo é mine", "timeout": 3}
            original = {"permissions": {"allow": ["Bash(ls)"]}, "hooks": {"Stop": [{"matcher": "x", "hooks": [user]}], "Other": [1]}}
            path.write_bytes(b"\xef\xbb\xbf" + json.dumps(original, ensure_ascii=False, indent=4).replace("\n", "\r\n").encode("utf-8"))
            self.assertEqual(run("integration", "install", "claude", "--claude-hooks", "--root", str(root))[0], 0)
            raw = path.read_bytes()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
            self.assertNotIn(b"\\u00e9", raw)  # non-ASCII text not escaped away
            text = raw.decode("utf-8-sig")
            self.assertNotIn("\n", text.replace("\r\n", ""))
            data = json.loads(text)
            self.assertEqual(data["permissions"], original["permissions"])
            self.assertEqual(data["hooks"]["Other"], [1])
            self.assertEqual(data["hooks"]["Stop"][0], {"matcher": "x", "hooks": [user]})
            self.assertEqual(len(data["hooks"]["Stop"]), 2)
            self.assertEqual(run("integration", "install", "claude", "--claude-hooks", "--root", str(root))[0], 0)
            self.assertEqual(path.read_bytes(), raw)  # repeated install: byte-for-byte unchanged
            self.assertEqual(run("integration", "remove", "claude", "--root", str(root))[0], 0)
            after = json.loads(path.read_bytes().decode("utf-8-sig"))
            self.assertEqual(after, original)
            self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_already_configured_file_is_not_reformatted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            run("integration", "install", "claude", "--claude-hooks", "--root", str(root))
            path = root / ".claude/settings.json"
            odd = json.dumps(json.loads(path.read_text(encoding="utf-8")), separators=(",", ":"))
            path.write_text(odd, encoding="utf-8")
            self.assertEqual(run("integration", "install", "claude", "--claude-hooks", "--root", str(root))[0], 0)
            self.assertEqual(path.read_text(encoding="utf-8"), odd)

    def test_no_hooks_without_flag_even_when_settings_exist(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".claude").mkdir()
            path = root / ".claude/settings.json"
            path.write_text("[]", encoding="utf-8")  # would be refused if touched
            self.assertEqual(run("integration", "install", "claude", "--root", str(root))[0], 0)
            self.assertEqual(path.read_text(encoding="utf-8"), "[]")


class ReadmeLifecycleTests(unittest.TestCase):
    def test_first_section_preserves_original_text_exactly(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = b"# P\r\n\r\nBody.   \r\n\r\n\r\n"
            (root / "README.md").write_bytes(original)
            self.assertEqual(init(root, "--readme")[0], 0)
            data = (root / "README.md").read_bytes()
            self.assertTrue(data.startswith(original))
            self.assertNotIn("\n", data.decode("utf-8").replace("\r\n", ""))

    def test_update_maintains_section_at_explicit_nested_path_without_config(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "docs/guide").mkdir(parents=True)
            (root / "docs/guide/intro.md").write_text("# Intro\n\nUser text.\n", encoding="utf-8")
            (root / "README.md").write_text("# Root\n", encoding="utf-8")
            self.assertEqual(init(root, "--readme", "--readme-path", "docs/guide/intro.md")[0], 0)
            nested = root / "docs/guide/intro.md"
            self.assertIn("(../../wiki/wiki-index.md)", nested.read_text(encoding="utf-8"))
            self.assertEqual((root / "README.md").read_text(encoding="utf-8"), "# Root\n")
            nested.write_text(nested.read_text(encoding="utf-8").replace("local wiki", "TAMPERED"), encoding="utf-8")
            before_root = (root / "README.md").read_bytes()
            self.assertEqual(run("update", "--root", str(root))[0], 0)
            text = nested.read_text(encoding="utf-8")
            self.assertNotIn("TAMPERED", text)
            self.assertIn("User text.", text)
            self.assertEqual((root / "README.md").read_bytes(), before_root)
            # init --readme later (no path) follows the established section instead of adding a second one
            self.assertEqual(init(root, "--readme")[0], 0)
            self.assertNotIn(README_START, (root / "README.md").read_text(encoding="utf-8"))
            self.assertEqual(run("readme", "remove", "--root", str(root))[0], 0)
            self.assertEqual(nested.read_text(encoding="utf-8"), "# Intro\n\nUser text.\n")

    def test_two_established_sections_are_refused_and_update_only_warns(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "sub").mkdir()
            section = f"{README_START}\nx\n{README_END}\n"
            (root / "README.md").write_text("# a\n\n" + section, encoding="utf-8")
            (root / "sub/README.md").write_text("# b\n\n" + section, encoding="utf-8")
            self.assertEqual(len(discover_established(root)), 2)
            before = snapshot(root)
            code, _, err = run("readme", "update", "--root", str(root))
            self.assertEqual(code, 2)
            self.assertIn("Several README files", err)
            self.assertEqual(snapshot(root), before)
            code, out, _ = run("update", "--root", str(root), "--json")
            self.assertEqual(code, 0)  # optional README problem does not fail the update
            self.assertTrue(any("README section left untouched" in w for w in json.loads(out)["warnings"]))
            self.assertEqual((root / "README.md").read_text(encoding="utf-8"), "# a\n\n" + section)
            # an explicit path still works
            self.assertEqual(run("readme", "update", "--path", "sub/README.md", "--root", str(root))[0], 0)

    def test_fenced_example_is_not_an_established_section(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            doc = f"# Docs\n\n```\n{README_START}\n{README_END}\n```\n"
            (root / "README.md").write_text(doc, encoding="utf-8")
            self.assertEqual(discover_established(root), [])
            self.assertEqual(run("readme", "update", "--root", str(root))[0], 1)
            self.assertEqual((root / "README.md").read_text(encoding="utf-8"), doc)

    def test_discovery_skips_symlinks_and_dependency_dirs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            section = f"{README_START}\nx\n{README_END}\n"
            (root / "node_modules/pkg").mkdir(parents=True)
            (root / "node_modules/pkg/README.md").write_text(section, encoding="utf-8")
            self.assertEqual(discover_established(root), [])

    def test_update_reports_readme_oserror_as_warning(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init(root)
            with mock.patch("lliki.core.update.update_readme", side_effect=PermissionError("denied")):
                code, out, _ = run("update", "--root", str(root), "--json")
            self.assertEqual(code, 0)
            self.assertTrue(any("README section left untouched" in w for w in json.loads(out)["warnings"]))

    def test_malformed_established_readme_is_refused_by_update_and_untouched(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            doc = f"# P\n{README_START}\nno end\nuser text\n"
            (root / "README.md").write_text(doc, encoding="utf-8")
            self.assertEqual(run("readme", "update", "--root", str(root))[0], 2)
            code, out, _ = run("update", "--root", str(root), "--json")
            self.assertEqual(code, 0)
            self.assertTrue(any("README section left untouched" in w for w in json.loads(out)["warnings"]))
            self.assertEqual((root / "README.md").read_text(encoding="utf-8"), doc)


if __name__ == "__main__":
    unittest.main()
