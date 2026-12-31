"""Grouped document operations share notes conventions."""
import json
import os
import shlex
import runpy
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))

try:
    from wp03_support import IsolatedHome, git, mark_private, run
except ImportError:
    from tests.wp03_support import IsolatedHome, git, mark_private, run


class GroupDocuments(IsolatedHome):
    use_git = True

    def test_scoped_private_documents(self):
        for group, folder in (("doc", "docs"), ("explore", "exploratory")):
            code, out, err = self.make(group, "new", "Secret", "--filename", "secret.md")
            self.assertEqual(code, 0, err)
            mark_private(self.root, f"wiki/{folder}/secret.md")
            self.assertIn("[private]", self.make(group, "list")[1])
            self.assertNotIn("Secret", self.make(group, "list", "--public", "--json")[1])
            data = json.loads(self.make(group, "list", "--private", "--json")[1])
            self.assertTrue(data[folder][0]["private"])
            self.append(group, "secret", folder)
            data = json.loads(self.make(group, "show", "secret.md", "--json")[1])
            self.assertIn("\nNew line\n", data["text"])
            self.assertEqual(self.make(group, "show", "../secret")[0], 2)

    def append(self, group, name, folder):
        source = self.root / "input.txt"
        source.write_text("New line", encoding="utf-8")
        code, out, err = self.make(group, "append", name, "--file", str(source), "--json")
        self.assertEqual(code, 0, err)
        path = json.loads(out)["path"]
        self.assertTrue(path.startswith(f"wiki/{folder}/"))
        self.assertIn("\nNew line\n", self.read(path))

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

    def test_documented_examples(self):
        from lliki.core import config

        config.set_value("shared_learning", {
            "directory": str(self.home / "shared"), "projects": {str(self.root): "example"},
        })
        git(self.root, "add", ".")
        git(self.root, "commit", "-qm", "Initial wiki")
        previous = Path.cwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(self.root)
        for name in ("changes.md", "results.md"):
            Path(name).write_text("Example", encoding="utf-8")
        for command in (
            'task new Example', 'explore new Experiment --filename experiment.md',
            'doc new "API"', 'doc list', 'doc show api', 'explore show experiment',
            'doc new "API overview" --tag api', 'doc list --public --tag api --limit 5 --json',
            'doc show api-overview', 'doc append api-overview --heading Changes --file changes.md',
            'explore append experiment --file results.md', 'task append TASK-001 --file results.md',
            'search --scope docs TERM', 'search --scope decisions "file lock"',
            'decisions search "file lock"', 'check --fix', 'lessons sync', 'learning sync',
            'task evidence refresh TASK-001', 'task evidence capture TASK-001',
        ):
            with self.subTest(command=command):
                code, out, err = run(*shlex.split(command))
                self.assertEqual(code, 0, (out, err))

    def test_markdown_and_repeated_heading(self):
        body = "~~~python\nprint(1)\n~~~\n\n- first\n- second"
        for group, name in (("task", "TASK-001"), ("doc", "example"), ("explore", "example")):
            self.assertEqual(self.make(group, "new", "Example")[0], 0)
            args = (group, "append", name)
            self.assertEqual(self.make(*args, "  ")[0], 2)
            result = json.loads(self.make(*args, body, "--dry-run", "--json")[1])
            path = result["path"]
            self.assertNotIn(body, self.read(path))
            self.assertEqual(self.make(*args, body)[0], 0)
            self.assertIn(body, self.read(path))
            for _ in range(2):
                self.assertEqual(self.make(*args, "--heading", "Same", "text", "--level", "3")[0], 0)
            self.assertEqual(self.read(path).count("### Same\n\ntext"), 2)
            if group == "task":
                self.assertEqual(self.make(group, "append", Path(path).name, "More")[0], 0)

    def test_group_help(self):
        for group in ("task", "doc", "explore"):
            from contextlib import redirect_stdout
            from io import StringIO
            from lliki.cli import build_parser

            output = StringIO()
            with redirect_stdout(output), self.assertRaises(SystemExit) as exit_code:
                build_parser().parse_args([group, "--help"])
            self.assertEqual(exit_code.exception.code, 0)
            help_text = " ".join(output.getvalue().split())
            self.assertIn("Append Markdown", help_text)
            if group == "task":
                self.assertIn("refresh or capture", help_text)
            else:
                self.assertIn("Show a document", help_text)
