"""TASK-148: the end of input (Ctrl+D) at a question cancels like Ctrl+C, in one place."""
from __future__ import annotations

import ast
import io
import json
import os
import runpy
import subprocess
import symtable
import sys
import tempfile
import unittest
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

from lliki.cli import _result_text, main
from lliki.core import interaction
from lliki.core.bootstrap import apply_template_pack, initialize_repository
from lliki.core.models import SetupConfig
from lliki.core.resources import export_built_in_templates, validate_template_pack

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
    """A fake terminal stream: answers are lines, and a line without its line break is the
    end of input, as Ctrl+D is. ``interrupt`` makes the next read raise Ctrl+C's exception."""

    def __init__(self, text: str = "") -> None:
        super().__init__(text)
        self.interrupt = False

    def isatty(self) -> bool:
        return True

    def readline(self, *args) -> str:
        if self.interrupt:
            raise KeyboardInterrupt
        return super().readline(*args)


def run_in_process(argv, cwd, *, stdin_text: str = "", interrupt: bool = False,
                   home: Path = None, extra_env: Dict[str, str] = None) -> Tuple[int, str, str]:
    """Run ``main`` with a terminal-looking output and ``stdin_text`` as the typed lines.

    A last line without its line break is the end of input (Ctrl+D); ``interrupt`` raises
    ``KeyboardInterrupt`` at the first read (Ctrl+C).
    """
    out, err, stdin = _TTY(), io.StringIO(), _TTY(stdin_text)
    stdin.interrupt = interrupt
    env = {"LLIKI_AGENT": "", "LLIKI_NO_INPUT": "", "LLIKI_NO_UPDATE_CHECK": "1", "LLIKI_NO_BANNER": "1"}
    if home is not None:
        env["LLIKI_HOME"] = str(home)
    env.update(extra_env or {})
    before = os.getcwd()
    os.chdir(str(cwd))
    try:
        with mock.patch.dict(os.environ, env), mock.patch("sys.stdin", stdin), \
                mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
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

    def initialise(self) -> None:
        result = subprocess.run([sys.executable, "-m", "lliki", "init", "--yes", "--root", str(self.root)],
                                cwd=str(self.root), env=self.env(), capture_output=True, text=True,
                                encoding="utf-8", timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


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

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_ctrl_d_at_the_append_contract_question_writes_nothing_and_leaves_the_repo(self):
        (self.root / "AGENTS.md").write_text("# My own rules\n\nKeep me.\n", encoding="utf-8")
        before = self.state()
        term = Terminal([sys.executable, "-m", "lliki", "init", "--root", str(self.root)], self.root, env=self.env())
        term.expect("Select [1]:").send(b"\n")
        term.expect("Proceed with this setup?").send(b"\n")
        term.expect("Append the stable managed contract?").send(b"\x04")
        term.finish_cancelled("append contract")
        self.assertEqual(self.state(), before)

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_text_without_enter_then_ctrl_d_is_a_cancel_not_the_default_answer(self):
        before = self.state()
        term = Terminal([sys.executable, "-m", "lliki", "init", "--root", str(self.root)], self.root, env=self.env())
        term.expect("Select [1]:").send(b"\n")
        term.expect("Proceed with this setup?").send(b"n\x04\x04\x04")
        term.finish_cancelled("n without Enter, then Ctrl+D")
        self.assertEqual(self.state(), before)

    def test_end_of_input_at_each_question_without_a_terminal(self):
        (self.root / "AGENTS.md").write_text("# My own rules\n\nKeep me.\n", encoding="utf-8")
        before = self.state()
        for argv, stdin_text in (
            (["init", "--root", str(self.root)], ""),  # setup mode
            (["init", "--root", str(self.root)], "1\n"),  # Proceed with this setup?
            (["init", "--root", str(self.root)], "\n\n"),  # Append the stable managed contract?
            (["init", "--root", str(self.root), "--custom"], ""),  # agent selection
        ):
            with self.subTest(argv=argv, stdin_text=stdin_text):
                code, out, err = run_in_process(argv, self.root, stdin_text=stdin_text, home=self.home)
                self.assertEqual(code, 130, out + err)
                self.assertIn("Cancelled.", err)
                self.assertNotIn("Traceback", out + err)
                self.assertEqual(self.state(), before)

    def test_ctrl_c_at_a_question_is_unchanged(self):
        before = self.state()
        code, out, err = run_in_process(["init", "--root", str(self.root)], self.root,
                                        interrupt=True, home=self.home)
        self.assertEqual(code, 130, out + err)
        self.assertIn("Cancelled.", err)
        self.assertNotIn("Traceback", out + err)
        self.assertEqual(self.state(), before)

    def test_an_empty_answer_still_takes_the_default(self):
        code, out, err = run_in_process(["init", "--root", str(self.root)], self.root,
                                        stdin_text="\n\n", home=self.home)
        self.assertEqual(code, 0, out + err)
        self.assertIn("Setup summary", out)
        self.assertTrue((self.root / "wiki" / "wiki-index.md").is_file())

    def test_a_wrong_answer_is_asked_again_as_before(self):
        code, out, err = run_in_process(["init", "--root", str(self.root)], self.root,
                                        stdin_text="9\n1\ny\n", home=self.home)
        self.assertEqual(code, 0, out + err)
        self.assertIn("Please select a valid number.", out)
        self.assertTrue((self.root / "wiki" / "wiki-index.md").is_file())
        before = self.state()
        code, out, err = run_in_process(["init", "--root", str(self.root), "--custom"], self.root,
                                        stdin_text="\nmaybe\nn\nn\n", home=self.home)
        self.assertEqual(code, 1, out + err)
        self.assertIn("Please answer y or n.", out)
        self.assertIn("Cancelled; nothing was changed.", out)
        self.assertEqual(self.state(), before)


class TemplatesSyncTests(FolderCase):
    """A managed section that differs: the question comes before the first write."""

    def setUp(self) -> None:
        super().setUp()
        self.initialise()
        agents = self.root / "AGENTS.md"
        text = agents.read_text(encoding="utf-8")
        self.assertIn("stable repository-wide contract", text)
        agents.write_text(text.replace("stable repository-wide contract", "STALE managed section", 1),
                          encoding="utf-8")

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_ctrl_d_at_update_managed_section_writes_nothing(self):
        before = self.state()
        term = Terminal([sys.executable, "-m", "lliki", "templates", "sync", "--root", str(self.root)],
                        self.root, env=self.env())
        term.expect("Update managed section in AGENTS.md?").send(b"\x04")
        term.finish_cancelled("templates sync")
        self.assertEqual(self.state(), before)

    def test_end_of_input_at_update_managed_section_without_a_terminal(self):
        before = self.state()
        code, out, err = run_in_process(["templates", "sync", "--root", str(self.root)], self.root, home=self.home)
        self.assertEqual(code, 130, out + err)
        self.assertIn("Cancelled.", err)
        self.assertNotIn("Traceback", out + err)
        self.assertEqual(self.state(), before)


class QuestionOrderTests(FolderCase):
    """A file that needs a question only after the asking stage is never written unasked, and a
    second managed entry for the file this run just made needs no question (TASK-148)."""

    def stale_rules(self) -> None:
        rules = self.root / "wiki" / "wiki-rules.md"
        text = rules.read_text(encoding="utf-8")
        start = text.index("<!-- lliki:managed:start id=wiki-rules -->")
        end = text.index("<!-- lliki:managed:end id=wiki-rules -->")
        stale = text[:start] + "<!-- lliki:managed:start id=wiki-rules -->\nSTALE RULES\n" + text[end:]
        rules.write_text(stale, encoding="utf-8")

    def run_init(self, fake_input):
        return initialize_repository(self.root, SetupConfig(), interactive=True, yes=False,
                                     input_fn=fake_input, output_fn=lambda *_: None)["result"]

    def test_a_file_created_while_a_later_question_is_open_is_preserved(self):
        self.initialise()
        self.stale_rules()
        agents = self.root / "AGENTS.md"
        agents.unlink()
        asked = []

        def fake_input(text):
            asked.append(text)
            if not agents.exists():  # someone else makes it while the question is open
                agents.write_text("# Someone else's rules\n", encoding="utf-8")
            return "y"

        result = self.run_init(fake_input)
        self.assertEqual(len(asked), 1)
        self.assertIn("Update managed section in wiki/wiki-rules.md?", asked[0])
        self.assertIn("AGENTS.md", result.preserved)
        self.assertNotIn("AGENTS.md", result.updated)
        self.assertEqual(agents.read_text(encoding="utf-8"), "# Someone else's rules\n")
        self.assertNotIn("STALE RULES", (self.root / "wiki" / "wiki-rules.md").read_text(encoding="utf-8"))
        line, = [warning for warning in result.warnings if "AGENTS.md" in warning]
        self.assertIn("Preserved AGENTS.md", line)
        self.assertIn("`lliki init` again", line)

    def test_a_file_edited_while_a_later_question_is_open_is_preserved(self):
        self.initialise()
        self.stale_rules()
        agents = self.root / "AGENTS.md"
        asked = []

        def fake_input(text):
            asked.append(text)
            agents.write_text("# Rewritten by someone else\n", encoding="utf-8")  # no lliki section any more
            return "y"

        result = self.run_init(fake_input)
        self.assertEqual(len(asked), 1)
        self.assertIn("AGENTS.md", result.preserved)
        self.assertNotIn("AGENTS.md", result.updated)
        self.assertEqual(agents.read_text(encoding="utf-8"), "# Rewritten by someone else\n")
        line, = [warning for warning in result.warnings if "AGENTS.md" in warning]
        self.assertIn("Preserved AGENTS.md", line)
        self.assertIn("`lliki init` again", line)

    def test_templates_sync_preserves_a_file_created_while_a_question_is_open(self):
        self.initialise()
        self.stale_rules()
        agents = self.root / "AGENTS.md"
        agents.unlink()

        def fake_input(text):
            agents.write_text("# Someone else's rules\n", encoding="utf-8")  # while the question is open
            return "y"

        result = apply_template_pack(self.root, interactive=True, yes=False, input_fn=fake_input,
                                     output_fn=lambda *_: None)
        self.assertIn("AGENTS.md", result.preserved)
        self.assertEqual(agents.read_text(encoding="utf-8"), "# Someone else's rules\n")
        line, = [warning for warning in result.warnings if "AGENTS.md" in warning]
        self.assertIn("Preserved AGENTS.md", line)
        self.assertIn("`lliki templates sync` again", line)
        self.assertIn("WARNING: " + line, _result_text(result))  # the text output shows the one line

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_cli_init_preserves_a_file_created_while_a_question_is_open(self):
        self.initialise()
        self.stale_rules()
        agents = self.root / "AGENTS.md"
        agents.unlink()
        term = Terminal([sys.executable, "-m", "lliki", "init", "--root", str(self.root)], self.root, env=self.env())
        term.expect("Select [1]:").send(b"\n")
        term.expect("Proceed with this setup?").send(b"\n")
        term.expect("Update managed section in wiki/wiki-rules.md?")
        agents.write_text("# Someone else's rules\n", encoding="utf-8")  # while the question is open
        term.send(b"\n")
        code, out, err = term.finish()
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("Traceback", out + err)
        self.assertIn("Preserved AGENTS.md", out)
        self.assertIn("`lliki init` again", out)
        self.assertEqual(agents.read_text(encoding="utf-8"), "# Someone else's rules\n")
        self.assertNotIn("STALE RULES", (self.root / "wiki" / "wiki-rules.md").read_text(encoding="utf-8"))

    def custom_pack_with_two_agents_entries(self) -> Path:
        pack = self.base / "pack"
        export_built_in_templates(pack)
        file = pack / "template-pack.json"
        data = json.loads(file.read_text(encoding="utf-8"))
        agents = next(item for item in data["files"] if item["target"] == "AGENTS.md")
        (pack / "integrations" / "generic" / "extra.md").write_text(
            "<!-- lliki:managed:start id=extra-contract -->\nExtra contract.\n"
            "<!-- lliki:managed:end id=extra-contract -->\n", encoding="utf-8")
        data["files"].append({**agents, "template": "integrations/generic/extra.md", "section_id": "extra-contract"})
        file.write_text(json.dumps(data, indent=2), encoding="utf-8")
        self.assertEqual(validate_template_pack(pack), [])
        return pack

    def test_two_managed_entries_for_agents_md_work_without_a_question(self):
        pack = self.custom_pack_with_two_agents_entries()
        code, out, err = run_in_process(["init", "--root", str(self.root)], self.root, stdin_text="\n\n",
                                        home=self.home, extra_env={"LLIKI_TEMPLATE_DIR": str(pack)})
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("Traceback", out + err)
        self.assertNotIn("Append the stable managed contract", out + err)
        self.assertNotIn("Update managed section in AGENTS.md", out + err)
        text = (self.root / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("id=generic-agent-contract", text)
        self.assertIn("id=extra-contract", text)

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_two_managed_entries_for_agents_md_in_a_terminal(self):
        pack = self.custom_pack_with_two_agents_entries()
        term = Terminal([sys.executable, "-m", "lliki", "init", "--root", str(self.root)], self.root,
                        env=self.env(LLIKI_TEMPLATE_DIR=str(pack)))
        term.expect("Select [1]:").send(b"\n")
        term.expect("Proceed with this setup?").send(b"\n")
        code, out, err = term.finish()
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("Traceback", out + err)
        self.assertNotIn("Append the stable managed contract", out + err)
        text = (self.root / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("id=generic-agent-contract", text)
        self.assertIn("id=extra-contract", text)

    SECTIONS = ("generic-agent-contract", "extra-contract")

    def sections_in(self, root: Path) -> List[str]:
        text = (root / "AGENTS.md").read_text(encoding="utf-8")
        return [section for section in self.SECTIONS if f"id={section}" in text]

    def root_with_own_agents(self, name: str) -> Path:
        root = self.base / name
        root.mkdir()
        (root / "AGENTS.md").write_text("# My own rules\n\nKeep me.\n", encoding="utf-8")
        return root

    ANSWERS = (("n", "y", ["extra-contract"]), ("y", "n", ["generic-agent-contract"]))

    def test_two_answers_for_one_existing_file_are_kept_per_section_on_stdin(self):
        pack = self.custom_pack_with_two_agents_entries()
        for first, second, expected in self.ANSWERS:
            with self.subTest(answers=f"{first}/{second}"):
                root = self.root_with_own_agents(f"stdin_{first}{second}")
                code, out, err = run_in_process(
                    ["init", "--root", str(root)], root, home=self.home,
                    stdin_text=f"\n\n{first}\n{second}\n", extra_env={"LLIKI_TEMPLATE_DIR": str(pack)})
                self.assertEqual(code, 0, out + err)
                self.assertIn("Append the managed section generic-agent-contract?", out)
                self.assertIn("Append the managed section extra-contract?", out)
                self.assertEqual(self.sections_in(root), expected)
                self.assertIn("Keep me.", (root / "AGENTS.md").read_text(encoding="utf-8"))

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_two_answers_for_one_existing_file_are_kept_per_section_in_a_terminal(self):
        pack = self.custom_pack_with_two_agents_entries()
        for first, second, expected in self.ANSWERS:
            with self.subTest(answers=f"{first}/{second}"):
                root = self.root_with_own_agents(f"pty_{first}{second}")
                term = Terminal([sys.executable, "-m", "lliki", "init", "--root", str(root)], root,
                                env=self.env(LLIKI_TEMPLATE_DIR=str(pack)))
                term.expect("Select [1]:").send(b"\n")
                term.expect("Proceed with this setup?").send(b"\n")
                term.expect("Append the managed section generic-agent-contract?").send(first.encode() + b"\n")
                term.expect("Append the managed section extra-contract?").send(second.encode() + b"\n")
                code, out, err = term.finish()
                self.assertEqual(code, 0, out + err)
                self.assertNotIn("Traceback", out + err)
                self.assertEqual(self.sections_in(root), expected)


class TemplateQuestionTests(FolderCase):
    """``task new --template`` asks a line per section: Ctrl+D there cancels and writes nothing."""

    def setUp(self) -> None:
        super().setUp()
        self.initialise()

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_ctrl_d_at_title_creates_no_task(self):
        before = self.state()
        term = Terminal([sys.executable, "-m", "lliki", "task", "new", "--template", "bug"], self.root, env=self.env())
        term.expect("Title:").send(b"\x04")
        term.finish_cancelled("Title")
        self.assertEqual(self.state(), before)

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_ctrl_d_at_a_section_after_the_title_creates_no_task(self):
        before = self.state()
        term = Terminal([sys.executable, "-m", "lliki", "task", "new", "--template", "bug"], self.root, env=self.env())
        term.expect("Title:").send(b"Fix the parser\n")
        term.expect("Summary:").send(b"\x04")
        term.finish_cancelled("Summary")
        self.assertEqual(self.state(), before)

    def test_end_of_input_at_the_template_questions_without_a_terminal(self):
        before = self.state()
        for stdin_text in ("", "Fix the parser\n"):
            with self.subTest(stdin_text=stdin_text):
                code, out, err = run_in_process(["task", "new", "--template", "bug"], self.root,
                                                stdin_text=stdin_text, home=self.home)
                self.assertEqual(code, 130, out + err)
                self.assertIn("Cancelled.", err)
                self.assertNotIn("Traceback", out + err)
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

    @unittest.skipUnless(pty is not None, "needs a pseudo terminal (POSIX)")
    def test_text_without_enter_then_ctrl_d_at_run_them_runs_nothing(self):
        before = self.state()
        term = Terminal([sys.executable, "-m", "lliki", "task", "verify", "rerun", "TASK-001", "--all"],
                        self.root, env=self.env())
        term.expect("Run them?").send(b"y\x04\x04\x04")
        term.finish_cancelled("Run them? without Enter")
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

    def test_ctrl_c_at_run_them_is_unchanged(self):
        before = self.state()
        code, out, err = run_in_process(["task", "verify", "rerun", "TASK-001", "--all"], self.root,
                                        interrupt=True, home=self.home)
        self.assertEqual(code, 130, out + err)
        self.assertIn("Cancelled.", err)
        self.assertNotIn("Traceback", out + err)
        self.assertEqual(self.state(), before)


class NotesNewTests(FolderCase):
    """``notes new`` reads its text until Ctrl+D on purpose: there it ends the text."""

    def setUp(self) -> None:
        super().setUp()
        self.initialise()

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


class PromptStreamTests(unittest.TestCase):
    """A pipe, not a terminal: answers without a final line break keep working."""

    def test_a_pipe_answer_without_a_final_line_break_keeps_working(self):
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO("y")), mock.patch("sys.stdout", out):
            self.assertEqual(interaction.prompt("P: "), "y")
        self.assertEqual(out.getvalue(), "P: ")

    def test_the_end_of_a_pipe_cancels(self):
        with mock.patch("sys.stdin", io.StringIO("")), mock.patch("sys.stdout", io.StringIO()):
            with self.assertRaises(KeyboardInterrupt):
                interaction.prompt("P: ")

    def test_a_replaced_input_that_raises_EOFError_cancels(self):
        with mock.patch("sys.stdin", io.StringIO("")), mock.patch("sys.stdout", io.StringIO()), \
                mock.patch("builtins.input", side_effect=EOFError):
            with self.assertRaises(KeyboardInterrupt):
                interaction.prompt("P: ")

    def test_a_terminal_line_without_its_line_break_cancels_and_one_with_it_does_not(self):
        with mock.patch("sys.stdin", _TTY("no line break")), mock.patch("sys.stdout", io.StringIO()):
            with self.assertRaises(KeyboardInterrupt):
                interaction.prompt("P: ")
        with mock.patch("sys.stdin", _TTY("answer\n")), mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(interaction.prompt("P: "), "answer")
        with mock.patch("sys.stdin", _TTY("\n")), mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(interaction.prompt("P: "), "")  # Enter: the default answer


class OnePlaceTests(unittest.TestCase):
    """Every reference to the builtin ``input`` -- a call or a default such as ``input_fn=input``
    -- is inside ``interaction.prompt``. A local variable of that name, as the ``input=`` of
    ``subprocess.run``, is not a reference to the builtin."""

    def test_no_reference_to_input_is_outside_the_one_prompt_helper(self):
        found = []
        for path in sorted((SRC / "lliki").rglob("*.py")):
            source = path.read_text(encoding="utf-8")
            ast.parse(source, str(path))  # a syntax error fails here first
            stack = [symtable.symtable(source, str(path), "exec")]
            while stack:
                scope = stack.pop()
                stack.extend(scope.get_children())
                for symbol in scope.get_symbols():
                    if symbol.get_name() == "input" and symbol.is_referenced() and not symbol.is_local():
                        found.append((path.relative_to(SRC).as_posix(), scope.get_name()))
        self.assertEqual([path for path, _ in found], ["lliki/core/interaction.py"])
        self.assertEqual([name for _, name in found], ["prompt"])


if __name__ == "__main__":
    unittest.main()
