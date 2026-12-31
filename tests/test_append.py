"""LLIKI-095 item 3: generic `lliki append`, the legacy `append decision|lesson` and `notes append`."""
from __future__ import annotations

import hashlib
import io
import json
import os
import runpy
import subprocess
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from typing import Tuple
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from lliki.core import append as append_core
from lliki.core import notes as notes_core
from lliki.core import records
from lliki.core.bootstrap import initialize_repository
from lliki.core.models import SetupConfig

TODAY = date(2026, 12, 20)


class FakeStdin(io.TextIOWrapper):
    """A UTF-8 byte-backed stdin; ``tty`` makes it look like an interactive terminal."""

    tty = False

    def isatty(self) -> bool:
        return self.tty


def fake_stdin(text: str = "", *, tty: bool = False) -> FakeStdin:
    stream = FakeStdin(io.BytesIO(text.encode("utf-8")), encoding="utf-8")
    stream.tty = tty
    return stream


def cli(*argv: str, stdin: str = None, tty: bool = False) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err), mock.patch("sys.stdin", fake_stdin(stdin or "", tty=tty)):
        try:
            code = main(list(argv))
        except SystemExit as exc:  # argparse usage errors
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


def tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(path.read_bytes() if path.is_file() else b"<dir>")
    return digest.hexdigest()


class AppendBase(unittest.TestCase):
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
        for target in (append_core, records):
            clock = mock.patch.object(target, "_today", return_value=TODAY)
            clock.start()
            self.addCleanup(clock.stop)
        clock = mock.patch.object(notes_core, "date", mock.Mock(today=lambda: TODAY))
        clock.start()
        self.addCleanup(clock.stop)
        self.r = ("--root", str(self.root))
        self.wiki = self.root / "wiki"

    def run_cli(self, *argv, **kw):
        return cli(*argv, *self.r, **kw)

    def write(self, rel: str, data, *, binary: bool = False) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if binary else data.encode("utf-8"))
        return path

    def ok(self, *argv, **kw) -> str:
        code, out, err = self.run_cli(*argv, **kw)
        self.assertEqual(code, 0, err)
        return out

    def refused(self, *argv, expect: str = "", **kw) -> str:
        code, out, err = self.run_cli(*argv, **kw)
        self.assertEqual((code, out), (2, ""), argv)
        self.assertIn(expect, err)
        return err


class GenericAppendTests(AppendBase):
    def test_appends_after_one_blank_line_and_keeps_every_existing_byte(self):
        for ending, expect in (("body", "\n\nnew"), ("body\n", "\nnew"), ("body\n\n", "new"), ("body\n\n\n", "new")):
            path = self.write("wiki/notes/a.md", "# A\n\n" + ending)
            before = path.read_bytes()
            self.ok("append", "wiki/notes/a.md", "new")
            after = path.read_bytes()
            self.assertEqual(after, before + expect.encode("utf-8") + b"\n", ending)
            self.assertTrue(after.startswith(before))

    def test_crlf_documents_stay_crlf(self):
        path = self.write("wiki/notes/crlf.md", "# A\r\n\r\nbody\r\n")
        self.ok("append", "wiki/notes/crlf.md", "line one\nline two")
        self.assertEqual(path.read_bytes(), b"# A\r\n\r\nbody\r\n\r\nline one\r\nline two\r\n")

    def test_front_matter_updated_only_when_the_key_exists(self):
        with_key = self.write("wiki/notes/with.md", '---\ntitle: "T"\nupdated: "2026-01-01T10:00:00"\ntags: []\n---\n\n# T\n')
        without = self.write("wiki/notes/without.md", '---\ntitle: "T"\ncreated: "2026-01-01"\n---\n\n# T\n')
        plain = self.write("wiki/notes/plain.md", "# Plain\n\nupdated: 2025-05-05 stays\n")
        body_only = self.write("wiki/notes/body.md", '---\ntitle: "T"\n---\n\nupdated: 2025-05-05\n')
        for name in ("with", "without", "plain", "body"):
            self.ok("append", f"wiki/notes/{name}.md", "added")
        self.assertEqual(with_key.read_text(encoding="utf-8"), '---\ntitle: "T"\nupdated: "2026-12-20"\ntags: []\n---\n\n# T\n\nadded\n')
        self.assertEqual(without.read_text(encoding="utf-8"), '---\ntitle: "T"\ncreated: "2026-01-01"\n---\n\n# T\n\nadded\n')
        self.assertEqual(plain.read_text(encoding="utf-8"), "# Plain\n\nupdated: 2025-05-05 stays\n\nadded\n")
        self.assertEqual(body_only.read_text(encoding="utf-8"), '---\ntitle: "T"\n---\n\nupdated: 2025-05-05\n\nadded\n')

    def test_heading_and_level(self):
        path = self.write("wiki/notes/h.md", "# H\n")
        self.ok("append", "wiki/notes/h.md", "first", "--heading", "Result")
        self.ok("append", "wiki/notes/h.md", "second", "--heading", "Detail", "--level", "3")
        self.assertEqual(path.read_text(encoding="utf-8"), "# H\n\n## Result\n\nfirst\n\n### Detail\n\nsecond\n")
        for bad in (("--level", "1"), ("--level", "7")):
            self.assertEqual(self.run_cli("append", "wiki/notes/h.md", "x", "--heading", "H", *bad)[0], 2)
        self.refused("append", "wiki/notes/h.md", "x", "--heading", "two\nlines", expect="single non-empty line")

    def test_options_may_come_before_the_text(self):
        path = self.write("wiki/notes/order.md", "# O\n")
        self.ok("append", "wiki/notes/order.md", "--heading", "Result", "after the option")
        self.ok("append", "--dry-run", "wiki/notes/order.md", "--level", "3", "--heading", "Detail", "dry text")
        self.ok("append", "wiki/notes/order.md", "--heading", "Last", "--level", "3", "tail text")
        self.assertEqual(path.read_text(encoding="utf-8"), "# O\n\n## Result\n\nafter the option\n\n### Last\n\ntail text\n")

    def test_text_sources_file_stdin_and_the_refusal_without_a_source(self):
        path = self.write("wiki/notes/src.md", "# S\n")
        source = Path(self._tmp.name) / "in.md"
        source.write_bytes(b"\xef\xbb\xbffrom a file\r\nsecond\r\n")  # BOM and CRLF are normalised
        self.ok("append", "wiki/notes/src.md", "--file", str(source))
        self.ok("append", "wiki/notes/src.md", "--stdin", stdin="from stdin\n")
        self.ok("append", "wiki/notes/src.md", "inline")
        self.assertEqual(path.read_text(encoding="utf-8"), "# S\n\nfrom a file\nsecond\n\nfrom stdin\n\ninline\n")
        before = path.read_bytes()
        self.refused("append", "wiki/notes/src.md", expect="No input")  # no TEXT, not a terminal: refused (DEC-017)
        self.refused("append", "wiki/notes/src.md", "text", "--stdin", stdin="x", expect="only one input source")
        self.refused("append", "wiki/notes/src.md", "--stdin", stdin="  \n\n", expect="Nothing to append")
        self.refused("append", "wiki/notes/src.md", "--file", str(Path(self._tmp.name) / "missing.md"), expect="not found")
        self.assertEqual(path.read_bytes(), before)

    def test_interactive_terminal_input_when_text_is_omitted(self):
        path = self.write("wiki/notes/tty.md", "# T\n")
        code, out, err = self.run_cli("append", "wiki/notes/tty.md", stdin="typed text\n", tty=True)
        self.assertEqual(code, 0, err)
        self.assertIn("Enter the text to append", err)  # the prompt goes to stderr
        self.assertEqual(path.read_text(encoding="utf-8"), "# T\n\ntyped text\n")

    def test_dry_run_and_json(self):
        path = self.write("wiki/notes/d.md", '---\nupdated: "2026-01-01"\n---\n# D\n')
        before = tree_hash(self.root)
        out = self.ok("append", "wiki/notes/d.md", "preview", "--heading", "Plan", "--dry-run")
        self.assertIn("Would append to wiki/notes/d.md", out)
        self.assertTrue(out.rstrip().endswith("## Plan\n\npreview"))
        data = json.loads(self.ok("append", "wiki/notes/d.md", "preview", "--dry-run", "--json"))
        self.assertEqual((data["dry_run"], data["changed"], data["path"], data["front_matter_updated"]), (True, False, "wiki/notes/d.md", True))
        self.assertEqual(tree_hash(self.root), before)
        data = json.loads(self.ok("append", "wiki/notes/d.md", "real", "--json"))
        self.assertEqual(set(data), {"schema_version", "ok", "path", "dry_run", "changed", "heading", "level", "front_matter_updated", "index_refreshed", "appended"})
        self.assertEqual((data["changed"], data["appended"]), (True, "real"))
        self.assertIn('updated: "2026-12-20"', path.read_text(encoding="utf-8"))

    def test_short_names_resolve_like_show(self):
        note = self.write("wiki/notes/2026-12-01-battery-analysis.md", "# Battery\n")
        task = self.write("wiki/tasks/LLIKI-070-wp03.md", '---\nid: LLIKI-070\ntitle: WP03\nstatus: active\n---\n# WP03\n')
        task2 = self.write("wiki/tasks/TASK-001-first.md", '---\nid: TASK-001\ntitle: First\nstatus: planned\n---\n# First\n')
        idea = self.write("wiki/exploratory/auth-alternatives.md", "# Auth\n")
        doc = self.write("wiki/docs/architecture.md", "# Arch\n")
        for name, path in (("battery-analysis", note), ("battery-analysis.md", note), ("2026-12-01-battery-analysis", note),
                           ("LLIKI-070", task), ("lliki-070", task), ("TASK-001", task2), ("TASK-001-first", task2),
                           ("auth-alternatives", idea), ("alternatives", idea), ("architecture", doc)):
            before = path.read_bytes()
            self.ok("append", name, "via " + name)
            self.assertTrue(path.read_bytes().startswith(before), name)
            self.assertTrue(path.read_text(encoding="utf-8").rstrip().endswith("via " + name), name)

    def test_ambiguous_short_names_list_their_candidates(self):
        self.write("wiki/notes/ideas.md", "# One\n")
        self.write("wiki/exploratory/ideas.md", "# Two\n")
        err = self.refused("append", "ideas", "x", expect="Ambiguous target 'ideas'")
        self.assertIn("wiki/notes/ideas.md", err)
        self.assertIn("wiki/exploratory/ideas.md", err)
        self.write("wiki/notes/battery-a.md", "# A\n")
        self.write("wiki/notes/battery-b.md", "# B\n")
        self.refused("append", "battery", "x", expect="battery-a.md")
        self.ok("append", "wiki/notes/ideas.md", "explicit path resolves it")
        self.write("wiki/tasks/TASK-001-a.md", '---\nid: TASK-001\ntitle: A\nstatus: planned\n---\n')
        self.write("wiki/tasks/TASK-001-b.md", '---\nid: TASK-001\ntitle: B\nstatus: planned\n---\n')
        self.refused("append", "TASK-001", "x", expect="TASK-001-a.md")  # duplicate ids are reported, never guessed
        self.refused("append", "no-such-thing", "x", expect="No wiki document matches")

    def test_docs_examples_fixture_is_not_a_short_name_candidate(self):
        doc = self.write("wiki/docs/project-overview.md", "# Real\n")
        fixture = self.write("wiki/docs/examples/minimal-repo/wiki/docs/project-overview.md", "# Fixture\n")
        example_only = self.write("wiki/docs/examples/minimal-repo/wiki/docs/fixture-only.md", "# Fixture\n")
        self.ok("append", "project-overview", "real update")
        self.assertTrue(doc.read_text(encoding="utf-8").endswith("real update\n"))
        self.assertEqual(fixture.read_text(encoding="utf-8"), "# Fixture\n")
        self.refused("append", "fixture-only", "x", expect="No wiki document matches")
        self.assertEqual(example_only.read_text(encoding="utf-8"), "# Fixture\n")

    def test_the_exact_name_beats_a_partial_match(self):
        exact = self.write("wiki/notes/plan.md", "# Plan\n")
        self.write("wiki/notes/plan-b.md", "# Plan B\n")
        self.ok("append", "plan", "exact")
        self.assertTrue(exact.read_text(encoding="utf-8").endswith("exact\n"))

    def test_refuses_paths_outside_the_wiki(self):
        self.write("README.md", "# Repo\n")
        outside = Path(self._tmp.name) / "outside.md"
        outside.write_text("# Outside\n", encoding="utf-8")
        for target, expect in (("README.md", "outside wiki/"), ("docs/guide.md", "outside wiki/"), ("../outside.md", "escapes"),
                               ("wiki/../README.md", "escapes"), (str(outside), "Absolute"), ("/etc/passwd", "Absolute"),
                               ("C:\\Windows\\win.ini", "Absolute"), ("wiki\\..\\README.md", "escapes")):
            self.refused("append", target, "x", expect=expect)
        self.assertEqual((self.root / "README.md").read_text(encoding="utf-8"), "# Repo\n")
        self.assertEqual(outside.read_text(encoding="utf-8"), "# Outside\n")

    def test_refuses_generated_indexes_evidence_hidden_backup_and_non_markdown_files(self):
        self.write("wiki/raw/sessions/s.md", "# Session\n")
        self.write("wiki/notes/.hidden.md", "# H\n")
        self.write("wiki/notes/x.bak.20261220-120000-abc123.md", "# B\n")
        self.write("wiki/notes/data.txt", "plain\n")
        self.write("wiki/tasks/.backup/old.md", "# Old\n")
        for target, expect in (("wiki/wiki-index.md", "generated index"), ("wiki/notes/notes-index.md", "generated index"),
                               ("wiki/tasks/tasks-index.md", "generated index"), ("wiki/raw/sessions/s.md", "wiki/raw"),
                               ("wiki/notes/.hidden.md", "hidden"), ("wiki/notes/x.bak.20261220-120000-abc123.md", "backup"),
                               ("wiki/notes/data.txt", "non-Markdown"), ("wiki/tasks/.backup/old.md", "hidden or backup")):
            before = tree_hash(self.root)
            self.refused("append", target, "x", expect=expect)
            self.assertEqual(tree_hash(self.root), before, target)

    def test_never_creates_files_or_appends_to_directories(self):
        self.write("wiki/notes/folder.md/inner.txt", "x")
        before = tree_hash(self.root)
        self.refused("append", "wiki/notes/new-file.md", "x", expect="does not exist")
        self.refused("append", "wiki/notes", "x", expect="non-Markdown")
        self.refused("append", "wiki/notes/folder.md", "x", expect="not a regular file")
        self.assertFalse((self.wiki / "notes/new-file.md").exists())
        self.assertEqual(tree_hash(self.root), before)

    def test_refuses_binary_and_non_utf8_files_without_touching_them(self):
        binary = self.write("wiki/notes/bin.md", b"# A\n\x00\x01\x02", binary=True)
        latin = self.write("wiki/notes/latin.md", "# Caf\xe9\n".encode("latin-1"), binary=True)
        self.refused("append", "wiki/notes/bin.md", "x", expect="binary")
        self.refused("append", "wiki/notes/latin.md", "x", expect="not valid UTF-8")
        self.assertEqual(binary.read_bytes(), b"# A\n\x00\x01\x02")
        self.assertEqual(latin.read_bytes(), "# Caf\xe9\n".encode("latin-1"))

    def test_refuses_symlinks_and_junctions(self):
        target = self.write("wiki/notes/real.md", "# Real\n")
        link = self.wiki / "notes" / "link.md"
        try:
            os.symlink(target, link)
        except (OSError, NotImplementedError):
            link = None
        if link is not None:
            self.refused("append", "wiki/notes/link.md", "x", expect="symlink")
        outside = Path(self._tmp.name) / "elsewhere"
        outside.mkdir()
        (outside / "e.md").write_text("# E\n", encoding="utf-8")
        folder = self.wiki / "linked"
        made = False
        if os.name == "nt":
            made = subprocess.run(["cmd", "/c", "mklink", "/J", str(folder), str(outside)], capture_output=True).returncode == 0
        else:
            try:
                os.symlink(outside, folder, target_is_directory=True)
                made = True
            except (OSError, NotImplementedError):
                pass
        if made:
            self.refused("append", "wiki/linked/e.md", "x", expect="")  # a link component, whichever check catches it first
            self.assertEqual((outside / "e.md").read_text(encoding="utf-8"), "# E\n")
        if link is None and not made:
            self.skipTest("neither symlinks nor junctions can be created here")

    def test_refuses_files_that_end_inside_a_managed_or_generated_region(self):
        for kind in ("managed", "generated"):
            text = f"# Doc\n\n<!-- lliki:{kind}:start id=part -->\nline\n"
            path = self.write(f"wiki/docs/{kind}.md", text)
            self.refused("append", f"wiki/docs/{kind}.md", "x", expect=f"ends inside a lliki:{kind} region")
            self.assertEqual(path.read_text(encoding="utf-8"), text)
        self.write("wiki/docs/stray-end.md", "# Doc\n<!-- lliki:managed:end id=part -->\n")
        self.refused("append", "wiki/docs/stray-end.md", "x", expect="unmatched")
        self.write("wiki/docs/dup.md", "<!-- lliki:managed:start id=a -->\n<!-- lliki:managed:start id=a -->\n")
        self.refused("append", "wiki/docs/dup.md", "x", expect="unbalanced")

    def test_a_closed_region_is_fine_and_the_text_lands_after_it(self):
        text = "# Doc\n\n<!-- lliki:managed:start id=part -->\nmanaged\n<!-- lliki:managed:end id=part -->\n"
        path = self.write("wiki/docs/closed.md", text)
        self.ok("append", "wiki/docs/closed.md", "after the region")
        self.assertEqual(path.read_text(encoding="utf-8"), text + "\nafter the region\n")
        fenced = "# Doc\n\n```\n<!-- lliki:managed:start id=sample -->\n```\n"  # a marker in a code sample is not a marker
        path = self.write("wiki/docs/fenced.md", fenced)
        self.ok("append", "wiki/docs/fenced.md", "ok")
        self.assertTrue(path.read_text(encoding="utf-8").endswith("```\n\nok\n"))
        wiki_rules = (self.wiki / "wiki-rules.md").read_bytes()  # managed to the last line: appending after it is allowed
        self.ok("append", "wiki/wiki-rules.md", "local addendum")
        self.assertTrue((self.wiki / "wiki-rules.md").read_bytes().startswith(wiki_rules))

    def test_refuses_files_ending_in_an_unclosed_code_fence(self):
        path = self.write("wiki/notes/fence.md", "# F\n\n```python\nprint(1)\n")
        self.refused("append", "wiki/notes/fence.md", "x", expect="unclosed code fence")
        self.assertEqual(path.read_text(encoding="utf-8"), "# F\n\n```python\nprint(1)\n")

    def test_the_folder_index_is_refreshed_only_when_the_label_changed(self):
        self.write("wiki/notes/bare.md", "no heading yet\n")
        self.ok("index", "notes")
        self.assertNotIn("|", (self.wiki / "notes/notes-index.md").read_text(encoding="utf-8").split("bare", 1)[1].split("\n", 1)[0])
        data = json.loads(self.ok("append", "wiki/notes/bare.md", "# Now titled", "--json"))
        self.assertTrue(data["index_refreshed"])
        self.assertIn("[[notes/bare|Now titled]]", (self.wiki / "notes/notes-index.md").read_text(encoding="utf-8"))
        self.assertEqual(self.run_cli("index", "--check")[0], 0)
        before = (self.wiki / "notes/notes-index.md").read_bytes()
        self.assertFalse(json.loads(self.ok("append", "wiki/notes/bare.md", "more text", "--json"))["index_refreshed"])
        self.assertEqual((self.wiki / "notes/notes-index.md").read_bytes(), before)

    def test_concurrent_appends_are_all_kept(self):
        path = self.write("wiki/notes/shared.md", "# Shared\n")
        errors = []

        def work(i):
            try:
                append_core.append_text(self.root, "wiki/notes/shared.md", f"entry {i}", today=TODAY)
            except Exception as exc:  # pragma: no cover
                errors.append(repr(exc))

        threads = [threading.Thread(target=work, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Shared\n"))
        for i in range(8):
            self.assertEqual(text.count(f"entry {i}\n"), 1)

    def test_the_notes_command_group_still_appends_and_shares_the_implementation(self):
        path = self.write("wiki/notes/n.md", '---\nupdated: "2026-01-01"\n---\n# N\n')
        source = Path(self._tmp.name) / "n.txt"
        source.write_text("plain text\nsecond", encoding="utf-8")
        self.assertIn("Appended to wiki/notes/n.md", self.ok("notes", "append", "n", "--file", str(source)))
        self.ok("notes", "append", "n", "--file", str(source), "--heading", "Log")
        self.ok("notes", "append", "n", "--file", str(source), "--heading", "Log")  # an existing heading is not repeated
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith('---\nupdated: "2026-12-20"\n---\n# N\n\n- plain text\n- second\n'))
        self.assertEqual(text.count("## Log"), 1)
        self.assertTrue(text.endswith("## Log\n\nplain text\nsecond\n\nplain text\nsecond\n"))


class LegacyRecordAppendTests(AppendBase):
    def entries(self, kind=records.DECISION):
        return records.load(self.root, kind).entries

    def test_the_documented_interface_still_works_on_stdin_and_with_file(self):
        entry = "## DEC-900: Contract probe\n\n- **Decision:** probe.\n"
        before = (self.wiki / "decisions.md").read_text(encoding="utf-8")
        out = self.ok("append", "decision", stdin=entry)
        self.assertIn("Appended decision entry DEC-900 to wiki/decisions.md", out)
        after = (self.wiki / "decisions.md").read_text(encoding="utf-8")
        self.assertTrue(after.startswith(before.rstrip()))
        self.assertTrue(after.endswith("## DEC-900: Contract probe\n\n- **Decision:** probe.\n"))
        source = Path(self._tmp.name) / "lesson.md"
        source.write_text("## LL-050: From a file\n\n- **Date:** 2026-12-20\n", encoding="utf-8")
        self.assertIn("LL-050", self.ok("append", "lesson", "--file", str(source)))
        self.assertEqual([e.number for e in self.entries(records.LESSON)], [50])

    def test_a_heading_without_an_id_receives_the_next_one(self):
        self.ok("decisions", "new", "--title", "First", *())  # DEC-001 via the new command
        out = self.ok("append", "decision", stdin="## Plain heading\n\n- **Date:** 2026-12-20\n- **Decision:** Go.\n")
        self.assertIn("DEC-002", out)
        text = (self.wiki / "decisions.md").read_text(encoding="utf-8")
        self.assertTrue(text.endswith("## DEC-002: Plain heading\n\n- **Date:** 2026-12-20\n- **Decision:** Go.\n"))
        self.assertIn("DEC-003", self.ok("append", "decisions", "## Another one\n\nbody"))  # alias + inline TEXT
        self.assertIn("LL-001", self.ok("append", "lesson", stdin="## First lesson\n\nbody\n"))
        self.assertEqual([e.title for e in self.entries(records.LESSON)], ["First lesson"])

    def test_an_existing_id_is_refused_and_an_unused_id_is_accepted(self):
        self.ok("append", "decision", stdin="## DEC-005: Five\n\nbody\n")
        before = (self.wiki / "decisions.md").read_bytes()
        code, out, err = self.run_cli("append", "decision", stdin="## DEC-005: Five again\n\nbody\n")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("DEC-005 already exists in wiki/decisions.md", err)
        self.assertIn("DEC-006 automatically", err)
        self.assertEqual((self.wiki / "decisions.md").read_bytes(), before)
        self.ok("append", "decision", stdin="## DEC-009: Nine\n\nbody\n")  # a gap is fine, as today
        self.assertIn("DEC-010", self.ok("append", "decision", stdin="## No id\n\nbody\n"))
        self.run_cli("append", "decision", stdin="## DEC-020: Twenty\n\nbody\n\n## DEC-020: Twenty twice\n")
        self.assertEqual(self.refused("append", "decision", stdin="## DEC-021: A\n\n## DEC-021: B\n", expect="repeats the same id").count("\n"), 1)

    def test_a_non_entry_is_refused(self):
        self.refused("append", "decision", stdin="just text\n", expect="level-2 Markdown heading")
        self.refused("append", "decision", stdin="", expect="Nothing to append")
        self.refused("append", "decision", stdin="## \n", expect="level-2 Markdown heading")
        self.refused("append", "lesson", "--stdin", "--file", "x", stdin="x", expect="only one input source")
        self.assertEqual(self.entries(), [])

    def test_dry_run_and_json_for_entries(self):
        before = tree_hash(self.root)
        out = self.ok("append", "lesson", "--dry-run", stdin="## Preview\n\nbody\n")
        self.assertIn("Would append LL-001 to wiki/lessons_learned.md", out)
        self.assertTrue(out.endswith("## LL-001: Preview\n\nbody\n"))
        data = json.loads(self.ok("append", "decision", "--dry-run", "--json", stdin="## Preview\n"))
        self.assertEqual((data["id"], data["dry_run"]), ("DEC-001", True))
        self.assertEqual(tree_hash(self.root), before)

    def test_ids_stay_distinct_under_concurrency_with_the_new_command(self):
        results = []

        def work(i):
            if i % 2:
                results.append(append_core.append_entry(self.root, "lesson", f"## Entry {i}\n\nbody {i}"))
            else:
                results.append(records.create_record(self.root, records.LESSON, title=f"Entry {i}", today=TODAY)["path"])

        threads = [threading.Thread(target=work, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual([e.number for e in self.entries(records.LESSON)], list(range(1, 9)))

    def test_generic_append_to_the_record_files_keeps_the_id_logic(self):
        self.ok("append", "wiki/decisions.md", "## Via the path\n\nbody")
        self.assertEqual([e.id for e in self.entries()], ["DEC-001"])
        self.ok("append", "decisions.md", "Entry body", "--heading", "Via heading")  # a short name, with a heading
        self.assertEqual([e.id for e in self.entries()], ["DEC-001", "DEC-002"])
        self.ok("append", "wiki/lessons_learned.md", "a plain closing remark")  # not an entry: plain text
        self.assertTrue((self.wiki / "lessons_learned.md").read_text(encoding="utf-8").endswith("\n\na plain closing remark\n"))


if __name__ == "__main__":
    unittest.main()
