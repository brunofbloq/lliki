"""Unified Markdown creation UX: new == -n, input modes, title lines and template prompts."""
from __future__ import annotations

import io
import json
import runpy
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core.bootstrap import initialize_repository
from lliki.core.models import SetupConfig

try:
    from wp03_support import IsolatedHome, run, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, run, snapshot

NOW = datetime(2026, 12, 19, 9, 0, 0)
FOLDERS = {"note": "wiki/notes", "task": "wiki/tasks", "explore": "wiki/exploratory", "doc": "wiki/docs"}


class FakeTTY(io.StringIO):
    """A simple terminal stream for prompt tests."""

    def isatty(self) -> bool:
        return True


def prompt_input(*lines: str) -> FakeTTY:
    return FakeTTY("\n".join(lines) + "\n")


class UnifiedCreationTests(IsolatedHome):
    use_git = True

    def cli(self, root: Path, *argv: str):
        with mock.patch("lliki.core.creation.datetime") as clock:
            clock.now.return_value = NOW
            return run(*argv, "--root", str(root))

    def make(self, *argv: str):
        return self.cli(self.root, *argv)

    def repo(self, name: str) -> Path:
        root = self.root.parent / name
        root.mkdir()
        initialize_repository(root, SetupConfig(), interactive=False, yes=True)
        return root

    def document(self, root: Path, kind: str, slug: str) -> Path:
        matches = [
            path for path in (root / FOLDERS[kind]).glob(f"*{slug}.md")
            if not path.name.endswith("-index.md")
        ]
        self.assertEqual(len(matches), 1, (kind, slug, matches))
        return matches[0]

    def test_new_and_dash_n_produce_identical_markdown(self):
        commands = (
            (("new", "One"), ("-n", "# One"), "one"),
            (("new", "Two\nDetails line"), ("-n", "# Two\nDetails line"), "two"),
            (("new", "# Three"), ("-n", "Three"), "three"),
        )
        for kind in ("note", "task", "explore"):
            left = self.repo(f"{kind}-new")
            right = self.repo(f"{kind}-dash-n")
            for new_args, dash_n_args, slug in commands:
                self.assertEqual(self.cli(left, kind, *new_args)[0], 0)
                self.assertEqual(self.cli(right, kind, *dash_n_args)[0], 0)
                self.assertEqual(
                    self.document(left, kind, slug).read_bytes(),
                    self.document(right, kind, slug).read_bytes(),
                    (kind, new_args, dash_n_args),
                )

    def test_doc_dash_n_normalizes_hash_and_plain_first_lines_identically(self):
        left = self.repo("doc-plain")
        right = self.repo("doc-hash")
        self.assertEqual(self.cli(left, "doc", "-n", "One\nBody")[0], 0)
        self.assertEqual(self.cli(right, "doc", "-n", "# One\nBody")[0], 0)
        self.assertEqual(
            self.document(left, "doc", "one").read_bytes(),
            self.document(right, "doc", "one").read_bytes(),
        )

    def test_input_modes_preserve_content_and_never_hang(self):
        # inline Markdown
        code, out, _ = self.make("note", "-n", "# Inline heading\n\nSome **bold** text.\n\n- one\n- two")
        self.assertEqual(code, 0, out)
        self.assertIn("Some **bold** text.", self.read("wiki/notes/2026-12-19-inline-heading.md"))
        # inline raw text, via the `new` subcommand
        code, out, _ = self.make("task", "new", "Raw first line\nsecond line")
        self.assertEqual(code, 0, out)
        self.assertIn("second line", self.read("wiki/tasks/TASK-001-raw-first-line.md"))
        # --file (BOM and CRLF are handled)
        source = self.root / "source.md"
        source.write_bytes(b"\xef\xbb\xbf# File task\r\nFile body\r\n")
        code, out, _ = self.make("task", "new", "--file", str(source))
        self.assertEqual(code, 0, out)
        file_text = self.read("wiki/tasks/TASK-002-file-task.md")
        self.assertNotIn("\r", file_text)
        self.assertNotIn("\ufeff", file_text)
        self.assertIn("File body", file_text)
        # --stdin
        with mock.patch("sys.stdin", io.StringIO("# Piped note\nPiped body\n")):
            code, out, _ = self.make("note", "-n", "--stdin")
        self.assertEqual(code, 0, out)
        self.assertIn("Piped body", self.read("wiki/notes/2026-12-19-piped-note.md"))
        # multiline terminal input for the default template
        with mock.patch("sys.stdin", FakeTTY("# Typed task\nTyped body\n")):
            code, out, err = self.make("task", "-n", "--json")
        self.assertEqual(code, 0, err)
        typed = self.read(json.loads(out)["path"])
        self.assertIn("Enter the task", err)
        self.assertNotIn("Goal:", err)
        self.assertIn("Typed body", typed)
        self.assertNotIn("# Typed task", typed)
        # non-TTY with no content fails cleanly instead of consuming piped stdin
        stream = io.StringIO("should not be read")
        before = snapshot(self.root)
        with mock.patch("sys.stdin", stream):
            code, _, err = self.make("task", "new")
        self.assertEqual(code, 2)
        self.assertIn("No input", err)
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(stream.tell(), 0)

    def test_file_stdin_and_tty_inputs_match_for_new_and_dash_n(self):
        source = self.root.parent / "creation-input.md"
        source.write_text("# File title\nFile body\n", encoding="utf-8")
        cases = (
            ("file", ["--file", str(source)], "file-title", None),
            ("stdin", ["--stdin"], "piped-title", lambda: io.StringIO("# Piped title\nPiped body\n")),
            ("tty", [], "typed-title", lambda: FakeTTY("# Typed title\nTyped body\n")),
        )
        for kind in ("note", "task", "explore"):
            left = self.repo(f"{kind}-new-modes")
            right = self.repo(f"{kind}-dashn-modes")
            for mode, options, slug, stream_factory in cases:
                with self.subTest(kind=kind, mode=mode):
                    for root, command in ((left, ["new", *options]), (right, ["-n", *options])):
                        if stream_factory is None:
                            code, out, err = self.cli(root, kind, *command)
                        else:
                            with mock.patch("sys.stdin", stream_factory()):
                                code, out, err = self.cli(root, kind, *command)
                        self.assertEqual(code, 0, err)
                    self.assertEqual(
                        self.document(left, kind, slug).read_bytes(),
                        self.document(right, kind, slug).read_bytes(),
                        (kind, mode),
                    )

    def test_hash_and_plain_first_lines_normalize_identically_per_command(self):
        for kind in ("note", "task", "explore"):
            documents = {}
            for label, command, content in (
                ("new-plain", "new", "Two\nBody line"),
                ("new-hash", "new", "# Two\nBody line"),
                ("dashn-plain", "-n", "Two\nBody line"),
                ("dashn-hash", "-n", "# Two\nBody line"),
            ):
                with self.subTest(kind=kind, variant=label):
                    root = self.repo(f"{kind}-{label}")
                    self.assertEqual(self.cli(root, kind, command, content)[0], 0)
                    documents[label] = self.document(root, kind, "two").read_bytes()
            self.assertEqual(len(set(documents.values())), 1, (kind, documents))

    def test_non_tty_without_content_refuses_without_reading_stdin_for_new_and_dash_n(self):
        for kind in ("note", "task", "explore", "doc"):
            commands = ("-n",) if kind == "doc" else ("new", "-n")
            for command in commands:
                with self.subTest(kind=kind, command=command):
                    stream = io.StringIO("# Piped but not requested\nBody\n")
                    before = snapshot(self.root)
                    with mock.patch("sys.stdin", stream):
                        code, _, err = self.make(kind, command)
                    self.assertEqual(code, 2, err)
                    self.assertIn("No input", err)
                    self.assertEqual(stream.tell(), 0)
                    self.assertEqual(snapshot(self.root), before)

    def test_configured_default_template_with_sections_keeps_multiline_input(self):
        run("config", "set", "documents.tasks.default_template", "bug")
        stdin = FakeTTY("# Default task\nBody text\n")
        with mock.patch("sys.stdin", stdin):
            code, out, err = self.make("task", "-n", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertIn("Enter the task", err)
        for prompt in ("Title:", "Summary:", "Goal:"):
            self.assertNotIn(prompt, err)
        self.assertEqual((data["title"], data["title_source"]), ("Default task", "heading"))
        self.assertIn("Body text", self.read(data["path"]))

    def test_template_prompts_are_skipped_for_every_explicit_content_source(self):
        source = self.root.parent / "template-input.md"
        source.write_text("# From file\nFile body\n", encoding="utf-8")
        cases = (
            ("inline", ["task", "new", "# From inline\nInline body", "--template", "bug"], FakeTTY("SHOULD NOT BE READ\n"), "Inline body", 0),
            ("file", ["task", "new", "--file", str(source), "--template", "bug"], FakeTTY("SHOULD NOT BE READ\n"), "File body", 0),
            ("stdin", ["task", "-n", "--stdin", "--template", "bug"], FakeTTY("# From stdin\nStdin body\n"), "Stdin body", None),
        )
        for label, argv, stream, body, expected_pos in cases:
            with self.subTest(source=label):
                with mock.patch("sys.stdin", stream):
                    code, out, err = self.cli(self.root, *argv, "--json")
                self.assertEqual(code, 0, err)
                for prompt in ("Title:", "Summary:", "Steps to Reproduce:"):
                    self.assertNotIn(prompt, err)
                if expected_pos is not None:
                    self.assertEqual(stream.tell(), expected_pos)
                self.assertIn(body, self.read(json.loads(out)["path"]))

    def test_doc_dash_n_explicit_template_prompts_on_tty_and_refuses_non_tty(self):
        templates = self.root / "wiki/templates/docs"
        templates.mkdir(parents=True, exist_ok=True)
        (templates / "design.md").write_text(
            '---\ntitle: "{title}"\n---\n# {title}\n\n## Scope\n{body}\n\n## Risks\n', encoding="utf-8"
        )
        stdin = FakeTTY("Design doc\nScope answer\nRisk answer\n")
        with mock.patch("sys.stdin", stdin):
            code, out, err = self.make("doc", "-n", "--template", "design", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        text = self.read(data["path"])
        self.assertEqual((data["title"], data["title_source"]), ("Design doc", "explicit"))
        self.assertIn("## Scope\n\nScope answer", text)
        self.assertIn("## Risks\n\nRisk answer", text)
        for prompt in ("Title: ", "Scope: ", "Risks: "):
            self.assertIn(prompt, err)
        stream = io.StringIO("piped but not requested\n")
        before = snapshot(self.root)
        with mock.patch("sys.stdin", stream):
            code, _, err = self.make("doc", "-n", "--template", "design")
        self.assertEqual(code, 2, err)
        self.assertIn("No input", err)
        self.assertNotIn("Title:", err)
        self.assertEqual(stream.tell(), 0)
        self.assertEqual(snapshot(self.root), before)

    def test_explicit_title_keeps_the_body_as_written(self):
        code, _, _ = self.make("note", "-n", "# Real heading\nBody line", "--title", "Custom title")
        self.assertEqual(code, 0)
        text = self.read("wiki/notes/2026-12-19-custom-title.md")
        self.assertIn('title: "Custom title"', text)
        self.assertIn("# Real heading\nBody line", text)
        code, out, _ = self.make("task", "new", "# Real heading\nBody line", "--title", "Custom task", "--json")
        self.assertEqual(code, 0, out)
        task = self.read(json.loads(out)["path"])
        self.assertIn('title: "Custom task"', task)
        self.assertIn("# Real heading\nBody line", task)
        code, out, _ = self.make("explore", "-n", "# Real heading\nBody line", "--title", "Custom explore", "--json")
        self.assertEqual(code, 0, out)
        explored = self.read(json.loads(out)["path"])
        self.assertIn('title: "Custom explore"', explored)
        self.assertIn("# Real heading\nBody line", explored)
        code, out, _ = self.make("doc", "-n", "# Real heading\nBody line", "--title", "Custom doc", "--json")
        self.assertEqual(code, 0, out)
        doc = self.read(json.loads(out)["path"])
        self.assertIn('title: "Custom doc"', doc)
        self.assertIn("# Real heading\nBody line", doc)

    def test_configured_prefix_privacy_and_options_on_new(self):
        run("config", "set", "tasks.prefix", "BUG")
        run("config", "set", "documents.notes.private", "false")
        run("config", "set", "documents.notes.auto_index", "true")
        code, out, _ = self.make("task", "new", "Bug fix", "--json")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertEqual((data["id"], data["private"], data["indexed"]), ("BUG-001", False, True))
        self.assertTrue((self.root / "wiki/tasks/BUG-001-bug-fix.md").exists())
        code, out, _ = self.make("notes", "new", "Shared note", "--json")
        self.assertEqual(code, 0, out)
        note = json.loads(out)
        self.assertEqual((note["private"], note["indexed"]), (False, True))
        self.assertIn("shared-note", self.read("wiki/notes/notes-index.md"))
        # every capture option is accepted by `new`, unified with `-n`
        code, out, _ = self.make(
            "task", "new", "Body under title", "--title", "Chosen", "--template", "feature",
            "--tag", "alpha", "--priority", "high", "--prefix", "FEAT", "--filename", "custom.md",
            "--no-index", "--public", "--dry-run", "--json",
        )
        self.assertEqual(code, 0, out)
        preview = json.loads(out)
        self.assertEqual(
            (preview["id"], preview["title"], preview["path"], preview["template"], preview["private"], preview["indexed"]),
            ("FEAT-002", "Chosen", "wiki/tasks/custom.md", "feature", False, False),
        )
        self.assertTrue(preview["dry_run"])
        self.assertFalse((self.root / "wiki/tasks/custom.md").exists())

    def test_template_sections_prompt_title_first_and_fill_sections(self):
        stdin = prompt_input(
            "Fix parser", "Crashes on empty input.", "", "Parses input", "Crashes",
            "No crash", "unit tests pass", "fixed",
        )
        with mock.patch("sys.stdin", stdin):
            code, out, err = self.make("task", "new", "--template", "bug", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        text = self.read(data["path"])
        self.assertEqual((data["title"], data["title_source"]), ("Fix parser", "explicit"))
        self.assertIn("# Fix parser", text)
        self.assertIn("## Summary\n\nCrashes on empty input.", text)
        self.assertIn("## Expected Behavior\n\nParses input", text)
        self.assertIn("## Actual Behavior\n\nCrashes", text)
        self.assertIn("## Acceptance Criteria\n\nNo crash", text)
        self.assertIn("## Validation\n\nunit tests pass", text)
        self.assertIn("## Result\n\nfixed", text)
        self.assertRegex(text, r"## Steps to Reproduce\n\n## Expected Behavior")
        for prompt in ("Title: ", "Summary: ", "Steps to Reproduce: ", "Acceptance Criteria: "):
            self.assertIn(prompt, err)

    def test_title_prompt_is_skipped_with_explicit_title_and_blank_section_stays_blank(self):
        stdin = prompt_input("Alice", "", "Discussed the roadmap.", "Ship it", "Follow up")
        with mock.patch("sys.stdin", stdin):
            code, out, err = self.make(
                "note", "-n", "--template", "meeting", "--title", "Weekly sync", "--json",
            )
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        text = self.read(data["path"])
        self.assertNotIn("Title:", err)
        self.assertIn("Attendees:", err)
        self.assertEqual(data["title"], "Weekly sync")
        self.assertIn("## Attendees\n\nAlice", text)
        self.assertRegex(text, r"## Agenda\n\n## Notes\n\nDiscussed the roadmap\.")
        self.assertIn("## Decisions\n\nShip it", text)
        self.assertIn("## Action Items\n\nFollow up", text)

    def test_content_supplied_skips_template_prompts(self):
        stdin = FakeTTY("SHOULD NOT BE READ\n")
        with mock.patch("sys.stdin", stdin):
            code, out, err = self.make(
                "task", "-n", "# Fix parser\nCrashes on empty input.", "--template", "bug", "--json",
            )
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        text = self.read(data["path"])
        self.assertNotIn("Title:", err)
        self.assertNotIn("Summary:", err)
        self.assertEqual(stdin.tell(), 0)
        self.assertIn("## Summary\n\nCrashes on empty input.", text)

    def test_explicit_template_without_content_refuses_non_tty(self):
        cases = (
            ("task", "new", "bug"),
            ("task", "-n", "bug"),
            ("note", "new", "meeting"),
            ("note", "-n", "meeting"),
        )
        for kind, command, template in cases:
            with self.subTest(kind=kind, command=command):
                stream = io.StringIO("# Piped but not requested\nBody\n")
                before = snapshot(self.root)
                with mock.patch("sys.stdin", stream):
                    code, _, err = self.make(kind, command, "--template", template)
                self.assertEqual(code, 2, err)
                self.assertIn("No input", err)
                self.assertNotIn("Title:", err)
                self.assertEqual(stream.tell(), 0)
                self.assertEqual(snapshot(self.root), before)

    def test_template_without_section_headings_falls_back_to_multiline_input(self):
        templates = self.root / "wiki/templates/notes"
        templates.mkdir(parents=True, exist_ok=True)
        (templates / "plain.md").write_text("---\ntype: note\n---\n# {title}\n", encoding="utf-8")
        stdin = FakeTTY("# Typed title\n\nTyped body\n")
        with mock.patch("sys.stdin", stdin):
            code, out, err = self.make("note", "-n", "--template", "plain", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        text = self.read(data["path"])
        self.assertIn("Enter the note", err)
        self.assertNotIn("Title:", err)
        self.assertEqual(data["title"], "Typed title")
        self.assertEqual(text.count("# Typed title"), 1)
        self.assertIn("Typed body", text)

    def test_default_template_without_flag_keeps_multiline_input(self):
        stdin = FakeTTY("# Default task\nBody text\n")
        with mock.patch("sys.stdin", stdin):
            code, out, err = self.make("task", "-n", "--json")
        self.assertEqual(code, 0, err)
        text = self.read(json.loads(out)["path"])
        self.assertIn("Enter the task", err)
        self.assertNotIn("Goal:", err)
        self.assertIn("Body text", text)

    def test_long_first_line_is_truncated_for_the_title_and_kept_in_the_body(self):
        """A long first line is only a truncated title, so the full line stays in the body."""
        long_line = ("Detailed context for the document " * 6).strip()
        second = "Second body line."
        self.assertGreater(len(long_line), 120)
        # A stem with no humanizable text falls through to the first-line title source.
        source = self.root.parent / "_.md"
        source.write_text(long_line + "\n" + second + "\n", encoding="utf-8")
        for kind in ("note", "task", "explore"):
            cases = (
                ("inline", ["-n", long_line + "\n" + second], io.StringIO("")),
                ("stdin", ["-n", "--stdin"], io.StringIO(long_line + "\n" + second + "\n")),
                ("file", ["-n", "--file", str(source)], io.StringIO("")),
            )
            for mode, options, stdin in cases:
                with self.subTest(kind=kind, mode=mode):
                    root = self.repo(f"longline-{kind}-{mode}")
                    with mock.patch("sys.stdin", stdin):
                        code, out, err = self.cli(root, kind, *options, "--json")
                    self.assertEqual(code, 0, err)
                    data = json.loads(out)
                    self.assertEqual(data["title_source"], "first-line")
                    self.assertLessEqual(len(data["title"]), 80)
                    self.assertTrue(long_line.startswith(data["title"]))
                    text = (root / data["path"]).read_text(encoding="utf-8")
                    self.assertIn(long_line, text)
                    self.assertIn(second, text)

    def test_long_h1_is_truncated_for_the_title_and_kept_in_the_body(self):
        heading = "# " + ("Detailed heading text " * 8).strip()
        self.assertGreater(len(heading) - 2, 120)
        for kind in ("note", "task", "explore"):
            with self.subTest(kind=kind):
                root = self.repo(f"longheading-{kind}")
                code, out, err = self.cli(root, kind, "-n", heading + "\nBody line.", "--json")
                self.assertEqual(code, 0, err)
                data = json.loads(out)
                self.assertEqual(data["title_source"], "heading")
                self.assertLessEqual(len(data["title"]), 120)
                text = (root / data["path"]).read_text(encoding="utf-8")
                self.assertIn(heading, text)
                self.assertIn("Body line.", text)


if __name__ == "__main__":
    unittest.main()
