"""Grouped document operations share notes conventions."""
import json
import runpy
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))

try:
    from wp03_support import IsolatedHome
except ImportError:
    from tests.wp03_support import IsolatedHome


class GroupDocuments(IsolatedHome):
    use_git = True

    def test_scoped_private_documents(self):
        for group, folder in (("doc", "docs"), ("explore", "exploratory")):
            code, out, err = self.make(group, "new", "Secret", "--filename", "secret.md", "--private")
            self.assertEqual(code, 0, err)
            self.assertIn("[private]", self.make(group, "list")[1])
            self.assertNotIn("Secret", self.make(group, "list", "--public", "--json")[1])
            data = json.loads(self.make(group, "list", "--private", "--json")[1])
            self.assertTrue(data[folder][0]["private"])
            self.append(group, "secret", folder)
            data = json.loads(self.make(group, "show", "secret.md", "--json")[1])
            self.assertIn("- New line", data["text"])
            self.assertEqual(self.make(group, "show", "../secret")[0], 2)

    def append(self, group, name, folder):
        source = self.root / "input.txt"
        source.write_text("New line", encoding="utf-8")
        code, out, err = self.make(group, "append", name, "--file", str(source), "--json")
        self.assertEqual(code, 0, err)
        path = json.loads(out)["path"]
        self.assertTrue(path.startswith(f"wiki/{folder}/"))
        self.assertIn("- New line", self.read(path))

    def test_task_id(self):
        self.assertEqual(self.make("task", "new", "Example")[0], 0)
        self.append("task", "TASK-001", "tasks")

    def test_symlink_refused(self):
        target = self.root / "outside.md"
        target.write_text("Original", encoding="utf-8")
        try:
            (self.root / "wiki/docs/link.md").symlink_to(target)
        except OSError as exc:
            self.skipTest(str(exc))
        self.assertEqual(self.make("doc", "append", "link", "--file", str(target))[0], 2)
        self.assertEqual(target.read_text(encoding="utf-8"), "Original")

    def test_unclosed_regions_and_fences_are_preserved(self):
        path = self.root / "wiki/docs/unfinished.md"
        for text in ("~~~python\n", "<!-- lliki:managed:start id=test -->\n"):
            path.write_text(text, encoding="utf-8")
            self.assertEqual(self.make("doc", "append", "unfinished", "--file", str(path))[0], 2)
            self.assertEqual(path.read_text(encoding="utf-8"), text)
