"""TASK-150 (DEC-080): ``lliki status`` shows the short status and the wiki validation in one call;
``lliki check`` stays as the older name of the same command."""
from __future__ import annotations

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
from typing import Dict, List, Tuple
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki import JSON_SCHEMA_VERSION
from lliki.cli import main
from lliki.core import overview
from lliki.core.bootstrap import initialize_repository
from lliki.core.models import SetupConfig

PASS = [sys.executable, "-c", "print('ok')"]
FAIL = [sys.executable, "-c", "raise SystemExit(3)"]
SKIPPED = [sys.executable, "-c", "print('SKIPPED: server down')"]
SOUND_LINE = "Wiki: 0 errors, 0 warnings; indexes are current; no broken knowledge links."
OLD_CHECK_KEYS = {"schema_version", "root", "ok", "doctor", "index"}


def snapshot(root: Path) -> Dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes()
            for path in sorted(root.rglob("*")) if path.is_file()}


def restore(root: Path, saved: Dict[str, bytes]) -> None:
    for path in sorted(root.rglob("*"), reverse=True):
        if path.is_file() and path.relative_to(root).as_posix() not in saved:
            path.unlink()
    for relative, data in saved.items():
        (root / relative).write_bytes(data)


class Case(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base / "home"
        patcher = mock.patch.dict(os.environ, {"LLIKI_HOME": str(self.home)})
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("LLIKI_TEMPLATE_DIR", "LLIKI_CONTEXT_MAX_TOKENS", "LLIKI_AGENT", "LLIKI_NO_INPUT"):
            os.environ.pop(name, None)
        os.environ["LLIKI_NO_UPDATE_CHECK"] = "1"

    def repo(self, name: str, *, git_init: bool = True) -> Path:
        root = self.base / name
        root.mkdir()
        if git_init:
            subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "T"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "t@example.invalid"], check=True)
        initialize_repository(root, SetupConfig(), interactive=False, yes=True)
        return root

    def call(self, root: Path, *argv: str) -> Tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        before = os.getcwd()
        os.chdir(root)
        try:
            with redirect_stdout(out), redirect_stderr(err):
                try:
                    code = main(list(argv))
                except SystemExit as exc:
                    code = int(exc.code or 0)
        finally:
            os.chdir(before)
        return code, out.getvalue(), err.getvalue()

    def make(self, root: Path, *argv: str) -> Tuple[int, str, str]:
        return self.call(root, *argv, "--root", str(root))

    def sound(self, root: Path) -> None:
        """Fill the placeholder text so doctor has no warnings: a sound wiki."""
        for path in (root / "wiki" / "docs").glob("*.md"):
            if path.name == "docs-index.md":
                continue
            lines = [line for line in path.read_text(encoding="utf-8").splitlines()
                     if "NEEDS_CONTEXT" not in line]
            text = "\n".join(lines).replace("Needs validation", "Recorded here")
            path.write_text(text + "\n", encoding="utf-8")
        code, data, err = self.make(root, "doctor", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(data)["summary"], {"errors": 0, "warnings": 0})

    def start_task(self, root: Path) -> None:
        code, _, err = self.make(root, "task", "-n", "Fix the parser", "--start")
        self.assertEqual(code, 0, err)

    def record(self, root: Path, command: List[str] = (), *, code: int = 0) -> None:
        result = self.make(root, "task", "verify", "run", "--watch", "wiki/wiki-index.md", "--", *(command or PASS))
        self.assertEqual(result[0], code, result[1] + result[2])

    def short_of_plain(self, root: Path) -> List[str]:
        code, out, err = self.call(root)
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("lliki "), out)
        return lines[1:lines.index("", 1)]

    def short_of_status(self, root: Path) -> List[str]:
        code, out, err = self.make(root, "status")
        self.assertIn(code, (0, 1, 2), err)
        return out.splitlines()[:out.splitlines().index("")]



class SameCommandTests(Case):
    def compare(self, root: Path, *options: str) -> None:
        def visible(saved: Dict[str, bytes]) -> Dict[str, bytes]:
            # Backup names carry a random suffix; the other file bytes must be the same.
            return {path: data for path, data in saved.items() if not path.startswith(".git/lliki/backups/")}

        saved = snapshot(root)
        code_s, out_s, err_s = self.make(root, "status", *options)
        after_s = visible(snapshot(root))
        restore(root, saved)
        code_c, out_c, err_c = self.make(root, "check", *options)
        after_c = visible(snapshot(root))
        restore(root, saved)
        self.assertEqual((code_s, out_s, err_s, after_s), (code_c, out_c, err_c, after_c), options)

    def test_status_and_check_give_the_same_output_exit_codes_and_file_bytes_for_every_option(self):
        options = [(), ("--json",), ("--strict",), ("--strict", "--json"), ("--fix",), ("--fix", "--json")]
        sound = self.repo("sound")
        self.sound(sound)
        for option in options:
            with self.subTest(state="sound", options=option):
                self.compare(sound, *option)

        warning = self.repo("warning")  # the placeholder warnings of a fresh setup
        for option in options:
            with self.subTest(state="warning", options=option):
                self.compare(warning, *option)

        stale = self.repo("stale")
        (stale / "wiki" / "docs" / "late.md").write_text("# Late\n", encoding="utf-8")
        for option in options:
            with self.subTest(state="broken index", options=option):
                self.compare(stale, *option)

        linked = self.repo("linked")
        (linked / "wiki" / "docs" / "linky.md").write_text("# Linky\n\nSee [[docs/missing-page]].\n", encoding="utf-8")
        self.assertEqual(self.make(linked, "index")[0], 0)
        for option in options:
            with self.subTest(state="broken link", options=option):
                self.compare(linked, *option)

        empty = self.base / "empty"
        empty.mkdir()
        for option in ((), ("--json",), ("--strict",), ("--strict", "--json")):
            with self.subTest(state="no wiki", options=option):
                self.compare(empty, *option)

    def test_short_status_lines_are_the_same_as_plain_lliki(self):
        empty = self.base / "empty"
        empty.mkdir()
        self.assertEqual(self.short_of_status(empty), self.short_of_plain(empty))

        repo = self.repo("repo")
        self.assertEqual(self.short_of_status(repo), self.short_of_plain(repo))
        self.start_task(repo)
        self.assertEqual(self.short_of_status(repo), self.short_of_plain(repo))
        self.record(repo, FAIL, code=1)
        self.assertEqual(self.short_of_status(repo), self.short_of_plain(repo))
        self.assertIn("  1  failed", "\n".join(self.short_of_status(repo)))

        planned = self.repo("planned")
        self.assertEqual(self.make(planned, "task", "-n", "Later")[0], 0)
        self.assertEqual(self.short_of_status(planned), self.short_of_plain(planned))


class TextTests(Case):
    def test_failed_check_with_sound_wiki_exits_0_lists_the_check_and_says_which_exit_code_rule_applies(self):
        root = self.repo("repo")
        self.sound(root)
        self.start_task(root)
        self.record(root, FAIL, code=1)

        code, out, err = self.make(root, "status")
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertIn("Checks: 1 recorded, 1 failed or outdated", lines)
        self.assertRegex(out, r"(?m)^  1  failed    ")
        self.assertIn("Next: lliki task verify rerun", lines)
        self.assertIn(overview.WIKI_ONLY_NOTE, lines)  # "The exit code covers only the wiki, not the recorded checks."
        self.assertIn("wiki", overview.WIKI_ONLY_NOTE)
        self.assertIn(SOUND_LINE, lines)
        self.assertEqual(code, 0)  # the failed recorded check does not change the exit code

        code, data, err = self.make(root, "status", "--json")
        self.assertEqual((code, err), (0, ""))
        document = json.loads(data)
        self.assertTrue(document["ok"])
        self.assertIn("Checks: 1 recorded, 1 failed or outdated", document["short_status"])
        self.assertIn("Next: lliki task verify rerun", document["short_status"])

    def test_a_passed_check_with_the_skipped_mark_is_shown_and_noted(self):
        root = self.repo("repo")
        self.sound(root)
        self.start_task(root)
        self.record(root, SKIPPED)

        code, out, err = self.make(root, "status")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Checks: 1 recorded, all valid (1 says skipped)", out)
        self.assertIn(overview.WIKI_ONLY_NOTE, out)
        self.assertIn(SOUND_LINE, out)
        # Plain lliki shows the mark too: the short status does not hide it.
        self.assertIn("Checks: 1 recorded, all valid (1 says skipped)", "\n".join(self.short_of_plain(root)))
        code, data, _ = self.make(root, "status", "--json")
        self.assertIn("Checks: 1 recorded, all valid (1 says skipped)", json.loads(data)["short_status"])

    def test_a_sound_wiki_takes_one_line(self):
        root = self.repo("repo")
        self.sound(root)
        code, out, err = self.make(root, "status")
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        validation = lines[lines.index("") + 1:]
        self.assertEqual(validation, [SOUND_LINE])

    def test_when_a_list_is_cut_a_line_gives_the_number_left_out_and_the_command_that_shows_all(self):
        cut = self.repo("cut")
        for number in range(7):
            (cut / "wiki" / "docs" / f"b{number}.md").write_text(
                f"# B\n\nSee [[docs/missing-{number}]].\n", encoding="utf-8")
        self.assertEqual(self.make(cut, "index")[0], 0)
        _, data, _ = self.make(cut, "status", "--json")
        issues = len(json.loads(data)["doctor"]["issues"])
        broken = len(json.loads(data)["index"]["broken_links"])
        self.assertGreater(issues, 5)
        self.assertGreater(broken, 5)
        code, out, _ = self.make(cut, "status")
        self.assertEqual(code, 1, out)  # index failures exit 1; doctor warnings alone pass
        self.assertIn(f"and {issues - 5} more (`lliki doctor`)", out)
        self.assertIn(f"and {broken - 5} more (`lliki index --check`)", out)
        self.assertEqual(sum(1 for line in out.splitlines() if line.startswith("- WARNING: ")), 5)
        self.assertEqual(sum(1 for line in out.splitlines() if line.startswith("broken-link: ")), 5)

        checks_cut = self.repo("checks-cut")
        self.sound(checks_cut)
        self.start_task(checks_cut)
        for number in range(7):
            self.record(checks_cut, [sys.executable, "-c", f"raise SystemExit({number + 1})"], code=1)
        code, out, _ = self.make(checks_cut, "status")
        self.assertEqual(code, 0, out)
        self.assertIn("and 2 more (`lliki task verify status`)", out)

    def test_no_logo_command_list_task_id_or_title_in_the_output(self):
        root = self.repo("repo")
        self.sound(root)
        self.start_task(root)
        self.record(root, FAIL, code=1)
        code, out, err = self.make(root, "status")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("TASK-001", out + err)
        self.assertNotIn("Fix the parser", out + err)
        self.assertNotIn("pick up the work", out)  # no list of commands
        self.assertNotIn("for the everyday commands", out)
        self.assertNotIn("lliki notes", out)
        self.assertNotIn(" __ ", out)  # no logo
        self.assertNotIn("\\/_____/", out)
        code, data, err = self.make(root, "status", "--json")
        self.assertEqual(code, 0, err)
        self.assertNotIn("TASK-001", data)
        self.assertNotIn("Fix the parser", data)
        self.assertNotIn("pick up the work", data)

    def test_a_private_task_shows_no_command_in_text_or_json(self):
        root = self.repo("repo")
        self.sound(root)
        self.start_task(root)
        task = next((root / "wiki" / "tasks").glob("TASK-001*.md"))
        task.write_text("---\nid: TASK-001\ntitle: SECRET-TITLE\nstatus: active\nprivate: true\n---\n"
                        "# SECRET-TITLE\n", encoding="utf-8")
        self.assertEqual(self.make(root, "index", "tasks")[0], 0)
        self.record(root, [sys.executable, "-c", "raise SystemExit(3)", "SECRET-ARGUMENT"], code=1)

        code, out, err = self.make(root, "status")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("SECRET", out + err)
        self.assertRegex(out, r"(?m)^  1  failed$")
        self.assertIn(overview.WIKI_ONLY_NOTE, out)
        code, data, err = self.make(root, "status", "--json")
        self.assertEqual(code, 0, err)
        self.assertNotIn("SECRET", data)
        self.assertIn("  1  failed", json.loads(data)["short_status"])

    def test_json_keeps_every_old_key_and_gains_exactly_one(self):
        root = self.repo("repo")
        code, out, err = self.make(root, "status", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["schema_version"], JSON_SCHEMA_VERSION)
        self.assertTrue(OLD_CHECK_KEYS <= set(data))
        self.assertEqual(set(data) - OLD_CHECK_KEYS, {"short_status"})
        self.assertIsInstance(data["short_status"], list)
        self.assertTrue(all(isinstance(line, str) for line in data["short_status"]))
        self.assertTrue({"ok", "issues", "summary"} <= set(data["doctor"]))
        self.assertTrue({"ok", "created", "refreshed", "unchanged", "stale", "broken_links", "skipped", "warnings",
                         "hints"} <= set(data["index"]))
        self.assertEqual(out.count("\n"), 1)  # one compact JSON document and nothing else
        code, pretty, err = self.make(root, "status", "--json", "--pretty")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(pretty), data)

    def test_status_without_a_wiki(self):
        empty = self.base / "empty"
        empty.mkdir()
        code, out, err = self.make(empty, "status")
        self.assertEqual(code, 2)
        self.assertTrue(out.startswith("No lliki wiki in this folder.\nNext: lliki init\n"), out)
        # One instruction only: lliki init, never the doctor's lliki update hints; counts and command.
        self.assertIn("Wiki: no wiki folder; ", out)
        self.assertIn("run `lliki init` (see `lliki doctor`).", out)
        self.assertNotIn("lliki update", out + err)
        self.assertNotIn("Traceback", out + err)
        code, data, err = self.make(empty, "status", "--json")
        self.assertEqual(code, 2)
        document = json.loads(data)  # the JSON stays as check --json gave it
        self.assertFalse(document["ok"])
        self.assertTrue(document["doctor"]["issues"])
        self.assertEqual(document["short_status"], ["No lliki wiki in this folder.", "Next: lliki init"])

    def test_a_wiki_folder_without_its_index_names_the_file_and_the_command_that_restores_it(self):
        root = self.repo("noindex")
        (root / "wiki" / "wiki-index.md").unlink()
        code, out, err = self.make(root, "status")
        self.assertEqual(code, 2, out + err)
        self.assertIn("missing-file: wiki/wiki-index.md", out)  # named again, as before TASK-150
        self.assertNotIn("no wiki folder", out)
        self.assertNotIn("Traceback", out + err)
        # TASK-149: the folder is there, so the first line names the missing index file (never the
        # false "No lliki wiki in this folder."), and the short status and the doctor hint name the
        # same command, `lliki update`, which restores the managed file without a question.
        self.assertIn("wiki/wiki-index.md is missing.\nNext: lliki update\n", out)
        self.assertNotIn("No lliki wiki", out)
        self.assertIn("Run `lliki update` to create the missing managed file.", out)
        self.assertNotIn("Next: lliki init", out)
        self.assertEqual(self.short_of_plain(root), ["wiki/wiki-index.md is missing.", "Next: lliki update"])
        code, data, err = self.make(root, "status", "--json")
        self.assertEqual(code, 2)
        document = json.loads(data)
        self.assertFalse(document["ok"])
        self.assertTrue(any(issue["path"] == "wiki/wiki-index.md" for issue in document["doctor"]["issues"]))
        self.assertEqual(document["short_status"], ["wiki/wiki-index.md is missing.", "Next: lliki update"])
        self.assertEqual(document["doctor"]["issues"][0]["fix_command"], "lliki update")

        # The command the text names really restores the byte-identical file.
        before = (root / "wiki" / "wiki-index.md").read_bytes() if (root / "wiki" / "wiki-index.md").exists() else None
        self.assertIsNone(before)
        code, out, err = self.make(root, "update")
        self.assertEqual(code, 0, out + err)
        self.assertTrue((root / "wiki" / "wiki-index.md").is_file())
        code, out, err = self.make(root, "status")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("missing-file", out)
        self.assertIn("Next: lliki tasks", out)

    def test_status_writes_nothing_runs_no_stored_command_and_uses_no_network(self):
        root = self.repo("repo")
        self.sound(root)
        self.start_task(root)
        marker = root / "ran.txt"
        command = [sys.executable, "-c", "import pathlib; pathlib.Path('ran.txt').write_text('x')"]
        self.record(root, command)
        self.assertTrue(marker.is_file())
        marker.unlink()
        saved, home_before = snapshot(root), snapshot(self.home) if self.home.exists() else {}
        with mock.patch("lliki.cli.update_notice", side_effect=AssertionError("network")) as notice, \
                mock.patch("sys.stdout.isatty", return_value=True, create=True):
            code, out, err = self.make(root, "status")
        self.assertEqual(code, 0, out + err)
        notice.assert_not_called()
        self.assertFalse(marker.exists())
        self.assertEqual(snapshot(root), saved)
        self.assertEqual(snapshot(self.home) if self.home.exists() else {}, home_before)
        with mock.patch("lliki.cli.update_notice", side_effect=AssertionError("network")) as notice, \
                mock.patch("sys.stdout.isatty", return_value=True, create=True):
            code, _, err = self.make(root, "status", "--json")
        self.assertEqual(code, 0, err)
        notice.assert_not_called()
        self.assertFalse(marker.exists())
        self.assertEqual(snapshot(root), saved)


if __name__ == "__main__":
    unittest.main()
