"""LLIKI-092 / DEC-038: the tracked tasks index never depends on the ignored local scratchpad."""
from __future__ import annotations

import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core.bootstrap import initialize_repository
from lliki.core.context import scratchpad_route
from lliki.core.doctor import run_doctor
from lliki.core.indexing import refresh_indexes
from lliki.core.models import SetupConfig

REPO = Path(__file__).resolve().parents[1]
SCRATCHPAD = "wiki/tasks/scratchpad.md"
INDEX = "wiki/tasks/tasks-index.md"
ACTIVE_TASK = "---\nid: T-1\ntitle: Active work\nstatus: active\npriority: high\n---\n# Task\n"
ACTIVE_SCRATCHPAD = "# S\n\n## Task\n\n- **File:** `wiki/tasks/T-1-active.md`\n\n## Next Action\n\nGo.\n"


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)


def cli(root, *argv):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "lliki", *argv], cwd=str(root), env=env, text=True, encoding="utf-8",
        capture_output=True, stdin=subprocess.DEVNULL, check=False, timeout=120,
    )


class TasksIndexScratchpadTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        initialize_repository(self.root, SetupConfig(), interactive=False, yes=True)

    def index(self) -> str:
        refresh_indexes(self.root, ["tasks"])
        return (self.root / INDEX).read_text(encoding="utf-8")

    def test_index_never_links_the_scratchpad_present_or_absent(self):
        present = self.index()
        self.assertTrue((self.root / SCRATCHPAD).exists())
        (self.root / SCRATCHPAD).unlink()
        absent = self.index()
        self.assertEqual(present, absent)  # deterministic: same bytes either way
        self.assertNotIn("scratchpad", absent.lower())

    def test_active_task_routing_still_uses_the_local_scratchpad(self):
        (self.root / "wiki/tasks/T-1-active.md").write_text(ACTIVE_TASK, encoding="utf-8")
        (self.root / SCRATCHPAD).write_text(ACTIVE_SCRATCHPAD, encoding="utf-8")
        mode, target = scratchpad_route(self.root)
        self.assertEqual((mode, target), ("resume", "wiki/tasks/T-1-active.md"))
        text = self.index()
        self.assertIn("**Task:**", text)
        self.assertIn("T-1", text.split("## Current Task", 1)[1])
        self.assertNotIn("tasks/scratchpad", text)

    def test_init_and_update_still_create_the_local_scratchpad(self):
        (self.root / SCRATCHPAD).unlink()
        self.assertEqual(cli(self.root, "update").returncode, 0)
        self.assertTrue((self.root / SCRATCHPAD).is_file())

    def test_doctor_is_quiet_about_an_absent_ignored_scratchpad(self):
        (self.root / SCRATCHPAD).unlink()
        codes = {issue["code"] for issue in run_doctor(self.root)["issues"]}
        self.assertFalse(codes & {"missing-scratchpad", "missing-file", "broken-link", "stale-index"}, codes)
        self.assertEqual(cli(self.root, "index", "--check").returncode, 0)

    def test_doctor_still_reports_present_scratchpad_problems(self):
        (self.root / SCRATCHPAD).write_text("# nothing useful\n", encoding="utf-8")
        codes = {issue["code"] for issue in run_doctor(self.root)["issues"]}
        self.assertIn("scratchpad-missing-section", codes)

    def test_absent_scratchpad_is_still_reported_when_not_ignored(self):
        (self.root / SCRATCHPAD).unlink()
        (self.root / ".gitignore").write_text("", encoding="utf-8")
        codes = {issue["code"] for issue in run_doctor(self.root)["issues"]}
        self.assertIn("missing-scratchpad", codes)
        self.assertIn("scratchpad-not-ignored", codes)


@unittest.skipUnless(subprocess.run(["git", "--version"], capture_output=True).returncode == 0, "git is not available")
class CleanCloneTests(unittest.TestCase):
    def test_fresh_clone_without_scratchpad_passes_strict_doctor_and_index_check(self):
        with tempfile.TemporaryDirectory() as temp:
            origin = Path(temp) / "origin"
            origin.mkdir()
            git(origin, "init", "-q")
            git(origin, "config", "user.email", "t@example.invalid")
            git(origin, "config", "user.name", "t")
            shutil.copytree(REPO / "wiki" / "docs" / "examples" / "minimal-repo", origin, dirs_exist_ok=True)
            self.assertEqual(cli(origin, "update").returncode, 0)  # creates the ignored local scratchpad
            self.assertTrue((origin / SCRATCHPAD).is_file())
            self.assertEqual(cli(origin, "doctor", "--strict").returncode, 0)
            self.assertEqual(cli(origin, "index", "--check").returncode, 0)
            git(origin, "add", "-A")
            self.assertEqual(git(origin, "ls-files", SCRATCHPAD).stdout.strip(), "")  # ignored, never committed
            self.assertEqual(git(origin, "commit", "-qm", "init").returncode, 0)
            clone = Path(temp) / "clone"
            self.assertEqual(git(Path(temp), "clone", "-q", "--no-local", str(origin), str(clone)).returncode, 0)
            self.assertFalse((clone / SCRATCHPAD).exists())
            self.assertEqual(cli(clone, "doctor", "--strict").returncode, 0)
            self.assertEqual(cli(clone, "index", "--check").returncode, 0)


if __name__ == "__main__":
    unittest.main()
