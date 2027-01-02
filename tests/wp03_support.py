"""Shared helpers for the LLIKI-070 (WP03) tests."""
from __future__ import annotations

import io
import os
import runpy
import subprocess
import time
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from lliki.core.bootstrap import initialize_repository
from lliki.core.gitinfo import exclude_locally
from lliki.core.models import SetupConfig


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)


def git_available() -> bool:
    try:
        return subprocess.run(["git", "--version"], capture_output=True).returncode == 0
    except OSError:
        return False


def snapshot(root: Path) -> dict:
    """Relative path -> bytes for every file below ``root`` (including .git)."""
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def mark_private(root: Path, relative: str) -> None:
    """Make a document private the way older versions did for every kind (now only notes, DEC-074)."""
    path = root / relative
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        text = "---\n---\n" + text
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text.replace("---\n", "---\nprivate: true\n", 1))
    exclude_locally(root, path)


class IsolatedHome(unittest.TestCase):
    """Own LLIKI_HOME and an initialized repository per test."""

    use_git = False

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name).resolve()
        self.home = base / "home"
        self.root = base / "repo"
        self.root.mkdir()
        patcher = mock.patch.dict(os.environ, {"LLIKI_HOME": str(self.home)})
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("LLIKI_TEMPLATE_DIR", None)
        os.environ.pop("LLIKI_CONTEXT_MAX_TOKENS", None)
        os.environ.pop("LLIKI_AGENT", None)
        if self.use_git:
            if not git_available():
                self.skipTest("git is not available")
            git(self.root, "init", "-q")
            git(self.root, "config", "user.email", "t@example.invalid")
            git(self.root, "config", "user.name", "t")
        initialize_repository(self.root, SetupConfig(), interactive=False, yes=True)

    def make(self, *argv):
        return run(*argv, "--root", str(self.root))

    def read(self, relative: str) -> str:
        return (self.root / relative).read_text(encoding="utf-8")


def next_second():
    """Wait until the clock shows another second. A pass counts for a failure only from then on (DEC-086)."""
    time.sleep(1.01 - time.time() % 1)
