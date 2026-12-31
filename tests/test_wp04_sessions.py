"""Raw-session linking in context exports (`--session`, `-b`)."""
import json
import os
import runpy
import unittest
from unittest import mock
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from lliki.core import contextexport

try:
    from wp03_support import IsolatedHome, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, snapshot


SESSION_LINES = [
    '{"role":"user","prompt_id":"PROMPT-0001","text":"start alpha"}\n',
    '{"role":"assistant","prompt_id":"11111111-2222-3333-4444-555555555555","text":"constraint WATCHDOG_LIMIT_3 BETA_TEXT"}\n',
    '{"role":"user","text":"please apply the pending retry diff GAMMA_TEXT"}\n',
    '{"role":"assistant","text":"done END_MARKER"}\n',
]
SESSION_TEXT = "".join(SESSION_LINES)


def _write_exact(path, text):
    path.write_bytes(text.encode("utf-8"))


class SessionContextTests(IsolatedHome):
    def setUp(self):
        super().setUp()
        self.source = self.root.parent.resolve() / "raw-session.jsonl"
        _write_exact(self.source, SESSION_TEXT)
        self.args = ("context", "--session", str(self.source))

    @staticmethod
    def session_item(out):
        sessions = [item for item in json.loads(out)["items"] if item["kind"] == "session"]
        if len(sessions) != 1:
            raise AssertionError("expected exactly one session item, got %r" % (sessions,))
        return sessions[0]

    def test_whole_session_verbatim_basename_only_and_read_only(self):
        self.source.write_bytes("\ufeff  café\r\n~~~~\nlast  \n\n".encode())
        original = self.source.read_bytes().decode("utf-8")
        before = snapshot(self.root.parent)
        code, out, err = self.make(*self.args, "--format", "json", "--max-tokens", "0")
        self.assertEqual(code, 0, err)
        item = self.session_item(out)
        self.assertEqual(item["content"], original)
        self.assertEqual(item["path"], self.source.name)
        self.assertEqual(item["title"], self.source.name)
        self.assertEqual(item["selection"], ["session"])
        self.assertEqual(item["visibility"], "private")
        self.assertEqual(item["start_line"], 1)
        self.assertEqual(item["revision"], {})
        self.assertEqual(item["id"], "")
        self.assertNotIn(str(self.source.parent), out)
        code, out, err = self.make(*self.args, "--max-tokens", "0")
        self.assertEqual(code, 0, err)
        self.assertIn(original, out)
        self.assertEqual(snapshot(self.root.parent), before)

    def test_pointer_uuid_and_distinctive_text_slice_to_eof(self):
        code, out, err = self.make(
            *self.args, "-b", "11111111-2222-3333-4444-555555555555",
            "--format", "json", "--max-tokens", "0",
        )
        self.assertEqual(code, 0, err)
        item = self.session_item(out)
        self.assertEqual(item["content"], "".join(SESSION_LINES[1:]))
        self.assertEqual(item["start_line"], 2)

        code, out, err = self.make(
            *self.args, "-b", "GAMMA_TEXT", "--format", "json", "--max-tokens", "0",
        )
        self.assertEqual(code, 0, err)
        item = self.session_item(out)
        self.assertEqual(item["content"], "".join(SESSION_LINES[2:]))
        self.assertEqual(item["start_line"], 3)

    def test_pointer_numeric_line_fallback_with_text_precedence(self):
        _write_exact(self.source, "alpha\nbeta\ngamma\ndelta\n")
        code, out, err = self.make(*self.args, "-b", "3", "--format", "json", "--max-tokens", "0")
        self.assertEqual(code, 0, err)
        item = self.session_item(out)
        self.assertEqual(item["content"], "gamma\ndelta\n")
        self.assertEqual(item["start_line"], 3)

        # A literal text match wins over the 1-based line-number fallback.
        _write_exact(self.source, "first\nsecond\ncontains code 2 here\nfourth\n")
        code, out, err = self.make(*self.args, "-b", "2", "--format", "json", "--max-tokens", "0")
        self.assertEqual(code, 0, err)
        item = self.session_item(out)
        self.assertEqual(item["content"], "contains code 2 here\nfourth\n")
        self.assertEqual(item["start_line"], 3)

    def test_pointer_ambiguity_lists_candidate_lines(self):
        _write_exact(self.source, "one REPEAT\ntwo\nthree REPEAT\nfour\n")
        code, out, err = self.make(*self.args, "-b", "REPEAT")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("ambiguous", err)
        self.assertIn("1, 3", err)

    def test_pointer_no_match_errors(self):
        _write_exact(self.source, "alpha\nbeta\n")
        for pointer in ("missing-pointer", "99", "0"):
            with self.subTest(pointer=pointer):
                code, out, err = self.make(*self.args, "-b", pointer)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("matched no line", err)
                self.assertIn("1-based line number", err)

    def test_pointer_requires_session(self):
        for argv in (("context", "-b", "1"), ("context", "--format", "json", "-b", "1")):
            with self.subTest(argv=argv):
                code, out, err = self.make(*argv)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("--session", err)

    def test_invalid_session_paths_and_inputs(self):
        base = self.root.parent.resolve()
        directory = base / "session-dir"
        directory.mkdir()
        missing = base / "missing-session.jsonl"
        traversal = str(self.root / ".." / self.source.name)
        for path in (directory, missing, traversal, "//server/share/session.jsonl"):
            with self.subTest(path=path):
                code, out, err = self.make("context", "--session", str(path))
                self.assertEqual((code, out), (2, ""))
        bad = base / "input-case"
        for raw in (b"", b"   \n\t", b"\xff", b"abc\0", b"\x01", b"\xc3\x28"):
            with self.subTest(size=len(raw), raw=raw):
                bad.write_bytes(raw)
                code, out, err = self.make("context", "--session", str(bad))
                self.assertEqual((code, out), (2, ""))
        with mock.patch.object(contextexport, "MAX_SESSION_BYTES", 16):
            ok = base / "limit-ok.jsonl"
            ok.write_bytes(b"0123456789abcdef")
            too = base / "limit-too.jsonl"
            too.write_bytes(b"0123456789abcdefg")
            code, out, err = self.make(
                "context", "--session", str(ok), "--format", "json", "--max-tokens", "0"
            )
            self.assertEqual(code, 0, err)
            code, out, err = self.make("context", "--session", str(too))
            self.assertEqual((code, out), (2, ""))
            self.assertIn("exceeds", err)

    def test_session_without_include_private_and_private_wiki_stays_excluded(self):
        private = self.root / "wiki" / "docs" / "secret-session.md"
        _write_exact(
            private,
            '---\ntitle: "Secret session"\ntype: docs\nprivate: true\n---\n\n# Secret session\n\nPRIVATE_WIKI_MARKER\n',
        )
        self.assertEqual(self.make("task", "-n", "Session handover")[0], 0)
        code, out, err = self.make(
            *self.args, "--task", "TASK-001", "--include", "wiki/docs/secret-session.md",
            "--format", "json", "--max-tokens", "0",
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(self.session_item(out)["content"], SESSION_TEXT)
        self.assertNotIn("PRIVATE_WIKI_MARKER", out)
        self.assertNotIn("secret-session", out)
        code, out, err = self.make(
            *self.args, "--task", "TASK-001", "--include", "wiki/docs/secret-session.md",
            "--include-private", "--format", "json", "--max-tokens", "0",
        )
        self.assertEqual(code, 0, err)
        self.assertIn("PRIVATE_WIKI_MARKER", out)

    def test_markdown_privacy_note_mentions_selected_session_file(self):
        code, out, err = self.make(*self.args, "--format", "markdown", "--max-tokens", "0")
        self.assertEqual(code, 0, err)
        self.assertIn(
            "- Private wiki content is excluded unless `--include-private` was given; "
            "the explicitly selected session file is included verbatim; "
            "stale documents unless requested.",
            out,
        )
        self.assertNotIn(
            "- Private content is excluded unless `--include-private` was given;", out
        )
        self.assertIn(SESSION_TEXT, out)

    def test_markdown_privacy_note_without_session_is_unchanged(self):
        code, out, err = self.make("context", "--format", "markdown", "--max-tokens", "0")
        self.assertEqual(code, 0, err)
        self.assertIn(
            "- Private content is excluded unless `--include-private` was given; "
            "stale documents unless requested.",
            out,
        )
        self.assertNotIn("explicitly selected session file", out)

    def test_session_inside_raw_sessions_folder_is_allowed(self):
        raw = self.root / "wiki" / "raw" / "sessions" / "manual" / "session.jsonl"
        raw.parent.mkdir(parents=True, exist_ok=True)
        _write_exact(raw, SESSION_TEXT)
        code, out, err = self.make("context", "--session", str(raw), "--format", "json", "--max-tokens", "0")
        self.assertEqual(code, 0, err)
        item = self.session_item(out)
        self.assertEqual(item["path"], "session.jsonl")
        self.assertEqual(item["content"], SESSION_TEXT)
        self.assertNotIn(str(self.root), out)

    def test_ranked_items_yield_then_mandatory_overflow_refuses(self):
        self.assertEqual(self.make("task", "-n", "Driver retry")[0], 0)
        self.assertEqual(self.make("decisions", "new", "--title", "Driver retry")[0], 0)
        args = (*self.args, "--task", "TASK-001", "--format", "json")
        code, out, err = self.make(*args)
        self.assertEqual(code, 0, err)
        items = json.loads(out)["items"]
        mandatory = [i for i in items if "ranked" not in i["selection"]]
        self.assertTrue(any(i["kind"] == "session" for i in mandatory))
        self.assertLess(len(mandatory), len(items))
        limit = 400 + sum(i["tokens"] for i in mandatory)
        code, out, err = self.make(*args, "--max-tokens", str(limit))
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["items"], mandatory)
        code, out, err = self.make(*args, "--max-tokens", str(limit - 1))
        self.assertEqual((code, out), (2, ""))
        self.assertIn(str(limit), err)
        self.assertIn("increase --max-tokens", err)

    def test_zero_budget_disables_budget_and_never_truncates_session(self):
        self.assertEqual(self.make("task", "-n", "Driver retry")[0], 0)
        code, out, err = self.make(
            *self.args, "--task", "TASK-001", "--format", "json", "--max-tokens", "0"
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["budget"]["max_tokens"], 0)
        self.assertFalse(data["budget"]["truncated"])
        self.assertFalse(any(o["reason"] == "token-budget" for o in data["omitted"]))
        session = [i for i in data["items"] if i["kind"] == "session"][0]
        self.assertEqual(session["content"], SESSION_TEXT)
        self.assertFalse(session["truncated"])

    def test_optional_max_tokens_defaults_to_6000_without_flag(self):
        self.assertEqual(self.make("task", "-n", "Session default budget")[0], 0)
        code, out, err = self.make(*self.args, "--task", "TASK-001", "--format", "json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["budget"]["max_tokens"], contextexport.DEFAULT_MAX_TOKENS)
        self.assertEqual(data["budget"]["max_tokens"], 6000)
        session = self.session_item(out)
        self.assertEqual(session["content"], SESSION_TEXT)
        self.assertFalse(session["truncated"])
        code, out, err = self.make(
            *self.args, "--task", "TASK-001", "-b", "GAMMA_TEXT", "--format", "json"
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(self.session_item(out)["content"], "".join(SESSION_LINES[2:]))
        self.assertEqual(
            json.loads(out)["budget"]["max_tokens"], contextexport.DEFAULT_MAX_TOKENS
        )

    def test_default_budget_refuses_session_over_estimate(self):
        _write_exact(self.source, "x" * (contextexport.DEFAULT_MAX_TOKENS * 4 + 1000))
        code, out, err = self.make(*self.args)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("Mandatory context needs about", err)
        self.assertIn("increase --max-tokens", err)

    def test_context_without_session_is_unchanged_and_has_no_session_item(self):
        self.assertEqual(self.make("task", "-n", "Driver retry")[0], 0)
        for fmt in ("markdown", "json"):
            args = ("context", "--task", "TASK-001", "--format", fmt, "--max-tokens", "0")
            baseline = self.make(*args)
            self.assertEqual(baseline[0], 0)
            self.assertNotIn("WATCHDOG_LIMIT_3", baseline[1])
            self.assertNotIn('"kind": "session"', baseline[1])
            self.assertEqual(self.make(*args), baseline)
            self.assertEqual(
                self.make(*self.args, "--task", "TASK-001", "--format", fmt)[0], 0
            )
            self.assertEqual(self.make(*args), baseline)

    def test_session_export_skips_interactive_update_notice(self):
        for extra in ((), ("-b", "GAMMA_TEXT")):
            with self.subTest(extra=extra):
                args = ("context", "--session", str(self.source), *extra, "--root", str(self.root))
                with mock.patch("lliki.cli.update_notice") as notice, mock.patch("sys.stdout") as out:
                    out.isatty.return_value = True
                    self.assertEqual(main(list(args)), 0)
                notice.assert_not_called()

    def test_context_export_without_session_still_checks_for_updates(self):
        args = ("context", "--format", "json", "--root", str(self.root))
        with mock.patch("lliki.cli.update_notice", return_value=None) as notice, mock.patch("sys.stdout") as out:
            out.isatty.return_value = True
            self.assertEqual(main(list(args)), 0)
        notice.assert_called_once()


class SessionPathSafetyTests(IsolatedHome):
    def setUp(self):
        super().setUp()
        self.source = self.root.parent.resolve() / "raw-session.jsonl"
        _write_exact(self.source, "ALIAS_OK\n")

    def context(self, path, *extra):
        return self.make("context", "--session", str(path), *extra)

    def test_final_symlink_is_refused(self):
        link = self.root.resolve() / "linked-session.jsonl"
        try:
            link.symlink_to(self.source)
        except OSError:
            self.skipTest("symlinks unavailable")
        code, out, err = self.context(link)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("symlink", err)

    def test_symlinked_home_alias_ancestor_is_read(self):
        base = self.root.parent.resolve()
        real = base / "home-real"
        (real / "user").mkdir(parents=True)
        selected = real / "user" / "aliased.jsonl"
        _write_exact(selected, "ALIAS_OK\n")
        alias = base / "home-alias"
        try:
            alias.symlink_to(real, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        alias_home = alias / "user"
        with mock.patch.dict(os.environ, {"HOME": str(alias_home), "USERPROFILE": str(alias_home)}):
            code, out, err = self.context(alias_home / selected.name, "--format", "json", "--max-tokens", "0")
            self.assertEqual(code, 0, err)
            self.assertEqual(self.session_content(out), "ALIAS_OK\n")
            link = real / "user" / "linked.jsonl"
            try:
                link.symlink_to(selected)
            except OSError:
                self.skipTest("symlinks unavailable")
            code, out, err = self.context(alias_home / link.name)
            self.assertEqual((code, out), (2, ""))
            self.assertIn("symlink", err)

    def test_symlinked_tmpdir_alias_ancestor_is_read(self):
        base = self.root.parent.resolve()
        real = base / "tmp-real"
        nested = real / "nested"
        nested.mkdir(parents=True)
        selected = nested / "aliased.jsonl"
        _write_exact(selected, "ALIAS_OK\n")
        alias = base / "tmp-alias"
        try:
            alias.symlink_to(real, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        with mock.patch.dict(os.environ, {"TMPDIR": str(alias / "nested")}):
            code, out, err = self.context(
                alias / "nested" / selected.name, "--format", "json", "--max-tokens", "0"
            )
        self.assertEqual(code, 0, err)
        self.assertEqual(self.session_content(out), "ALIAS_OK\n")

    def test_sibling_symlink_alias_is_refused(self):
        base = self.root.parent.resolve()
        real = base / "real-dir"
        real.mkdir()
        selected = real / "aliased.jsonl"
        _write_exact(selected, "ALIAS_OK\n")
        alias = base / "alias-dir"
        try:
            alias.symlink_to(real, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        code, out, err = self.context(alias / selected.name)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("symlink", err)

    def test_alias_to_repository_is_refused(self):
        base = self.root.parent.resolve()
        alias_repo = base / "repo-alias"
        try:
            alias_repo.symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        internal = self.root / "handover.jsonl"
        _write_exact(internal, "INTERNAL\n")
        code, out, err = self.context(alias_repo / internal.name)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("symlink", err)

    def test_cross_parent_symlink_alias_is_refused(self):
        base = self.root.parent.resolve()
        parent = base / "one"
        parent.mkdir()
        target_dir = base / "two"
        target_dir.mkdir()
        selected = target_dir / "secret.jsonl"
        _write_exact(selected, "CROSS_PARENT\n")
        alias = parent / "alias"
        try:
            alias.symlink_to(target_dir, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        code, out, err = self.context(alias / selected.name)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("symlink", err)
        self.assertNotIn("CROSS_PARENT", err)

    def test_repo_local_symlinked_directory_pointing_outside_is_refused(self):
        base = self.root.parent.resolve()
        outside = base / "outside"
        outside.mkdir()
        secret = outside / "secret.jsonl"
        _write_exact(secret, "TOP_SECRET_LOCAL_DATA\n")
        link = self.root / "docs-link"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        code, out, err = self.context(link / secret.name, "--format", "json")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("symlink", err)
        self.assertNotIn("TOP_SECRET_LOCAL_DATA", err)

    def test_repo_local_symlinked_directory_with_internal_target_is_refused(self):
        real = self.root / "real-docs"
        real.mkdir()
        selected = real / "inside.jsonl"
        _write_exact(selected, "INTERNAL\n")
        link = self.root / "docs-link"
        try:
            link.symlink_to(real, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        code, out, err = self.context(link / selected.name)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("symlink", err)

    @staticmethod
    def session_content(out):
        sessions = [item for item in json.loads(out)["items"] if item["kind"] == "session"]
        if len(sessions) != 1:
            raise AssertionError("expected exactly one session item, got %r" % (sessions,))
        return sessions[0]["content"]


if __name__ == "__main__":
    unittest.main()
