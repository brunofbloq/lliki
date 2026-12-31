"""TASK-148: the end of input (Ctrl+D) at a question cancels like Ctrl+C, in one place."""
from __future__ import annotations

import ast
import io
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Dict, List, Tuple
from unittest import mock

try:  # a pseudo terminal exists on POSIX only
    import pty
    import select
    import time
except ImportError:  # Windows
    pty = None

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src"
NOTE = "# A note\n\nBody text\n"


def clean_env(**extra: str) -> Dict[str, str]:
    """The environment of a real ``lliki`` process: no inherited LLIKI_* variable."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("LLIKI_")}
    env.update(PYTHONPATH=str(SRC), LLIKI_NO_UPDATE_CHECK="1", PYTHONUTF8="1")
    env.update(extra)
    return env


def folder_state(root: Path) -> Dict[str, bytes]:
    """Every path below ``root`` except Git's own files, with the bytes of a file."""
    if not root.exists():
        return {}
    state = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if relative == ".git" or relative.startswith(".git/"):
            continue
        state[relative] = b"<dir>" if path.is_dir() else path.read_bytes()
    return state


def local_state(root: Path) -> Dict[str, object]:
    """The recorded checks and the temporary worktrees: what a cancel must leave as it was."""
    records = {}
    lliki = root / ".git" / "lliki"
    if lliki.is_dir():
        for path in sorted(lliki.rglob("*")):
            if path.is_file():
                records[path.relative_to(root).as_posix()] = (path.read_bytes(), path.stat().st_mtime_ns)
    worktrees_dir = root / ".git" / "worktrees"
    worktrees = sorted(path.name for path in worktrees_dir.glob("*")) if worktrees_dir.is_dir() else []
    return {"records": records, "worktrees": worktrees}


class _TTY(io.StringIO):
    def isatty(self) -> bool:
        return True


def run_in_process(argv, cwd, *, answers=(), stdin_text: str = "", home: Path = None) -> Tuple[int, str, str]:
    """Run ``main`` with a terminal-looking output and a replacement for ``input``.

    ``answers`` are returned by ``input`` in order; when they end, ``input`` raises ``EOFError``
    as Ctrl+D does. An exception in ``answers`` is raised instead (for Ctrl+C).
    """
    out, err = _TTY(), io.StringIO()
    pending = list(answers)

    def fake_input(prompt: str = "") -> str:
        print(prompt, end="", file=out)
        if not pending:
            raise EOFError()
        answer = pending.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer

    env = {"LLIKI_AGENT": "", "LLIKI_NO_INPUT": "", "LLIKI_NO_UPDATE_CHECK": "1", "LLIKI_NO_BANNER": "1"}
    if home is not None:
        env["LLIKI_HOME"] = str(home)
    before = os.getcwd()
    os.chdir(str(cwd))
    try:
        with mock.patch.dict(os.environ, env), mock.patch("sys.stdin", _TTY(stdin_text)), \
                mock.patch("sys.stdout", out), mock.patch("sys.stderr", err), \
                mock.patch("builtins.input", fake_input):
            code = main(list(argv))
    finally:
        os.chdir(before)
    return code, out.getvalue(), err.getvalue()


class Terminal:
    """A child process on a real pseudo terminal: its standard input and output, and a pipe
    for standard error so a test sees what was written there."""

    def __init__(self, argv, cwd, env=None, *, stderr_pipe: bool = True) -> None:
        self.master, slave = pty.openpty()
        self.proc = subprocess.Popen(
            argv, cwd=str(cwd), env=env if env is not None else clean_env(), stdin=slave, stdout=slave,
            stderr=subprocess.PIPE if stderr_pipe else slave, close_fds=True)
        os.close(slave)
        self.text = ""
        self.err_text = ""
        self._open = {"out": True, "err": self.proc.stderr is not None}

    def _read(self, timeout: float) -> bool:
        """Read what is ready; return False when both streams are closed."""
        sources = {}
        if self._open["out"]:
            sources[self.master] = "out"
        if self._open["err"]:
            sources[self.proc.stderr.fileno()] = "err"
        if not sources:
            return False
        ready, _, _ = select.select(list(sources), [], [], timeout)
        if not ready:
            return True
        for fd in ready:
            try:
                chunk = os.read(fd, 4096)
            except OSError:  # the child closed its terminal
                chunk = b""
            name = sources[fd]
            if not chunk:
                self._open[name] = False
            elif name == "out":
                self.text += chunk.decode("utf-8", "replace")
            else:
                self.err_text += chunk.decode("utf-8", "replace")
        return True

    def expect(self, text: str, timeout: float = 60) -> "Terminal":
        deadline = time.monotonic() + timeout
        while text not in self.text + self.err_text:
            if time.monotonic() > deadline or not self._read(0.2):
                self.stop()
                raise AssertionError(f"never saw {text!r}; output so far:\n{self.text}\nerr:\n{self.err_text}")
        return self

    def send(self, data: bytes) -> None:
        os.write(self.master, data)

    def stop(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(timeout=10)
        try:
            os.close(self.master)
        except OSError:
            pass
        if self.proc.stderr is not None:
            self.proc.stderr.close()

    def finish(self, timeout: float = 60) -> Tuple[int, str, str]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and self._read(0.2):
            pass
        try:
            code = self.proc.wait(timeout=max(1.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            self.stop()
            raise AssertionError(f"the command did not end; output so far:\n{self.text}\nerr:\n{self.err_text}")
        err = self.err_text
        self.stop()
        return code, self.text, err

    def finish_cancelled(self, where: str) -> Tuple[int, str, str]:
        code, out, err = self.finish()
        self.assert_cancelled(code, out, err, where)
        return code, out, err

    def assert_cancelled(self, code: int, out: str, err: str, where: str) -> None:
        message = f"{where}: exit {code}\nout:\n{out}\nerr:\n{err}"
        if code != 130:
            raise AssertionError(message)
        if "Cancelled." not in err:
            raise AssertionError(f"{where}: no Cancelled. on stderr\n{message}")
        if "Traceback" in out + err:
            raise AssertionError(f"{where}: traceback\n{message}")


class FolderCase(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "project"
        self.root.mkdir()
        self.home = self.base / "home"
        (self.root / "app.py").write_text("print('hi')\n", encoding="utf-8")

    def env(self, **extra: str) -> Dict[str, str]:
        return clean_env(LLIKI_NO_BANNER="1", LLIKI_HOME=str(self.home), **extra)

    def state(self) -> Tuple[Dict[str, bytes], Dict[str, bytes]]:
        return folder_state(self.root), folder_state(self.home)


class InitTerminalTests(FolderCase):
    """Ctrl+D at each question of ``lliki init`` on a real pseudo terminal."""

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_ctrl_d_at_the_setup_mode_question_writes_no_file(self):
        before = self.state()
        term = Terminal([sys.executable, "-m", "lliki", "init", "--root", str(self.root)], self.root, env=self.env())
        term.expect("Select [1]:").send(b"\x04")
        term.finish_cancelled("setup mode")
        self.assertEqual(self.state(), before)

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_ctrl_d_at_the_agent_selection_writes_no_file(self):
        before = self.state()
        term = Terminal([sys.executable, "-m", "lliki", "init", "--root", str(self.root), "--custom"],
                        self.root, env=self.env())
        term.expect("Select agents").send(b"\x04")
        term.finish_cancelled("agent selection")
        self.assertEqual(self.state(), before)

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_ctrl_d_at_the_confirmation_question_writes_no_file(self):
        before = self.state()
        term = Terminal([sys.executable, "-m", "lliki", "init", "--root", str(self.root)], self.root, env=self.env())
        term.expect("Select [1]:").send(b"1\n")
        term.expect("Proceed with this setup?").send(b"\x04")
        term.finish_cancelled("confirmation")
        self.assertEqual(self.state(), before)

    def test_end_of_input_at_each_question_without_a_terminal(self):
        before = self.state()
        for argv, answers in (
            (["init", "--root", str(self.root)], []),  # setup mode
            (["init", "--root", str(self.root)], ["1"]),  # Proceed with this setup?
            (["init", "--root", str(self.root), "--custom"], []),  # agent selection
        ):
            with self.subTest(argv=argv, answers=answers):
                code, out, err = run_in_process(argv, self.root, answers=answers, home=self.home)
                self.assertEqual(code, 130, out + err)
                self.assertIn("Cancelled.", err)
                self.assertNotIn("Traceback", out + err)
                self.assertEqual(self.state(), before)

    def test_ctrl_c_without_a_terminal_is_unchanged(self):
        before = self.state()
        code, out, err = run_in_process(["init", "--root", str(self.root)], self.root,
                                        answers=[KeyboardInterrupt()], home=self.home)
        self.assertEqual(code, 130, out + err)
        self.assertIn("Cancelled.", err)
        self.assertNotIn("Traceback", out + err)
        self.assertEqual(self.state(), before)

    def test_an_empty_answer_still_takes_the_default(self):
        code, out, err = run_in_process(["init", "--root", str(self.root)], self.root,
                                        answers=["", ""], home=self.home)
        self.assertEqual(code, 0, out + err)
        self.assertIn("Setup summary", out)
        self.assertTrue((self.root / "wiki" / "wiki-index.md").is_file())

    def test_a_wrong_answer_is_asked_again_as_before(self):
        code, out, err = run_in_process(["init", "--root", str(self.root)], self.root,
                                        answers=["9", "1", "y"], home=self.home)
        self.assertEqual(code, 0, out + err)
        self.assertIn("Please select a valid number.", out)
        self.assertTrue((self.root / "wiki" / "wiki-index.md").is_file())
        before = self.state()
        code, out, err = run_in_process(["init", "--root", str(self.root), "--custom"], self.root,
                                        answers=["", "maybe", "n", "n"], home=self.home)
        self.assertEqual(code, 1, out + err)
        self.assertIn("Please answer y or n.", out)
        self.assertIn("Cancelled; nothing was changed.", out)
        self.assertEqual(self.state(), before)


class VerifyCase(FolderCase):
    """A committed repository with one active task and one recorded check that writes ``ran.txt``."""

    def setUp(self) -> None:
        super().setUp()
        for argv in (["init", "-q"], ["add", "-A"],
                     ["-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "base"]):
            subprocess.run(["git", "-C", str(self.root), *argv], check=True, capture_output=True)
        (self.root / "wiki" / "tasks").mkdir(parents=True)
        (self.root / "wiki" / "wiki-index.md").write_text("# Index\n", encoding="utf-8")
        (self.root / "wiki" / "tasks" / "TASK-001-work.md").write_text(
            "---\nid: TASK-001\ntitle: Do the work\nstatus: active\n---\n# Do the work\n\n## Goal\n\nWork.\n",
            encoding="utf-8")
        for argv in (["add", "-A"], ["-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "task"]):
            subprocess.run(["git", "-C", str(self.root), *argv], check=True, capture_output=True)
        self.marker = self.root / "ran.txt"
        command = [sys.executable, "-c", "import pathlib; pathlib.Path('ran.txt').write_text('x')"]
        result = subprocess.run([sys.executable, "-m", "lliki", "task", "verify", "run", "TASK-001",
                                 "--watch", "wiki/wiki-index.md", "--", *command], cwd=str(self.root),
                                env=self.env(), capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(self.marker.is_file())
        self.marker.unlink()

    def state(self):
        return folder_state(self.root), local_state(self.root), self.marker.exists()


class VerifyTerminalTests(VerifyCase):
    """Ctrl+D at "Run them?" of ``task verify rerun`` and ``task verify contrast``."""

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_ctrl_d_at_run_them_of_rerun(self):
        before = self.state()
        term = Terminal([sys.executable, "-m", "lliki", "task", "verify", "rerun", "TASK-001", "--all"],
                        self.root, env=self.env())
        term.expect("Run them?").send(b"\x04")
        term.finish_cancelled("rerun")
        self.assertEqual(self.state(), before)

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_ctrl_d_at_run_them_of_contrast(self):
        before = self.state()
        term = Terminal([sys.executable, "-m", "lliki", "task", "verify", "contrast", "TASK-001"],
                        self.root, env=self.env())
        term.expect("Run them?").send(b"\x04")
        term.finish_cancelled("contrast")
        self.assertEqual(self.state(), before)

    def test_end_of_input_at_run_them_without_a_terminal(self):
        before = self.state()
        for argv in (["task", "verify", "rerun", "TASK-001", "--all"], ["task", "verify", "contrast", "TASK-001"]):
            with self.subTest(argv=argv):
                code, out, err = run_in_process(argv, self.root, home=self.home)
                self.assertEqual(code, 130, out + err)
                self.assertIn("Cancelled.", err)
                self.assertNotIn("Traceback", out + err)
                self.assertIn("Run them?", out)
                self.assertEqual(self.state(), before)

    def test_ctrl_c_at_run_them_without_a_terminal_is_unchanged(self):
        before = self.state()
        code, out, err = run_in_process(["task", "verify", "rerun", "TASK-001", "--all"], self.root,
                                        answers=[KeyboardInterrupt()], home=self.home)
        self.assertEqual(code, 130, out + err)
        self.assertIn("Cancelled.", err)
        self.assertNotIn("Traceback", out + err)
        self.assertEqual(self.state(), before)


class NotesNewTests(FolderCase):
    """``notes new`` reads its text until Ctrl+D on purpose (out of scope of the cancel)."""

    def setUp(self) -> None:
        super().setUp()
        result = subprocess.run([sys.executable, "-m", "lliki", "init", "--yes", "--root", str(self.root)],
                                cwd=str(self.root), env=self.env(), capture_output=True, text=True,
                                encoding="utf-8", timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def notes(self) -> List[Path]:
        folder = self.root / "wiki" / "notes"
        return [path for path in folder.glob("*.md") if path.name != "notes-index.md"]

    def test_end_of_input_after_a_text_creates_the_note(self):
        code, out, err = run_in_process(["notes", "new"], self.root, stdin_text=NOTE, home=self.home)
        self.assertEqual(code, 0, out + err)
        self.assertIn("Created", out)
        self.assertEqual(len(self.notes()), 1)
        self.assertIn("Body text", self.notes()[0].read_text(encoding="utf-8"))

    def test_end_of_input_without_a_text_exits_2(self):
        before = folder_state(self.root)
        code, out, err = run_in_process(["notes", "new"], self.root, stdin_text="", home=self.home)
        self.assertEqual(code, 2, out + err)
        self.assertIn("Empty input; nothing was created", err)
        self.assertEqual(self.notes(), [])
        self.assertEqual(folder_state(self.root), before)

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_ctrl_d_after_a_text_in_a_terminal_creates_the_note(self):
        term = Terminal([sys.executable, "-m", "lliki", "notes", "new"], self.root, env=self.env(),
                        stderr_pipe=False)
        term.expect("finish with Ctrl-D").send(NOTE.encode("utf-8") + b"\x04")
        code, out, _ = term.finish()
        self.assertEqual(code, 0, out)
        self.assertIn("Created", out)
        self.assertEqual(len(self.notes()), 1)

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_ctrl_d_without_a_text_in_a_terminal_exits_2(self):
        before = folder_state(self.root)
        term = Terminal([sys.executable, "-m", "lliki", "notes", "new"], self.root, env=self.env(),
                        stderr_pipe=False)
        term.expect("finish with Ctrl-D").send(b"\x04")
        code, out, _ = term.finish()
        self.assertEqual(code, 2, out)
        self.assertIn("Empty input; nothing was created", out)
        self.assertEqual(folder_state(self.root), before)


class OnePlaceTests(unittest.TestCase):
    def test_no_input_call_is_outside_the_one_prompt_helper(self):
        callers = []
        for path in sorted((SRC / "lliki").rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "input":
                    callers.append(path.relative_to(SRC).as_posix())
        self.assertEqual(sorted(set(callers)), ["lliki/core/interaction.py"])

        path = SRC / "lliki" / "core" / "interaction.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
        owners = [node.name for node in ast.walk(tree)
                  if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                  for inner in ast.walk(node)
                  if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id == "input"]
        self.assertEqual(owners, ["prompt"])


if __name__ == "__main__":
    unittest.main()
