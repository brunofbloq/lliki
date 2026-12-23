"""Private, verbatim excerpts in context exports."""
import json
import os
from unittest import mock

from lliki.cli import main

try:
    from wp03_support import IsolatedHome, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, snapshot


class ExcerptTests(IsolatedHome):
    def setUp(self):
        super().setUp()
        self.source = self.root.parent.resolve() / "session.md"
        self.source.write_bytes("\ufeff  café\r\n~~~~\nlast  \n\n".encode())
        self.args = ("context", "--include-private", "--excerpt", str(self.source))

    def test_exact_order_private_and_read_only(self):
        diff = self.root.resolve() / self.source.name
        diff.write_bytes(b"@@ -1 +1 @@\n-old\n+new  ")
        before = snapshot(self.root.parent)
        args = (*self.args, "--excerpt", str(diff), "--max-tokens", "0")
        code, out, err = self.make(*args, "--format", "json")
        self.assertEqual(code, 0, err)
        self.assertNotIn(str(self.source.parent), out)
        items = [i for i in json.loads(out)["items"] if i["kind"] == "excerpt"]
        originals = [p.read_bytes().decode() for p in (self.source, diff)]
        self.assertEqual([i["content"] for i in items], originals)
        self.assertEqual([i["title"] for i in items], ["1. session.md", "2. session.md"])
        self.assertEqual([i["path"] for i in items], ["session.md", "session.md"])
        self.assertEqual([i["selection"] for i in items], [["excerpt"], ["excerpt"]])
        self.assertEqual([i["visibility"] for i in items], ["private", "private"])
        code, out, err = self.make(*args)
        self.assertEqual(code, 0, err)
        for text in originals:
            self.assertIn(text, out)
        self.assertEqual(snapshot(self.root.parent), before)

    def test_ranked_items_yield_then_mandatory_overflow_refuses(self):
        self.assertEqual(self.make("task", "-n", "Driver retry")[0], 0)
        self.assertEqual(self.make("decisions", "new", "--title", "Driver retry")[0], 0)
        args = (*self.args, "--task", "TASK-001", "--format", "json")
        code, out, err = self.make(*args)
        self.assertEqual(code, 0, err)
        items = json.loads(out)["items"]
        mandatory = [i for i in items if "ranked" not in i["selection"]]
        self.assertLess(len(mandatory), len(items))
        limit = 400 + sum(i["tokens"] for i in mandatory)
        code, out, err = self.make(*args, "--max-tokens", str(limit))
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["items"], mandatory)
        code, out, err = self.make(*args, "--max-tokens", str(limit - 1))
        self.assertEqual((code, out), (2, ""))
        self.assertIn(str(limit), err)
        self.assertIn("increase --max-tokens", err)

    def test_requires_consent_before_reading(self):
        code, out, err = self.make("context", "--excerpt", "missing")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("--include-private", err)

    def test_invalid_inputs(self):
        for path in (self.root, self.root / "missing", self.root / ".." / self.source.name):
            with self.subTest(path=path):
                self.assertEqual(self.make(*self.args, "--excerpt", str(path))[:2], (2, ""))
        for raw in (b"", b"\xff", b"abc\0", b"\x01", b"a" * 65537):
            with self.subTest(size=len(raw)):
                self.source.write_bytes(raw)
                self.assertEqual(self.make(*self.args)[:2], (2, ""))

    def test_symlink(self):
        link = self.root.resolve() / "link"
        try:
            link.symlink_to(self.source)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual(self.make(*self.args, "--excerpt", str(link))[:2], (2, ""))

    def test_symlinked_home_alias_ancestor_is_read(self):
        base = self.root.parent.resolve()
        real = base / "home-real"
        (real / "user").mkdir(parents=True)
        selected = real / "user" / "aliased.md"
        selected.write_text("ALIAS_OK\n", encoding="utf-8")
        alias = base / "home-alias"
        try:
            alias.symlink_to(real, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        alias_home = alias / "user"
        with mock.patch.dict(os.environ, {"HOME": str(alias_home), "USERPROFILE": str(alias_home)}):
            code, out, err = self.make(
                "context", "--include-private", "--excerpt", str(alias_home / selected.name)
            )
            self.assertEqual(code, 0, err)
            self.assertIn("ALIAS_OK", out)
            link = real / "user" / "linked.md"
            try:
                link.symlink_to(selected)
            except OSError:
                self.skipTest("symlinks unavailable")
            code, out, err = self.make(
                "context", "--include-private", "--excerpt", str(alias_home / link.name)
            )
            self.assertEqual((code, out), (2, ""))
            self.assertIn("symlink", err)

    def test_symlinked_tmpdir_alias_ancestor_is_read(self):
        base = self.root.parent.resolve()
        real = base / "tmp-real"
        nested = real / "nested"
        nested.mkdir(parents=True)
        selected = nested / "aliased.md"
        selected.write_text("ALIAS_OK\n", encoding="utf-8")
        alias = base / "tmp-alias"
        try:
            alias.symlink_to(real, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        with mock.patch.dict(os.environ, {"TMPDIR": str(alias / "nested")}):
            code, out, err = self.make(
                "context", "--include-private", "--excerpt", str(alias / "nested" / selected.name)
            )
        self.assertEqual(code, 0, err)
        self.assertIn("ALIAS_OK", out)

    def test_sibling_symlink_alias_is_refused(self):
        base = self.root.parent.resolve()
        real = base / "real-dir"
        real.mkdir()
        selected = real / "aliased.md"
        selected.write_text("ALIAS_OK\n", encoding="utf-8")
        alias = base / "alias-dir"
        try:
            alias.symlink_to(real, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        code, out, err = self.make(
            "context", "--include-private", "--excerpt", str(alias / selected.name)
        )
        self.assertEqual((code, out), (2, ""))
        self.assertIn("symlink", err)

    def test_alias_to_repository_is_refused(self):
        base = self.root.parent.resolve()
        alias_repo = base / "repo-alias"
        try:
            alias_repo.symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        internal = self.root / "handover.md"
        internal.write_text("INTERNAL\n", encoding="utf-8")
        code, out, err = self.make(
            "context", "--include-private", "--excerpt", str(alias_repo / internal.name)
        )
        self.assertEqual((code, out), (2, ""))
        self.assertIn("symlink", err)

    def test_cross_parent_symlink_alias_is_refused(self):
        base = self.root.parent.resolve()
        parent = base / "one"
        parent.mkdir()
        target_dir = base / "two"
        target_dir.mkdir()
        selected = target_dir / "secret.md"
        selected.write_text("CROSS_PARENT\n", encoding="utf-8")
        alias = parent / "alias"
        try:
            alias.symlink_to(target_dir, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        code, out, err = self.make(
            "context", "--include-private", "--excerpt", str(alias / selected.name)
        )
        self.assertEqual((code, out), (2, ""))
        self.assertIn("symlink", err)
        self.assertNotIn("CROSS_PARENT", err)

    def test_repo_local_symlinked_directory_pointing_outside_is_refused(self):
        base = self.root.parent.resolve()
        outside = base / "outside"
        outside.mkdir()
        secret = outside / "secret.md"
        secret.write_text("TOP_SECRET_LOCAL_DATA\n", encoding="utf-8")
        link = self.root / "docs-link"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        code, out, err = self.make(
            "context", "--include-private", "--excerpt", str(link / secret.name), "--format", "json"
        )
        self.assertEqual((code, out), (2, ""))
        self.assertIn("symlink", err)
        self.assertNotIn("TOP_SECRET_LOCAL_DATA", err)

    def test_repo_local_symlinked_directory_with_internal_target_is_refused(self):
        real = self.root / "real-docs"
        real.mkdir()
        selected = real / "inside.md"
        selected.write_text("INTERNAL\n", encoding="utf-8")
        link = self.root / "docs-link"
        try:
            link.symlink_to(real, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        code, out, err = self.make(
            "context", "--include-private", "--excerpt", str(link / selected.name)
        )
        self.assertEqual((code, out), (2, ""))
        self.assertIn("symlink", err)

    def test_without_excerpts(self):
        for fmt in ("markdown", "json"):
            args = ("context", "--include-private", "--format", fmt)
            baseline = self.make(*args)
            self.assertEqual(baseline[0], 0)
            self.assertNotIn("excerpt", baseline[1])
            self.assertEqual(self.make(*self.args, "--format", fmt)[0], 0)
            self.assertEqual(self.make(*args), baseline)

    def test_excerpt_export_skips_interactive_update_notice(self):
        args = (*self.args, "--root", str(self.root))
        with mock.patch("lliki.cli.update_notice") as notice, mock.patch("sys.stdout") as out:
            out.isatty.return_value = True
            self.assertEqual(main(list(args)), 0)
        notice.assert_not_called()

    def test_selected_external_text_needs_excerpt_and_is_absent_without_it(self):
        sentinel = "WATCHDOG_LIMIT_3"
        self.source.write_text(f"constraint_id: {sentinel}\n", encoding="utf-8")
        code, out, err = self.make("context", "--include-private")
        self.assertEqual(code, 0, err)
        self.assertNotIn(sentinel, out)
        code, out, err = self.make(*self.args)
        self.assertEqual(code, 0, err)
        self.assertIn(sentinel, out)

    def test_context_export_without_excerpts_still_checks_for_updates(self):
        args = ("context", "--format", "json", "--root", str(self.root))
        with mock.patch("lliki.cli.update_notice", return_value=None) as notice, mock.patch("sys.stdout") as out:
            out.isatty.return_value = True
            self.assertEqual(main(list(args)), 0)
        notice.assert_called_once()
