"""LLIKI-070 / F03: `note -n` and the shared creation engine."""
from __future__ import annotations

import io
import json
import runpy
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import creation
from lliki.core.creation import CreateOptions, create, make_slug, resolve_title, validate_filename

try:
    from wp03_support import IsolatedHome, git, run, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, git, run, snapshot

NOW = datetime(2026, 12, 19, 14, 30, 5)


def title_of(body, explicit=None, stem=None, kind="note"):
    return resolve_title(body, explicit, stem, None, kind, NOW)


class TitleResolutionTests(unittest.TestCase):
    def test_order_explicit_heading_filename_first_line_generated(self):
        body = "# From heading\ntext"
        self.assertEqual(title_of(body, explicit="Explicit", stem="stem").source, "explicit")
        self.assertEqual(title_of(body, stem="stem").text, "From heading")
        self.assertEqual(title_of("plain first line", stem="my-research_notes").text, "My research notes")
        self.assertEqual(title_of("\n\n  Plain first line\nsecond").text, "Plain first line")
        generated = title_of("", kind="note")
        self.assertEqual((generated.source, generated.text), ("generated", "Note 2026-12-19 1430"))

    def test_headings_inside_fenced_code_are_ignored(self):
        body = "```bash\n# comment, not a title\n```\n\n~~~\n# also not\n~~~\n# Real title\n"
        self.assertEqual(title_of(body).text, "Real title")
        only_code = "```\n# nope\n```\nvisible line"
        self.assertEqual(title_of(only_code).text, "visible line")

    def test_h1_forms(self):
        self.assertEqual(title_of("#   Spaced   title  ##\n").text, "Spaced title")
        self.assertEqual(title_of("#hashtag is not a heading").source, "first-line")
        self.assertEqual(title_of("## Second level only").text, "Second level only")
        self.assertEqual(title_of('# Quote " here').text, "Quote ' here")

    def test_long_first_line_is_truncated_at_a_word(self):
        title = title_of("word " * 40)
        self.assertLessEqual(len(title.text), 80)
        self.assertEqual((title.source, title.line, title.complete), ("first-line", 0, False))

    def test_complete_title_line_flag_requires_no_truncation_or_rewriting(self):
        self.assertTrue(title_of("Plain first line").complete)
        self.assertTrue(title_of("# Real heading").complete)
        self.assertFalse(title_of("word " * 40).complete)
        self.assertFalse(title_of('# Quote " here').complete)
        long_heading = title_of("# " + "word " * 40)
        self.assertLessEqual(len(long_heading.text), 120)
        self.assertEqual((long_heading.source, long_heading.line, long_heading.complete), ("heading", 0, False))

    def test_slug_folds_accents_and_handles_non_latin(self):
        self.assertEqual(make_slug("Investigação sobre alocação!"), "investigacao-sobre-alocacao")
        self.assertEqual(make_slug("日本語"), "")
        self.assertLessEqual(len(make_slug("a " * 100)), 60)


class FilenameValidationTests(unittest.TestCase):
    def test_accepts_plain_and_adds_extension(self):
        self.assertEqual(validate_filename("custom-task.md"), "custom-task.md")
        self.assertEqual(validate_filename("custom"), "custom.md")

    def test_rejects_paths_traversal_reserved_names_and_other_extensions(self):
        for bad in ("../x.md", "a/b.md", "a\\b.md", "C:\\temp\\x.md", "\\\\server\\share\\x.md", "/abs.md",
                    "x.txt", "CON.md", "nul.md", "bad:name.md", "trailing.md.", "", "  ", "q?.md"):
            with self.assertRaises(ValueError, msg=bad):
                validate_filename(bad)


class NoteCreationTests(IsolatedHome):
    def create(self, text=None, **kw):
        return create(self.root, CreateOptions(kind="note", text=text, **kw), now=NOW)

    def test_single_command_creates_complete_note_without_title_or_filename(self):
        code, out, _ = self.make("note", "-n", "Investigate memory allocation")
        self.assertEqual(code, 0, out)
        files = [p.name for p in (self.root / "wiki/notes").glob("*investigate*")]
        self.assertEqual(len(files), 1)
        text = self.read(f"wiki/notes/{files[0]}")
        self.assertIn('title: "Investigate memory allocation"', text)
        self.assertIn("type: note", text)
        self.assertRegex(text, r'created: "\d{4}-\d{2}-\d{2}"')
        self.assertIn("private: true", text)
        self.assertEqual(text.count("Investigate memory allocation"), 2)  # title field + one H1, body not repeated

    def test_markdown_is_preserved_and_h1_not_duplicated(self):
        body = "# Battery Research\n\nSome **bold** text.\n\n- one\n- two\n\n```python\n# comment\nprint('x')\n```\n"
        result = self.create(body)
        text = self.read(result["path"])
        self.assertEqual(text.count("# Battery Research"), 1)
        self.assertIn("Some **bold** text.", text)
        self.assertIn("```python\n# comment\nprint('x')\n```", text)
        self.assertIn('title: "Battery Research"', text)
        self.assertEqual(result["title_source"], "heading")
        self.assertTrue(result["path"].endswith("2026-12-19-battery-research.md"))

    def test_explicit_title_keeps_content_and_h1(self):
        result = self.create("Initial findings", title="Research")
        text = self.read(result["path"])
        self.assertIn('title: "Research"', text)
        self.assertIn("# Research\n\nInitial findings", text)

    def test_file_input_uses_stem_and_handles_bom_and_crlf(self):
        source = self.root / "Research Notes.md"
        source.write_bytes(b"\xef\xbb\xbfplain line one\r\nplain line two\r\n")
        result = create(self.root, CreateOptions(kind="note", file=str(source)), now=NOW)
        self.assertEqual(result["title_source"], "filename")
        text = self.read(result["path"])
        self.assertIn('title: "Research Notes"', text)
        self.assertNotIn("\r", text)
        self.assertNotIn("\ufeff", text)
        self.assertIn("plain line one\nplain line two", text)

    def test_stdin_input_is_decoded_as_utf8_regardless_of_console_codepage(self):
        stream = io.TextIOWrapper(io.BytesIO("# Café ☕\n\nAção rápida".encode("utf-8")), encoding="cp1252")
        result = create(self.root, CreateOptions(kind="note", use_stdin=True), now=NOW, stdin=stream)
        text = self.read(result["path"])
        self.assertIn("Café ☕", text)
        self.assertIn("Ação rápida", text)
        self.assertTrue(result["path"].endswith("cafe.md"))

    def test_invalid_utf8_input_is_refused_without_writing(self):
        bad = self.root / "bad.md"
        bad.write_bytes(b"\xff\xfe\x00bad")
        before = snapshot(self.root)
        with self.assertRaises(ValueError):
            create(self.root, CreateOptions(kind="note", file=str(bad)), now=NOW)
        self.assertEqual(snapshot(self.root), before)

    def test_terminal_multiline_input_and_non_tty_refusal(self):
        with mock.patch("sys.stderr", io.StringIO()):  # the prompt goes to stderr
            tty = io.StringIO("# Typed note\n\nline two\n")
            result = create(self.root, CreateOptions(kind="note", text=""), now=NOW, stdin=tty, interactive=True)
            self.assertIn("line two", self.read(result["path"]))
            before = snapshot(self.root)
            with self.assertRaises(ValueError) as caught:
                create(self.root, CreateOptions(kind="note", text=""), now=NOW, interactive=False)
            self.assertIn("No input", str(caught.exception))
            with self.assertRaises(ValueError):
                create(self.root, CreateOptions(kind="note", text=""), now=NOW, stdin=io.StringIO("  \n"), interactive=True)
        self.assertEqual(snapshot(self.root), before)

    def test_only_one_input_source(self):
        with self.assertRaises(ValueError):
            create(self.root, CreateOptions(kind="note", text="x", use_stdin=True), now=NOW)
        with self.assertRaises(ValueError):
            create(self.root, CreateOptions(kind="note", text="x", file="y.md"), now=NOW)

    def test_cli_bare_new_without_terminal_exits_2(self):
        with mock.patch("sys.stdin", io.StringIO("")):
            code, _, err = self.make("note", "-n")
        self.assertEqual(code, 2)
        self.assertIn("No input", err)

    def test_front_matter_in_supplied_content_is_dropped_with_warning(self):
        result = self.create("---\ntitle: Imported\nowner: me\n---\nBody text\n")
        text = self.read(result["path"])
        self.assertEqual(text.count("---"), 2)
        self.assertNotIn("owner", text)
        self.assertIn('title: "Imported"', text)
        self.assertTrue(any("owner" in w for w in result["warnings"]))

    def test_collision_refuses_overwrite_and_reports_conflict(self):
        first = self.create("# Same title\nfirst")
        before = self.read(first["path"])
        with self.assertRaises(FileExistsError) as caught:
            self.create("# Same title\nsecond")
        self.assertIn(first["path"], str(caught.exception))
        self.assertEqual(self.read(first["path"]), before)
        with mock.patch("lliki.core.creation.datetime") as clock:  # the CLI must see the fixture's day, not today's
            clock.now.return_value = NOW
            code, _, err = self.make("note", "-n", "# Same title\nthird", "--title", "Same title")
        self.assertEqual(code, 2)
        self.assertEqual(self.read(first["path"]), before)

    def test_dry_run_changes_nothing(self):
        before = snapshot(self.root)
        result = create(self.root, CreateOptions(kind="note", text="# Dry", dry_run=True), now=NOW)
        self.assertTrue(result["dry_run"])
        self.assertTrue(result["path"].endswith("dry.md"))
        self.assertEqual(snapshot(self.root), before)
        code, out, _ = self.make("note", "-n", "# Dry", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("Would create", out)
        self.assertEqual(snapshot(self.root), before)

    def test_json_output(self):
        code, out, _ = self.make("note", "-n", "# Json note", "--json")
        data = json.loads(out)
        self.assertEqual((code, data["kind"], data["private"], data["indexed"]), (0, "note", True, False))

    def test_unwritable_target_leaves_no_partial_file(self):
        with mock.patch("lliki.core.creation.atomic_write", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.create("# Interrupted")
        leftovers = [p.name for p in (self.root / "wiki/notes").iterdir() if "interrupted" in p.name or p.name.endswith(".tmp")]
        self.assertEqual(leftovers, [])


class TemplateAndFilenameTests(IsolatedHome):
    def create(self, text=None, **kw):
        return create(self.root, CreateOptions(kind="note", text=text, **kw), now=NOW)

    def test_named_builtin_template_places_body(self):
        result = self.create("# Weekly sync\nDiscussed the roadmap.", template="meeting")
        text = self.read(result["path"])
        self.assertIn("## Attendees", text)
        self.assertIn("## Notes\n\nDiscussed the roadmap.", text)
        self.assertEqual(text.count("# Weekly sync"), 1)
        self.assertEqual((result["template"], result["template_level"]), ("meeting", "explicit"))

    def test_user_template_and_configured_default_apply(self):
        (self.home / "templates" / "notes").mkdir(parents=True)
        (self.home / "templates" / "notes" / "journal.md").write_text(
            "---\ntype: note\ntitle: \"{title}\"\ndate: \"{date}\"\ntags: [{tags}]\n---\nJOURNAL {slug}\n{body}\n",
            encoding="utf-8",
        )
        self.assertEqual(run("config", "set", "documents.notes.default_template", "journal")[0], 0)
        result = self.create("# Day one\ncontent", tags=["a", "b"])
        text = self.read(result["path"])
        # the title line is removed whether or not the template prints # {title}
        self.assertIn("JOURNAL day-one\ncontent", text)
        self.assertNotIn("# Day one", text)
        self.assertIn('tags: ["a", "b"]', text)
        self.assertIn("private: true", text)  # injected even though the template lacks it
        self.assertEqual(result["template_level"], "user-default")

    def test_template_with_unknown_placeholder_is_refused(self):
        (self.root / "wiki/templates/notes").mkdir(parents=True)
        (self.root / "wiki/templates/notes/default.md").write_text("---\ntype: note\n---\n# {titel}\n", encoding="utf-8")
        before = snapshot(self.root)
        with self.assertRaises(ValueError):
            self.create("# x")
        self.assertEqual(snapshot(self.root), before)

    def test_template_never_executes_code(self):
        (self.home / "templates" / "notes").mkdir(parents=True)
        (self.home / "templates" / "notes" / "evil.md").write_text(
            "---\ntype: note\n---\n{__import__('os').system('echo pwned')} {title.__class__} ${HOME} {0}\n",
            encoding="utf-8",
        )
        result = self.create("# Safe", template="evil")
        text = self.read(result["path"])
        self.assertIn("{__import__('os').system('echo pwned')}", text)
        self.assertIn("{title.__class__}", text)

    def test_filename_pattern_from_config_and_cli_override(self):
        run("config", "set", "documents.notes.filename_pattern", "{slug}-{date}.md")
        result = self.create("# Pattern test")
        self.assertTrue(result["path"].endswith("wiki/notes/pattern-test-2026-12-19.md"))
        code, out, _ = self.make("note", "-n", "# Other", "--filename", "my-name.md")
        self.assertEqual(code, 0)
        self.assertTrue((self.root / "wiki/notes/my-name.md").exists())
        for bad in ("../escape.md", "a\\b.md", "x.txt"):
            self.assertEqual(self.make("note", "-n", "# Other", "--filename", bad)[0], 2, bad)
        self.assertFalse((self.root.parent / "escape.md").exists())

    def test_non_latin_title_uses_generated_file_name(self):
        result = self.create("# 日本語のメモ")
        self.assertIn("2026-12-19-note-20261219-143005", result["path"])
        self.assertIn("日本語のメモ", self.read(result["path"]))


class PrivacyAndIndexTests(IsolatedHome):
    def test_private_by_default_and_never_leaked_into_tracked_indexes(self):
        result = create(self.root, CreateOptions(kind="note", text="# Secret plan"), now=NOW)
        self.assertTrue(result["private"])
        self.assertFalse(result["indexed"])
        for rel in ("wiki/notes/notes-index.md", "wiki/wiki-index.md"):
            self.assertNotIn("secret", self.read(rel).lower())
        run("index", "--root", str(self.root))  # existing refresh commands keep the policy
        self.assertNotIn("secret", self.read("wiki/notes/notes-index.md").lower())
        self.assertFalse(any("secret" in line.lower() for line in self.read(".gitignore").splitlines()))

    def test_index_flag_shares_and_lists_the_note(self):
        result = create(self.root, CreateOptions(kind="note", text="# Public research", index=True), now=NOW)
        self.assertFalse(result["private"])
        self.assertTrue(result["indexed"])
        self.assertIn("not private", " ".join(result["warnings"]))
        self.assertNotIn("private:", self.read(result["path"]))
        self.assertIn("public-research", self.read("wiki/notes/notes-index.md"))

    def test_private_and_index_together_is_a_conflict(self):
        before = snapshot(self.root)
        with self.assertRaises(ValueError):
            create(self.root, CreateOptions(kind="note", text="# x", index=True, private=True), now=NOW)
        self.assertEqual(snapshot(self.root), before)

    def test_config_can_make_notes_public_and_auto_indexed(self):
        run("config", "set", "documents.notes.private", "false")
        run("config", "set", "documents.notes.auto_index", "true")
        result = create(self.root, CreateOptions(kind="note", text="# Shared by config"), now=NOW)
        self.assertEqual((result["private"], result["indexed"]), (False, True))
        self.assertIn("shared-by-config", self.read("wiki/notes/notes-index.md"))
        # CLI beats config
        result = create(self.root, CreateOptions(kind="note", text="# Now private", private=True, index=False), now=NOW)
        self.assertEqual((result["private"], result["indexed"]), (True, False))

    def test_private_note_stays_usable_through_existing_notes_commands(self):
        create(self.root, CreateOptions(kind="note", text="# Findable thing"), now=NOW)
        code, out, _ = self.make("notes", "list")
        self.assertIn("Findable thing", out)
        self.assertEqual(self.make("notes", "search", "findable")[0], 0)
        self.assertEqual(self.make("notes", "append", "findable-thing", "--file", str(self.root / "AGENTS.md"))[0], 0)

    def test_notes_new_uses_the_same_private_default_as_dash_n(self):
        self.assertEqual(self.make("notes", "new", "Legacy note")[0], 0)
        self.assertNotIn("legacy-note", self.read("wiki/notes/notes-index.md"))
        path, = (self.root / "wiki/notes").glob("*legacy-note.md")
        self.assertIn("private: true", path.read_text(encoding="utf-8"))
        self.assertEqual(self.make("notes", "new", "Shared note", "--index")[0], 0)
        self.assertIn("shared-note", self.read("wiki/notes/notes-index.md"))

    def test_doctor_does_not_flag_private_note_as_orphan(self):
        create(self.root, CreateOptions(kind="note", text="# Hidden"), now=NOW)
        code, out, _ = run("doctor", "--root", str(self.root))
        self.assertNotIn("orphan", out)
        self.assertEqual(code, 0)


class GitPrivacyTests(IsolatedHome):
    use_git = True

    def test_private_note_is_ignored_locally_without_touching_tracked_files(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "init")
        tracked_before = git(self.root, "ls-files").stdout
        gitignore_before = self.read(".gitignore")
        result = create(self.root, CreateOptions(kind="note", text="# Private one"), now=NOW)
        self.assertTrue(result["excluded"].startswith("/wiki/notes/"))
        self.assertEqual(git(self.root, "check-ignore", result["path"]).returncode, 0)
        self.assertEqual(git(self.root, "status", "--porcelain").stdout.strip(), "")
        self.assertEqual(self.read(".gitignore"), gitignore_before)
        self.assertEqual(git(self.root, "ls-files").stdout, tracked_before)

    def test_public_note_is_not_ignored(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "init")
        result = create(self.root, CreateOptions(kind="note", text="# Shared", index=True), now=NOW)
        self.assertNotEqual(git(self.root, "check-ignore", result["path"]).returncode, 0)
        self.assertIn("wiki/notes", git(self.root, "status", "--porcelain").stdout)

    def test_already_tracked_private_files_are_reported_not_untracked(self):
        result = create(self.root, CreateOptions(kind="note", text="# Committed by mistake"), now=NOW)
        git(self.root, "add", "-f", result["path"])
        git(self.root, "commit", "-qm", "oops")
        code, out, _ = run("doctor", "--root", str(self.root))
        self.assertIn("private-document-tracked", out)
        self.assertEqual(code, 0)  # a warning, not an error
        self.assertIn(result["path"], git(self.root, "ls-files").stdout)  # still tracked

    def test_exclude_file_is_not_duplicated(self):
        from lliki.core.gitinfo import exclude_locally

        target = self.root / "wiki/notes/x.md"
        target.write_text("x", encoding="utf-8")
        self.assertEqual(exclude_locally(self.root, target), "/wiki/notes/x.md")
        exclude_locally(self.root, target)
        info = Path(git(self.root, "rev-parse", "--git-path", "info/exclude").stdout.strip())
        info = info if info.is_absolute() else self.root / info
        self.assertEqual(info.read_text(encoding="utf-8").count("/wiki/notes/x.md"), 1)

    def test_special_characters_in_names_are_escaped(self):
        from lliki.core.gitinfo import exclude_locally

        target = self.root / "wiki/notes/odd[1]#.md"
        target.write_text("x", encoding="utf-8")
        exclude_locally(self.root, target)
        self.assertEqual(git(self.root, "check-ignore", "wiki/notes/odd[1]#.md").returncode, 0)


class FilenameTitlePrecedenceTests(IsolatedHome):
    """LLIKI-091 / DEC-037: --title > first H1 > --filename stem > first line > generated."""

    use_git = True

    def create(self, text=None, **kw):
        return create(self.root, CreateOptions(kind="note", text=text, **kw), now=NOW)

    def test_filename_stem_beats_body_first_line(self):
        result = self.create("This body differs", filename="chosen-name.md")
        self.assertEqual(result["title_source"], "filename")
        self.assertEqual(result["title"], "Chosen name")
        self.assertTrue(result["path"].endswith("/chosen-name.md"))
        text = self.read(result["path"])
        self.assertIn('title: "Chosen name"', text)
        self.assertIn("# Chosen name\n\nThis body differs", text)
        self.assertEqual(text.count("This body differs"), 1)  # body preserved, not duplicated
        self.assertRegex(text, r'created: "2026-12-19"')

    def test_filename_without_extension_is_a_stem_too(self):
        result = self.create("body line", filename="my_notes")
        self.assertEqual((result["title_source"], result["title"]), ("filename", "My notes"))
        self.assertTrue(result["path"].endswith("/my_notes.md"))

    def test_explicit_title_beats_filename_stem(self):
        result = self.create("body line", title="Explicit", filename="chosen-name.md")
        self.assertEqual((result["title_source"], result["title"]), ("explicit", "Explicit"))
        self.assertTrue(result["path"].endswith("/chosen-name.md"))

    def test_h1_beats_filename_stem_without_duplicating_it(self):
        result = self.create("# Real heading\n\nBody", filename="chosen-name.md")
        self.assertEqual((result["title_source"], result["title"]), ("heading", "Real heading"))
        text = self.read(result["path"])
        self.assertEqual(text.count("# Real heading"), 1)
        self.assertNotIn("Chosen name", text)

    def test_heading_inside_code_fence_does_not_beat_filename_stem(self):
        result = self.create("```\n# not a title\n```\ntext", filename="chosen-name.md")
        self.assertEqual(result["title"], "Chosen name")
        self.assertIn("```\n# not a title\n```", self.read(result["path"]))

    def test_first_line_is_used_without_filename(self):
        result = self.create("\n\nFirst real line\nsecond")
        self.assertEqual((result["title_source"], result["title"]), ("first-line", "First real line"))

    def test_generated_fallback_without_text_or_filename(self):
        result = self.create("   \n", title=None)
        self.assertEqual(result["title_source"], "generated")

    def test_filename_stem_beats_file_input_name(self):
        source = self.root / "Source Name.md"
        source.write_text("plain line\n", encoding="utf-8")
        result = create(self.root, CreateOptions(kind="note", file=str(source), filename="chosen-name.md"), now=NOW)
        self.assertEqual((result["title_source"], result["title"]), ("filename", "Chosen name"))

    def test_cli_filename_title_keeps_privacy_exclusion_and_index_flag(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "init")
        code, out, _ = self.make("note", "-n", "This body differs", "--filename", "private-name.md")
        self.assertEqual(code, 0, out)
        text = self.read("wiki/notes/private-name.md")
        self.assertIn('title: "Private name"', text)
        self.assertIn("private: true", text)
        self.assertEqual(git(self.root, "check-ignore", "wiki/notes/private-name.md").returncode, 0)
        code, out, _ = self.make("note", "-n", "Shared body", "--filename", "shared-name.md", "--index")
        self.assertEqual(code, 0, out)
        shared = self.read("wiki/notes/shared-name.md")
        self.assertIn('title: "Shared name"', shared)
        self.assertNotIn("private:", shared)
        self.assertNotEqual(git(self.root, "check-ignore", "wiki/notes/shared-name.md").returncode, 0)
        self.assertIn("shared-name", self.read("wiki/notes/notes-index.md"))
        self.assertNotIn("private-name", self.read("wiki/notes/notes-index.md"))

    def test_task_filename_stem_also_names_the_task_title(self):
        result = create(self.root, CreateOptions(kind="task", text="Body line", filename="custom-task.md"), now=NOW)
        self.assertEqual((result["title_source"], result["title"]), ("filename", "Custom task"))


if __name__ == "__main__":
    unittest.main()
