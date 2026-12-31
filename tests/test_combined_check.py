"""P1 item 11: read-only combined validation (``lliki check``)."""
from __future__ import annotations

import json
import runpy
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki import JSON_SCHEMA_VERSION

try:
    from wp03_support import IsolatedHome, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, snapshot


def put(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class CombinedCheckTests(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        self.assertEqual(self.make("index")[0], 0)

    def check(self, *args):
        code, out, err = self.make("check", "--json", *args)
        self.assertIn(code, (0, 1, 2), err)
        return code, json.loads(out), err

    def test_fix_refreshes_once_and_reports_remaining_links(self):
        put(self.root, "wiki/docs/new.md", "# New\n\n[[missing-page]]\n")
        code, data, _ = self.check("--fix", "--strict")
        self.assertEqual(code, 2)
        self.assertFalse(data["index"]["stale"])
        self.assertTrue(data["index"]["broken_links"])
        before = snapshot(self.root)
        _, _, err = self.check("--fix")
        self.assertNotIn("lliki index", err)
        self.assertEqual(snapshot(self.root), before)

    def test_interrupted_fix_names_completed_indexes(self):
        from unittest.mock import patch
        from lliki.core.indexing import refresh_folder

        def interrupt(root, folder, *, dry_run=False):
            if not dry_run and folder != root / "wiki":
                raise PermissionError("locked folder")
            return refresh_folder(root, folder, dry_run=dry_run)

        (self.root / "wiki/wiki-index.md").unlink()
        with patch("lliki.core.indexing.refresh_folder", interrupt):
            code, _, err = self.make("check", "--fix", "--json")
        self.assertEqual(code, 2)
        self.assertIn("Already refreshed: wiki/wiki-index.md", err)

    def test_sync_and_refresh_aliases(self):
        for old, new in [(("learning", "sync"), ("lessons", "sync")),
                         (("task", "evidence", "capture", "TASK-999"),
                          ("task", "evidence", "refresh", "TASK-999"))]:
            self.assertEqual(self.make(*old, "--dry-run", "--json"),
                             self.make(*new, "--dry-run", "--json"))

    def home_snapshot(self):
        return snapshot(self.home) if self.home.exists() else None

    def test_clean_repo_combines_both_reports_and_stays_read_only(self):
        before_root, before_home = snapshot(self.root), self.home_snapshot()
        code, data, err = self.check()
        self.assertEqual(code, 0, err)
        self.assertEqual(data["schema_version"], JSON_SCHEMA_VERSION)
        self.assertEqual(data["root"], str(self.root.resolve()))
        self.assertTrue(data["ok"])
        self.assertEqual(set(data), {"schema_version", "root", "ok", "doctor", "index", "short_status"})
        self.assertEqual(data["short_status"], ["Next: lliki tasks"])  # the short status of plain lliki

        self.assertTrue(data["doctor"]["ok"])
        self.assertEqual(data["doctor"]["summary"]["errors"], 0)
        self.assertTrue(all("hint" in issue for issue in data["doctor"]["issues"]))
        self.assertNotIn("strict", data["doctor"])  # strict appears only with --strict
        self.assertTrue(data["index"]["ok"])
        self.assertEqual(data["index"]["hints"], [])
        self.assertNotIn("schema_version", data["index"])

        # The nested reports compose the standalone commands unchanged.
        doctor_code, doctor_out, _ = self.make("doctor", "--json")
        doctor = json.loads(doctor_out)
        self.assertEqual(doctor_code, 0)
        self.assertEqual(data["doctor"]["issues"], doctor["issues"])
        self.assertEqual(data["doctor"]["summary"], doctor["summary"])
        index_code, index_out, _ = self.make("index", "--check", "--json")
        index = json.loads(index_out)
        self.assertEqual(index_code, 0)
        self.assertEqual(data["index"], {k: v for k, v in index.items() if k != "schema_version"})
        self.assertEqual(snapshot(self.root), before_root, "check must stay read-only")
        self.assertEqual(self.home_snapshot(), before_home, "check must not write lliki home state")

    def test_strict_turns_doctor_warnings_into_exit_2(self):
        before = snapshot(self.root)
        code, data, err = self.check("--strict")
        self.assertEqual(code, 2)
        self.assertFalse(data["ok"])
        self.assertTrue(data["doctor"]["strict"])
        self.assertFalse(data["doctor"]["ok"])
        self.assertGreater(data["doctor"]["summary"]["warnings"], 0)
        self.assertTrue(data["index"]["ok"])
        payload = json.loads(err)
        self.assertEqual(payload["code"], "doctor-strict-warnings")
        self.assertEqual(snapshot(self.root), before)

    def test_missing_and_stale_index_exit_1_with_hints_and_no_writes(self):
        (self.root / "wiki/docs/docs-index.md").unlink()
        before = snapshot(self.root)
        code, data, err = self.check()
        self.assertEqual(code, 1)
        self.assertFalse(data["ok"])
        self.assertTrue(data["doctor"]["ok"])  # index-only problem in an error-free doctor
        self.assertFalse(data["index"]["ok"])
        self.assertEqual(data["index"]["created"], ["wiki/docs/docs-index.md"])
        self.assertEqual(data["index"]["hints"][0]["code"], "missing-index")
        self.assertEqual(data["index"]["hints"][0]["fix_command"], "lliki index docs")
        self.assertEqual(json.loads(err)["code"], "index-stale")
        self.assertEqual(snapshot(self.root), before)

        self.assertEqual(self.make("index")[0], 0)
        put(self.root, "wiki/docs/late.md", "# Late\n")
        before = snapshot(self.root)
        code, data, err = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(data["index"]["refreshed"], ["wiki/docs/docs-index.md"])
        self.assertEqual(data["index"]["hints"][0]["code"], "stale-index")
        self.assertEqual(data["index"]["hints"][0]["fix_command"], "lliki index docs")
        self.assertEqual(json.loads(err)["code"], "index-stale")
        self.assertEqual(snapshot(self.root), before)

    def test_doctor_error_exit_2_takes_precedence_and_stays_read_only(self):
        (self.root / "wiki/wiki-index.md").unlink()
        put(self.root, "wiki/docs/late.md", "# Late\n")
        before = snapshot(self.root)
        code, data, err = self.check()
        self.assertEqual(code, 2)
        self.assertFalse(data["ok"])
        self.assertFalse(data["doctor"]["ok"])
        self.assertGreater(data["doctor"]["summary"]["errors"], 0)
        self.assertFalse(data["index"]["ok"])
        payload = json.loads(err)
        self.assertEqual(payload["code"], "doctor-errors")
        self.assertIn("index", payload["message"].lower())
        self.assertEqual(snapshot(self.root), before)

    def test_doctor_warnings_alone_do_not_fail_without_strict(self):
        code, data, err = self.check()
        self.assertEqual(code, 0, err)
        self.assertGreater(data["doctor"]["summary"]["warnings"], 0)
        self.assertTrue(data["ok"])

    def test_human_output_combines_doctor_and_index_blocks(self):
        _, data, _ = self.check()
        warnings = data["doctor"]["summary"]["warnings"]
        code, out, err = self.make("status")
        self.assertEqual(code, 0, err)
        # A sound wiki takes one line; the warning count and the command that lists them say the rest.
        self.assertEqual(out, "Next: lliki tasks\n\n"
                              f"Wiki: 0 errors, {warnings} warnings (see `lliki doctor`); "
                              "indexes are current; no broken knowledge links.\n")
        self.assertNotIn("needs-context", out)

        put(self.root, "wiki/docs/linky.md", "# Linky\n\nSee [[docs/does-not-exist]].\n")
        self.assertEqual(self.make("index")[0], 0)
        before = snapshot(self.root)
        code, out, err = self.make("status")
        self.assertEqual(code, 1, err)
        self.assertIn("Errors: 0  Warnings:", out)
        self.assertIn("broken-link: wiki/docs/linky.md -> [[docs/does-not-exist]]", out)
        self.assertIn("Fix or remove the broken wiki link", out)
        self.assertEqual(snapshot(self.root), before)

    def test_existing_doctor_and_index_check_semantics_are_unchanged(self):
        self.assertEqual(self.make("doctor")[0], 0)
        self.assertEqual(self.make("doctor", "--strict", "--json")[0], 2)
        self.assertEqual(self.make("index", "--check", "--json")[0], 0)
        (self.root / "wiki/docs/docs-index.md").unlink()
        self.assertEqual(self.make("index", "--check", "--json")[0], 1)
        self.assertEqual(self.make("doctor")[0], 0)


if __name__ == "__main__":
    unittest.main()
