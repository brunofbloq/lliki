"""Regression coverage for the v1 title adapters and maintained docs."""
import io
import json
import runpy
from unittest import mock
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from wp03_support import IsolatedHome, git, run, snapshot


class CreationTests(IsolatedHome):
    use_git = True

    def success(self, *args):
        code, out, err = self.make(*args)
        self.assertEqual(code, 0, err)
        return out

    def test_new_uses_the_unified_engine_and_shared_counter(self):
        with mock.patch("sys.stdin") as stream:
            for kind, label in (("note", "private, not indexed"), ("task", "id TASK-001"),
                                ("explore", "shared, indexed")):
                args = (kind, "new", "First", "--tag", "alpha")
                before = snapshot(self.root)
                self.assertIn("Would create", self.success(*args, "--dry-run"))
                self.assertEqual(snapshot(self.root), before)
                code, out, err = self.make(*args)
                self.assertEqual(code, 0, err)
                self.assertIn(label, out)
                if kind == "note":
                    self.assertNotIn("shared note", err)
                if kind != "task":
                    self.assertEqual(self.make(*args)[0], 2)
            stream.assert_not_called()
            self.assertFalse(stream.method_calls)
        task = json.loads(self.success("task", "-n", "# Second", "--template", "bug", "--json"))
        self.assertEqual(task["id"], "TASK-002")
        self.assertIn("Steps to Reproduce", self.read(task["path"]))
        self.assertIn("TASK-003", self.success("task", "new", "Third"))

    def test_visibility_and_conflicts(self):
        for kind, folder in (("note", "notes"), ("task", "tasks"),
                             ("explore", "exploratory"), ("doc", "docs")):
            index = f"wiki/{folder}/{folder}-index.md"
            for mode in (("-n", "Local"), ("new", "Legacy")):
                if kind == "doc" and mode[0] == "new":
                    continue
                args = (kind, *mode, "--private")
                if kind != "note":  # only notes can be private (DEC-074)
                    self.assertEqual(self.make(*args)[0], 2)
                    continue
                self.assertEqual(self.make(*args, "--index")[0], 2)
                self.success(*args)
                name = mode[1].lower()
                path, = (self.root / "wiki" / folder).glob(f"*{name}.md")
                self.assertIn("private: true", path.read_text(encoding="utf-8"))
                self.assertEqual(git(self.root, "check-ignore", str(path)).returncode, 0)
                self.assertNotIn(name, self.read(index))
                original = path.read_bytes()
                self.assertEqual(self.make(kind, "-n", "Changed", "--filename", path.name)[0], 2)
                self.assertEqual(path.read_bytes(), original)
            run("config", "set", f"documents.{folder}.private", "true")
            if kind == "note":
                result = json.loads(self.success(kind, "-n", "Hidden", "--json"))
                self.assertTrue(result["private"])
                self.success(kind, "-n", "Shared", "--index")
            else:
                self.assertEqual(self.make(kind, "-n", "Hidden")[0], 2)
                self.success(kind, "-n", "Shared", "--public")
            self.assertIn("shared", self.read(index))

    def test_docs_capture_discovery_and_revision(self):
        source = self.root / "design.md"
        source.write_text("# CAN architecture\n\nBus topology", encoding="utf-8")
        args = ("doc", "-n", "--file", str(source), "--json")
        before = snapshot(self.root)
        self.success(*args, "--dry-run")
        self.assertEqual(snapshot(self.root), before)
        path = json.loads(self.success(*args))["path"]
        self.assertEqual(path, "wiki/docs/can-architecture.md")
        self.assertNotIn("revision_status", self.read(path))
        self.assertNotIn("last_reviewed", self.read(path))
        self.assertIn(path, self.success("search", "topology", "--scope", "docs"))
        self.success("append", path, "New section")
        self.success("doc", "stale", path)
        self.success("doc", "revision-needed", path)
        self.success("doc", "reviewed", path, "--date", "2026-01-01")
        self.assertIn("New section", self.read(path))
        self.assertIn("2026-01-01", self.read(path))

    def test_docs_stdin_template_and_filename(self):
        templates = self.root / "wiki/templates/docs"
        templates.mkdir(parents=True, exist_ok=True)
        (templates / "design.md").write_text("# {title}\n\n## Design\n{body}", encoding="utf-8")
        run("config", "set", "documents.docs.filename_pattern", "spec-{slug}.md")
        with mock.patch("sys.stdin", io.StringIO("# Protocol\nPayload")):
            self.success("doc", "--stdin", "--template", "design")
        self.assertEqual(self.read("wiki/docs/spec-protocol.md"), "# Protocol\n\n## Design\nPayload\n")
        (templates / "default.md").write_text(
            "---\nprivate: false\n---\n# {title}\n{body}", encoding="utf-8"
        )
        self.success("doc", "-n", "# Open")
        self.assertIn("private: false", self.read("wiki/docs/spec-open.md"))
