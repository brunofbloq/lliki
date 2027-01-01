"""TASK-111: a missing wiki must not look like an empty one."""
from __future__ import annotations

import io
import json
import runpy
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Tuple

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main

NOTICE = "no wiki folder found here"
ROUTING_KEYS = {
    "mode", "entry", "scratchpad", "active_task", "decisions", "lessons", "collections",
    "tasks", "docs", "exploratory", "notes",
}


def cli(*argv: str) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


class MissingWikiTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.r = ("--root", str(self.root))

    def test_text_output_warns_on_stderr_and_keeps_exit_code(self):
        for argv, stdout in (
            (("search", "lock"), "No matches.\n"),
            (("tasks", "list"), "0 task(s)\n"),
            (("tasks", "list", "--brief"), "0 task(s)\n"),
            (("tasks", "counter"), None),
            (("context",), None),
        ):
            with self.subTest(argv=argv):
                code, out, err = cli(*argv, *self.r)
                self.assertEqual(code, 0)
                self.assertEqual(err.count(NOTICE), 1)
                self.assertTrue(err.startswith("WARNING: "))
                self.assertNotIn(NOTICE, out)
                if stdout is not None:
                    self.assertEqual(out, stdout)
        self.assertEqual(list(self.root.iterdir()), [])  # read-only

    def test_json_output_carries_the_warning(self):
        for argv in (
            ("search", "lock", "--json"), ("tasks", "list", "--json"), ("tasks", "list", "--brief", "--json"),
            ("tasks", "counter", "--json"), ("context", "--format", "json"),
        ):
            with self.subTest(argv=argv):
                code, out, err = cli(*argv, *self.r)
                self.assertEqual((code, err), (0, ""))
                self.assertTrue(any(NOTICE in item for item in json.loads(out)["warnings"]))

    def test_routing_json_keeps_its_keys(self):
        code, out, err = cli("context", "--json", *self.r)
        self.assertEqual(code, 0)
        self.assertEqual(set(json.loads(out)), ROUTING_KEYS)
        self.assertIn(NOTICE, err)

    def test_markdown_export_carries_the_warning(self):
        code, out, _ = cli("context", "--format", "markdown", *self.r)
        self.assertEqual(code, 0)
        self.assertIn(f"- WARNING: {NOTICE}", out)

    def test_unknown_task_names_the_missing_wiki(self):
        for argv in (("tasks", "show", "TASK-001"), ("context", "--task", "TASK-001")):
            with self.subTest(argv=argv):
                code, _, err = cli(*argv, *self.r)
                self.assertEqual(code, 2)
                self.assertIn("No such task: TASK-001 (no wiki folder found here", err)
        code, _, err = cli("tasks", "show", "TASK-001", "--json", *self.r)
        self.assertEqual((code, json.loads(err)["code"]), (2, "task-not-found"))

    def test_no_warning_with_a_wiki(self):
        self.assertEqual(cli("init", "--default", "--non-interactive", *self.r)[0], 0)
        for argv in (("search", "nothinghere"), ("tasks", "list"), ("tasks", "counter"), ("context",)):
            with self.subTest(argv=argv):
                code, _, err = cli(*argv, *self.r)
                self.assertEqual((code, err), (0, ""))
        self.assertNotIn("warnings", json.loads(cli("tasks", "list", "--json", *self.r)[1]))
        self.assertTrue(cli("tasks", "show", "TASK-001", *self.r)[2].rstrip().endswith("No such task: TASK-001"))

    def test_only_the_tasks_folder_is_missing(self):
        self.assertEqual(cli("init", "--default", "--non-interactive", *self.r)[0], 0)
        shutil.rmtree(self.root / "wiki" / "tasks")
        code, out, err = cli("tasks", "list", *self.r)
        self.assertEqual((code, out), (0, "0 task(s)\n"))
        self.assertIn("no wiki/tasks folder found here", err)
        self.assertIn("lliki update", err)


if __name__ == "__main__":
    unittest.main()
