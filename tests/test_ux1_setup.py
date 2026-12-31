"""LLIKI-093 package 1: numbered agent menu, unified agent setup, summary, wiki/raw."""
from __future__ import annotations

import hashlib
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Sequence, Tuple
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from lliki.core.agents import MENU_AGENTS, native_compatible_labels, parse_menu_selection
from lliki.core.resources import load_template_pack, validate_template_pack


class _TTYIn(io.StringIO):
    def isatty(self) -> bool:
        return True


class _TTYOut(io.StringIO):
    def isatty(self) -> bool:
        return True


def tty_init(root: Path, answers: Sequence[str], *extra: str) -> Tuple[int, str, str]:
    """Run ``lliki init`` as if on a terminal, answering prompts from ``answers``."""
    out, err = _TTYOut(), io.StringIO()
    stdin = _TTYIn("".join(answer + "\n" for answer in answers))
    env = {"LLIKI_NO_BANNER": "1"}
    with mock.patch.dict(os.environ, env), mock.patch("sys.stdin", stdin), redirect_stdout(out), redirect_stderr(err):
        code = main(["init", "--root", str(root), *extra])
    return code, out.getvalue(), err.getvalue()


def cli(*argv: str) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def tree_hash(root: Path) -> str:
    """Hash of every path (files AND directories) with file bytes."""
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if relative == ".git" or relative.startswith(".git/"):
            continue
        digest.update(relative.encode("utf-8") + (b"/" if path.is_dir() else b":"))
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


def git(root: Path, *args: str):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)


def git_available() -> bool:
    try:
        return subprocess.run(["git", "--version"], capture_output=True).returncode == 0
    except OSError:
        return False


class MenuParsingTests(unittest.TestCase):
    def test_numbers_single_multiple_whitespace_and_duplicates(self):
        self.assertEqual(parse_menu_selection("1"), ("claude",))
        self.assertEqual(parse_menu_selection("1,3"), ("claude", "hermes"))
        self.assertEqual(parse_menu_selection(" 3 , 1 ,, 1 "), ("claude", "hermes"))  # menu order, deduplicated
        self.assertEqual(parse_menu_selection("2 1"), ("claude", "gemini"))

    def test_enter_selects_nothing_beyond_agents_md(self):
        self.assertEqual(parse_menu_selection(""), ())
        self.assertEqual(parse_menu_selection("   "), ())

    def test_typed_names_still_work(self):
        self.assertEqual(parse_menu_selection("claude, Gemini"), ("claude", "gemini"))
        self.assertEqual(parse_menu_selection("1,hermes"), ("claude", "hermes"))

    def test_native_readers_need_no_files_and_generic_is_not_a_menu_entry(self):
        self.assertEqual(parse_menu_selection("codex,cursor,opencode"), ())
        self.assertEqual(parse_menu_selection("generic"), ())
        self.assertNotIn("generic", [entry.key for entry in MENU_AGENTS])

    def test_invalid_selections_raise_with_a_clear_message(self):
        for bad in ("0", "4", "7,x", "1,abc", "-1", "1.5"):
            with self.assertRaises(ValueError, msg=bad) as ctx:
                parse_menu_selection(bad)
            self.assertIn("Invalid selection", str(ctx.exception))
            self.assertIn("1-3", str(ctx.exception))

    def test_native_compatible_labels_exclude_menu_agents(self):
        labels = native_compatible_labels()
        for expected in ("Codex", "Cursor", "OpenCode", "Pi", "JetBrains Junie"):
            self.assertIn(expected, labels)
        self.assertIn("GitHub Copilot (partial)", labels)
        self.assertFalse([label for label in labels if "Hermes" in label])


class InteractiveCustomSetupTests(unittest.TestCase):
    def test_invalid_then_valid_selection_reasks_and_installs_everything_for_each_agent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            # custom, bad menu input, then "1, 3, 3" (claude + hermes), hooks n, readme n, proceed y
            code, out, err = tty_init(root, ["2", "7,x", "1, 3, 3", "n", "n", "y"])
            self.assertEqual(code, 0, err)
            self.assertIn("Invalid selection: 7, x", out)
            self.assertEqual(out.count("Select agents (e.g. 1,3)"), 2)  # asked again after the error
            for expected in ("AGENTS.md", "CLAUDE.md", ".claude/skills/lliki/SKILL.md", ".hermes.md", "wiki/wiki-index.md"):
                self.assertTrue((root / expected).is_file(), expected)
            self.assertFalse((root / "GEMINI.md").exists())
            self.assertFalse((root / ".claude" / "settings.json").exists())
            self.assertTrue((root / "wiki" / "raw").is_dir())

    def test_single_menu_replaces_the_two_old_prompts(self):
        with tempfile.TemporaryDirectory() as temp:
            code, out, _ = tty_init(Path(temp), ["2", "", "n", "y"])  # custom, Enter, readme n, proceed y
            self.assertEqual(code, 0)
            self.assertNotIn("Repository-local agent integrations", out)
            self.assertNotIn("Agent contract files", out)
            self.assertEqual(out.count("Select additional agents"), 1)
            self.assertNotIn("generic", out.split("Select additional agents")[1].split("Setup summary")[0])

    def test_enter_creates_agents_md_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            code, _, err = tty_init(root, ["2", "", "n", "y"])
            self.assertEqual(code, 0, err)
            self.assertTrue((root / "AGENTS.md").is_file())
            for absent in ("CLAUDE.md", "GEMINI.md", ".hermes.md", ".claude"):
                self.assertFalse((root / absent).exists(), absent)

    def test_gemini_creates_contract_that_imports_agents_md(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            code, _, err = tty_init(root, ["2", "2", "n", "y"])
            self.assertEqual(code, 0, err)
            self.assertIn("@./AGENTS.md", (root / "GEMINI.md").read_text(encoding="utf-8"))
            self.assertFalse((root / "CLAUDE.md").exists())

    def test_claude_hooks_question_only_when_claude_selected(self):
        with tempfile.TemporaryDirectory() as temp:
            code, out, _ = tty_init(Path(temp), ["2", "2", "n", "y"])
            self.assertNotIn("Claude hooks for mechanical", out)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            code, out, _ = tty_init(root, ["2", "1", "y", "n", "y"])  # claude, hooks y, readme n, proceed
            self.assertIn("Claude hooks for mechanical", out)
            self.assertTrue((root / ".claude" / "settings.json").is_file())

    def test_repair_preserves_existing_integrations_and_user_content(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(cli("init", "--root", temp, "--custom", "--integrate", "claude,gemini", "--yes")[0], 0)
            claude = root / "CLAUDE.md"
            claude.write_text("# My own rules\n\nKeep me.\n\n" + claude.read_text(encoding="utf-8"), encoding="utf-8")
            skill_before = (root / ".claude" / "skills" / "lliki" / "SKILL.md").read_bytes()
            # Re-run custom setup choosing only Hermes: nothing established is removed
            code, _, err = tty_init(root, ["2", "3", "n", "y"])
            self.assertEqual(code, 0, err)
            self.assertIn("Keep me.", claude.read_text(encoding="utf-8"))
            self.assertTrue((root / "GEMINI.md").is_file())
            self.assertEqual((root / ".claude" / "skills" / "lliki" / "SKILL.md").read_bytes(), skill_before)
            self.assertTrue((root / ".hermes.md").is_file())

    def test_repeated_initialization_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(tty_init(root, ["2", "1,2,3", "n", "n", "y"])[0], 0)
            first = tree_hash(root)
            self.assertEqual(tty_init(root, ["2", "1,2,3", "n", "n", "y"])[0], 0)
            self.assertEqual(tree_hash(root), first)

    def test_noninteractive_flags_are_unchanged(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            code, out, err = cli("init", "--root", temp, "--custom", "--integrate", "claude", "--integrate", "hermes", "--yes")
            self.assertEqual(code, 0, err)
            self.assertNotIn("Setup summary", out)  # scripts keep their old output
            for expected in ("CLAUDE.md", ".claude/skills/lliki/SKILL.md", ".hermes.md"):
                self.assertTrue((root / expected).is_file(), expected)
            self.assertEqual(cli("init", "--root", temp, "--integrate", "bogus", "--yes")[0], 2)


class SetupSummaryTests(unittest.TestCase):
    def test_summary_precedes_confirmation_and_lists_actual_files(self):
        with tempfile.TemporaryDirectory() as temp:
            code, out, _ = tty_init(Path(temp), ["2", "1,3", "n", "n", "y"])
            self.assertEqual(code, 0)
            summary = out[out.index("Setup summary"):out.index("Proceed with this setup?")]
            for line in ("Setup mode:     Custom", "AGENTS.md", "CLAUDE.md", ".claude/skills/lliki/SKILL.md", ".hermes.md",
                         "wiki/raw/", "README managed section:  no", "your content is preserved"):
                self.assertIn(line, summary)
            self.assertNotIn("GEMINI.md", summary)
            self.assertLess(out.index("Setup summary"), out.index("Proceed with this setup?"))
            self.assertLess(out.index("Proceed with this setup?"), out.index("Setup result"))

    def test_summary_is_shown_for_default_mode_too(self):
        with tempfile.TemporaryDirectory() as temp:
            code, out, _ = tty_init(Path(temp), ["1", "y"])
            self.assertEqual(code, 0)
            self.assertIn("Setup mode:     Default", out)
            self.assertIn("AGENTS.md", out.split("Setup summary")[1])
            self.assertNotIn("CLAUDE.md", out.split("Setup summary")[1].split("Proceed")[0])

    def test_summary_reports_readme_hooks_and_existing_actions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "AGENTS.md").write_text("# mine\n", encoding="utf-8")
            code, out, _ = tty_init(root, ["2", "1", "y", "n"], "--readme")  # claude, hooks y, proceed n (README prompt skipped by --readme)
            self.assertEqual(code, 1)
            summary = out.split("Setup summary")[1]
            self.assertIn("append managed section", summary)  # AGENTS.md exists without a lliki section
            self.assertIn("Claude hooks:            enabled", summary)
            self.assertIn("README managed section:  yes - README.md", summary)
            self.assertIn(".claude/settings.json", summary)

    def test_cancelling_leaves_the_repository_unchanged(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "AGENTS.md").write_text("# existing\n", encoding="utf-8")
            (root / "README.md").write_text("# project\n", encoding="utf-8")
            before = tree_hash(root)
            for answers, extra in ((["2", "1,2,3", "y", "n"], ("--readme",)), (["1", "n"], ())):
                code, out, _ = tty_init(root, answers, *extra)
                self.assertEqual(code, 1, out)
                self.assertIn("Cancelled", out)
                self.assertEqual(tree_hash(root), before)
            self.assertFalse((root / "wiki").exists())

    @unittest.skipUnless(git_available(), "git is not available")
    def test_cancelling_does_not_touch_git_exclude(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git(root, "init", "-q")
            exclude = root / ".git" / "info" / "exclude"
            before = exclude.read_bytes() if exclude.exists() else b""
            self.assertEqual(tty_init(root, ["1", "n"])[0], 1)
            self.assertEqual(exclude.read_bytes() if exclude.exists() else b"", before)

    def test_dry_run_shows_summary_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before = tree_hash(root)
            code, out, err = cli("init", "--root", temp, "--custom", "--integrate", "claude,gemini", "--readme", "--dry-run")
            self.assertEqual(code, 0, err)
            self.assertIn("Setup summary (dry run", out)
            self.assertIn("CLAUDE.md", out)
            self.assertIn("GEMINI.md", out)
            self.assertIn("README managed section:  yes", out)
            self.assertEqual(tree_hash(root), before)
            code, out, _ = cli("init", "--root", temp, "--default", "--dry-run")
            self.assertIn("Setup mode:     Default", out)
            self.assertEqual(tree_hash(root), before)

    def test_summary_files_match_what_setup_really_creates(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            code, out, _ = tty_init(root, ["2", "1,2,3", "y", "n", "y"])
            self.assertEqual(code, 0)
            summary = out[out.index("Setup summary"):out.index("Proceed with this setup?")]
            listed = sorted(line.split()[0] for line in summary.splitlines() if "create -" in line or "merge lliki hooks" in line)
            self.assertEqual(listed, sorted([".claude/settings.json", ".claude/skills/lliki/SKILL.md", ".hermes.md",
                                             "AGENTS.md", "CLAUDE.md", "GEMINI.md"]))
            for path in listed:
                self.assertTrue((root / path).is_file(), path)


@unittest.skipUnless(git_available(), "git is not available")
class RawDirectoryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"
        self.root.mkdir()
        git(self.root, "init", "-q")
        git(self.root, "config", "user.email", "t@example.invalid")
        git(self.root, "config", "user.name", "t")

    def exclude_text(self) -> str:
        path = self.root / ".git" / "info" / "exclude"
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def test_init_creates_raw_without_placeholder_and_excludes_it_locally(self):
        self.assertEqual(cli("init", "--root", str(self.root), "--yes")[0], 0)
        raw = self.root / "wiki" / "raw"
        self.assertTrue(raw.is_dir())
        self.assertEqual(list(raw.iterdir()), [])  # no .gitkeep
        self.assertIn("/wiki/raw", self.exclude_text().splitlines())
        self.assertFalse((self.root / ".gitignore").read_text(encoding="utf-8").count("raw"))  # DEC-014: never tracked
        (raw / "x.log").write_text("secret", encoding="utf-8")
        self.assertEqual(git(self.root, "status", "--porcelain", "--", "wiki/raw").stdout.strip(), "")

    def test_update_repairs_a_missing_raw_and_keeps_existing_files(self):
        cli("init", "--root", str(self.root), "--yes")
        raw = self.root / "wiki" / "raw"
        (raw / "sessions").mkdir()
        (raw / "sessions" / "kept.jsonl").write_text("data", encoding="utf-8")
        self.assertEqual(cli("update", "--root", str(self.root))[0], 0)
        self.assertEqual((raw / "sessions" / "kept.jsonl").read_text(encoding="utf-8"), "data")
        (raw / "sessions" / "kept.jsonl").unlink()
        (raw / "sessions").rmdir()
        raw.rmdir()
        code, out, _ = cli("doctor", "--root", str(self.root))
        self.assertIn("missing-private-directory", out)
        code, out, _ = cli("update", "--root", str(self.root))
        self.assertEqual(code, 0)
        self.assertIn("wiki/raw/", out)
        self.assertTrue(raw.is_dir())
        self.assertNotIn("missing-private-directory", cli("doctor", "--root", str(self.root))[1])

    def test_update_dry_run_reports_but_does_not_create_raw(self):
        cli("init", "--root", str(self.root), "--yes")
        (self.root / "wiki" / "raw").rmdir()
        code, out, _ = cli("update", "--root", str(self.root), "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("wiki/raw/", out)
        self.assertFalse((self.root / "wiki" / "raw").exists())

    def test_init_is_idempotent_for_raw_and_exclude(self):
        cli("init", "--root", str(self.root), "--yes")
        first = self.exclude_text()
        cli("init", "--root", str(self.root), "--yes")
        self.assertEqual(self.exclude_text(), first)
        self.assertEqual(self.exclude_text().splitlines().count("/wiki/raw"), 1)

    def test_raw_content_never_breaks_doctor_or_index_check(self):
        cli("init", "--root", str(self.root), "--yes")
        raw = self.root / "wiki" / "raw" / "sessions" / "claude"
        raw.mkdir(parents=True)
        (raw / "s.md").write_text("# imported\n\n[[nowhere]]\n", encoding="utf-8")
        data = json.loads(cli("doctor", "--root", str(self.root), "--json")[1])
        self.assertFalse([i for i in data["issues"] if "raw" in i.get("path", "")], data["issues"])
        self.assertEqual(cli("index", "--check", "--root", str(self.root))[0], 0)

    def test_raw_that_is_a_file_is_reported_not_overwritten(self):
        (self.root / "wiki").mkdir()
        (self.root / "wiki" / "raw").write_text("not a dir", encoding="utf-8")
        code, out, err = cli("init", "--root", str(self.root), "--yes")
        self.assertEqual(code, 0, err)
        self.assertIn("wiki/raw exists but is not a directory", out)
        self.assertEqual((self.root / "wiki" / "raw").read_text(encoding="utf-8"), "not a dir")
        data = json.loads(cli("doctor", "--root", str(self.root), "--json")[1])
        self.assertIn("invalid-location", {i["code"] for i in data["issues"]})

    def test_clean_clone_has_no_raw_and_doctor_and_index_check_pass(self):
        cli("init", "--root", str(self.root), "--yes")
        # Fill the needs-context documents so doctor --strict is clean, as in a maintained repository.
        for name in ("project-overview", "development-workflow", "repository-rules"):
            path = self.root / "wiki" / "docs" / f"{name}.md"
            text = path.read_text(encoding="utf-8").replace("NEEDS_CONTEXT: LLM_OR_HUMAN", "").replace("Needs validation", "Documented")
            path.write_text(text, encoding="utf-8")
        cli("index", "--all", "--root", str(self.root))
        (self.root / "wiki" / "raw" / "a.txt").write_text("private", encoding="utf-8")
        git(self.root, "add", "-A")
        self.assertEqual(git(self.root, "commit", "-qm", "wiki").returncode, 0)
        clone = Path(self._tmp.name) / "clone"
        self.assertEqual(git(Path(self._tmp.name), "clone", "-q", "--no-local", str(self.root), str(clone)).returncode, 0)
        self.assertFalse((clone / "wiki" / "raw").exists())
        self.assertEqual(cli("doctor", "--strict", "--root", str(clone))[0], 0, cli("doctor", "--strict", "--root", str(clone))[1])
        self.assertEqual(cli("index", "--check", "--root", str(clone))[0], 0)
        self.assertEqual(cli("update", "--root", str(clone))[0], 0)  # repairs: creates it locally
        self.assertTrue((clone / "wiki" / "raw").is_dir())

    def test_non_git_directory_still_gets_raw_without_errors(self):
        with tempfile.TemporaryDirectory() as temp:
            code, _, err = cli("init", "--root", temp, "--yes")
            self.assertEqual(code, 0, err)
            self.assertTrue((Path(temp) / "wiki" / "raw").is_dir())
            self.assertEqual(cli("doctor", "--root", temp)[0], 0)


class TemplatePackTests(unittest.TestCase):
    def test_pack_declares_raw_as_private_not_required_directory(self):
        pack = load_template_pack()
        self.assertIn("wiki/raw", pack.private_directories)
        self.assertNotIn("wiki/raw", pack.directories)  # doctor requires `directories`; raw is absent in clean clones
        self.assertEqual(validate_template_pack(), [])

    def test_custom_pack_without_the_key_still_gets_raw(self):
        from lliki.core.resources import export_built_in_templates

        with tempfile.TemporaryDirectory() as temp:
            custom = Path(temp) / "tpl"
            export_built_in_templates(custom)
            manifest = custom / "template-pack.json"
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data.pop("private_directories")
            manifest.write_text(json.dumps(data), encoding="utf-8")
            repo = Path(temp) / "repo"
            repo.mkdir()
            with mock.patch.dict(os.environ, {"LLIKI_TEMPLATE_DIR": str(custom)}):
                self.assertEqual(cli("init", "--root", str(repo), "--yes")[0], 0)
            self.assertTrue((repo / "wiki" / "raw").is_dir())


class UpdateRefreshesInstalledIntegrationsTests(unittest.TestCase):
    SKILL = Path(".claude") / "skills" / "lliki" / "SKILL.md"

    def test_update_never_creates_an_integration(self):
        with tempfile.TemporaryDirectory() as temp:
            cli("init", "--root", temp, "--yes")
            self.assertEqual(cli("update", "--root", temp)[0], 0)
            self.assertFalse((Path(temp) / ".claude").exists())

    def test_update_refreshes_only_the_managed_section_of_an_installed_skill(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cli("init", "--root", temp, "--custom", "--integrate", "claude", "--yes")
            skill = root / self.SKILL
            current = skill.read_text(encoding="utf-8")
            stale = current.replace("# Lliki Workflow", "# Outdated Workflow") + "\nMy own skill note.\n"
            skill.write_text(stale, encoding="utf-8")
            before = tree_hash(root)
            code, out, _ = cli("update", "--root", temp, "--dry-run")
            self.assertEqual(code, 0)
            self.assertIn(self.SKILL.as_posix(), out)
            self.assertEqual(tree_hash(root), before)  # dry run writes nothing
            self.assertEqual(cli("update", "--root", temp)[0], 0)
            text = skill.read_text(encoding="utf-8")
            self.assertIn("# Lliki Workflow", text)
            self.assertNotIn("Outdated Workflow", text)
            self.assertIn("My own skill note.", text)  # content outside the managed section survives
            again = tree_hash(root)
            cli("update", "--root", temp)
            self.assertEqual(tree_hash(root), again)  # idempotent


if __name__ == "__main__":
    unittest.main()
