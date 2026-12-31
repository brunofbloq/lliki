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


def commands(found, shell: str) -> str:
    """The script for ``shell``: a PowerShell block replaces the Bash block before it."""
    script = []
    for language, body in found:
        if language == "bash":
            script.append(body)
        elif language == "powershell" and shell == "powershell":
            script[-1] = body
    return "".join(script)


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
        lines = iter(output.splitlines())
        for language, body in found:
            for line in body.splitlines() if language == "text" else ():
                if line != "...":
                    self.assertTrue(any(line == actual for actual in lines), f"not shown: {line!r}\n{output}")

    def guide(self):
        return blocks(read(GUIDE).split("## 2. Set up a project", 1)[1])

    @unittest.skipUnless(BASH, "needs Bash")
    def test_guide_in_bash(self):
        output = self.bash(commands(self.guide(), "bash"))
        self.assert_shown(self.guide(), output)
        self.assertIn(NEXT, output)
        self.assertFalse((self.root / "project/next.tmp").exists())

    @unittest.skipUnless(POWERSHELL, "needs PowerShell")
    def test_guide_in_powershell(self):
        script = self.temp / "guide.ps1"
        script.write_text("$ErrorActionPreference = 'Stop'\n" + commands(self.guide(), "powershell"), encoding="utf-8")
        argv = [POWERSHELL, "-NoProfile", "-NonInteractive"]
        output = self.run_script(argv + (["-ExecutionPolicy", "Bypass"] if WINDOWS else []) + ["-File", str(script)])
        self.assert_shown(self.guide(), output)

    @unittest.skipUnless(BASH, "needs Bash")
    def test_guide_uses_the_id_that_was_created(self):
        script = commands(self.guide(), "bash").replace(
            "lliki init --yes\n", 'lliki init --yes\nlliki task -n "An earlier task"\n')
        output = self.bash(script)
        self.assertIn("Changed TASK-002: planned -> active.", output)
        self.assertIn("Active task: wiki/tasks/TASK-002-add-a-farewell-function.md", output)
        self.assertIn(NEXT, output)

    @unittest.skipUnless(BASH, "needs Bash")
    def test_demo_script(self):
        shutil.copy(APP, self.root)
        demo = section(read(SHEET), "<!-- demo:start -->", "<!-- demo:end -->")
        shown = section(read(SHEET), "<!-- demo:end -->", "\n## ")
        output = self.bash("git init -q\n" + commands(blocks(demo), "bash"))
        self.assert_shown(blocks(shown), output)

    def test_tape_types_the_demo_script(self):
        demo = section(read(SHEET), "<!-- demo:start -->", "<!-- demo:end -->")
        self.assertEqual(tape_commands(), commands(blocks(demo), "bash").splitlines())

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
