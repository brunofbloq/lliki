"""P0 item 1: the non-interactive guard for agents and scripts.

``LLIKI_NO_INPUT=1`` and ``--non-interactive`` make every interactive prompt
path fail fast with an actionable error while explicit input keeps working.
"""
from __future__ import annotations

import io
import json
import os
from unittest import mock
from contextlib import redirect_stderr, redirect_stdout

from lliki.cli import main
from lliki.core.creation import CreateOptions, create, read_tty_text

try:
    from wp03_support import IsolatedHome, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, snapshot

GUARD_ENV = {"LLIKI_NO_INPUT": "1"}


class FakeTTY(io.StringIO):
    def isatty(self) -> bool:
        return True


def run_tty(argv, *, answers: str = "", env=None):
    """Run ``main`` as if both stdin and stdout were a terminal."""
    out, err = FakeTTY(), io.StringIO()
    stdin = FakeTTY(answers)
    environment = {"LLIKI_NO_UPDATE_CHECK": "1", "LLIKI_NO_INPUT": ""}
    environment.update(env or {})
    with mock.patch.dict(os.environ, environment), mock.patch("sys.stdin", stdin), \
            redirect_stdout(out), redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as exc:  # argparse usage errors
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue(), stdin


class NonInteractiveGuardTests(IsolatedHome):
    def repo(self, name: str):
        root = self.root.parent / name
        root.mkdir()
        return root

    def test_creation_raw_input_fails_fast_without_tty_read(self):
        guards = (
            (("note", "-n"), (), GUARD_ENV, "LLIKI_NO_INPUT=1"),
            (("task", "new"), (), GUARD_ENV, "LLIKI_NO_INPUT=1"),
            (("explore", "-n"), (), GUARD_ENV, "LLIKI_NO_INPUT=1"),
            (("note", "-n"), ("--non-interactive",), {}, "--non-interactive"),
            (("task", "new"), ("--non-interactive",), {}, "--non-interactive"),
            (("task", "-n"), ("--non-interactive",), {}, "--non-interactive"),
        )
        for argv, flag, env, label in guards:
            with self.subTest(command=argv, guard=label):
                before = snapshot(self.root)
                code, out, err, stream = run_tty(
                    [*argv, *flag, "--root", str(self.root)],
                    answers="SHOULD NOT BE READ\n", env=env,
                )
                self.assertEqual(code, 2, out + err)
                self.assertIn(label, err)
                self.assertIn("inline text", err)
                self.assertIn("--file", err)
                self.assertIn("--stdin", err)
                self.assertNotIn("Enter the", err)
                self.assertEqual(stream.tell(), 0)
                self.assertEqual(snapshot(self.root), before)

    def test_template_prompts_fail_fast_with_guard(self):
        guards = (
            (GUARD_ENV, "LLIKI_NO_INPUT=1", ()),
            ({}, "--non-interactive", ("--non-interactive",)),
        )
        for env, label, flag in guards:
            for argv in (("task", "new", "--template", "bug"), ("task", "-n", "--template", "bug")):
                with self.subTest(argv=argv, guard=label):
                    before = snapshot(self.root)
                    code, out, err, stream = run_tty(
                        [*argv, *flag, "--root", str(self.root)],
                        answers="Fix parser\nSummary\nSHOULD NOT BE READ\n", env=env,
                    )
                    self.assertEqual(code, 2, out + err)
                    self.assertIn(label, err)
                    self.assertIn("--file", err)
                    self.assertIn("--stdin", err)
                    self.assertNotIn("Title:", err)
                    self.assertEqual(stream.tell(), 0)
                    self.assertEqual(snapshot(self.root), before)

    def test_explicit_input_is_unaffected_by_the_guard(self):
        # inline text
        code, out, err, _ = run_tty(
            ["note", "-n", "# Guard inline\nInline body", "--json", "--root", str(self.root)], env=GUARD_ENV
        )
        self.assertEqual(code, 0, out + err)
        self.assertIn("Inline body", self.read(json.loads(out)["path"]))
        # inline text via `new` and --non-interactive
        code, out, err, _ = run_tty(
            ["task", "new", "# Guard raw\nRaw body", "--non-interactive", "--json", "--root", str(self.root)],
            env=GUARD_ENV,
        )
        self.assertEqual(code, 0, out + err)
        self.assertIn("Raw body", self.read("wiki/tasks/TASK-001-guard-raw.md"))
        # --file
        source = self.root.parent / "guard-source.md"
        source.write_text("# Guard file\nFile body\n", encoding="utf-8")
        code, out, err, _ = run_tty(
            ["task", "new", "--file", str(source), "--non-interactive", "--json", "--root", str(self.root)],
            env=GUARD_ENV,
        )
        self.assertEqual(code, 0, out + err)
        self.assertIn("File body", self.read("wiki/tasks/TASK-002-guard-file.md"))
        # --stdin
        code, out, err, _ = run_tty(
            ["note", "-n", "--stdin", "--json", "--root", str(self.root)],
            answers="# Guard stdin\nPiped body\n", env=GUARD_ENV,
        )
        self.assertEqual(code, 0, out + err)
        self.assertIn("Piped body", self.read(json.loads(out)["path"]))
        # explicit content with --template never prompts
        code, out, err, stream = run_tty(
            ["task", "new", "# Guard template\nTemplate body", "--template", "bug", "--json",
             "--non-interactive", "--root", str(self.root)],
            answers="SHOULD NOT BE READ\n", env=GUARD_ENV,
        )
        self.assertEqual(code, 0, out + err)
        self.assertEqual(stream.tell(), 0)
        self.assertNotIn("Title:", err)
        self.assertIn("Template body", self.read("wiki/tasks/TASK-003-guard-template.md"))
        # --file via `-n` and --stdin via `new` are explicit and keep working under the guard.
        code, out, err, _ = run_tty(
            ["note", "-n", "--file", str(source), "--json", "--non-interactive", "--root", str(self.root)],
            env=GUARD_ENV,
        )
        self.assertEqual(code, 0, out + err)
        self.assertIn("File body", self.read(json.loads(out)["path"]))
        code, out, err, _ = run_tty(
            ["task", "new", "--stdin", "--json", "--non-interactive", "--root", str(self.root)],
            answers="# Guard stdin new\nStdin body\n", env=GUARD_ENV,
        )
        self.assertEqual(code, 0, out + err)
        self.assertIn("Stdin body", self.read(json.loads(out)["path"]))

    def test_init_custom_menu_fails_fast_under_env_guard(self):
        root = self.repo("guard-init")
        code, out, err, stream = run_tty(
            ["init", "--root", str(root)], answers="2\n\nn\ny\n", env=GUARD_ENV
        )
        self.assertEqual(code, 2, out + err)
        self.assertIn("LLIKI_NO_INPUT=1", err)
        self.assertIn("--yes", err)
        self.assertIn("--non-interactive", err)
        self.assertEqual(stream.tell(), 0)
        self.assertEqual(snapshot(root), {})
        # --default still asks for confirmation on a TTY: the guard refuses that too.
        code, out, err, stream = run_tty(
            ["init", "--root", str(root), "--default"], answers="y\n", env=GUARD_ENV
        )
        self.assertEqual(code, 2, out + err)
        self.assertIn("LLIKI_NO_INPUT=1", err)
        self.assertEqual(snapshot(root), {})

    def test_init_noninteractive_flags_keep_working_under_env_guard(self):
        for name, argv in (
            ("guard-init-flag", ["init", "--non-interactive"]),
            ("guard-init-yes", ["init", "--yes"]),
            ("guard-init-default-yes", ["init", "--default", "--yes"]),
        ):
            with self.subTest(argv=argv):
                root = self.repo(name)
                code, out, err, stream = run_tty([*argv, "--root", str(root)], env=GUARD_ENV)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(stream.tell(), 0)
                self.assertTrue((root / "wiki" / "wiki-index.md").is_file())

    def test_update_never_prompts_under_guard(self):
        code, out, err, stream = run_tty(["update", "--root", str(self.root)], env=GUARD_ENV)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(stream.tell(), 0)

    def test_templates_sync_fails_fast_without_confirmation_and_yes_still_works(self):
        path = self.root / "AGENTS.md"
        text = path.read_text(encoding="utf-8")
        stale = text.replace(
            "This section is the stable repository-wide contract for coding agents.",
            "STALE managed section",
        )
        self.assertNotEqual(stale, text)
        path.write_text(stale, encoding="utf-8")
        guards = (
            ((), GUARD_ENV, "LLIKI_NO_INPUT=1"),
            (("--non-interactive",), {}, "--non-interactive"),
        )
        for flag, env, label in guards:
            with self.subTest(guard=label):
                before = snapshot(self.root)
                code, out, err, stream = run_tty(
                    ["templates", "sync", *flag, "--root", str(self.root)],
                    answers="y\n", env=env,
                )
                self.assertEqual(code, 2, out + err)
                self.assertIn(label, err)
                self.assertIn("--yes", err)
                self.assertEqual(stream.tell(), 0)
                self.assertEqual(snapshot(self.root), before)
                self.assertIn("STALE managed section", path.read_text(encoding="utf-8"))
        code, out, err, stream = run_tty(
            ["templates", "sync", "--yes", "--root", str(self.root)], env=GUARD_ENV
        )
        self.assertEqual(code, 0, out + err)
        self.assertEqual(stream.tell(), 0)
        self.assertNotIn("STALE managed section", path.read_text(encoding="utf-8"))

    def test_templates_new_paste_guard_and_explicit_sources(self):
        root = self.root
        guards = (
            ((), GUARD_ENV, "LLIKI_NO_INPUT=1"),
            (("--non-interactive",), {}, "--non-interactive"),
        )
        for flag, env, label in guards:
            with self.subTest(guard=label):
                before = snapshot(root)
                code, out, err, stream = run_tty(
                    ["templates", "new", "note", "guarded", "--paste", *flag, "--repo", "--root", str(root)],
                    answers="SHOULD NOT BE READ\n", env=env,
                )
                self.assertEqual(code, 2, out + err)
                self.assertIn(label, err)
                self.assertIn("--file", err)
                self.assertIn("--stdin", err)
                self.assertEqual(stream.tell(), 0)
                self.assertEqual(snapshot(root), before)
        source = root.parent / "template-source.md"
        source.write_text("---\ntype: note\n---\n# {title}\n", encoding="utf-8")
        code, out, err, _ = run_tty(
            ["templates", "new", "note", "from-file", "--file", str(source), "--repo", "--root", str(root)],
            env=GUARD_ENV,
        )
        self.assertEqual(code, 0, out + err)
        self.assertTrue((root / "wiki" / "templates" / "notes" / "from-file.md").is_file())
        code, out, err, _ = run_tty(
            ["templates", "new", "note", "from-stdin", "--stdin", "--repo", "--root", str(root)],
            answers="---\ntype: note\n---\n# {title}\n", env=GUARD_ENV,
        )
        self.assertEqual(code, 0, out + err)
        self.assertTrue((root / "wiki" / "templates" / "notes" / "from-stdin.md").is_file())
        # Without --paste there is no prompt; the scaffold still works.
        code, out, err, stream = run_tty(
            ["templates", "new", "note", "scaffold", "--repo", "--root", str(root)], env=GUARD_ENV
        )
        self.assertEqual(code, 0, out + err)
        self.assertEqual(stream.tell(), 0)
        self.assertTrue((root / "wiki" / "templates" / "notes" / "scaffold.md").is_file())

    def test_append_and_notes_append_guards_and_explicit_input(self):
        # A task target and a note target, both created with explicit input.
        code, out, err = self.make("task", "-n", "# Guard append\nBody")
        self.assertEqual(code, 0, out + err)
        code, out, err = self.make("note", "-n", "# Guard note\nBody", "--filename", "guard-note.md", "--public")
        self.assertEqual(code, 0, out + err)
        note_path = self.root / "wiki" / "notes" / "guard-note.md"

        for flag, env, label in (
            ((), GUARD_ENV, "LLIKI_NO_INPUT=1"),
            (("--non-interactive",), {}, "--non-interactive"),
        ):
            with self.subTest(guard=label, command="append"):
                before = snapshot(self.root)
                code, out, err, stream = run_tty(
                    ["append", "TASK-001", *flag, "--root", str(self.root)],
                    answers="SHOULD NOT BE READ\n", env=env,
                )
                self.assertEqual(code, 2, out + err)
                self.assertIn(label, err)
                self.assertIn("--file", err)
                self.assertIn("--stdin", err)
                self.assertEqual(stream.tell(), 0)
                self.assertEqual(snapshot(self.root), before)
            with self.subTest(guard=label, command="notes append"):
                before = snapshot(self.root)
                code, out, err, stream = run_tty(
                    ["notes", "append", "guard-note", *flag, "--root", str(self.root)],
                    answers="SHOULD NOT BE READ\n", env=env,
                )
                self.assertEqual(code, 2, out + err)
                self.assertIn(label, err)
                self.assertIn("--file", err)
                self.assertEqual(stream.tell(), 0)
                self.assertEqual(snapshot(self.root), before)

        # Explicit inline, --file and `--file -` keep working with the guard active.
        code, out, err, _ = run_tty(
            ["append", "TASK-001", "Inline append", "--root", str(self.root)], env=GUARD_ENV
        )
        self.assertEqual(code, 0, out + err)
        self.assertIn("Inline append", self.read("wiki/tasks/TASK-001-guard-append.md"))
        source = self.root.parent / "append-source.md"
        source.write_text("File append", encoding="utf-8")
        code, out, err, _ = run_tty(
            ["append", "TASK-001", "--file", str(source), "--root", str(self.root)], env=GUARD_ENV
        )
        self.assertEqual(code, 0, out + err)
        self.assertIn("File append", self.read("wiki/tasks/TASK-001-guard-append.md"))
        code, out, err, _ = run_tty(
            ["notes", "append", "guard-note", "--file", "-", "--root", str(self.root)],
            answers="Piped note append\n", env=GUARD_ENV,
        )
        self.assertEqual(code, 0, out + err)
        self.assertIn("Piped note append", note_path.read_text(encoding="utf-8"))

    def test_direct_helpers_and_tty_prompt_refuse_under_guard(self):
        before = snapshot(self.root)
        tty = FakeTTY("SHOULD NOT BE READ\n")
        with mock.patch.dict(os.environ, GUARD_ENV):
            with self.assertRaises(ValueError) as caught:
                create(self.root, CreateOptions(kind="note"), stdin=tty, interactive=True)
            self.assertIn("LLIKI_NO_INPUT=1", str(caught.exception))
            self.assertEqual(tty.tell(), 0)
            with self.assertRaises(ValueError) as caught:
                read_tty_text("Enter: ", tty)
            self.assertIn("LLIKI_NO_INPUT=1", str(caught.exception))
            self.assertEqual(tty.tell(), 0)
        with mock.patch.dict(os.environ, {"LLIKI_NO_INPUT": ""}):
            with self.assertRaises(ValueError) as caught:
                create(self.root, CreateOptions(kind="note"), stdin=tty, interactive=True, non_interactive=True)
            self.assertIn("--non-interactive", str(caught.exception))
            self.assertEqual(tty.tell(), 0)
            with self.assertRaises(ValueError) as caught:
                create(
                    self.root,
                    CreateOptions(kind="task", template="bug"),
                    stdin=tty,
                    interactive=True,
                    non_interactive=True,
                )
            self.assertIn("--non-interactive", str(caught.exception))
            self.assertEqual(tty.tell(), 0)
        self.assertEqual(snapshot(self.root), before)
