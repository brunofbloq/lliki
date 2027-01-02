"""P0 item 3: stable actionable validation hints for doctor and index --check."""
from __future__ import annotations

import json
import runpy
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki import JSON_SCHEMA_VERSION

try:
    from wp03_support import IsolatedHome, git, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, git, snapshot


def put(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class DoctorHintTests(IsolatedHome):
    use_git = True

    def doctor(self, *args):
        code, out, err = self.make("doctor", "--json", *args)
        self.assertIn(code, (0, 2), err)
        data = json.loads(out)
        self.assertEqual(data["schema_version"], JSON_SCHEMA_VERSION)
        for issue in data["issues"]:
            self.assertTrue({"severity", "code", "path"} <= set(issue))
            self.assertIn(issue["severity"], ("error", "warning"))
        return code, data

    def issue(self, data, code, path=None):
        matches = [
            item for item in data["issues"]
            if item["code"] == code and (path is None or item["path"] == path)
        ]
        self.assertTrue(matches, f"no {code} issue in {data['issues']}")
        return matches[0]

    def test_every_issue_has_a_hint_and_strict_semantics_are_unchanged(self):
        before = snapshot(self.root)
        code, data = self.doctor()
        self.assertEqual(code, 0)
        self.assertTrue(data["ok"])
        self.assertTrue(data["issues"])
        for issue in data["issues"]:
            self.assertIsInstance(issue["hint"], str)
            self.assertTrue(issue["hint"])
        needs = self.issue(data, "needs-context")
        self.assertIn("NEEDS_CONTEXT", needs["hint"])
        self.assertNotIn("fix_command", needs)  # manual fix only

        strict_code, strict = self.doctor("--strict")
        self.assertEqual(strict_code, 2)
        self.assertFalse(strict["ok"])
        self.assertTrue(strict["strict"])
        self.assertEqual(
            [(i["code"], i["path"], i["hint"]) for i in strict["issues"]],
            [(i["code"], i["path"], i["hint"]) for i in data["issues"]],
        )
        self.assertEqual(snapshot(self.root), before, "doctor must stay read-only")

    def test_git_untrack_hints_for_private_document_and_scratchpad(self):
        put(self.root, "wiki/notes/secret.md", "---\ntitle: Secret\nprivate: true\n---\n\n# Secret\n")
        git(self.root, "add", "-f", "wiki/notes/secret.md", "wiki/tasks/scratchpad.md")
        code, data = self.doctor()
        self.assertEqual(code, 0)
        private = self.issue(data, "private-document-tracked", "wiki/notes/secret.md")
        self.assertEqual(private["fix_command"], "git rm --cached wiki/notes/secret.md")
        self.assertIn("git rm --cached wiki/notes/secret.md", private["hint"])
        scratch = self.issue(data, "scratchpad-tracked", "wiki/tasks/scratchpad.md")
        self.assertEqual(scratch["fix_command"], "git rm --cached wiki/tasks/scratchpad.md")
        self.assertIn("git rm --cached", scratch["hint"])
        self.assertEqual(self.doctor("--strict")[0], 2)

    def test_index_contract_hints_name_the_new_form_and_keep_the_folder_fix_command(self):
        # TASK-149 (DEC-081): the hint text names `lliki status --fix`, which does the same;
        # `fix_command` keeps its `lliki index <folder>` value and still repairs the finding.
        self.assertEqual(self.make("index")[0], 0)
        (self.root / "wiki/docs/docs-index.md").unlink()
        code, data = self.doctor()
        missing = self.issue(data, "WIKI001-missing-folder-index", "wiki/docs/docs-index.md")
        self.assertEqual(missing["fix_command"], "lliki index docs")
        self.assertIn("`lliki status --fix`", missing["hint"])
        self.assertNotIn("lliki index", missing["hint"])

        self.assertEqual(self.make("index")[0], 0)
        put(self.root, "wiki/docs/late-addition.md", "# Late\n")
        code, data = self.doctor()
        stale = self.issue(data, "WIKI005-stale-generated-index", "wiki/docs/docs-index.md")
        self.assertEqual(stale["fix_command"], "lliki index docs")
        self.assertIn("`lliki status --fix`", stale["hint"])
        self.assertIn("refresh", stale["hint"])

        self.assertEqual(self.make("index")[0], 0)
        put(self.root, "wiki/notes/orphan.md", "# Orphan\n")
        code, data = self.doctor()
        orphan = self.issue(data, "WIKI003-orphan-document", "wiki/notes/orphan.md")
        self.assertEqual(orphan["fix_command"], "lliki index notes")
        self.assertIn("`lliki status --fix`", orphan["hint"])

    def test_broken_link_hint_is_manual_and_human_output_appends_hints(self):
        put(self.root, "wiki/docs/linky.md", "# Linky\n\nSee [[docs/does-not-exist]].\n")
        self.assertEqual(self.make("index")[0], 0)
        code, data = self.doctor()
        item = self.issue(data, "WIKI002-broken-internal-link", "wiki/docs/linky.md")
        self.assertIn("broken wiki link", item["hint"])
        self.assertNotIn("fix_command", item)
        _, text, _ = self.make("doctor")
        self.assertIn("WIKI002-broken-internal-link: wiki/docs/linky.md", text)
        self.assertIn(item["hint"], text)

    def test_record_and_task_issue_hints(self):
        put(self.root, "wiki/decisions.md", "## DEC-001: First\n\n## DEC-001: Second\n")
        put(self.root, "wiki/tasks/TASK-900-probe.md", "---\ntitle: Probe\nstatus: planned\n---\n\n# Probe\n")
        put(self.root, "wiki/tasks/TASK-901-status.md",
            "---\nid: TASK-901\ntitle: Bad\nstatus: banana\n---\n\n# Bad\n")
        code, data = self.doctor()
        duplicate = self.issue(data, "duplicate-record-id", "wiki/decisions.md")
        self.assertIn("renumber", duplicate["hint"])
        self.assertNotIn("fix_command", duplicate)
        metadata = self.issue(data, "task-missing-metadata", "wiki/tasks/TASK-900-probe.md")
        self.assertIn("`id:`", metadata["hint"])
        self.assertNotIn("fix_command", metadata)
        invalid = self.issue(data, "task-invalid-status", "wiki/tasks/TASK-901-status.md")
        self.assertIn("supported value", invalid["hint"])

    def test_stale_document_hint_suggests_review_command(self):
        put(self.root, "wiki/docs/architecture.md",
            "---\ntitle: Architecture\nrevision_status: stale\nrevision_reason: changed\n---\n\n# Architecture\n")
        code, data = self.doctor("--stale")
        self.assertEqual(code, 0)
        stale = self.issue(data, "document-stale", "wiki/docs/architecture.md")
        self.assertEqual(stale["fix_command"], "lliki doc reviewed wiki/docs/architecture.md")
        self.assertIn("lliki doc reviewed wiki/docs/architecture.md", stale["hint"])


class IndexCheckHintTests(IsolatedHome):
    def check(self, *args):
        code, out, err = self.make("index", *args, "--check", "--json")
        self.assertIn(code, (0, 1), err)
        data = json.loads(out)
        self.assertEqual(data["schema_version"], JSON_SCHEMA_VERSION)
        return code, data

    def test_clean_check_has_empty_hints_and_unchanged_shape(self):
        self.assertEqual(self.make("index")[0], 0)
        before = snapshot(self.root)
        code, data = self.check()
        self.assertEqual(code, 0)
        self.assertTrue(data["ok"])
        self.assertEqual(data["hints"], [])
        self.assertTrue(
            {"schema_version", "ok", "created", "refreshed", "unchanged", "stale", "broken_links", "skipped",
             "warnings", "hints"} <= set(data)
        )
        self.assertEqual(snapshot(self.root), before, "index --check must stay read-only")

    def test_missing_and_stale_index_hints_suggest_the_folder_command(self):
        self.assertEqual(self.make("index")[0], 0)
        (self.root / "wiki/docs/docs-index.md").unlink()
        before = snapshot(self.root)
        code, data = self.check()
        self.assertEqual(code, 1)
        self.assertFalse(data["ok"])
        self.assertEqual(data["created"], ["wiki/docs/docs-index.md"])
        self.assertEqual(data["hints"], [
            {
                "code": "missing-index",
                "path": "wiki/docs/docs-index.md",
                "hint": "Run `lliki status --fix` to create the missing folder index.",
                "fix_command": "lliki index docs",
            },
            {   # the top-level index still links the missing child index
                "code": "broken-link",
                "path": "wiki/wiki-index.md",
                "hint": "Fix or remove the broken wiki link, or restore the target document.",
            },
        ])
        self.assertEqual(snapshot(self.root), before)
        code, text, _ = self.make("index", "--check")
        self.assertEqual(code, 1)
        self.assertIn("missing: wiki/docs/docs-index.md (Run `lliki status --fix`", text)

        self.assertEqual(self.make("index")[0], 0)
        put(self.root, "wiki/docs/late.md", "# Late\n")
        before = snapshot(self.root)
        code, data = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(data["refreshed"], ["wiki/docs/docs-index.md"])
        self.assertEqual(data["hints"], [{
            "code": "stale-index",
            "path": "wiki/docs/docs-index.md",
            "hint": "Run `lliki status --fix` to refresh the stale folder index.",
            "fix_command": "lliki index docs",
        }])
        self.assertEqual(snapshot(self.root), before)

    def test_notes_folder_hint_names_the_notes_folder(self):
        self.assertEqual(self.make("index")[0], 0)
        put(self.root, "wiki/notes/fresh.md", "# Fresh\n")
        code, data = self.check("notes")
        self.assertEqual(code, 1)
        self.assertEqual(data["hints"], [{
            "code": "stale-index",
            "path": "wiki/notes/notes-index.md",
            "hint": "Run `lliki status --fix` to refresh the stale folder index.",
            "fix_command": "lliki index notes",
        }])

    def test_broken_link_hint_is_additive_and_manual(self):
        put(self.root, "wiki/docs/linky.md", "# Linky\n\nSee [[docs/does-not-exist]].\n")
        self.assertEqual(self.make("index")[0], 0)
        before = snapshot(self.root)
        code, data = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(data["broken_links"], [{"source": "wiki/docs/linky.md", "target": "docs/does-not-exist"}])
        self.assertEqual(data["hints"], [{
            "code": "broken-link",
            "path": "wiki/docs/linky.md",
            "hint": "Fix or remove the broken wiki link, or restore the target document.",
        }])
        self.assertEqual(snapshot(self.root), before)
        code, text, _ = self.make("index", "--check")
        self.assertEqual(code, 1)
        self.assertIn(
            "broken-link: wiki/docs/linky.md -> [[docs/does-not-exist]] "
            "(Fix or remove the broken wiki link, or restore the target document.)",
            text,
        )


if __name__ == "__main__":
    unittest.main()
