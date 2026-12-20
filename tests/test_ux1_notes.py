"""LLIKI-093 package 2: `notes list` (BF05)."""
from __future__ import annotations

import io
import json
import os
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


def tree(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): (p.read_bytes() if p.is_file() else None) for p in sorted(root.rglob("*"))}


class NotesBase(unittest.TestCase):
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
        self.notes = self.root / "wiki" / "notes"

    def write(self, name: str, text: str, *, binary: bool = False) -> Path:
        path = self.notes / name
        if binary:
            path.write_bytes(text.encode("latin-1"))
        else:
            path.write_text(text, encoding="utf-8")
        return path

    def listing(self, *extra: str) -> dict:
        code, out, err = cli("notes", "list", "--json", "--root", str(self.root), *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out)


class NotesListTests(NotesBase):
    def test_empty_folder_is_not_an_error(self):
        code, out, _ = cli("notes", "list", "--root", str(self.root))
        self.assertEqual(code, 0)
        self.assertIn("No notes.", out)
        self.assertIn("0 note(s) in wiki/notes/", out)
        data = self.listing()
        self.assertEqual((data["schema_version"], data["count"], data["notes"]), (1, 0, []))

    def test_missing_notes_folder_is_a_clear_error(self):
        with tempfile.TemporaryDirectory() as temp:
            code, _, err = cli("notes", "list", "--root", temp)
            self.assertEqual(code, 2)
            self.assertIn("wiki/notes", err)

    def test_lists_indexed_and_non_indexed_notes_without_the_index_file(self):
        created = cli("note", "-n", "# Indexed one", "--index", "--root", str(self.root))
        self.assertEqual(created[0], 0, created[2])
        self.write("by-hand.md", "# Written by hand\n\nnever indexed\n")
        self.assertIn("by-hand", [n["name"] for n in self.listing()["notes"]])
        self.assertNotIn("by-hand", (self.notes / "notes-index.md").read_text(encoding="utf-8"))
        (self.notes / "notes-index.md").unlink()  # the list must not depend on the generated index
        names = [n["name"] for n in self.listing()["notes"]]
        self.assertIn("by-hand", names)
        self.assertEqual(len([n for n in names if "indexed-one" in n]), 1)

    def test_private_notes_are_listed_and_marked(self):
        self.assertEqual(cli("note", "-n", "# Quietly private", "--private", "--root", str(self.root))[0], 0)
        self.assertEqual(cli("note", "-n", "# Openly public", "--public", "--root", str(self.root))[0], 0)
        code, out, _ = cli("notes", "list", "--root", str(self.root))
        lines = [line for line in out.splitlines() if "Quietly private" in line or "Openly public" in line]
        self.assertEqual(len(lines), 2)
        self.assertTrue(next(line for line in lines if "Quietly" in line).endswith("[private]"))
        self.assertFalse(next(line for line in lines if "Openly" in line).endswith("[private]"))
        by_title = {n["title"]: n for n in self.listing()["notes"]}
        self.assertTrue(by_title["Quietly private"]["private"])
        self.assertFalse(by_title["Openly public"]["private"])
        self.assertEqual([n["title"] for n in self.listing("--private")["notes"]], ["Quietly private"])
        self.assertEqual([n["title"] for n in self.listing("--public")["notes"]], ["Openly public"])
        self.assertEqual(cli("notes", "list", "--private", "--public", "--root", str(self.root))[0], 2)

    def test_generated_indexes_temp_files_backups_and_non_notes_are_excluded(self):
        self.write("real.md", "# Real note\n")
        self.write("other-index.md", "# generated\n")
        self.write("real.bak.20261220-120000-abc123.md", "# Backup copy\n")
        self.write("old.BAK.md", "# Upper backup\n")
        self.write("real.md.BAK", "# Backup suffix\n")
        self.write(".hidden.md", "# Hidden\n")
        self.write(".real.md.lliki-1-2-0123456789abcdef.tmp", "temp")
        self.write("data.txt", "not markdown")
        (self.notes / "sub").mkdir()
        self.write("sub/nested.md", "# Nested\n")
        names = [n["filename"] for n in self.listing()["notes"]]
        self.assertEqual(names, ["real.md"])

    def test_symlinked_notes_are_skipped(self):
        target = Path(self._tmp.name) / "outside.md"
        target.write_text("# Outside\n", encoding="utf-8")
        try:
            os.symlink(target, self.notes / "linked.md")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are not available")
        self.assertEqual(self.listing()["notes"], [])

    def test_title_comes_from_the_first_h1_then_front_matter_then_the_file_name(self):
        self.write("a-h1.md", '---\ntitle: "Front title"\n---\n\n```\n# not a heading\n```\n\n# Real heading\n')
        self.write("b-front.md", '---\ntitle: "Front title"\n---\n\nno heading here\n')
        self.write("c-plain.md", "just text\n")
        self.write("d-bom.md", "\ufeff# Bom heading\n")
        titles = {n["filename"]: n["title"] for n in self.listing()["notes"]}
        self.assertEqual(titles["a-h1.md"], "Real heading")
        self.assertEqual(titles["b-front.md"], "Front title")
        self.assertEqual(titles["c-plain.md"], "c-plain")
        self.assertEqual(titles["d-bom.md"], "Bom heading")

    def test_created_uses_metadata_then_file_name_then_none(self):
        self.write("meta.md", '---\ncreated: "2026-12-18"\nupdated: "2026-12-19T10:00:00"\ntags: [hw, ux]\n---\n# Meta\n')
        self.write("2026-11-02-named.md", "# Named by date\n")
        self.write("undated.md", "# Undated\n")
        data = {n["filename"]: n for n in self.listing()["notes"]}
        self.assertEqual((data["meta.md"]["created"], data["meta.md"]["updated"]), ("2026-12-18", "2026-12-19"))
        self.assertEqual(data["meta.md"]["tags"], ["hw", "ux"])
        self.assertEqual(data["2026-11-02-named.md"]["created"], "2026-11-02")
        self.assertIsNone(data["undated.md"]["created"])
        self.assertEqual(data["undated.md"]["tags"], [])
        code, out, _ = cli("notes", "list", "--root", str(self.root))
        self.assertRegex(out, r"undated\.md\s+-\s+Undated")

    def test_order_is_deterministic_by_creation_date_then_file_name(self):
        for name, created in (("zeta.md", "2026-12-20"), ("alpha.md", "2026-12-20"), ("mid.md", "2026-12-18"), ("none.md", "")):
            front = f'---\ncreated: "{created}"\n---\n' if created else ""
            self.write(name, front + f"# {name}\n")
        names = [n["filename"] for n in self.listing()["notes"]]
        self.assertEqual(names, ["none.md", "mid.md", "alpha.md", "zeta.md"])
        self.assertEqual(names, [n["filename"] for n in self.listing()["notes"]])

    def test_tag_filter_is_case_insensitive_and_requires_every_tag(self):
        self.write("one.md", '---\ntags: [HW, ux]\n---\n# One\n')
        self.write("two.md", '---\ntags: [hw]\n---\n# Two\n')
        self.write("three.md", "# Three\n")
        self.assertEqual([n["filename"] for n in self.listing("--tag", "hw")["notes"]], ["one.md", "two.md"])
        self.assertEqual([n["filename"] for n in self.listing("--tag", "hw", "--tag", "UX")["notes"]], ["one.md"])
        self.assertEqual(self.listing("--tag", "missing")["count"], 0)
        self.assertEqual(self.listing("--tag", "hw")["filter"], {"tags": ["hw"], "visibility": "all"})

    def test_non_utf8_notes_do_not_crash_the_listing(self):
        self.write("latin.md", "# Caf\xe9\n", binary=True)
        self.assertEqual(self.listing()["count"], 1)

    def test_listing_writes_nothing(self):
        cli("note", "-n", "# One", "--root", str(self.root))
        self.write("loose.md", "# Loose\n")
        before = tree(self.root)
        for argv in (("notes", "list"), ("notes", "list", "--json"), ("notes",), ("note",), ("note", "list", "--tag", "x")):
            self.assertEqual(cli(*argv, "--root", str(self.root))[0], 0, argv)
        self.assertEqual(tree(self.root), before)  # no index refreshed, no file created

    def test_json_is_valid_and_matches_the_text_output(self):
        self.write("a.md", '---\ncreated: "2026-12-18"\n---\n# Alpha\n')
        data = self.listing()
        self.assertEqual(set(data), {"schema_version", "filter", "location", "count", "notes", "warnings"})
        self.assertEqual(data["location"], "wiki/notes/")
        self.assertEqual(data["count"], len(data["notes"]))
        self.assertEqual(set(data["notes"][0]), {"path", "name", "filename", "title", "created", "updated", "tags", "private"})
        self.assertEqual(data["notes"][0]["path"], "wiki/notes/a.md")
        text = cli("notes", "list", "--root", str(self.root))[1]
        self.assertIn("a.md  2026-12-18  Alpha", text)
        self.assertTrue(text.rstrip().endswith("1 note(s) in wiki/notes/"))

    def test_note_and_notes_aliases_and_bare_commands_behave_the_same(self):
        self.write("a.md", "# Alpha\n")
        self.write("b.md", "# Beta\n")
        listing = cli("notes", "list", "--root", str(self.root))[1]
        self.assertEqual(cli("note", "list", "--root", str(self.root))[1], listing)
        for bare in (("notes",), ("note",)):
            code, out, _ = cli(*bare, "--root", str(self.root))
            self.assertEqual(code, 0)
            self.assertTrue(out.startswith("usage: lliki notes"))  # the command help first (details: test_bare_lists)
            self.assertTrue(out.endswith("\n\n" + listing))  # then a blank line and the `notes list` output
        self.assertEqual(json.loads(cli("notes", "--json", "--root", str(self.root))[1])["count"], 2)
        self.assertEqual(json.loads(cli("note", "list", "--json", "--root", str(self.root))[1])["count"], 2)

    def test_capture_still_works_and_new_notes_appear(self):
        code, _, err = cli("note", "-n", "# Captured thing", "--root", str(self.root))
        self.assertEqual(code, 0, err)
        self.assertIn("Captured thing", cli("notes", "--root", str(self.root))[1])

    def test_show_and_append_accept_the_file_name_printed_by_list(self):
        self.write("battery-analysis.md", "# Battery analysis\n")
        self.assertIn("# Battery analysis", cli("notes", "show", "battery-analysis.md", "--root", str(self.root))[1])
        self.assertIn("# Battery analysis", cli("notes", "show", "battery-analysis", "--root", str(self.root))[1])

    def test_list_help_documents_filters(self):
        code, out, _ = cli("notes", "list", "--help")
        self.assertEqual(code, 0)
        for flag in ("--json", "--tag", "--private", "--public"):
            self.assertIn(flag, out)


if __name__ == "__main__":
    unittest.main()
