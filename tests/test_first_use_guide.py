"""The first-use guide, the README and the demo run as written, with the output they show."""
from __future__ import annotations

import os
import re
import runpy
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

REPO = Path(__file__).resolve().parents[1]
GUIDE = REPO / "wiki/docs/FIRST_USE.md"
SHEET = REPO / "wiki/docs/lliki-demo-cheatsheet.md"
README = REPO / "README.md"
TAPE = REPO / "assets/demo.tape"
APP = REPO / "wiki/docs/examples/minimal-repo/app.py"
NEXT = "Next Action: Add farewell(name) to app.py, next to greet."
WINDOWS = os.name == "nt"
# On Windows `bash` can be the WSL launcher, which has no Python of ours.
BASH = None if WINDOWS else shutil.which("bash")
POWERSHELL = shutil.which("pwsh") or shutil.which("powershell")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def blocks(text: str):
    """(language, body) of each fenced block."""
    return re.findall(r"^```(\w+)\n(.*?)^```$", text, re.M | re.S)


def section(text: str, start: str, end: str) -> str:
    return text.split(start, 1)[1].split(end, 1)[0]


def scripts(found, shell: str):
    """The blocks to run in ``shell``: a PowerShell block replaces the Bash block before it."""
    script = []
    for language, body in found:
        if language == "bash":
            script.append(body)
        elif language == "powershell" and shell == "powershell":
            script[-1] = body
    return script


def commands(found, shell: str) -> str:
    return "".join(scripts(found, shell))


def steps():
    """The numbered steps of the guide: number -> text. Shown output has "## " lines too."""
    return {int(number): body for number, body in
            re.findall(r"^## (\d)\. .*?\n(.*?)(?=^## (?:\d\.|Did it work))", read(GUIDE), re.M | re.S)}


def prefix(step: int, shell: str) -> str:
    """The line that the guide puts before a block of ``step`` in a new shell."""
    for numbers, *cells in re.findall(r"^\| ([\d, ]+) \| `(.*?)` \| `(.*?)` \|$", read(GUIDE), re.M):
        if str(step) in numbers.split(", "):
            return cells[shell == "powershell"]
    raise AssertionError(f"the guide has no line for a new shell in step {step}")


def tape_commands():
    shown = read(TAPE).split("\nShow\n", 1)[1]
    return [line for line in re.findall(r"^Type `(.*)`$", shown, re.M) if line != "clear"]


class DocumentedCommandTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name).resolve()
        self.root = self.temp / "work"
        self.root.mkdir()
        tools = self.temp / "bin"
        tools.mkdir()
        if WINDOWS:
            (tools / "lliki.cmd").write_text(f'@"{sys.executable}" -m lliki %*\n', encoding="utf-8")
        else:
            tool = tools / "lliki"
            tool.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} -m lliki "$@"\n', encoding="utf-8")
            tool.chmod(0o755)
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("LLIKI_")}
        self.env.update(PATH=str(tools) + os.pathsep + self.env["PATH"], PYTHONPATH=str(REPO / "src"),
                        PYTHONUTF8="1", LLIKI_HOME=str(self.temp / "config"), LLIKI_NO_UPDATE_CHECK="1",
                        GIT_CEILING_DIRECTORIES=str(self.temp))

    def run_script(self, argv):
        result = subprocess.run(argv, cwd=str(self.root), env=self.env, text=True, encoding="utf-8",
                                errors="replace", capture_output=True, stdin=subprocess.DEVNULL, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stderr, "")
        return result.stdout

    def bash(self, script: str) -> str:
        # An empty environment file and no profile: nothing from the caller's shell.
        return self.run_script([BASH, "--noprofile", "--norc", "-euo", "pipefail", "-c", script])

    def assert_shown(self, found, output: str):
        """Every line of the ``text`` blocks is in the output, in this order."""
        self.assertTrue([line for language, body in found if language == "text"
                         for line in body.splitlines() if line != "..."], "the text shows no output")
        lines = iter(output.splitlines())
        for language, body in found:
            for line in body.splitlines() if language == "text" else ():
                if line != "...":
                    self.assertTrue(any(line == actual for actual in lines), f"not shown: {line!r}\n{output}")

    def powershell(self, script: str) -> str:
        # Native commands do not stop a script in every version, so check each line.
        checked = "".join(f"{line}\nif ($LASTEXITCODE) {{ exit $LASTEXITCODE }}\n" for line in script.splitlines())
        path = self.temp / "guide.ps1"
        path.write_text("$ErrorActionPreference = 'Stop'\n" + checked, encoding="utf-8")
        argv = [POWERSHELL, "-NoProfile", "-NonInteractive"]
        return self.run_script(argv + (["-ExecutionPolicy", "Bypass"] if WINDOWS else []) + ["-File", str(path)])

    def guide(self):
        return [block for number, text in steps().items() if number > 1 for block in blocks(text)]

    def assert_handover(self, output: str, task: str = "TASK-001"):
        """The success rule of the guide, not taken from its ``text`` blocks."""
        self.assertIn(f"- Task: **{task}** - Add a farewell function (status: active;", output)
        self.assertIn(NEXT, output.splitlines())

    def run_in_new_shells(self, shell: str):
        """Each block in a shell of its own, as many agents work."""
        # Stands for step 1: the prefix must find an activation script, but nothing is installed.
        for name in ("bin/activate", "Scripts/Activate.ps1"):
            script = self.root / "lliki-first-use/venv" / name
            script.parent.mkdir(parents=True)
            script.write_text("", encoding="utf-8")
        for number, text in steps().items():
            if number == 1:
                continue
            output = "".join(getattr(self, shell)(prefix(number, shell) + "\n" + body)
                             for body in scripts(blocks(text), shell))
            if number != 4:  # step 4 prints nothing
                self.assert_shown(blocks(text), output)
        self.assert_handover(output)

    def test_create_and_start_in_one_command(self):
        for shell in ("bash", "powershell"):
            self.assertEqual(commands(blocks(steps()[3]), shell).splitlines(),
                             ['lliki task -n "Add a farewell function" --start'])

    def test_guide_has_the_expected_steps(self):
        self.assertEqual(sorted(steps()), [1, 2, 3, 4, 5])
        install = [body for _, body in blocks(steps()[1])]
        self.assertEqual([language for language, _ in blocks(steps()[1])], ["bash", "powershell"])
        for body in install:  # checked as text only: a test does not download
            self.assertEqual(body.splitlines().count("python -m pip install lliki"), 1)
            self.assertEqual(body.splitlines()[-1], "lliki --version")

    @unittest.skipUnless(BASH, "needs Bash")
    def test_guide_in_bash(self):
        output = self.bash(commands(self.guide(), "bash"))
        self.assert_shown(self.guide(), output)
        self.assert_handover(output)
        self.assertFalse((self.root / "project/next.tmp").exists())

    @unittest.skipUnless(BASH, "needs Bash")
    def test_guide_in_bash_with_a_new_shell_for_each_block(self):
        self.run_in_new_shells("bash")

    @unittest.skipUnless(POWERSHELL, "needs PowerShell")
    def test_guide_in_powershell(self):
        output = self.powershell(commands(self.guide(), "powershell"))
        self.assert_shown(self.guide(), output)
        self.assert_handover(output)

    @unittest.skipUnless(POWERSHELL, "needs PowerShell")
    def test_guide_in_powershell_with_a_new_shell_for_each_block(self):
        self.run_in_new_shells("powershell")

    @unittest.skipUnless(BASH, "needs Bash")
    def test_guide_uses_the_id_that_was_created(self):
        script = commands(self.guide(), "bash").replace(
            "lliki init --yes\n", 'lliki init --yes\nlliki task -n "An earlier task"\n')
        output = self.bash(script)
        self.assertIn("Changed TASK-002: planned -> active.", output)
        self.assert_handover(output, "TASK-002")

    @unittest.skipUnless(BASH, "needs Bash")
    def test_demo_script(self):
        shutil.copy(APP, self.root)
        demo = section(read(SHEET), "<!-- demo:start -->", "<!-- demo:end -->")
        shown = section(read(SHEET), "<!-- demo:end -->", "\n## 1. ")  # the output has "## " too
        output = self.bash("git init -q\n" + commands(blocks(demo), "bash"))
        self.assert_shown(blocks(shown), output)
        self.assert_handover(output)

    def test_tape_types_the_demo_script(self):
        demo = section(read(SHEET), "<!-- demo:start -->", "<!-- demo:end -->")
        self.assertEqual(tape_commands(), commands(blocks(demo), "bash").splitlines())
        self.assertIn("LLIKI_NO_UPDATE_CHECK=1", read(TAPE).split("\nShow\n", 1)[0])

    @unittest.skipUnless(BASH, "needs Bash")
    def test_readme_get_started(self):
        found = blocks(section(read(README), "## Get started", "## The problem"))
        script = commands(found, "bash").replace("pipx install lliki\n", "").replace("cd your-project\n", "git init -q\n")
        self.assertIn("\nlliki init\n", script)  # it asks on a terminal only
        output = self.bash(script)
        self.assertIn("- Task: **TASK-001** - Implement API (status: active;", output)
        self.assertIn("## Resume (private)", output)


if __name__ == "__main__":
    unittest.main()
