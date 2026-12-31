"""The tests never touch the Git repository or configuration of their caller (TASK-120)."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import isolation  # noqa: F401
except ImportError:
    from tests import isolation  # noqa: F401

TESTS = Path(__file__).resolve().parent
# Each starts Git in its own way: shared helper, own helper, or only through lliki.
SAMPLES = (
    "test_verify.WatchedFilesTests.test_tracked_file_rewritten_with_the_same_content_still_counts",
    "test_completion_evidence.CompleteTests.test_range_files_hashes_and_checks",
    "test_worktree_handover.LinkedWorktreeTests.test_standby_in_one_worktree_is_restored_by_start_in_another",
    "test_clean_clone_scratchpad",
    "test_benchmark_guard",
    "test_cli_subprocess",
)


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def files(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


class IsolationTests(unittest.TestCase):
    def test_no_inherited_git_setting_is_left(self):
        left = {name for name in os.environ if name.upper().startswith("GIT_")}
        self.assertLessEqual(left, {*isolation.KEEP, "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"})
        self.assertEqual(os.environ["GIT_CONFIG_GLOBAL"], os.devnull)
        self.assertIn("lliki-test-home-", str(Path.home()))

    def test_every_test_and_benchmark_file_loads_it(self):
        loads = re.compile(r"^\s*(import (isolation|bench_cli)\b|from (tests\.)?wp03_support import)", re.M)
        missing = [p.name for p in sorted(TESTS.glob("*.py"))
                   if p.name != "isolation.py" and not loads.search(p.read_text(encoding="utf-8"))]
        self.assertEqual(missing, [], "add the `import isolation` lines of test_isolation.py")

    def test_tests_started_from_a_git_hook_leave_the_repository_alone(self):
        for sample in SAMPLES:
            with self.subTest(sample), tempfile.TemporaryDirectory() as temp:
                caller, config = Path(temp, "caller"), Path(temp, "gitconfig")
                git("init", "-q", str(caller))
                (caller / "file.txt").write_text("text\n", encoding="utf-8")
                git("-C", str(caller), "add", "-A")
                git("-C", str(caller), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "base")
                config.write_text("[user]\n\tname = caller\n", encoding="utf-8")
                before = files(Path(temp))
                env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(TESTS.parent / "src"), str(TESTS))),
                           GIT_DIR=str(caller / ".git"), GIT_WORK_TREE=str(caller),
                           GIT_INDEX_FILE=str(caller / ".git" / "index"), GIT_CONFIG_GLOBAL=str(config))
                done = subprocess.run([sys.executable, "-m", "unittest", sample], cwd=str(TESTS), env=env,
                                      stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                self.assertEqual(done.returncode, 0, done.stdout.decode("utf-8", "replace")[-3000:])
                after = files(Path(temp))
                self.assertEqual([name for name in {**before, **after} if before.get(name) != after.get(name)], [])


if __name__ == "__main__":
    unittest.main()
