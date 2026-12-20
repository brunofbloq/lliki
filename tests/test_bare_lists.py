"""LLIKI-095 item 1: a bare `notes` / `tasks` / `explore` prints the command help,
a blank line and the category list, and never writes anything."""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Tuple
from unittest import mock

from lliki.cli import main
from lliki.core.bootstrap import initialize_repository
from lliki.core.models import SetupConfig


def cli(*argv: str) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as exc:  # argparse --help / usage errors
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


def tree_hash(root: Path) -> str:
    """Digest of every path (hidden ones and ``.git`` included) and every file's bytes."""
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(path.read_bytes() if path.is_file() else b"<dir>")
    return digest.hexdigest()


class BareBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"
        self.root.mkdir()
        patcher = mock.patch.dict(os.environ, {"LLIKI_HOME": str(Path(self._tmp.name) / "home")})
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("LLIKI_TEMPLATE_DIR", None)
        initialize_repository(self.root, SetupConfig(), interactive=False, yes=True)
        self.r = ("--root", str(self.root))

    def seed(self):
        """One document of every category, indexed and not."""
        self.assertEqual(cli("note", "-n", "# Indexed note", "--index", *self.r)[0], 0)
        (self.root / "wiki/notes/by-hand.md").write_text("# Written by hand\n", encoding="utf-8")
        self.assertEqual(cli("explore", "-n", "# Open question", "--index", *self.r)[0], 0)
        (self.root / "wiki/exploratory/loose.md").write_text("# Loose idea\n", encoding="utf-8")
        self.assertEqual(cli("task", "-n", "# First task", *self.r)[0], 0)


class BareHelpAndListTests(BareBase):
    CASES = (
        # bare argv, list argv, usage prefix
        (("notes",), ("notes", "list"), "usage: lliki notes"),
        (("note",), ("notes", "list"), "usage: lliki notes"),
        (("tasks",), ("tasks", "list"), "usage: lliki tasks"),
        (("task",), ("tasks", "list"), "usage: lliki tasks"),
        (("explore",), ("explore", "list"), "usage: lliki explore"),
        (("exploratory",), ("explore", "list"), "usage: lliki explore"),
    )

    def test_bare_output_is_help_then_blank_line_then_the_list(self):
        self.seed()
        for bare, listing, usage in self.CASES:
            with self.subTest(bare=bare):
                code, out, err = cli(*bare, *self.r)
                self.assertEqual((code, err), (0, ""))
                help_text = cli(bare[0], "--help")[1]
                list_text = cli(*listing, *self.r)[1]
                self.assertTrue(help_text.startswith(usage), help_text[:60])
                self.assertEqual(out, help_text + "\n" + list_text)  # exactly: help, blank line, list

    def test_the_list_part_is_the_category_list_output(self):
        self.seed()
        out = cli("notes", *self.r)[1]
        self.assertRegex(out, r"(?m)^by-hand\.md\s+-\s+Written by hand$")
        self.assertTrue(out.rstrip().endswith("2 note(s) in wiki/notes/"))
        out = cli("tasks", *self.r)[1]
        self.assertRegex(out, r"(?m)^TASK-001  planned  normal  First task$")
        self.assertTrue(out.rstrip().endswith("1 task(s)"))
        out = cli("explore", *self.r)[1]
        self.assertRegex(out, r"(?m)^loose\.md\s+-\s+Loose idea$")  # a non-indexed document is listed
        self.assertTrue(out.rstrip().endswith("2 exploratory document(s) in wiki/exploratory/"))

    def test_empty_categories(self):
        # a fresh repository has no notes, tasks or exploratory documents
        for argv, empty, footer in (
            (("notes",), "No notes.", "0 note(s) in wiki/notes/"),
            (("tasks",), None, "0 task(s)"),
            (("explore",), "No exploratory documents.", "0 exploratory document(s) in wiki/exploratory/"),
        ):
            with self.subTest(argv=argv):
                code, out, err = cli(*argv, *self.r)
                self.assertEqual((code, err), (0, ""))
                self.assertTrue(out.startswith("usage: lliki " + argv[0]))
                if empty:
                    self.assertIn("\n\n" + empty + "\n" + footer + "\n", out)
                else:
                    self.assertTrue(out.endswith("\n\n" + footer + "\n"))

    def test_json_prints_only_the_list(self):
        self.seed()
        for bare, listing, _ in self.CASES:
            with self.subTest(bare=bare):
                code, out, err = cli(*bare, "--json", *self.r)
                self.assertEqual((code, err), (0, ""))
                self.assertTrue(out.startswith("{"), out[:40])  # no help text before the JSON
                self.assertNotIn("usage:", out)
                self.assertEqual(json.loads(out), json.loads(cli(*listing, "--json", *self.r)[1]))

    def test_bare_commands_never_write(self):
        self.seed()
        index = self.root / "wiki/tasks/tasks-index.md"
        index.write_text(index.read_text(encoding="utf-8").replace("TASK-001", "TASK-XXX"), encoding="utf-8")  # a stale index
        (self.root / "wiki/notes/another.md").write_text("# Not indexed\n", encoding="utf-8")
        before = tree_hash(self.root)
        for bare, _, _ in self.CASES:
            for extra in ((), ("--json",), ("--dry-run",), ("--tag", "x"), ("--private",)):
                code, _, err = cli(*bare, *extra, *self.r)
                self.assertEqual(code, 0, (bare, extra, err))
                self.assertEqual(tree_hash(self.root), before, (bare, extra))
        self.assertIn("TASK-XXX", index.read_text(encoding="utf-8"))  # the stale index stays stale

    @unittest.skipUnless(shutil.which("git"), "git is not available")
    def test_bare_commands_do_not_touch_the_task_counter(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.seed()
        before = tree_hash(self.root)  # includes .git/lliki/task-counter.json
        for bare, _, _ in self.CASES:
            self.assertEqual(cli(*bare, *self.r)[0], 0)
        self.assertEqual(tree_hash(self.root), before)

    def test_bare_tasks_no_longer_refreshes_and_index_still_does(self):
        self.seed()
        index = self.root / "wiki/tasks/tasks-index.md"
        (self.root / "wiki/tasks/TASK-009-by-hand.md").write_text(
            '---\nid: TASK-009\ntitle: "By hand"\nstatus: planned\npriority: normal\n---\n# By hand\n', encoding="utf-8")
        before = index.read_text(encoding="utf-8")
        code, out, _ = cli("tasks", *self.r)
        self.assertEqual(code, 0)
        self.assertIn("TASK-009", out)  # listed ...
        self.assertNotIn("created:", out)
        self.assertNotIn("refreshed:", out)
        self.assertEqual(index.read_text(encoding="utf-8"), before)  # ... but the index was not rewritten
        self.assertNotIn("TASK-009", before)
        self.assertEqual(cli("index", "tasks", *self.r)[0], 0)
        self.assertIn("TASK-009", index.read_text(encoding="utf-8"))

    def test_missing_wiki_folder_is_a_clear_error_and_prints_nothing(self):
        with tempfile.TemporaryDirectory() as temp:
            for argv, folder in (("notes", "wiki/notes"), ("tasks", "wiki/tasks"), ("explore", "wiki/exploratory")):
                code, out, err = cli(argv, "--root", temp)
                self.assertEqual((code, out), (2, ""), argv)
                self.assertIn(folder, err)
                self.assertIn("run lliki init/update first", err)

    def test_creation_flags_still_create_and_file_or_stdin_imply_n(self):
        self.assertEqual(cli("note", "-n", "# Via flag", *self.r)[0], 0)
        source = Path(self._tmp.name) / "input.md"
        source.write_text("# From a file\n\nbody\n", encoding="utf-8")
        for argv, folder in ((("note", "--file", str(source)), "notes"), (("explore", "--file", str(source)), "exploratory"),
                             (("task", "--file", str(source)), "tasks")):
            code, out, err = cli(*argv, *self.r)
            self.assertEqual(code, 0, (argv, err))
            self.assertIn("Created wiki/" + folder, out)
        self.assertEqual(len(list((self.root / "wiki/notes").glob("*from-a-file*.md"))), 1)
        stdin = io.TextIOWrapper(io.BytesIO(b"# From stdin\n"), encoding="utf-8")
        with mock.patch("sys.stdin", stdin):
            self.assertEqual(cli("note", "--stdin", *self.r)[0], 0)
        self.assertIn("From stdin", cli("notes", "list", *self.r)[1])

    def test_a_subcommand_file_option_is_not_mistaken_for_creation(self):
        (self.root / "wiki/notes/target.md").write_text("# Target\n", encoding="utf-8")
        source = Path(self._tmp.name) / "more.md"
        source.write_text("extra line\n", encoding="utf-8")
        before = sorted(p.name for p in (self.root / "wiki/notes").glob("*.md"))
        self.assertEqual(cli("notes", "append", "target", "--file", str(source), *self.r)[0], 0)
        self.assertEqual(sorted(p.name for p in (self.root / "wiki/notes").glob("*.md")), before)
        self.assertIn("extra line", (self.root / "wiki/notes/target.md").read_text(encoding="utf-8"))


class ExploreListTests(BareBase):
    def test_list_reads_the_folder_and_marks_private_documents(self):
        self.assertEqual(cli("explore", "-n", "# Shared idea", "--public", *self.r)[0], 0)
        self.assertEqual(cli("explore", "-n", "# Secret idea", "--private", *self.r)[0], 0)
        (self.root / "wiki/exploratory/by-hand.md").write_text('---\ncreated: "2026-12-01"\ntags: [hw]\n---\n# By hand\n', encoding="utf-8")
        code, out, _ = cli("explore", "list", *self.r)
        self.assertEqual(code, 0)
        self.assertTrue(any(line.endswith("Secret idea [private]") for line in out.splitlines()))
        self.assertTrue(any(line.endswith("Shared idea") for line in out.splitlines()))
        self.assertTrue(any("2026-12-01  By hand" in line for line in out.splitlines()))
        self.assertTrue(out.rstrip().endswith("3 exploratory document(s) in wiki/exploratory/"))
        self.assertEqual([d["title"] for d in json.loads(cli("explore", "list", "--private", "--json", *self.r)[1])["exploratory"]], ["Secret idea"])
        self.assertEqual([d["title"] for d in json.loads(cli("explore", "list", "--public", "--json", *self.r)[1])["exploratory"]],
                         ["By hand", "Shared idea"])
        self.assertEqual([d["title"] for d in json.loads(cli("explore", "list", "--tag", "HW", "--json", *self.r)[1])["exploratory"]], ["By hand"])
        self.assertEqual(cli("explore", "list", "--private", "--public", *self.r)[0], 2)

    def test_generated_indexes_backups_temp_files_and_folders_are_excluded(self):
        folder = self.root / "wiki/exploratory"
        (folder / "real.md").write_text("# Real\n", encoding="utf-8")
        (folder / "other-index.md").write_text("# generated\n", encoding="utf-8")
        (folder / "real.bak.20261220-120000-abc123.md").write_text("# Backup\n", encoding="utf-8")
        (folder / ".hidden.md").write_text("# Hidden\n", encoding="utf-8")
        (folder / ".real.md.lliki-1-2-0123456789abcdef.tmp").write_text("t", encoding="utf-8")
        (folder / "data.txt").write_text("not markdown", encoding="utf-8")
        (folder / "sub").mkdir()
        (folder / "sub/nested.md").write_text("# Nested\n", encoding="utf-8")
        data = json.loads(cli("explore", "list", "--json", *self.r)[1])
        self.assertEqual([d["filename"] for d in data["exploratory"]], ["real.md"])
        self.assertEqual(set(data), {"schema_version", "filter", "location", "count", "exploratory", "warnings"})
        self.assertEqual(set(data["exploratory"][0]), {"path", "name", "filename", "title", "created", "updated", "tags", "private"})
        self.assertEqual(data["exploratory"][0]["path"], "wiki/exploratory/real.md")

    def test_explore_list_is_read_only_and_accepts_the_alias(self):
        self.seed()
        before = tree_hash(self.root)
        for argv in (("explore", "list"), ("exploratory", "list"), ("explore", "list", "--json"), ("explore", "list", "--tag", "x")):
            self.assertEqual(cli(*argv, *self.r)[0], 0, argv)
        self.assertEqual(tree_hash(self.root), before)

    def test_explore_new_and_capture_still_work(self):
        self.assertEqual(cli("explore", "new", "Authentication alternatives", *self.r)[0], 0)
        self.assertEqual(cli("exploratory", "-n", "# Captured thing", *self.r)[0], 0)
        out = cli("explore", "list", *self.r)[1]
        self.assertIn("authentication-alternatives.md", out)
        self.assertIn("Captured thing", out)


if __name__ == "__main__":
    unittest.main()
