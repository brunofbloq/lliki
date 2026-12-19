"""LLIKI-065: init --non-interactive, the minimal example repository and the CI example."""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from lliki.cli import build_parser, main

REPO = Path(__file__).resolve().parents[1]
EXAMPLE = REPO / "examples" / "minimal-repo"
WORKFLOW = REPO / "examples" / "github-actions" / "lliki-validate.yml"


def cli(*argv: str, cwd: Path):
    """Run the CLI in a subprocess with stdin closed (no prompting possible)."""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "-m", "lliki", *argv],
        cwd=str(cwd), env=env, text=True, encoding="utf-8", capture_output=True,
        stdin=subprocess.DEVNULL, check=False, timeout=120,
    )


def snapshot(root: Path):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def workflow_commands():
    """``lliki ...`` commands the workflow runs (single-line ``run:`` steps)."""
    commands = []
    for line in WORKFLOW.read_text(encoding="utf-8").splitlines():
        match = re.match(r"\s*-?\s*run:\s*(lliki\s+.+?)\s*$", line)
        if match:
            commands.append(match.group(1).split()[1:])
    return commands


def workflow_scratchpad() -> str:
    text = WORKFLOW.read_text(encoding="utf-8")
    match = re.search(r"<<'EOF2'\n(.*?)\n\s*EOF2\n", text, re.DOTALL)
    assert match, "scratchpad placeholder step not found"
    return textwrap.dedent(match.group(1)) + "\n"


class NonInteractiveInitTests(unittest.TestCase):
    def test_help_documents_flag_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as temp:
            result = cli("init", "--help", cwd=Path(temp))
            self.assertEqual(result.returncode, 0)
            self.assertIn("--non-interactive", result.stdout)
            self.assertIn("Exit codes", " ".join(result.stdout.split()))

    def test_non_interactive_completes_without_prompting_and_matches_yes(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            first = cli("init", "--non-interactive", cwd=Path(a))
            second = cli("init", "--yes", cwd=Path(b))
            self.assertEqual((first.returncode, second.returncode), (0, 0), first.stderr + second.stderr)
            self.assertEqual(snapshot(Path(a)), snapshot(Path(b)))
            self.assertTrue((Path(a) / "AGENTS.md").is_file())
            before = snapshot(Path(a))
            again = cli("init", "--non-interactive", cwd=Path(a))
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual(snapshot(Path(a)), before)  # repeat run changes nothing

    def test_never_prompts_even_on_a_terminal(self):
        with tempfile.TemporaryDirectory() as temp:
            out, err = io.StringIO(), io.StringIO()
            with mock.patch("sys.stdin.isatty", return_value=True), \
                    mock.patch("sys.stdout.isatty", return_value=True), \
                    mock.patch("builtins.input", side_effect=AssertionError("prompted")), \
                    redirect_stdout(out), redirect_stderr(err):
                code = main(["init", "--root", temp, "--non-interactive"])
            self.assertEqual(code, 0, err.getvalue())
            self.assertTrue((Path(temp) / "wiki" / "wiki-index.md").is_file())

    def test_invalid_arguments_exit_2(self):
        with tempfile.TemporaryDirectory() as temp:
            result = cli("init", "--non-interactive", "--default", "--custom", cwd=Path(temp))
            self.assertEqual(result.returncode, 2)
            result = cli("init", "--non-interactive", "--claude-hooks", cwd=Path(temp))
            self.assertEqual(result.returncode, 2)
            self.assertEqual(list(Path(temp).iterdir()), [])


class MinimalExampleTests(unittest.TestCase):
    def copy_example(self, temp: str) -> Path:
        target = Path(temp) / "example"
        shutil.copytree(EXAMPLE, target)
        return target

    def test_example_contents(self):
        for name in ("README.md", "app.py", "AGENTS.md", "wiki/wiki-index.md", "wiki/docs/project-overview.md"):
            self.assertTrue((EXAMPLE / name).is_file(), name)
        self.assertFalse((EXAMPLE / "wiki/tasks/scratchpad.md").exists())  # local, ignored state
        self.assertIn("/wiki/tasks/scratchpad.md", (EXAMPLE / ".gitignore").read_text(encoding="utf-8"))
        self.assertFalse((EXAMPLE / ".lliki").exists())

    def test_example_initializes_idempotently_and_validates(self):
        with tempfile.TemporaryDirectory() as temp:
            root = self.copy_example(temp)
            first = cli("init", "--non-interactive", cwd=root)
            self.assertEqual(first.returncode, 0, first.stderr)
            after_init = snapshot(root)
            created = set(after_init) - set(snapshot(EXAMPLE))
            self.assertEqual(created, {"wiki/tasks/scratchpad.md"})
            for name, data in snapshot(EXAMPLE).items():
                self.assertEqual(after_init[name], data, name)  # nothing in the example was rewritten
            self.assertEqual(cli("doctor", "--strict", cwd=root).returncode, 0)
            self.assertEqual(cli("index", "--check", cwd=root).returncode, 0)
            self.assertEqual(cli("init", "--non-interactive", cwd=root).returncode, 0)
            self.assertEqual(snapshot(root), after_init)

    def test_fresh_wiki_from_app_only_initializes_and_checks(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copy(EXAMPLE / "app.py", root / "app.py")
            self.assertEqual(cli("init", "--non-interactive", cwd=root).returncode, 0)
            self.assertEqual(cli("doctor", cwd=root).returncode, 0)
            self.assertEqual(cli("index", "--check", cwd=root).returncode, 0)
            # documented: placeholder project docs make --strict fail until filled in
            self.assertEqual(cli("doctor", "--strict", cwd=root).returncode, 2)


class GitHubActionsExampleTests(unittest.TestCase):
    def test_example_is_outside_protected_workflows_and_read_only(self):
        self.assertTrue(WORKFLOW.is_file())
        self.assertNotIn(".github", WORKFLOW.relative_to(REPO).parts)
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("contents: read", text)
        self.assertEqual(workflow_commands(), [["doctor", "--strict"], ["index", "--check"]])

    def test_workflow_commands_match_supported_cli(self):
        parser = build_parser()
        for argv in workflow_commands():
            args = parser.parse_args(argv)  # raises SystemExit on unknown commands/flags
            self.assertTrue(callable(args.func))

    def test_workflow_validates_a_fresh_checkout_without_modifying_it(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "checkout"
            shutil.copytree(EXAMPLE, root)  # a clone has no local scratchpad
            scratchpad = root / "wiki/tasks/scratchpad.md"
            self.assertEqual(cli("doctor", "--strict", cwd=root).returncode, 2)  # why the step exists
            scratchpad.write_text(workflow_scratchpad(), encoding="utf-8")
            before = snapshot(root)
            for argv in workflow_commands():
                result = cli(*argv, cwd=root)
                self.assertEqual(result.returncode, 0, f"{argv}: {result.stdout}{result.stderr}")
            self.assertEqual(snapshot(root), before)

    def test_workflow_detects_stale_index(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "checkout"
            shutil.copytree(EXAMPLE, root)
            (root / "wiki/tasks/scratchpad.md").write_text(workflow_scratchpad(), encoding="utf-8")
            (root / "wiki/notes").joinpath("extra.md").write_text(
                "---\ntitle: Extra\n---\n# Extra\n", encoding="utf-8"
            )
            self.assertEqual(cli("index", "--check", cwd=root).returncode, 1)


if __name__ == "__main__":
    unittest.main()
