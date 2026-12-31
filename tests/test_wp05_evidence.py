"""LLIKI-073 / WP05 F15: task evidence references."""
from __future__ import annotations

import hashlib
import json
import os
import runpy
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

try:
    from wp03_support import IsolatedHome, git
except ImportError:
    from tests.wp03_support import IsolatedHome, git


class EvidenceBase(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        for title in ("First thing", "Second thing"):
            self.assertEqual(self.make("tasks", "-n", f"# {title}\n\nBody.", "--title", title)[0], 0)
        self.task_path = next((self.root / "wiki/tasks").glob("TASK-001-*.md"))
        raw = self.root / "wiki" / "raw"
        (raw / "tests").mkdir(parents=True)
        (raw / "reports").mkdir()
        self.log = raw / "tests" / "results.log"
        self.log.write_text("PASS 12 tests\nSECRETLOG-LINE\n", encoding="utf-8")
        self.pdf = raw / "reports" / "validation.pdf"
        self.pdf.write_bytes(b"%PDF-1.4\x00\x01\x02binary")
        self.spaced = raw / "reports" / "my report (final).txt"
        self.spaced.write_text("spaced", encoding="utf-8")

    def ev(self, *argv):
        return self.make("task", "evidence", *argv)

    def listing(self, ident="TASK-001"):
        code, out, err = self.ev("list", ident, "--json")
        self.assertEqual(code, 0, err)
        return json.loads(out)

    @staticmethod
    def sha(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def state_file(self):
        return list((self.root / ".git" / "lliki" / "evidence").glob("TASK-001*.json"))


class EvidenceLifecycleTests(EvidenceBase):
    def test_multiple_artifacts_and_types(self):
        self.assertEqual(self.ev("add", "TASK-001", "wiki/raw/tests/results.log")[0], 0)
        self.assertEqual(self.ev("add", "TASK-001", "wiki/raw/reports/validation.pdf", "--type", "validation",
                                 "--description", "Integration test results", "--shared")[0], 0)
        data = self.listing()
        by_path = {r["path"]: r for r in data["references"]}
        self.assertEqual(set(by_path), {"wiki/raw/tests/results.log", "wiki/raw/reports/validation.pdf"})
        self.assertEqual(by_path["wiki/raw/tests/results.log"]["visibility"], "private")
        self.assertEqual(by_path["wiki/raw/tests/results.log"]["type"], "general")
        pdf = by_path["wiki/raw/reports/validation.pdf"]
        self.assertEqual((pdf["visibility"], pdf["type"], pdf["description"]), ("shared", "validation", "Integration test results"))
        self.assertTrue(all(r["available"] for r in data["references"]))
        self.assertEqual(data["counts"], {"total": 2, "shared": 1, "private": 1, "missing": 0})
        self.assertIn("does not mean validation succeeded", data["note"])
        self.assertEqual(set(data), {"schema_version", "ok", "command", "task", "references", "counts", "note", "warnings"})

    def test_private_reference_never_enters_tracked_task_file(self):
        before = self.task_path.read_bytes()
        self.assertEqual(self.ev("add", "TASK-001", "wiki/raw/tests/results.log")[0], 0)
        self.assertEqual(self.task_path.read_bytes(), before)
        self.assertNotIn("results.log", (self.root / "wiki/tasks/tasks-index.md").read_text(encoding="utf-8"))
        stored = self.state_file()
        self.assertEqual(len(stored), 1)
        self.assertIn("wiki/raw/tests/results.log", stored[0].read_text(encoding="utf-8"))
        self.assertNotIn("results.log", git(self.root, "status", "--porcelain").stdout)

    def test_shared_reference_is_a_portable_relative_link(self):
        self.assertEqual(self.ev("add", "TASK-001", "wiki\\raw\\tests\\results.log", "--shared", "--type", "validation",
                                 "--description", "Unit tests")[0], 0)
        text = self.task_path.read_text(encoding="utf-8")
        self.assertIn("<!-- lliki:managed:start id=task-evidence -->", text)
        self.assertIn("- [wiki/raw/tests/results.log](../raw/tests/results.log) — validation: Unit tests", text)
        self.assertNotIn("\\", text.split("task-evidence")[1])
        self.assertNotIn(str(self.root), text)
        self.assertEqual(self.listing()["references"][0]["path"], "wiki/raw/tests/results.log")

    def test_special_characters_round_trip(self):
        self.assertEqual(self.ev("add", "TASK-001", "wiki/raw/reports/my report (final).txt", "--shared")[0], 0)
        self.assertIn("my%20report%20%28final%29.txt", self.task_path.read_text(encoding="utf-8"))
        self.assertEqual(self.listing()["references"][0]["path"], "wiki/raw/reports/my report (final).txt")
        self.assertTrue(self.listing()["references"][0]["available"])

    def test_duplicates_are_prevented(self):
        self.assertEqual(self.ev("add", "TASK-001", "wiki/raw/tests/results.log", "--shared")[0], 0)
        before = self.task_path.read_bytes()
        code, out, _ = self.ev("add", "TASK-001", "./wiki/raw/tests/../tests/results.log", "--shared", "--json")
        data = json.loads(out)
        self.assertEqual(code, 0)
        self.assertTrue(data["duplicate"])
        self.assertFalse(data["changed"])
        self.assertEqual(self.task_path.read_bytes(), before)
        code, out, err = self.ev("add", "TASK-001", "wiki/raw/tests/results.log")  # private twin of a shared ref
        self.assertEqual(code, 1)
        self.assertIn("already linked", err)
        self.assertEqual(self.listing()["counts"]["total"], 1)

    def test_remove_never_deletes_the_file(self):
        digest = self.sha(self.log)
        for flags in ((), ("--shared",)):
            self.assertEqual(self.ev("add", "TASK-001", "wiki/raw/tests/results.log", *flags)[0], 0)
            code, out, _ = self.ev("remove", "TASK-001", "wiki/raw/tests/results.log", "--json")
            data = json.loads(out)
            self.assertEqual(code, 0)
            self.assertTrue(data["removed"])
            self.assertFalse(data["file_modified"])
            self.assertTrue(self.log.exists())
            self.assertEqual(self.sha(self.log), digest)
            self.assertEqual(self.listing()["counts"]["total"], 0)
        self.assertEqual(self.state_file(), [])  # last private reference removed: no empty state file

    def test_removing_the_last_shared_reference_restores_the_task_file(self):
        before = self.task_path.read_bytes()
        self.ev("add", "TASK-001", "wiki/raw/tests/results.log", "--shared")
        self.ev("add", "TASK-001", "wiki/raw/reports/validation.pdf", "--shared")
        self.ev("remove", "TASK-001", "wiki/raw/tests/results.log")
        self.assertEqual([r["path"] for r in self.listing()["references"]], ["wiki/raw/reports/validation.pdf"])
        self.ev("remove", "TASK-001", "wiki/raw/reports/validation.pdf")
        self.assertNotIn("task-evidence", self.task_path.read_text(encoding="utf-8"))
        self.assertEqual(self.task_path.read_text(encoding="utf-8").rstrip(), before.decode("utf-8").rstrip())

    def test_remove_unlinked_is_refused(self):
        code, out, err = self.ev("remove", "TASK-001", "wiki/raw/tests/results.log")
        self.assertEqual(code, 1)
        self.assertIn("not linked", err)

    def test_missing_evidence_is_detected_and_removable(self):
        self.ev("add", "TASK-001", "wiki/raw/tests/results.log", "--shared")
        self.ev("add", "TASK-001", "wiki/raw/reports/validation.pdf")
        self.log.unlink()
        self.pdf.unlink()
        data = self.listing()
        self.assertEqual(data["counts"]["missing"], 2)
        self.assertFalse(any(r["available"] for r in data["references"]))
        self.assertEqual(self.ev("list", "TASK-001")[0], 0)
        self.assertEqual(self.ev("list", "TASK-001", "--check")[0], 1)
        code, out, err = self.ev("list", "TASK-001")
        self.assertIn("MISSING", out)
        code, out, _ = self.make("doctor")
        self.assertIn("task-evidence-missing", out + self.make("doctor", "--json")[1])
        self.assertEqual(self.ev("remove", "TASK-001", "wiki/raw/tests/results.log")[0], 0)  # cleanup of a dangling reference
        self.assertEqual(self.ev("remove", "TASK-001", "wiki/raw/reports/validation.pdf")[0], 0)

    def test_invalid_paths_and_types_are_rejected(self):
        outside = self.root.parent / "outside.txt"
        outside.write_text("x", encoding="utf-8")
        for bad in ("wiki/raw/nope.log", "../outside.txt", str(outside), ".git/config", "", "/etc/passwd"):
            code, _, err = self.ev("add", "TASK-001", bad)
            self.assertEqual(code, 2, bad)
        self.assertEqual(self.listing()["counts"]["total"], 0)
        with self.assertRaises(SystemExit):
            self.ev("add", "TASK-001", "wiki/raw/tests/results.log", "--type", "bogus")
        self.assertEqual(self.ev("add", "TASK-001", "wiki/raw/tests/results.log", "--description", "x" * 301)[0], 2)
        self.assertEqual(self.ev("add", "TASK-404", "wiki/raw/tests/results.log")[0], 2)

    def test_directories_and_any_format_are_accepted_and_untouched(self):
        digests = {p: self.sha(p) for p in (self.log, self.pdf)}
        self.assertEqual(self.ev("add", "TASK-001", "wiki/raw/reports")[0], 0)
        self.assertEqual(self.ev("add", "TASK-001", "wiki/raw/reports/validation.pdf", "--type", "research")[0], 0)
        refs = {r["path"]: r for r in self.listing()["references"]}
        self.assertTrue(refs["wiki/raw/reports"]["is_directory"])
        self.assertEqual({p: self.sha(p) for p in digests}, digests)

    def test_private_task_cannot_share_evidence(self):
        private = self.root / "wiki/tasks/TASK-009-secret.md"
        private.write_text('---\nid: TASK-009\ntype: task\ntitle: "Secret"\nstatus: planned\nprivate: true\n---\n\n# Goal\n', encoding="utf-8")
        before = private.read_bytes()
        self.assertEqual(self.ev("add", "TASK-009", "wiki/raw/tests/results.log", "--shared")[0], 2)
        self.assertEqual(self.ev("add", "TASK-009", "wiki/raw/tests/results.log")[0], 0)
        self.assertEqual(private.read_bytes(), before)

    def test_existing_task_content_and_crlf_preserved(self):
        text = self.task_path.read_text(encoding="utf-8").rstrip("\n") + "\n\n# Validation\n\nVALIDATION-NOTES\n"
        self.task_path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
        self.ev("add", "TASK-001", "wiki/raw/tests/results.log", "--shared")
        with self.task_path.open("r", encoding="utf-8", newline="") as handle:
            after = handle.read()
        self.assertIn("VALIDATION-NOTES", after)
        self.assertNotIn("\n", after.replace("\r\n", ""))
        self.assertTrue(after.startswith(text.replace("\n", "\r\n").rstrip("\r\n")))

    def test_dry_run_writes_nothing(self):
        before = self.task_path.read_bytes()
        code, out, _ = self.ev("add", "TASK-001", "wiki/raw/tests/results.log", "--shared", "--dry-run", "--json")
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["dry_run"])
        self.assertEqual(self.task_path.read_bytes(), before)
        self.ev("add", "TASK-001", "wiki/raw/tests/results.log", "--dry-run")
        self.assertEqual(self.state_file(), [])

    def test_evidence_is_not_validation(self):
        self.ev("add", "TASK-001", "wiki/raw/tests/results.log", "--shared", "--type", "validation")
        self.make("task", "start", "TASK-001")
        code, out, _ = self.make("task", "complete", "--json")
        data = json.loads(out)
        self.assertFalse(data["validation_checked"])
        self.assertTrue(any("no recorded validation" in w for w in data["warnings"]))  # evidence link != recorded validation
        self.assertEqual(self.make("doctor")[0], 0)

    def test_show_summarises_evidence(self):
        self.ev("add", "TASK-001", "wiki/raw/tests/results.log", "--shared")
        self.ev("add", "TASK-001", "wiki/raw/reports/validation.pdf")
        data = json.loads(self.make("task", "show", "TASK-001", "--json")[1])
        self.assertEqual(data["evidence"], {"shared": 1, "private": 1, "missing": 0})


class EvidenceContextTests(EvidenceBase):
    def export(self, *extra):
        code, out, err = self.make("context", "--task", "TASK-001", "--format", "json", "--max-tokens", "0", *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_shared_referenced_private_omitted_by_default(self):
        self.ev("add", "TASK-001", "wiki/raw/tests/results.log", "--shared", "--type", "validation")
        self.ev("add", "TASK-001", "wiki/raw/reports/validation.pdf")
        data = self.export()
        paths = [r["path"] for r in data["references"]["evidence"]]
        self.assertEqual(paths, ["wiki/raw/tests/results.log"])
        text = json.dumps(data)
        self.assertNotIn("validation.pdf", text)
        self.assertNotIn("SECRETLOG-LINE", text)  # contents only on explicit request
        self.assertEqual([o["count"] for o in data["omitted"] if o["reason"] == "private"], [1])
        data = self.export("--include-private")
        self.assertEqual(len(data["references"]["evidence"]), 2)
        md = self.make("context", "--task", "TASK-001", "--include-private")[1]
        self.assertIn("## Evidence references", md)
        self.assertIn("does not mean validation succeeded", md)

    def test_evidence_content_only_on_request_and_text_only(self):
        self.ev("add", "TASK-001", "wiki/raw/tests/results.log", "--shared")
        self.ev("add", "TASK-001", "wiki/raw/reports/validation.pdf", "--shared")
        data = self.export("--evidence-content")
        items = [i for i in data["items"] if i["kind"] == "evidence"]
        self.assertEqual([i["path"] for i in items], ["wiki/raw/tests/results.log"])
        self.assertIn("SECRETLOG-LINE", items[0]["content"])
        self.assertTrue(any(o["reason"] == "not-text" and o["path"] == "wiki/raw/reports/validation.pdf" for o in data["omitted"]))

    def test_export_is_deterministic_with_evidence(self):
        self.ev("add", "TASK-001", "wiki/raw/tests/results.log", "--shared")
        self.ev("add", "TASK-001", "wiki/raw/reports/validation.pdf", "--shared")
        a = self.make("context", "--task", "TASK-001", "--format", "json")[1]
        b = self.make("context", "--task", "TASK-001", "--format", "json")[1]
        self.assertEqual(a, b)

    def test_missing_evidence_flagged_in_export(self):
        self.ev("add", "TASK-001", "wiki/raw/tests/results.log", "--shared")
        self.log.unlink()
        data = self.export()
        self.assertFalse(data["references"]["evidence"][0]["available"])
        self.assertIn("MISSING", self.make("context", "--task", "TASK-001")[1])


if __name__ == "__main__":
    unittest.main()
