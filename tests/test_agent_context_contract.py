"""TASK-138: the agent instructions take over work with one `lliki context` call."""
from __future__ import annotations

import io
import json
import os
import re
import runpy
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from lliki.core.resources import read_template

REPO = Path(__file__).resolve().parents[1]
TAKE_OVER = "`lliki context --no-json`"

# The four managed contracts and the repository copies of them.
CONTRACT_TEMPLATES = (
    "CLAUDE.md",
    "integrations/generic/AGENTS.md",
    "integrations/hermes/HERMES.md",
    "integrations/claude/SKILL.md",
)
REPOSITORY_COPIES = (
    (REPO / "CLAUDE.md", "CLAUDE.md"),
    (REPO / "skills/lliki/SKILL.md", "integrations/claude/SKILL.md"),
    (REPO / "wiki/docs/examples/minimal-repo/AGENTS.md", "integrations/generic/AGENTS.md"),
    (REPO / "wiki/wiki-rules.md", "wiki/wiki-rules.md"),
)
CONTRACT_COPIES = REPOSITORY_COPIES[:3]
PROMPTS = (
    "complete-task", "explore-impact", "initialize-project",
    "maintenance-loop", "migrate-legacy", "review-wiki",
)
# Bytes of the templates at 8c7993e (a development state of 1.4.0): the contract may not grow from there.
CAPS_AT_8C7993E = {
    "CLAUDE.md": 6688,
    "integrations/generic/AGENTS.md": 2613,
    "integrations/hermes/HERMES.md": 2576,
    "integrations/claude/SKILL.md": 4362,
}
GIT_IDENTITY = ("-c", "user.name=lliki test", "-c", "user.email=test@example.invalid")
OLD_NAMES = re.compile(r"\blliki (?:index|check|append)\b")
PROJECT_SIZE = re.compile(r"\(\d+ KB\)")


def run(*argv: str):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def take_over_segment(text: str) -> str:
    """The part of a contract that says how to take over work."""
    for heading in ("## Context Routing", "## Start or resume"):
        if heading in text:
            return text[text.index(heading):]
    if "## LLIKI Maintenance Loop" in text:
        return text[:text.index("## LLIKI Maintenance Loop")]
    return text


def first_lliki_command(text: str) -> str:
    match = re.search(r"`lliki ([^`]+)`", text)
    return match.group(1) if match else ""


class TakeOverInstructionTests(unittest.TestCase):
    def _contracts(self):
        """Every contract a coding agent reads, template and repository copy."""
        for name in CONTRACT_TEMPLATES:
            yield name, read_template(name)
        for path, _template in CONTRACT_COPIES:
            yield path.relative_to(REPO).as_posix(), path.read_text(encoding="utf-8")
        for name in PROMPTS:
            yield "prompts/%s.md" % name, read_template("prompts/%s.md" % name)

    def test_every_contract_takes_over_work_with_the_context_view_first(self):
        for name, text in self._contracts():
            with self.subTest(contract=name):
                self.assertNotIn("focus file", text.lower())
                self.assertIn(TAKE_OVER, text)
                lines = [line for line in text.splitlines()
                         if "take over" in line.lower() or "taking over" in line.lower()]
                self.assertTrue(lines, name)
                self.assertIn(TAKE_OVER, lines[0], name)
                self.assertTrue(first_lliki_command(lines[0]).startswith("context"), name)

    def test_the_repository_agent_pointer_names_the_context_view(self):
        text = (REPO / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn(TAKE_OVER, take_over_segment(text))
        self.assertTrue(first_lliki_command(text).startswith("context"))
        self.assertNotIn("focus file", text.lower())

    def test_the_contracts_and_rules_name_no_old_command(self):
        paths = [REPO / "src/lliki/templates" / name for name in CONTRACT_TEMPLATES]
        paths += [REPO / "src/lliki/templates/prompts" / (name + ".md") for name in PROMPTS]
        paths += [
            REPO / "src/lliki/templates/wiki/wiki-rules.md", REPO / "wiki/wiki-rules.md",
            REPO / "wiki/docs/examples/minimal-repo/wiki/wiki-rules.md",
            REPO / "src/lliki/templates/wiki/wiki-index.md", REPO / "wiki/wiki-index.md",
            REPO / "wiki/docs/examples/minimal-repo/wiki/wiki-index.md",
            REPO / "AGENTS.md",
        ]
        for path in paths:
            with self.subTest(path=path.relative_to(REPO).as_posix()):
                text = path.read_text(encoding="utf-8")
                self.assertEqual(OLD_NAMES.findall(text), [], path)
                self.assertEqual(PROJECT_SIZE.findall(text), [], path)

    def test_the_old_name_check_would_see_the_old_text(self):
        self.assertEqual(OLD_NAMES.findall("Regenerate them with `lliki index` today."), ["lliki index"])
        self.assertEqual(OLD_NAMES.findall("Validate with `lliki check --strict --json`."), ["lliki check"])
        self.assertEqual(OLD_NAMES.findall("Append with `lliki append TASK-001`."), ["lliki append"])

    def test_the_stated_wiki_rules_size_matches_the_template(self):
        actual = round(len(read_template("wiki/wiki-rules.md").encode("utf-8")) / 1024.0)
        stated = set()
        for name in CONTRACT_TEMPLATES:
            for match in re.finditer(r"about (\d+) KB", read_template(name)):
                stated.add(int(match.group(1)))
        self.assertTrue(stated)
        self.assertEqual(stated, {actual})

    def test_the_contracts_stay_within_the_1_4_0_bytes(self):
        for name, cap in CAPS_AT_8C7993E.items():
            with self.subTest(template=name):
                self.assertLessEqual(len(read_template(name).encode("utf-8")), cap, name)

    def test_repository_copies_equal_their_templates(self):
        for path, template in REPOSITORY_COPIES:
            with self.subTest(path=path.relative_to(REPO).as_posix()):
                self.assertEqual(path.read_text(encoding="utf-8"), read_template(template))

    def test_the_skill_and_the_loop_name_only_commands_that_exist(self):
        from lliki.cli import build_parser
        import shlex
        parser = build_parser()
        text = read_template("integrations/claude/SKILL.md")
        commands = re.findall(r"`lliki ([^`]+)`", text)
        self.assertGreater(len(commands), 15)
        for command in commands:
            command = command.replace("<id>", "TASK-001").replace("<n>", "1").split(" -- ")[0]
            if command in ("version", "init", "capture"):
                continue
            with self.subTest(command=command):
                parser.parse_args(shlex.split(command))


class FinishSectionTests(unittest.TestCase):
    def test_finish_a_task_is_one_section_that_stands_alone(self):
        for path in (REPO / "wiki/wiki-rules.md", REPO / "src/lliki/templates/wiki/wiki-rules.md"):
            text = path.read_text(encoding="utf-8")
            self.assertEqual(text.count("## Finish a task"), 1, path)
            start = text.index("## Finish a task")
            following = text.find("\n## ", start + 1)
            section = text[start:following if following != -1 else len(text)]
            self.assertIn("it needs no other part of this file", section)
            for needed in ("lliki task verify run", "lliki task verify status", "lliki task complete",
                           "lliki task standby", "lliki task append", "lliki task evidence capture",
                           "lliki status --strict --json", "never left out", "scratchpad"):
                self.assertIn(needed, section, needed)
            self.assertRegex(section, r"(?i)valid means the check can be\s+skipped, never that someone reviewed")

    def test_the_contracts_name_the_finish_section(self):
        for name in ("CLAUDE.md", "integrations/generic/AGENTS.md", "integrations/hermes/HERMES.md",
                     "integrations/claude/SKILL.md", "prompts/complete-task.md"):
            with self.subTest(contract=name):
                self.assertIn("Finish a task", read_template(name))


def cli(repo: Path, *argv: str, env=None):
    child = os.environ.copy()
    child.update({"PYTHONPATH": str(REPO / "src"), "LLIKI_NO_INPUT": "1",
                  "LLIKI_NO_UPDATE_CHECK": "1", "PYTHONIOENCODING": "utf-8"})
    if env:
        child.update(env)
    return subprocess.run([sys.executable, "-m", "lliki", *argv], cwd=str(repo), env=child,
                          capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, timeout=120)


def git(repo: Path, *args: str):
    return subprocess.run(["git", *GIT_IDENTITY, *args], cwd=str(repo), capture_output=True,
                          text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=60)


def command_sources():
    """Every backticked ``lliki ...`` command in the contracts, skill, prompts and wiki-rules."""
    files = [REPO / "src/lliki/templates" / name for name in CONTRACT_TEMPLATES]
    files += [REPO / "src/lliki/templates/prompts" / (name + ".md") for name in PROMPTS]
    files += [REPO / "src/lliki/templates/wiki/wiki-rules.md", REPO / "AGENTS.md"]
    for path in files:
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"`lliki ([^`\n]+)`", text):
            yield match.group(1), path.relative_to(REPO).as_posix()


def filled(command: str):
    text = command
    for old, new in (("<id>", "TASK-001"), ("<n>", "1"),
                     ("<command>", "python3 -c \"print('ok')\""),
                     ("<target>", "api"), ("TASK-...", "TASK-001"), ("COMMIT", "HEAD"),
                     ('"Title"', '"Test task"'), ('"..."', '"note"'), ("TERM", "search")):
        text = text.replace(old, new)
    return shlex.split(text)


def make_fixture(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q", "-b", "main")
    assert cli(root, "init", "--root", ".", "--default", "--yes", "--agent", "claude").returncode == 0
    for name in ("project-overview", "development-workflow", "repository-rules"):
        (root / "wiki/docs" / (name + ".md")).write_bytes(
            ("# %s\n\nConcrete project text for the fixture.\n" % name).encode("utf-8"))
    (root / "wiki/exploratory/experiment.md").write_bytes(
        b'---\ntype: exploratory\ntitle: "Experiment"\ncreated: "2026-01-01"\n'
        b'updated: "2026-01-01"\ntags: []\n---\n\n# Experiment\n\nText.\n')
    (root / "result.md").write_bytes(b"done\n")
    assert cli(root, "status", "--fix").returncode == 0
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "init")
    assert cli(root, "task", "-n", "Fixture task", "--json").returncode == 0
    assert cli(root, "task", "-n", "Other task", "--json").returncode == 0
    assert cli(root, "task", "start", "TASK-001", "--json").returncode == 0
    (root / "work.txt").write_bytes(b"work\n")
    for title in ("One", "Two", "Three"):
        assert cli(root, "issues", "new", "--title", title, "--reproduce", "step").returncode == 0
    assert cli(root, "status", "--fix").returncode == 0
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "tasks and records")


INSTRUCTION_FILES = (
    "CLAUDE.md", "AGENTS.md", "skills/lliki/SKILL.md", "wiki/wiki-rules.md",
    "wiki/docs/examples/minimal-repo/AGENTS.md",
    "wiki/docs/examples/minimal-repo/wiki/wiki-rules.md",
    "README.md",
)
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d{1,3}[.)])\s+")
RESET = re.compile(r"(?i)\breset\b")
STATE_OF_DONE = re.compile(r"(?i)\bthe scratchpad is reset\b")


def instruction_files():
    for name in CONTRACT_TEMPLATES:
        yield REPO / "src/lliki/templates" / name
    for name in PROMPTS:
        yield REPO / "src/lliki/templates/prompts" / (name + ".md")
    yield REPO / "src/lliki/templates/wiki/wiki-rules.md"
    for name in INSTRUCTION_FILES:
        yield REPO / name
    for path in sorted((REPO / "wiki/docs").glob("*.md")):
        yield path


def units(text: str):
    """List items and paragraphs, with their lines joined."""
    blocks, current = [], []
    for line in text.splitlines():
        if not line.strip():
            if current:
                blocks.append(" ".join(current))
                current = []
        elif LIST_ITEM.match(line):
            if current:
                blocks.append(" ".join(current))
            current = [line.strip()]
        else:
            current.append(line.strip())
    if current:
        blocks.append(" ".join(current))
    return blocks


def resets_before_completion(text: str):
    """Sentences that tell to reset the scratchpad, except the no-CLI fallback and the state of done."""
    found = []
    for block in units(text):
        for sentence in re.split(r"(?<=[.!?])\s+", block):
            if "scratchpad" not in sentence.lower() or not RESET.search(sentence):
                continue
            lower = sentence.lower()
            if "without the cli" in lower or "no cli" in lower or STATE_OF_DONE.search(sentence):
                continue
            found.append(sentence.strip())
    return found


class InstructionConsistencyTests(unittest.TestCase):
    def test_the_skill_does_not_promise_the_active_task_in_bare_lliki(self):
        for path in (REPO / "skills/lliki/SKILL.md",
                     REPO / "src/lliki/templates/integrations/claude/SKILL.md"):
            with self.subTest(path=path.relative_to(REPO).as_posix()):
                text = path.read_text(encoding="utf-8")
                self.assertIn("short status", text)
                self.assertIn("The active task comes from `lliki context --no-json`", text)
                self.assertIn("`lliki capture` shows what still fails and what passed later", text)
                self.assertNotIn("prints the active task", text)

    def test_the_instruction_file_wins_over_the_skill(self):
        for path in (REPO / "skills/lliki/SKILL.md",
                     REPO / "src/lliki/templates/integrations/claude/SKILL.md"):
            text = " ".join(path.read_text(encoding="utf-8").split())
            self.assertIn("Where they differ, the instruction file wins.", text)
            self.assertNotIn("follow it where they differ", text)
        for name in ("integrations/generic/AGENTS.md", "integrations/hermes/HERMES.md"):
            self.assertIn("index refresh", read_template(name))

    def test_the_skill_separates_no_wiki_from_a_wiki_without_its_index(self):
        for path in (REPO / "skills/lliki/SKILL.md",
                     REPO / "src/lliki/templates/integrations/claude/SKILL.md"):
            with self.subTest(path=path.relative_to(REPO).as_posix()):
                text = path.read_text(encoding="utf-8")
                self.assertIn("No `wiki/` folder: ask before `lliki init`", text)
                self.assertIn("Without `wiki/wiki-index.md` in an existing lliki wiki: `lliki update`", text)
                self.assertNotIn("`wiki/wiki-index.md` is missing: ask before `lliki init`", text)

    def test_the_instruction_file_list_is_not_empty_and_lives_under_the_repository(self):
        files = list(instruction_files())
        self.assertGreater(len(files), 12, "no instruction files found")
        for path in files:
            self.assertTrue(path.is_absolute(), path)
            self.assertTrue(path.is_file(), path)

    def test_no_instruction_resets_the_scratchpad(self):
        for path in instruction_files():
            with self.subTest(path=path.relative_to(REPO).as_posix()):
                text = path.read_text(encoding="utf-8")
                self.assertEqual(resets_before_completion(text), [], path.relative_to(REPO).as_posix())

    def test_the_real_old_reset_sentences_are_caught_inside_the_new_files(self):
        old = (
            (REPO / "src/lliki/templates/CLAUDE.md", "and reset the scratchpad at completion."),
            (REPO / "src/lliki/templates/prompts/complete-task.md",
             "9. Reset `wiki/tasks/scratchpad.md` to the inactive template."),
            (REPO / "src/lliki/templates/wiki/wiki-rules.md",
             "8. Reset `wiki/tasks/scratchpad.md` to its inactive template."),
            (REPO / "wiki/docs/OBSIDIAN.md",
             "task result -> decisions/lessons/docs -> index refresh -> scratchpad reset"),
        )
        for path, sentence in old:
            with self.subTest(path=path.relative_to(REPO).as_posix()):
                text = path.read_text(encoding="utf-8")
                self.assertEqual(resets_before_completion(text), [], "the new text already hits")
                self.assertNotEqual(resets_before_completion(text + "\n\n" + sentence + "\n"), [],
                                    "the old sentence is not caught inside the new file")

    def test_completion_clears_the_scratchpad_and_a_failure_keeps_it(self):
        with tempfile.TemporaryDirectory(prefix="lliki-scratchpad-") as temp:
            root = Path(temp) / "repo"
            make_fixture(root)
            scratchpad = root / "wiki/tasks/scratchpad.md"
            before = scratchpad.read_bytes()
            failed = cli(root, "task", "complete", "TASK-001", "--result-file", "no-such-result.md")
            self.assertNotEqual(failed.returncode, 0)
            self.assertEqual(scratchpad.read_bytes(), before, "a failed completion changed the scratchpad")
            done = cli(root, "task", "complete", "TASK-001", "--no-json", "--not-verified", "omitted")
            self.assertEqual(done.returncode, 0, done.stderr)
            after = scratchpad.read_text(encoding="utf-8")
            self.assertNotIn("TASK-001", after)
            self.assertRegex(after, r"(?i)no active task|inactive")


class CommandExecutionTests(unittest.TestCase):
    def test_every_command_in_contracts_skill_prompts_and_wiki_rules_runs_as_written(self):
        commands, seen = [], set()
        for command, source in command_sources():
            if command not in seen:
                seen.add(command)
                commands.append((command, source))
        self.assertGreater(len(commands), 40)
        with tempfile.TemporaryDirectory(prefix="lliki-contract-commands-") as temp:
            root = Path(temp)
            base = root / "base"
            make_fixture(base)
            self.assertEqual(cli(base, "status", "--strict", "--json").returncode, 0, "fixture")
            shared = root / "shared"
            projects = {}
            for index, (command, source) in enumerate(commands):
                work = root / ("case%02d" % index)
                shutil.copytree(base, work)
                argv = filled(command)
                if command.startswith("doc show api") or command.startswith("doc append <target>"):
                    self.assertEqual(cli(work, "doc", "-n", "API").returncode, 0, command)
                if command in ('task -n "Title" --start', "task start <id>"):
                    self.assertEqual(cli(work, "task", "standby", "TASK-001").returncode, 0, command)
                if command == "task start <id>":
                    argv = ["task", "start", "TASK-002"]
                if command.startswith("issues new ") and "--from-capture" in command:
                    result = cli(work, "capture", "--", "python3", "-c", "import sys; sys.exit(1)")
                    self.assertEqual(result.returncode, 1, "fixture capture")
                if command in ("lessons sync", "learning sync"):
                    projects[str(work.resolve())] = "fixture%d" % index
                    self.assertEqual(cli(work, "config", "set", "shared_learning.directory",
                                         str(shared), "--json").returncode, 0)
                    self.assertEqual(cli(work, "config", "set", "shared_learning.projects",
                                         json.dumps(projects), "--json").returncode, 0)
                with self.subTest(command=command, source=source):
                    result = cli(work, *argv)
                    detail = (result.stderr or result.stdout or "").strip()
                    self.assertEqual(result.returncode, 0, "%s (%s): %s" % (command, source, detail[:400]))


class FinishSectionTests(unittest.TestCase):
    def test_the_finish_section_runs_in_order_on_a_real_repository(self):
        text = read_template("wiki/wiki-rules.md")
        start = text.index("## Finish a task")
        end = text.index("\nWork that stops before it is finished:", start)
        section_text = " ".join(text[start:end].split())
        commands = [match.group(1) for match in re.finditer(r"`lliki ([^`\n]+)`", text[start:end])]
        self.assertEqual(commands, [
            "task verify run <id> --shared -- <command>",
            "task verify status <id>",
            "task append TASK-... --heading Result --file result.md",
            "status --fix",
            'task complete <id> --no-json --not-verified "what was not checked"',
            "task verify status <id>",
            "task evidence capture <id>",
            "status --strict --json",
            "task summary <id>",
            "task summary <id> --since COMMIT",
        ])
        self.assertIn("For the reviewer, to copy:", section_text)
        self.assertIn("that step 4 printed", section_text)
        self.assertIn("--no-json --not-verified", section_text)
        self.assertNotIn("output does not hold", section_text)
        agent = {"LLIKI_AGENT": "1"}
        with tempfile.TemporaryDirectory(prefix="lliki-finish-") as temp:
            root = Path(temp) / "repo"
            make_fixture(root)
            # The fixture has TASK-001 active; the result file waits for step 3. The section
            # runs with LLIKI_AGENT=1 (cli also sets LLIKI_NO_INPUT=1).
            self.assertEqual(filled(commands[0])[:4], ["task", "verify", "run", "TASK-001"])
            self.assertEqual(cli(root, *filled(commands[0]), env=agent).returncode, 0)
            self.assertEqual(cli(root, "task", "verify", "status", "TASK-001", env=agent).returncode, 0)
            self.assertEqual(cli(root, "task", "append", "TASK-001", "--heading", "Result",
                                 "--file", "result.md", env=agent).returncode, 0)
            self.assertEqual(cli(root, "status", "--fix", env=agent).returncode, 0)
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "work and documents")
            result = cli(root, *filled(commands[4]), env=agent)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.count("For the reviewer, to copy:"), 1, result.stdout)
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "record completion")
            status = cli(root, "task", "verify", "status", "TASK-001", env=agent)
            self.assertEqual(status.returncode, 0, status.stderr)
            self.assertEqual(json.loads(status.stdout)["evidence"]["changed"], [])
            self.assertEqual(cli(root, "task", "evidence", "capture", "TASK-001", env=agent).returncode, 0)
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "refresh evidence")
            last = cli(root, *filled(commands[7]), env=agent)
            self.assertEqual(last.returncode, 0, last.stderr)
            summary = cli(root, *filled(commands[8]), env=agent)
            self.assertEqual(summary.returncode, 0, summary.stderr)
            self.assertIn("TASK-001", summary.stdout)
            self.assertNotIn("For the reviewer, to copy:", summary.stdout)
            self.assertEqual(cli(root, *filled(commands[9]), env=agent).returncode, 0)
            task_text = (root / "wiki/tasks/TASK-001-fixture-task.md").read_text(encoding="utf-8")
            self.assertIn("# Completion Evidence", task_text)
            self.assertIn("## Result", task_text)
            self.assertIn("status: completed", task_text)


class UpgradeToTheNewInstructionsTests(unittest.TestCase):
    """A repository made with 1.3.0 or a development state of 1.4.0 gets the new text and keeps the user's own text."""

    OLD_FILES = (
        ("src/lliki/templates/CLAUDE.md", "CLAUDE.md"),
        ("src/lliki/templates/integrations/generic/AGENTS.md", "AGENTS.md"),
        ("src/lliki/templates/integrations/claude/SKILL.md", ".claude/skills/lliki/SKILL.md"),
        ("src/lliki/templates/wiki/wiki-rules.md", "wiki/wiki-rules.md"),
    )

    @staticmethod
    def _old(ref: str, relative: str) -> str:
        result = subprocess.run(
            ["git", *GIT_IDENTITY, "-C", str(REPO), "show", "%s:%s" % (ref, relative)],
            capture_output=True, timeout=60,
        )
        if result.returncode != 0:
            raise unittest.SkipTest("commit %s is not in this clone" % ref)
        return result.stdout.decode("utf-8")

    def _check_upgrade(self, ref: str) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(run("init", "--root", str(root), "--agent", "claude", "--yes")[0], 0)
            for relative, target in self.OLD_FILES:
                old = self._old(ref, relative)
                path = root / target
                path.parent.mkdir(parents=True, exist_ok=True)
                if target == "CLAUDE.md":
                    path.write_bytes(("# My rules\n\n" + old + "\nMy own tail\n").encode("utf-8"))
                elif target == "AGENTS.md":
                    path.write_bytes(("# House\n\n" + old + "\nMy own tail\n").encode("utf-8"))
                else:
                    path.write_bytes((old + "\nMy own tail\n").encode("utf-8"))
            code, out, err = run("update", "--root", str(root))
            self.assertEqual(code, 0, out + err)
            claude = (root / "CLAUDE.md").read_text(encoding="utf-8")
            self.assertIn("# My rules", claude)
            self.assertIn("My own tail", claude)
            self.assertIn(TAKE_OVER, claude)
            self.assertIn("## LLIKI Maintenance Loop", claude)
            self.assertIn("lliki status --strict --json", claude)
            agents = (root / "AGENTS.md").read_text(encoding="utf-8")
            self.assertIn("# House", agents)
            self.assertIn(TAKE_OVER, agents)
            skill = (root / ".claude/skills/lliki/SKILL.md").read_text(encoding="utf-8")
            self.assertIn(TAKE_OVER, skill)
            self.assertIn("My own tail", skill)
            rules = (root / "wiki/wiki-rules.md").read_text(encoding="utf-8")
            self.assertIn("## Finish a task", rules)
            self.assertIn("My own tail", rules)

    def test_upgrade_from_1_4_0_brings_the_new_text_and_keeps_user_text(self):
        self._check_upgrade("8c7993e")

    def test_upgrade_from_1_3_0_brings_the_new_text_and_keeps_user_text(self):
        self._check_upgrade("v1.3.0")


if __name__ == "__main__":
    unittest.main()
