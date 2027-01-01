"""The known-issue loop (DEC-059): new, task new --from-issue, complete, resolve."""
from __future__ import annotations

import json
import runpy
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from wp03_support import IsolatedHome, git, run


class IssueLoopTests(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        self.list = self.root / "wiki" / "tasks" / "known-issues.md"
        self.initial = self.list.read_bytes()

    def lliki(self, *argv, code=0):
        got, out, err = run(*argv, "--root", str(self.root))
        self.assertEqual(got, code, out + err)
        self.err = err
        return out

    def new(self, title="Accents fail", *argv, code=0):
        return self.lliki("issues", "new", "--title", title, "--reproduce", "log in as Zoë", *argv, code=code)

    def task_text(self, number):
        return next((self.root / "wiki" / "tasks").glob(f"TASK-{number:03d}*.md")).read_text(encoding="utf-8")

    def test_whole_loop(self):
        self.lliki("task", "new", "x", "--title", "First")
        self.assertIn("KI-001", self.new("Accents fail", "--found-in", "TASK-001", "--impact", "No login", "--workaround", "None"))
        self.assertIn("[[tasks/TASK-001-first]]", self.lliki("issues", "show", "KI-001"))
        self.lliki("task", "new", "--from-issue", "KI-001")
        self.assertIn("Fixes KI-001", self.task_text(2))
        self.assertIn("title: \"Accents fail\"", self.task_text(2))
        self.assertIn("KI-001  Accents fail  ([[tasks/TASK-002-accents-fail]])", self.lliki("issues"))
        self.assertIn("has a task: TASK-002", " ".join(self.err_of("task", "new", "--from-issue", "KI-001").replace("already ", "").split()))
        self.assertIn("KI-001: Accents fail", self.lliki("context", "--task", "TASK-002"))
        self.lliki("task", "start", "TASK-002")
        self.assertIn("lliki issues resolve KI-001 --task TASK-002", self.lliki("task", "complete", "TASK-002"))
        self.lliki("issues", "resolve", "KI-001", "--task", "TASK-002", "--note", "normalised input")
        self.assertIn("no recorded check", self.err)
        self.assertEqual(self.list.read_bytes().rstrip(), self.initial.rstrip())
        self.assertIn("## Result\n\n- Resolved KI-001: Accents fail (normalised input)\n", self.task_text(2))
        self.assertNotIn("known-issue", self.lliki("doctor"))

    def err_of(self, *argv):
        self.lliki(*argv, code=2)
        return self.err

    def test_private_list_is_not_exported_by_default(self):
        self.new("Secret title", "--impact", "Secret impact")
        self.lliki("task", "new", "See KI-001 in [[tasks/known-issues]].", "--title", "Fix it")
        text = self.list.read_text(encoding="utf-8")
        self.assertIn("Secret title", self.lliki("context", "--task", "TASK-001"))
        text = "---\nprivate: true\n---\n\n" + text
        self.list.write_text(text, encoding="utf-8")
        for form in ((), ("--format", "json")):
            out = self.lliki("context", "--task", "TASK-001", *form)
            self.assertNotIn("Secret", out + self.err)
        omitted = [entry for entry in json.loads(out)["omitted"] if entry["reason"] == "private"]
        self.assertEqual(len(omitted), 1)
        self.assertIn("Secret title", self.lliki("context", "--task", "TASK-001", "--include-private"))

    def test_number_is_not_used_again(self):
        self.lliki("task", "new", "x", "--title", "Fix")
        self.new("One")
        self.new("Two")
        self.lliki("issues", "resolve", "KI-002", "--task", "TASK-001")
        self.assertIn("KI-003", self.new("Three"))

    def test_number_listed_in_another_worktree_is_not_used(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "base")
        other = self.root.parent / "other"
        self.assertEqual(git(self.root, "worktree", "add", "-q", str(other)).returncode, 0)
        run("issues", "new", "--title", "There", "--reproduce", "r", "--root", str(other))
        self.assertIn("KI-002", self.new("Here"))

    def test_resolve_middle_entry_keeps_every_other_byte(self):
        for ending in ("\n", "\r\n"):
            with self.subTest(ending=ending):
                text = "# Known Issues\n\n## KI-001: A\n\n- **Impact:** a\n\n## KI-002: B\n\n- **Impact:** b\n\n## KI-003: C\n\n- **Impact:** c\n"
                self.list.write_bytes(text.replace("\n", ending).encode())
                self.lliki("task", "new", "x", "--title", "Fix")
                self.lliki("issues", "resolve", "KI-002", "--task", "TASK-001")
                rest = text.replace("## KI-002: B\n\n- **Impact:** b\n\n", "")
                self.assertEqual(self.list.read_bytes(), rest.replace("\n", ending).encode())

    def test_result_section_with_text_after_it(self):
        self.new("One")
        self.new("Two")
        self.lliki("task", "new", "## Result\n\nDone.\n\n## Notes\n\nn", "--title", "Fix")
        self.lliki("issues", "resolve", "KI-001", "--task", "TASK-001")
        self.lliki("issues", "resolve", "KI-002", "--task", "TASK-001")
        self.assertIn("Done.\n\n- Resolved KI-001: One\n- Resolved KI-002: Two\n\n## Notes\n\nn", self.task_text(1))

    def test_refusals_change_nothing(self):
        self.lliki("issues", "new", "--title", "Guess", code=2)
        self.new("X", "--found-in", "TASK-099", code=2)
        self.lliki("issues", "resolve", "KI-001", "--task", "TASK-001", code=2)
        self.lliki("task", "new", "--from-issue", "KI-001", code=2)
        self.new("Dry", "--dry-run")
        self.assertEqual(self.list.read_bytes(), self.initial)
        self.new("Real")
        before = self.list.read_bytes()
        self.lliki("task", "new", "--from-issue", "KI-001", "--private", code=2)
        self.lliki("task", "new", "--from-issue", "KI-001", "--dry-run")
        self.assertEqual(self.list.read_bytes(), before)

    def test_json_list(self):
        self.new()
        data = json.loads(self.lliki("issues", "--json"))
        self.assertEqual([(e["id"], e["title"], e["task"]) for e in data["entries"]], [("KI-001", "Accents fail", None)])


if __name__ == "__main__":
    unittest.main()
