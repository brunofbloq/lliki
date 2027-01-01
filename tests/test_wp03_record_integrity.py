"""Doctor checks record IDs without editing the logs."""
import json
import runpy
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import records
from wp03_support import IsolatedHome, snapshot


class RecordIntegrityTests(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        # Clear the three unrelated bootstrap warnings for strict-mode tests.
        for name in ("project-overview", "development-workflow", "repository-rules"):
            path = self.root / f"wiki/docs/{name}.md"
            text = self.read(path).replace("NEEDS_CONTEXT: LLM_OR_HUMAN", "").replace("Needs validation", "Validated")
            path.write_text(text, encoding="utf-8")

    def doctor(self, *args, expected=0):
        code, out, err = self.make("doctor", "--json", *args)
        self.assertEqual(code, expected, (out, err))
        data = json.loads(out)
        self.assertEqual(data["ok"], expected == 0)
        return data["issues"]

    def test_duplicates_warn_once_per_id_and_strict_fails_without_writes(self):
        expected = []
        for kind in records.KINDS.values():
            prefix = kind.prefix
            (self.root / kind.path).write_text(
                f"## {prefix}-1: First\n## {prefix}-002: Other\n## {prefix}-001: Second\n"
                f"## {prefix}-0001: Third\n", encoding="utf-8"
            )
            expected.append(dict(severity="warning", code="duplicate-record-id", path=kind.path,
                                 detail=f"{prefix}-001 on lines 1, 3, 4",
                                 hint="Keep one entry per ID; renumber or merge the duplicate entry."))
        before = snapshot(self.root)
        self.assertCountEqual(self.doctor(), expected)
        self.assertCountEqual(self.doctor("--strict", expected=2), expected)
        self.assertEqual(snapshot(self.root), before)

    def test_valid_templates_empty_logs_and_examples_are_quiet(self):
        self.assertEqual(self.doctor("--strict"), [])
        for kind in records.KINDS.values():
            (self.root / kind.path).write_text("", encoding="utf-8")
        self.assertEqual(self.doctor("--strict"), [])
        for kind in records.KINDS.values():
            heading = f"## {kind.prefix}-001: Example\n"
            (self.root / kind.path).write_text(
                f"{heading}<!--\n{heading}-->\n```md\n{heading}```\n~~~\n{heading}~~~\n", encoding="utf-8"
            )
        self.assertEqual(self.doctor("--strict"), [])

    def test_unclosed_examples_are_incomplete_not_duplicates(self):
        for opening in ("<!--", "```"):
            (self.root / records.DECISION.path).write_text(
                f"## DEC-001: Real\n{opening}\n## DEC-001: Hidden\n", encoding="utf-8"
            )
            issue, = self.doctor("--strict", expected=2)
            self.assertEqual(issue["code"], "incomplete-record-log")
            self.assertEqual(issue["path"], records.DECISION.path)

    def test_unreadable_logs_are_reported(self):
        path = self.root / records.LESSON.path
        original = Path.read_text

        def denied(target, *args, **kwargs):
            if target == path:
                raise PermissionError("cannot read")
            return original(target, *args, **kwargs)

        with mock.patch.object(Path, "read_text", denied):
            issue, = self.doctor()
        self.assertEqual((issue["code"], issue["path"]), ("inaccessible-location", records.LESSON.path))
        path.write_bytes(b"\xff")
        issue, = self.doctor()
        self.assertEqual((issue["code"], issue["path"]), ("non-utf8", records.LESSON.path))
        path.unlink()
        self.assertIn("missing-file", [item["code"] for item in self.doctor(expected=2)])
