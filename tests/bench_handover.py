"""TASK-135: what an agent needs to take over work (fixture + measurement, no agent runs).

Not a unit test (the pattern is ``bench_*``). Builds six fixed repositories in a
temporary folder and, for each, runs the calls that the agent instructions of the
measured commit (``CLAUDE.md``) ask for in that situation. It reports the number
of calls (asked and assumed), their bytes and a **characters / 4 estimated token**
count, and whether nine fixed facts are present in the output. No agent ran and
tokens are an estimate, not a tokenizer.

The six repositories:

* ``normal-handover``: an active task in this worktree, with the scratchpad note
  written, a commit, an uncommitted file, a failed check, an outdated check and
  one captured failed command.
* ``large-handover``: the same handover at the sizes read from this repository
  once and kept as constants: a task file at the 75th percentile, 75 decisions
  in about 140 KB (three named by the task), 20 other tasks and 23 docs.
* ``stopped-before-note``: the same work, but the scratchpad note was never
  written (it still has the default next action and blocker).
* ``linked-worktree``: the work is active in another linked worktree of the same
  clone, with its unsaved scratchpad note and uncommitted file there.
* ``clone-other-machine``: a fresh clone of the same commits; only committed
  files travel, no scratchpad, local check records or captures.
* ``review-finished-task``: the task is completed, its completion evidence is in
  the task file and the reviewer uses the summary and check status.

The calls for each repository live in ``CALLS_BY_SCENARIO``, one list per
contract version in ``CALL_PROFILES``; the profile is chosen from the measured
commit's ``CLAUDE.md``. Each asked call carries the sentence that asks for it. A
call that no sentence asks for but that an agent needs (reading the commits and
uncommitted files with ``git log`` and ``git status`` on the new-work path) stays
in the list as ``"assumed": true`` and is counted separately. Every asked
sentence must be in the measured contract and every command must exist, or the
script stops. A call is either a file read (``"kind": "read"``) or a command
(``"kind": "command"``); ``lliki`` commands run through the source tree under
test and ``git`` commands are read-only. Every call records its own ``chars``
(and ``bytes``) in ``--json``, so a later comparison shows which call holds the
difference. A call that ends with a nonzero exit code stops the script and names
the call. An unknown ``--ref`` or a version without the ``capture`` command (for
example ``v1.3.0``) prints one line and exits 2. A working-tree run records and
prints ``uncommitted_changes`` when files have uncommitted changes, not only the
HEAD commit id.

The review skips the scratchpad and both indexes because it starts from a
finished task named by the reviewer: the scratchpad is reset at completion and
the indexes are for finding active or new work. A fact that cannot exist in a
situation (review: next action, blocker, uncommitted files) is reported as
``not applicable``, not ``missing``. Every fact has a fixed text that only its
own source can print; ``failed`` and ``outdated`` count only on a line that also
names that state. Tests remove each source on every repository.

Sizes for ``large-handover`` come from a small function, not this branch::

    python3 tests/bench_handover.py --sizes 8c7993e

It counts top-level ``wiki/tasks/TASK-*.md`` and ``wiki/tasks/LLIKI-*.md``
files (72 at 8c7993e, nearest-rank 75th percentile 5769 bytes; ``known-issues.md``,
``tasks-index.md`` and ``RELEASE-*.md`` are not counted), top-level
``wiki/docs/*.md`` (23 files, 193392 bytes, median 5427; subfolders do not
count), and ``wiki/decisions.md`` (143062 bytes, 75 headings, one a commented
template).

Safety: ``tests/isolation.py`` runs at import, before anything else from
``tests/``. Every child environment removes inherited ``GIT_*`` and ``LLIKI_*``
variables, redirects ``HOME``, ``USERPROFILE``, ``LLIKI_HOME``, ``TMPDIR`` and
the XDG folders into the temporary base, points ``GIT_CONFIG_GLOBAL`` and
``GIT_CONFIG_SYSTEM`` at an inert file, and passes the Git identity with ``-c``.
The fixture writes only under the temporary base, never over a hidden file, and
never runs ``git config --global``.

Usage (from the repository root)::

    PYTHONPATH=src python3 tests/bench_handover.py
    PYTHONPATH=src python3 tests/bench_handover.py --ref 8c7993e
    PYTHONPATH=src python3 tests/bench_handover.py --calls
    PYTHONPATH=src python3 tests/bench_handover.py --profile 1.4.0-dev
    PYTHONPATH=src python3 tests/bench_handover.py --sizes 8c7993e
    PYTHONPATH=src python3 tests/bench_handover.py --json OUT.json

``--ref`` extracts another commit of lliki with ``git archive`` and measures it
with the call list chosen for that commit's contract, so TASK-142 can repeat the
baseline of 8c7993e, a development state of 1.4.0 that was never
released, after the instructions change. ``--sizes`` prints the sizes read
from a commit.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import re
import runpy
import statistics
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

REPO = Path(__file__).resolve().parents[1]

GIT_IDENTITY = ("-c", "user.name=lliki bench", "-c", "user.email=bench@example.invalid")
FIXED_DATE = "2026-01-01"
TASK_PATH = "wiki/tasks/TASK-001-measure-handover.md"
FOCUS_DOC = "wiki/docs/focus-note.md"
UNCOMMITTED_FILE = "uncommitted-135-foxtrot.txt"
WATCHED_FILE = "src/OUTDATED-135-KILO.py"
TASK_TITLE = "Measure handover"

# Sizes read at 8c7993e with `--sizes 8c7993e` (see the module docstring for
# which files are counted): 72 TASK-*/LLIKI-* task files, nearest-rank 75th
# percentile 5769 bytes; wiki/decisions.md 143062 bytes and 75 headings;
# top-level wiki/docs 23 files, 193392 bytes, median 5427.
LARGE_TASK_BYTES = 5769
LARGE_DECISIONS_ENTRIES = 75
LARGE_DECISIONS_BYTES = 143062
LARGE_OTHER_TASKS = 20
LARGE_DOCS_FILES = 23
LARGE_DOCS_BYTES = 193392
LARGE_DOCS_MEDIAN_BYTES = 5427

# The nine facts and the fixed text that proves each one is in the output.
FACTS = (
    ("goal", "GOAL-135-ALPHA"),
    ("open_criteria", "CRITERIA-135-BRAVO"),
    ("next_action", "NEXT-135-CHARLIE"),
    ("blocker", "BLOCKER-135-DELTA"),
    ("commits", "COMMIT-135-ECHO"),
    ("uncommitted_files", "uncommitted-135-foxtrot.txt"),
    ("failed_checks", "FAILED-CHECK-135-GOLF"),
    ("outdated_checks", "OUTDATED-135-KILO"),
    ("last_failed_command", "LAST-FAILED-135-INDIA"),
)
FACT_LABELS = {
    "goal": "goal",
    "open_criteria": "open criteria",
    "next_action": "next action",
    "blocker": "blocker",
    "commits": "commits",
    "uncommitted_files": "uncommitted files",
    "failed_checks": "failed checks",
    "outdated_checks": "outdated checks",
    "last_failed_command": "last failed command",
}

SCENARIOS = (
    "normal-handover",
    "large-handover",
    "stopped-before-note",
    "linked-worktree",
    "clone-other-machine",
    "review-finished-task",
)

# The instruction sentences come from the repository agent contract (CLAUDE.md)
# at 8c7993e, a development state of 1.4.0 that was never released. Change these lists when the contract changes.
CONTRACT = "CLAUDE.md"

CALLS_BY_SCENARIO: Dict[str, List[Dict[str, str]]] = {
    "normal-handover": [
        {"kind": "read", "label": "read the contract", "path": "CLAUDE.md",
         "instruction": "When resuming active local work: 1. Read this stable contract.", "source": CONTRACT},
        {"kind": "read", "label": "read the scratchpad", "path": "wiki/tasks/scratchpad.md",
         "instruction": "2. Read `wiki/tasks/scratchpad.md` first.", "source": CONTRACT},
        {"kind": "read", "label": "read the task", "path": TASK_PATH,
         "instruction": "3. If the scratchpad identifies an active task, read that task file.", "source": CONTRACT},
        {"kind": "command", "label": "git log", "argv": ["git", "log", "--oneline", "-5"],
         "instruction": "4. Verify the recorded repository snapshot before trusting handover state.", "source": CONTRACT},
        {"kind": "command", "label": "git status", "argv": ["git", "status", "--short"],
         "instruction": "4. Verify the recorded repository snapshot before trusting handover state.", "source": CONTRACT},
        {"kind": "read", "label": "read the focus doc", "path": FOCUS_DOC,
         "instruction": "5. Load only the listed focus files and relevant docs.", "source": CONTRACT},
        {"kind": "command", "label": "check status", "argv": ["lliki", "task", "verify", "status", "TASK-001"],
         "instruction": "before repeating one, `lliki task verify status <id>` shows whether it still holds", "source": CONTRACT},
    ],
    "large-handover": [
        {"kind": "read", "label": "read the contract", "path": "CLAUDE.md",
         "instruction": "When resuming active local work: 1. Read this stable contract.", "source": CONTRACT},
        {"kind": "read", "label": "read the scratchpad", "path": "wiki/tasks/scratchpad.md",
         "instruction": "2. Read `wiki/tasks/scratchpad.md` first.", "source": CONTRACT},
        {"kind": "read", "label": "read the task", "path": TASK_PATH,
         "instruction": "3. If the scratchpad identifies an active task, read that task file.", "source": CONTRACT},
        {"kind": "command", "label": "git log", "argv": ["git", "log", "--oneline", "-5"],
         "instruction": "4. Verify the recorded repository snapshot before trusting handover state.", "source": CONTRACT},
        {"kind": "command", "label": "git status", "argv": ["git", "status", "--short"],
         "instruction": "4. Verify the recorded repository snapshot before trusting handover state.", "source": CONTRACT},
        {"kind": "read", "label": "read the focus doc", "path": FOCUS_DOC,
         "instruction": "5. Load only the listed focus files and relevant docs.", "source": CONTRACT},
        {"kind": "command", "label": "check status", "argv": ["lliki", "task", "verify", "status", "TASK-001"],
         "instruction": "before repeating one, `lliki task verify status <id>` shows whether it still holds", "source": CONTRACT},
    ],
    "stopped-before-note": [
        {"kind": "read", "label": "read the contract", "path": "CLAUDE.md",
         "instruction": "When resuming active local work: 1. Read this stable contract.", "source": CONTRACT},
        {"kind": "read", "label": "read the scratchpad", "path": "wiki/tasks/scratchpad.md",
         "instruction": "2. Read `wiki/tasks/scratchpad.md` first.", "source": CONTRACT},
        {"kind": "read", "label": "read the task", "path": TASK_PATH,
         "instruction": "3. If the scratchpad identifies an active task, read that task file.", "source": CONTRACT},
        {"kind": "command", "label": "git log", "argv": ["git", "log", "--oneline", "-5"],
         "instruction": "4. Verify the recorded repository snapshot before trusting handover state.", "source": CONTRACT},
        {"kind": "command", "label": "git status", "argv": ["git", "status", "--short"],
         "instruction": "4. Verify the recorded repository snapshot before trusting handover state.", "source": CONTRACT},
        {"kind": "read", "label": "read the focus doc", "path": FOCUS_DOC,
         "instruction": "5. Load only the listed focus files and relevant docs.", "source": CONTRACT},
        {"kind": "command", "label": "check status", "argv": ["lliki", "task", "verify", "status", "TASK-001"],
         "instruction": "before repeating one, `lliki task verify status <id>` shows whether it still holds", "source": CONTRACT},
    ],
    "linked-worktree": [
        {"kind": "read", "label": "read the contract", "path": "CLAUDE.md",
         "instruction": "For new work, a missing or inactive scratchpad, or a workstream switch: 1. Read this stable contract.", "source": CONTRACT},
        {"kind": "read", "label": "read the wiki index", "path": "wiki/wiki-index.md",
         "instruction": "2. Start from `wiki/wiki-index.md`.", "source": CONTRACT},
        {"kind": "read", "label": "read the tasks index", "path": "wiki/tasks/tasks-index.md",
         "instruction": "3. Use a named folder index (docs-index, tasks-index, or exploratory-index) to find relevant context.", "source": CONTRACT},
        {"kind": "read", "label": "read the task", "path": TASK_PATH,
         "instruction": "4. Read only required pages and repository files.", "source": CONTRACT},
        {"kind": "read", "label": "read the focus doc", "path": FOCUS_DOC,
         "instruction": "4. Read only required pages and repository files.", "source": CONTRACT},
        {"kind": "command", "label": "git log", "argv": ["git", "log", "--oneline", "-5"], "assumed": True,
         "instruction": "", "assumed_reason": "an agent needs to see the commits; no sentence on this path asks for it", "source": CONTRACT},
        {"kind": "command", "label": "git status", "argv": ["git", "status", "--short"], "assumed": True,
         "instruction": "", "assumed_reason": "an agent needs to see uncommitted files; no sentence on this path asks for it", "source": CONTRACT},
        {"kind": "command", "label": "check status", "argv": ["lliki", "task", "verify", "status", "TASK-001"],
         "instruction": "before repeating one, `lliki task verify status <id>` shows whether it still holds", "source": CONTRACT},
    ],
    "clone-other-machine": [
        {"kind": "read", "label": "read the contract", "path": "CLAUDE.md",
         "instruction": "For new work, a missing or inactive scratchpad, or a workstream switch: 1. Read this stable contract.", "source": CONTRACT},
        {"kind": "read", "label": "read the wiki index", "path": "wiki/wiki-index.md",
         "instruction": "2. Start from `wiki/wiki-index.md`.", "source": CONTRACT},
        {"kind": "read", "label": "read the tasks index", "path": "wiki/tasks/tasks-index.md",
         "instruction": "3. Use a named folder index (docs-index, tasks-index, or exploratory-index) to find relevant context.", "source": CONTRACT},
        {"kind": "read", "label": "read the task", "path": TASK_PATH,
         "instruction": "4. Read only required pages and repository files.", "source": CONTRACT},
        {"kind": "read", "label": "read the focus doc", "path": FOCUS_DOC,
         "instruction": "4. Read only required pages and repository files.", "source": CONTRACT},
        {"kind": "command", "label": "git log", "argv": ["git", "log", "--oneline", "-5"], "assumed": True,
         "instruction": "", "assumed_reason": "an agent needs to see the commits; no sentence on this path asks for it", "source": CONTRACT},
        {"kind": "command", "label": "git status", "argv": ["git", "status", "--short"], "assumed": True,
         "instruction": "", "assumed_reason": "an agent needs to see uncommitted files; no sentence on this path asks for it", "source": CONTRACT},
        {"kind": "command", "label": "check status", "argv": ["lliki", "task", "verify", "status", "TASK-001"],
         "instruction": "before repeating one, `lliki task verify status <id>` shows whether it still holds", "source": CONTRACT},
    ],
    "review-finished-task": [
        {"kind": "read", "label": "read the contract", "path": "CLAUDE.md",
         "instruction": "For new work, a missing or inactive scratchpad, or a workstream switch: 1. Read this stable contract.", "source": CONTRACT},
        {"kind": "read", "label": "read the task", "path": TASK_PATH,
         "instruction": "4. Read only required pages and repository files.", "source": CONTRACT},
        {"kind": "command", "label": "git log", "argv": ["git", "log", "--oneline", "-5"], "assumed": True,
         "instruction": "", "assumed_reason": "an agent needs to see the commits; no sentence on this path asks for it", "source": CONTRACT},
        {"kind": "command", "label": "git status", "argv": ["git", "status", "--short"], "assumed": True,
         "instruction": "", "assumed_reason": "an agent needs to see uncommitted files; no sentence on this path asks for it", "source": CONTRACT},
        {"kind": "command", "label": "task summary", "argv": ["lliki", "task", "summary", "TASK-001"],
         "instruction": "summarise a change for its reviewer: `lliki task summary <id>`", "source": CONTRACT},
        {"kind": "command", "label": "check status", "argv": ["lliki", "task", "verify", "status", "TASK-001"],
         "instruction": "before repeating one, `lliki task verify status <id>` shows whether it still holds", "source": CONTRACT},
    ],
}

# Facts whose text only counts on a line that also names this check state.
CHECK_STATES = {"failed_checks": "failed", "outdated_checks": "outdated"}

# The review starts from a finished task: the scratchpad is reset and the
# indexes only find active or new work, so those calls are skipped.
NOT_APPLICABLE = {
    "review-finished-task": ("next_action", "blocker", "uncommitted_files"),
}
SCENARIO_NOTES = {
    "review-finished-task": (
        "The scratchpad and both indexes are skipped: the reviewer starts from the finished "
        "task, the scratchpad is reset at completion, and the indexes find active or new work."
    ),
}

# TASK-138: the contract of 1.4.0 names `lliki context --no-json` as the first and only call to take
# over work. The separate scratchpad read, the git reads and the check status read leave the
# list, and the view names the files to read next with their estimated size.
_TAKE_OVER = "Take over work with one call: `lliki context --no-json`"
_READ_VIEW_FILES = "Continue from its next action. Read the task and the files it names"
_READ_CONTRACT = "This file defines stable repository-wide behavior for coding agents"
_VIEW_CALLS = (
    {"kind": "read", "label": "read the contract", "path": "CLAUDE.md",
     "instruction": _READ_CONTRACT, "source": CONTRACT},
    {"kind": "command", "label": "context view", "argv": ["lliki", "context", "--no-json"],
     "instruction": _TAKE_OVER, "source": CONTRACT},
    {"kind": "read", "label": "read the task", "path": TASK_PATH,
     "instruction": _READ_VIEW_FILES, "source": CONTRACT},
    {"kind": "read", "label": "read the focus doc", "path": FOCUS_DOC,
     "instruction": _READ_VIEW_FILES, "source": CONTRACT},
)
CALLS_140: Dict[str, List[Dict[str, str]]] = {
    name: [dict(call) for call in _VIEW_CALLS] for name in SCENARIOS
}
# The review of a finished task reads the task and the summary; the summary names the commits
# by hash only and lists the checks and their states, so git log and git status stay assumed
# and no separate check status call is needed.
CALLS_140["review-finished-task"] = [
    dict(_VIEW_CALLS[0]),
    dict(_VIEW_CALLS[2]),
    {"kind": "command", "label": "git log", "argv": ["git", "log", "--oneline", "-5"], "assumed": True,
     "instruction": "", "assumed_reason": "the reviewer needs the commit subjects; task summary shows only hashes",
     "source": CONTRACT},
    {"kind": "command", "label": "git status", "argv": ["git", "status", "--short"], "assumed": True,
     "instruction": "", "assumed_reason": "the reviewer needs the uncommitted files; the contract asks for no command here",
     "source": CONTRACT},
    {"kind": "command", "label": "task summary", "argv": ["lliki", "task", "summary", "TASK-001"],
     "instruction": "summarise: `lliki task summary <id>`", "source": CONTRACT},
]

CALL_PROFILES = (
    {"name": "1.4.0-dev", "marker": "When resuming active local work:",
     "calls_by_scenario": CALLS_BY_SCENARIO},
    {"name": "1.4.0", "marker": "Take over work with one call:",
     "calls_by_scenario": CALLS_140},
)

TASK_BODY = """# Goal

GOAL-135-ALPHA: measure what an agent needs to take over one task.

# Context

The work needs one focus page and the source files.

# Acceptance Criteria

- [ ] CRITERIA-135-BRAVO: the measurement reports every fact.
- [x] The fixture repository is fixed.

# Scope

Read [[docs/focus-note]] and `src/widget.py`.

# Validation

Run the recorded checks.

# Result
"""

FOCUS_BODY = """---
type: docs
title: "Focus note"
created: "2026-01-01"
updated: "2026-01-01"
tags: []
---

# Focus note

FOCUS-135-NOTE-ONLY: the page the active task links to.
"""

SCRATCHPAD_BODY = """# Active Task Scratchpad

> Local, ignored checkpoint for one active task. Keep only state, next action, blocker.

## Task

- **File:** `wiki/tasks/TASK-001-measure-handover.md`
- **ID:** TASK-001
- **Title:** Measure handover

## Current State

The widget change is in and one check failed.

## Next Action

NEXT-135-CHARLIE: fix the failed check, then rerun the outdated one.

## Blocker

BLOCKER-135-DELTA: waiting for the review of the widget change.
"""

_FAILED_COMMAND = "import sys; print('FAILED-CHECK-135-GOLF'); sys.exit(1)"
_CAPTURED_COMMAND = "python tools/check.py --case LAST-FAILED-135-INDIA"


def env_for(base: Path, source: Path) -> Dict[str, str]:
    """Child environment with Git, home and lliki state redirected into ``base``."""
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith("GIT_") and not key.upper().startswith("LLIKI_")}
    inert = "/dev/null" if os.name == "posix" else str(base / "no-such-git-config")
    for name in ("home", "tmp", "cache", "xdg-config", "lliki-home", "pycache"):
        (base / name).mkdir(parents=True, exist_ok=True)
    env.update({
        "GIT_CONFIG_GLOBAL": inert,
        "GIT_CONFIG_SYSTEM": inert,
        "HOME": str(base / "home"),
        "USERPROFILE": str(base / "home"),
        "LLIKI_HOME": str(base / "lliki-home"),
        "XDG_CONFIG_HOME": str(base / "xdg-config"),
        "XDG_CACHE_HOME": str(base / "cache"),
        "TMPDIR": str(base / "tmp"),
        "TMP": str(base / "tmp"),
        "TEMP": str(base / "tmp"),
        "GIT_CEILING_DIRECTORIES": str(base),
        "PYTHONPATH": str(source),
        "PYTHONUTF8": "1",
        "PYTHONPYCACHEPREFIX": str(base / "pycache"),
        "LLIKI_NO_INPUT": "1",
        "LLIKI_NO_UPDATE_CHECK": "1",
        "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
        "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
    })
    return env


def _git(env: Dict[str, str], cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(
        ["git", *GIT_IDENTITY, *args], cwd=str(cwd), env=env,
        stdin=subprocess.DEVNULL, capture_output=True, timeout=120,
    )
    if check and result.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), result.stderr.decode("utf-8", "replace").strip()))
    return result


def _cli(env: Dict[str, str], cwd: Path, *argv: str, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(
        [sys.executable, "-m", "lliki", *argv], cwd=str(cwd), env=env,
        stdin=subprocess.DEVNULL, capture_output=True, timeout=180,
    )
    if check and result.returncode != 0:
        raise RuntimeError("lliki %s failed: %s\n%s" % (
            " ".join(argv), result.stdout.decode("utf-8", "replace"), result.stderr.decode("utf-8", "replace")))
    return result


def _write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))


def _commit(env: Dict[str, str], repo: Path, message: str) -> None:
    _git(env, repo, "add", "-A")
    _git(env, repo, "commit", "-qm", message)


def _freeze_tracked_dates(root: Path) -> None:
    """Replace dates written by today's clock in tracked Markdown with a fixed date.

    Only non-hidden Markdown files are touched. In the local records of checks the fingerprint of each
    changed line changes with it, because for lliki a line with another date is a line that somebody edited.
    """
    prints: Dict[str, str] = {}
    for path in sorted(root.rglob("*.md")):
        relative = path.relative_to(root)
        if any(part.startswith(".") for part in relative.parts):
            continue
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        updated = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", FIXED_DATE, text)
        if updated != text:
            path.write_bytes(updated.encode("utf-8"))
            for old, new in zip(text.splitlines(), updated.splitlines()):
                prints[hashlib.sha256(old.encode("utf-8")).hexdigest()[:16]] = hashlib.sha256(new.encode("utf-8")).hexdigest()[:16]
    for record in (root / ".git" / "lliki" / "verify").glob("*.json"):
        text = record.read_text(encoding="utf-8")
        record.write_text(re.sub(r'(?<=")[0-9a-f]{16}(?=")', lambda found: prints.get(found.group(), found.group()), text), encoding="utf-8")


def _call_paths(env: Dict[str, str], cwd: Path, argv: Sequence[str]) -> subprocess.CompletedProcess:
    command = list(argv)
    if command and command[0] == "lliki":
        command = [sys.executable, "-m", "lliki", *command[1:]]
    return subprocess.run(
        command, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
        capture_output=True, timeout=120,
    )


def _path_variants(value: str) -> List[str]:
    variants = set()
    for candidate in (value, value.replace("\\", "/")):
        if candidate:
            variants.add(candidate)
            variants.add(json.dumps(candidate)[1:-1])
    return sorted(variants, key=len, reverse=True)


def normalize_output(text: str, base: Path) -> str:
    """Replace machine data (temporary base path, dates, command durations)."""
    for value in (str(base), str(base.resolve())):
        for variant in _path_variants(value):
            text = text.replace(variant, "<BASE>")
    text = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", "<DATE>", text)
    text = re.sub(r"\b\d+(?:\.\d+)? s\b", "<SECONDS> s", text)
    return text


def _write_task_body(task_path: Path, body: str = TASK_BODY) -> None:
    raw = task_path.read_bytes().decode("utf-8")
    match = re.search(r"\A---\n.*?\n---\n", raw, re.DOTALL)
    if not match:
        raise RuntimeError("task file has no front matter: %s" % task_path)
    task_path.write_bytes((raw[:match.end()] + "\n" + body).encode("utf-8"))


def _pad_to_bytes(text: str, target: int, label: str) -> str:
    """Append deterministic ASCII lines (or the exact final remainder) to reach target bytes."""
    data = text.encode("utf-8")
    if len(data) > target:
        raise RuntimeError("base text is %d bytes, over target %d" % (len(data), target))
    remaining = target - len(data)
    parts = []
    index = 1
    while remaining > 0:
        line = "- %s %04d: generated project detail for exact size.\n" % (label, index)
        size = len(line.encode("utf-8"))
        if size <= remaining:
            parts.append(line)
            remaining -= size
            index += 1
        else:
            parts.append("x" * remaining)
            remaining = 0
    return text + "".join(parts)


LARGE_TASK_BODY = """# Goal

GOAL-135-ALPHA: measure handover in a project of realistic size.

# Context

Follows DEC-001, DEC-038 and DEC-075; see [[docs/focus-note]].

# Acceptance Criteria

- [ ] CRITERIA-135-BRAVO: the measurement reports every fact.
- [x] The fixture repository is fixed.

# Scope

Read [[docs/focus-note]] and `src/widget.py`.

# Validation

Run the recorded checks.

# Notes

"""

FILLER_LINE = re.compile(r"^- detail \d{4}: generated project detail for exact size\.\n$")


def _write_large_task(task_path: Path, body: str) -> None:
    raw = task_path.read_bytes().decode("utf-8")
    match = re.match(r"\A---\n.*?\n---\n", raw, re.DOTALL)
    if not match:
        raise RuntimeError("task file has no front matter: %s" % task_path)
    front = raw[:match.end()]
    target = LARGE_TASK_BYTES - len(front.encode("utf-8")) - 1
    padded = _pad_to_bytes(body, target, "detail")
    data = (front + "\n" + padded).encode("utf-8")
    if len(data) != LARGE_TASK_BYTES:
        raise RuntimeError("large task is %d bytes, expected %d" % (len(data), LARGE_TASK_BYTES))
    task_path.write_bytes(data)


def _resize_large_task(task_path: Path) -> None:
    """Keep the large task at the target size after checks add shared lines."""
    text = task_path.read_bytes().decode("utf-8")
    lines = text.splitlines(keepends=True)
    kept = []
    insert_at = None
    for line in lines:
        if FILLER_LINE.match(line):
            if insert_at is None:
                insert_at = len(kept)
        else:
            kept.append(line)
    base = "".join(kept)
    need = LARGE_TASK_BYTES - len(base.encode("utf-8"))
    if need < 0:
        raise RuntimeError("large task base is %d bytes over target" % (-need))
    filler = _pad_to_bytes("", need, "detail") if need else ""
    if insert_at is None:
        insert_at = len(kept)
    data = ("".join(kept[:insert_at]) + filler + "".join(kept[insert_at:])).encode("utf-8")
    if len(data) != LARGE_TASK_BYTES:
        raise RuntimeError("large task is %d bytes after resize, expected %d" % (len(data), LARGE_TASK_BYTES))
    task_path.write_bytes(data)


def _decision_entry(number: int, target: int) -> str:
    text = ("## DEC-%03d: Generated decision %03d\n\n"
            "- **Date:** 2026-01-01\n"
            "- **Status:** Accepted\n"
            "- **Context:** Generated context for decision %03d.{pad}\n"
            "- **Options considered:** keep as is -- why not: generated trade-off.\n"
            "- **Decision:** Generated decision %03d stands.\n"
            "- **Consequences:** Generated consequence for size.\n"
            "- **Evidence:** generated fixture.\n"
            "- **Related tasks:** TBD\n") % (number, number, number, number)
    head, _, tail = text.partition("{pad}")
    need = target - len((head + tail).encode("utf-8"))
    if need < 0:
        raise RuntimeError("decision entry is over target %d" % target)
    pad = (" " + "x" * (need - 1)) if need else ""
    return head + pad + tail


def _write_large_decisions(root: Path, total_bytes: int, entries: int) -> None:
    per, extra = divmod(total_bytes, entries)
    parts = []
    for number in range(1, entries + 1):
        target = per + (1 if number <= extra else 0)
        parts.append(_decision_entry(number, target))
    data = "".join(parts).encode("utf-8")
    if len(data) != total_bytes:
        raise RuntimeError("large decisions are %d bytes, expected %d" % (len(data), total_bytes))
    path = root / "wiki" / "decisions.md"
    path.write_bytes(data)


def _doc_text(title: str, target: int) -> str:
    prefix = ('---\ntype: docs\ntitle: "%s"\ncreated: "2026-01-01"\n'
              'updated: "2026-01-01"\ntags: []\n---\n\n# %s\n\n' % (title, title))
    return _pad_to_bytes(prefix, target, "detail")


def _write_large_docs(root: Path) -> None:
    docs = root / "wiki" / "docs"
    for path in sorted(docs.glob("*.md")):
        path.unlink()
    names = ["focus-note.md", "docs-index.md"]
    names += ["generated-doc-%02d.md" % number for number in range(1, LARGE_DOCS_FILES - 1)]
    if len(names) != LARGE_DOCS_FILES:
        raise RuntimeError("generated doc count %d, expected %d" % (len(names), LARGE_DOCS_FILES))
    remaining = LARGE_DOCS_BYTES - LARGE_DOCS_MEDIAN_BYTES
    count = LARGE_DOCS_FILES - 1
    per, extra = divmod(remaining, count)
    sizes = [per + (1 if index < extra else 0) for index in range(count)]
    _write(root, "wiki/docs/focus-note.md", _doc_text("Focus note", LARGE_DOCS_MEDIAN_BYTES))
    for index, name in enumerate(names[1:]):
        _write(root, "wiki/docs/" + name, _doc_text("Generated doc %02d" % (index + 1), sizes[index]))
    total = sum(path.stat().st_size for path in docs.glob("*.md"))
    if total != LARGE_DOCS_BYTES or len(list(docs.glob("*.md"))) != LARGE_DOCS_FILES:
        raise RuntimeError("large docs are %d bytes in %d files" % (total, len(list(docs.glob("*.md")))))


def _write_other_tasks(root: Path, count: int) -> None:
    for number in range(2, count + 2):
        relative = "wiki/tasks/TASK-%03d-other-project-task-%02d.md" % (number, number)
        text = ('---\nid: "TASK-%03d"\ntype: task\ntitle: "Other project task %02d"\n'
                'status: planned\npriority: normal\ncreated: "2026-01-01"\nupdated: "2026-01-01"\n'
                'tags: []\n---\n\n# Goal\n\nOTHER-TASK-%02d: generated placeholder task.\n'
                % (number, number, number))
        _write(root, relative, text)


def _write_large_project(root: Path, task_path: Path, body: str) -> None:
    _write_large_task(task_path, body)
    _write_large_docs(root)
    _write_large_decisions(root, LARGE_DECISIONS_BYTES, LARGE_DECISIONS_ENTRIES)
    _write_other_tasks(root, LARGE_OTHER_TASKS)


def _assert_large_sizes(root: Path) -> None:
    if (root / TASK_PATH).stat().st_size != LARGE_TASK_BYTES:
        raise RuntimeError("large task size changed")
    if len((root / "wiki" / "decisions.md").read_bytes()) != LARGE_DECISIONS_BYTES:
        raise RuntimeError("large decisions size changed")
    docs = list((root / "wiki" / "docs").glob("*.md"))
    if len(docs) != LARGE_DOCS_FILES or sum(path.stat().st_size for path in docs) != LARGE_DOCS_BYTES:
        raise RuntimeError("large docs size changed")


def _scratchpad_text(omit_fact: Optional[str] = None) -> str:
    text = SCRATCHPAD_BODY
    if omit_fact in ("next_action", "blocker"):
        marker = dict(FACTS)[omit_fact]
        text = text.replace(marker, "OMITTED")
    return text


def _task_body(omit_fact: Optional[str] = None, *, large: bool = False) -> str:
    text = LARGE_TASK_BODY if large else TASK_BODY
    if omit_fact in ("goal", "open_criteria"):
        marker = dict(FACTS)[omit_fact]
        text = text.replace(marker, "OMITTED")
    return text


def _build_work(root: Path, env: Dict[str, str], *, large: bool = False,
                omit_fact: Optional[str] = None) -> None:
    """Seed, start the task, commit work, record checks and one capture."""
    root.mkdir(parents=True, exist_ok=True)
    _git(env, root, "init", "-q", "-b", "main")
    _cli(env, root, "init", "--root", ".", "--default", "--yes", "--agent", "claude")
    _cli(env, root, "task", "-n", TASK_TITLE, "--json")
    task_path = root / TASK_PATH
    if not task_path.is_file():
        raise RuntimeError("unexpected task path; expected %s" % TASK_PATH)
    body = _task_body(omit_fact, large=large)
    if large:
        _write_large_project(root, task_path, body)
        _cli(env, root, "index", "tasks")
    else:
        _write_task_body(task_path, body)
        _write(root, FOCUS_DOC, FOCUS_BODY)
    _write(root, "src/widget.py", "VALUE = 'widget v1'\n")
    _write(root, WATCHED_FILE, "VALUE = 'watched v1'\n")
    _freeze_tracked_dates(root)
    if large:
        _assert_large_sizes(root)
    _commit(env, root, "seed handover fixture")
    _git(env, root, "checkout", "-q", "-b", "feature/handover")

    started = _cli(env, root, "task", "start", "TASK-001", "--json")
    if started.returncode != 0:
        raise RuntimeError("task start failed")
    if large:
        # task start adds base_commit to the front matter: keep the body at the exact target size.
        _write_large_task(task_path, body)
    _freeze_tracked_dates(root)
    if large:
        _assert_large_sizes(root)
    _commit(env, root, "start TASK-001")

    _write(root, "src/widget.py", "VALUE = 'widget v2'\n")
    message = "COMMIT-135-ECHO change the widget" if omit_fact != "commits" else "change the widget"
    _commit(env, root, message)

    passed = _cli(env, root, "task", "verify", "run", "TASK-001", "--shared",
                  "--watch", WATCHED_FILE, "--", "python", "-c", "print('check passed')")
    if passed.returncode != 0:
        raise RuntimeError("passing check did not pass")
    if omit_fact != "failed_checks":
        failed = _cli(env, root, "task", "verify", "run", "TASK-001", "--shared",
                      "--watch", "src/widget.py", "--", "python", "-c", _FAILED_COMMAND, check=False)
        if failed.returncode != 1:
            raise RuntimeError("failing check did not fail: returncode %s" % failed.returncode)

    # Both contracts record checks with --shared; the task file is committed.
    _freeze_tracked_dates(root)
    if large:
        _resize_large_task(task_path)
        _assert_large_sizes(root)
    _commit(env, root, "record the checks")

    if omit_fact != "outdated_checks":
        _write(root, WATCHED_FILE, "VALUE = 'watched v2'\n")
        _commit(env, root, "change the watched file")

    if omit_fact != "last_failed_command":
        _cli(env, root, "capture", "record", "--command", _CAPTURED_COMMAND, "--exit-code", "3")


def build_scenario(name: str, base: Path, source: Path,
                   omit_fact: Optional[str] = None) -> Tuple[Path, Dict[str, str]]:
    """Build one fixed repository and return its cwd and child environment."""
    base = Path(base)
    base.mkdir(parents=True, exist_ok=True)
    env = env_for(base, source)
    repo = base / "repo"

    if name == "large-handover":
        _build_work(repo, env, large=True, omit_fact=omit_fact)
        _write(repo, "wiki/tasks/scratchpad.md", _scratchpad_text(omit_fact))
        if omit_fact != "uncommitted_files":
            _write(repo, UNCOMMITTED_FILE, "uncommitted work\n")
        return repo, env

    if name == "linked-worktree":
        _build_work(repo, env, omit_fact=omit_fact)
        _write(repo, "wiki/tasks/scratchpad.md", _scratchpad_text(omit_fact))
        if omit_fact != "uncommitted_files":
            _write(repo, UNCOMMITTED_FILE, "uncommitted work\n")
        worktree = base / "other-worktree"
        _git(env, repo, "worktree", "add", "-q", "-b", "teammate-135", str(worktree), "HEAD")
        return worktree, env

    if name == "clone-other-machine":
        _build_work(repo, env, omit_fact=omit_fact)
        _write(repo, "wiki/tasks/scratchpad.md", _scratchpad_text(omit_fact))
        _write(repo, UNCOMMITTED_FILE, "uncommitted work\n")
        clone = base / "clone"
        _git(env, repo, "clone", "-q", str(repo), str(clone))
        return clone, env

    _build_work(repo, env, omit_fact=omit_fact)
    if name == "normal-handover":
        _write(repo, "wiki/tasks/scratchpad.md", _scratchpad_text(omit_fact))
        if omit_fact != "uncommitted_files":
            _write(repo, UNCOMMITTED_FILE, "uncommitted work\n")
        return repo, env
    if name == "stopped-before-note":
        # The scratchpad keeps the default next action and blocker from task start.
        if omit_fact != "uncommitted_files":
            _write(repo, UNCOMMITTED_FILE, "uncommitted work\n")
        return repo, env
    if name == "review-finished-task":
        _write(repo, "wiki/tasks/scratchpad.md", _scratchpad_text(omit_fact))
        _cli(env, repo, "task", "complete", "TASK-001", "--not-verified", "Windows", "--json")
        _freeze_tracked_dates(repo)
        _commit(env, repo, "complete TASK-001")
        return repo, env
    raise ValueError("unknown scenario: %s" % name)


class BenchError(Exception):
    """A measurement request the script stops on (one line, exit 2)."""


def _state_line_present(name: str, marker: str, combined: str) -> bool:
    state = CHECK_STATES[name]
    word = re.compile(r"\b%s\b" % state, re.IGNORECASE)
    for line in combined.splitlines():
        if marker in line and word.search(line.replace(marker, "")):
            return True
    return False


def evaluate_facts(outputs: Sequence[str], not_applicable: Sequence[str] = ()) -> Dict[str, str]:
    """Presence of each fixed fact value across the collected outputs."""
    combined = "\n".join(outputs)
    result: Dict[str, str] = {}
    for name, marker in FACTS:
        if name in not_applicable:
            result[name] = "not applicable"
        elif name in CHECK_STATES:
            result[name] = "present" if _state_line_present(name, marker, combined) else "missing"
        else:
            result[name] = "present" if marker in combined else "missing"
    return result


def collect_readings(cwd: Path, env: Dict[str, str], base: Path,
                     calls: Sequence[Dict[str, Any]]) -> List[Tuple[Dict[str, Any], str]]:
    """Run each call and return its record with normalized output."""
    readings: List[Tuple[Dict[str, Any], str]] = []
    for call in calls:
        assumed = bool(call.get("assumed", False))
        record: Dict[str, Any] = {
            "label": call["label"],
            "kind": call["kind"],
            "instruction": call["instruction"],
            "source": call["source"],
            "assumed": assumed,
        }
        if assumed:
            record["assumed_reason"] = call.get("assumed_reason", "")
        if call["kind"] == "read":
            path = cwd / call["path"]
            record["path"] = call["path"]
            record["missing"] = not path.is_file()
            raw = path.read_bytes() if path.is_file() else b""
            text = raw.decode("utf-8", "replace")
            record["exit"] = 0
        else:
            record["argv"] = list(call["argv"])
            result = _call_paths(env, cwd, call["argv"])
            record["exit"] = result.returncode
            if result.returncode != 0:
                raise BenchError("call %s failed with exit %d: %s" % (
                    record["label"], result.returncode, " ".join(call["argv"])))
            # An agent sees both streams; count both.
            text = (result.stdout + result.stderr).decode("utf-8", "replace")
        normalized = normalize_output(text, base)
        record["bytes"] = len(normalized.encode("utf-8"))
        record["chars"] = len(normalized)
        record["missing_output"] = normalized == ""
        readings.append((record, normalized))
    return readings


def measure_repo(name: str, cwd: Path, env: Dict[str, str], base: Path,
                 calls: Optional[Sequence[Dict[str, Any]]] = None) -> Dict[str, Any]:
    selected = list(CALLS_140[name] if calls is None else calls)
    readings = collect_readings(cwd, env, base, selected)
    records = [record for record, _ in readings]
    outputs = [text for _, text in readings]
    total_bytes = sum(record["bytes"] for record in records)
    total_chars = sum(record["chars"] for record in records)
    result: Dict[str, Any] = {
        "repository": name,
        "call_count": len(records),
        "asked_calls": sum(1 for record in records if not record["assumed"]),
        "assumed_calls": sum(1 for record in records if record["assumed"]),
        "calls": records,
        "bytes": total_bytes,
        "chars": total_chars,
        "estimated_tokens": round(total_chars / 4.0, 1),
        "facts": evaluate_facts(outputs, NOT_APPLICABLE.get(name, ())),
    }
    if name in SCENARIO_NOTES:
        result["note"] = SCENARIO_NOTES[name]
    return result


def _normalized(text: str) -> str:
    return " ".join(text.split())


def contract_text(source: Path) -> str:
    """The CLAUDE.md template of the source tree under test."""
    path = Path(source) / "lliki" / "templates" / "CLAUDE.md"
    return path.read_bytes().decode("utf-8")


def choose_profile(contract: str, name: str = "") -> Dict[str, Any]:
    if name:
        for profile in CALL_PROFILES:
            if profile["name"] == name:
                return profile
        raise BenchError("unknown profile: %s" % name)
    normalized = _normalized(contract)
    for profile in CALL_PROFILES:
        if _normalized(profile["marker"]) in normalized:
            return profile
    raise BenchError("no call profile matches the measured contract")


def _source_env(source: Path) -> Dict[str, str]:
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith("GIT_") and not key.upper().startswith("LLIKI_")}
    env.update({"PYTHONPATH": str(source), "PYTHONUTF8": "1", "LLIKI_NO_INPUT": "1",
                "LLIKI_NO_UPDATE_CHECK": "1"})
    return env


def _command_exists(source: Path, argv: Sequence[str]) -> bool:
    result = subprocess.run(
        [sys.executable, "-m", "lliki", *argv[1:], "--help"],
        env=_source_env(source), stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
    )
    return result.returncode == 0


def _validate_command(argv: Sequence[str], source: Path) -> None:
    if len(argv) < 2:
        raise BenchError("unknown command: %s" % " ".join(argv))
    if argv[0] == "git":
        if argv[1] not in ("log", "status"):
            raise BenchError("unknown command: %s" % " ".join(argv))
        return
    if argv[0] != "lliki":
        raise BenchError("unknown command: %s" % " ".join(argv))
    if not _command_exists(source, argv):
        raise BenchError("unknown command: %s" % " ".join(argv))


def validate_profile(profile: Dict[str, Any], contract: str, source: Path) -> None:
    normalized = _normalized(contract)
    seen = set()
    for name in SCENARIOS:
        for call in profile["calls_by_scenario"][name]:
            if call.get("assumed"):
                if not call.get("assumed_reason"):
                    raise BenchError("assumed call has no reason: %s/%s" % (name, call["label"]))
                continue
            instruction = call.get("instruction", "")
            if not instruction or _normalized(instruction) not in normalized:
                raise BenchError("sentence not in the measured contract: %s" % (instruction or call["label"]))
            if call["kind"] == "command":
                key = tuple(call["argv"])
                if key not in seen:
                    _validate_command(call["argv"], source)
                    seen.add(key)


def measure_all(source: Path, lliki_commit: str, lliki_ref: str,
                temp_root: Optional[Path] = None, workers: int = 1,
                uncommitted_changes: bool = False, profile_name: str = "") -> Dict[str, Any]:
    contract = contract_text(source)
    profile = choose_profile(contract, profile_name)
    validate_profile(profile, contract, source)
    if not _command_exists(source, ["lliki", "capture"]):
        raise BenchError("lliki %s has no capture command" % lliki_ref)
    calls_by_scenario = profile["calls_by_scenario"]
    with tempfile.TemporaryDirectory(prefix="lliki-handover-", dir=str(temp_root) if temp_root else None) as temp:
        root = Path(temp)

        def one(name: str) -> Dict[str, Any]:
            base = root / name
            cwd, env = build_scenario(name, base, source)
            return measure_repo(name, cwd, env, base, calls_by_scenario[name])

        if workers > 1:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                repos = list(pool.map(one, SCENARIOS))
        else:
            repos = [one(name) for name in SCENARIOS]
    return {
        "schema_version": 1,
        "lliki_ref": lliki_ref,
        "lliki_commit": lliki_commit,
        "uncommitted_changes": bool(uncommitted_changes),
        "contract": profile["name"],
        "machine_data": {"python": sys.version.split()[0], "platform": sys.platform},
        "note": "Estimated tokens = characters / 4, an estimate and not a tokenizer. No agent ran.",
        "repos": repos,
    }


def working_tree_uncommitted(root: Path = REPO) -> bool:
    result = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain"],
        capture_output=True, timeout=60,
    )
    if result.returncode != 0:
        raise BenchError("cannot read the working tree state of %s" % root.name)
    return bool(result.stdout.strip())


def format_source(result: Dict[str, Any]) -> str:
    if result.get("uncommitted_changes"):
        return ("working tree has uncommitted changes (HEAD %s); the measured source is the "
                "working tree." % result["lliki_commit"][:12])
    return ""


def resolve_ref(ref: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(REPO), "rev-parse", "--verify", "%s^{commit}" % ref],
        capture_output=True, timeout=60,
    )
    if result.returncode != 0:
        raise BenchError("unknown ref: %s" % ref)
    return result.stdout.decode("utf-8", "replace").strip()


def extract_ref(ref: str, dest: Path) -> Path:
    """Extract another commit of lliki with ``git archive`` and return its ``src``."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(
        ["git", "-C", str(REPO), "archive", "--format=tar", ref],
        capture_output=True,
    )
    if archive.returncode != 0:
        raise BenchError("unknown ref: %s" % ref)
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
        # Python 3.12 and 3.13 warn without a filter; older ones may not know it.
        tar.extractall(path=str(dest), **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
    return dest / "src"


TASK_FILE_PATTERN = re.compile(r"^wiki/tasks/(?:TASK|LLIKI)-\d+-.*\.md$")
DOC_FILE_PATTERN = re.compile(r"^wiki/docs/[^/]+\.md$")


def _git_tree(ref: str, path: str) -> List[str]:
    result = subprocess.run(
        ["git", "-C", str(REPO), "ls-tree", "-r", "--name-only", ref, path],
        capture_output=True, timeout=60,
    )
    if result.returncode != 0:
        raise BenchError("cannot read %s at %s" % (path, ref))
    return [line for line in result.stdout.decode("utf-8", "replace").splitlines() if line]


def _git_show(ref: str, path: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(REPO), "show", "%s:%s" % (ref, path)],
        capture_output=True, timeout=60,
    )
    if result.returncode != 0:
        raise BenchError("cannot read %s at %s" % (path, ref))
    return result.stdout


def measure_sizes(ref: str, label: Optional[str] = None) -> Dict[str, Any]:
    """Sizes of one commit: top-level task and doc files, plus decisions.md."""
    commit = resolve_ref(ref)
    tasks = [path for path in _git_tree(commit, "wiki/tasks") if TASK_FILE_PATTERN.match(path)]
    task_sizes = sorted(len(_git_show(commit, path)) for path in tasks)
    p75 = task_sizes[math.ceil(0.75 * len(task_sizes)) - 1] if task_sizes else 0
    docs = [path for path in _git_tree(commit, "wiki/docs") if DOC_FILE_PATTERN.match(path)]
    doc_sizes = sorted(len(_git_show(commit, path)) for path in docs)
    median = statistics.median(doc_sizes) if doc_sizes else 0
    if median == int(median):
        median = int(median)
    decisions = _git_show(commit, "wiki/decisions.md")
    headings = len(re.findall(rb"^## DEC-\d+", decisions, re.M))
    return {
        "ref": label or ref,
        "commit": commit,
        "tasks": {
            "files": len(tasks),
            "p75_bytes": p75,
            "rule": "top-level wiki/tasks/TASK-*.md and LLIKI-*.md; subfolders not counted",
        },
        "decisions": {
            "bytes": len(decisions),
            "headings": headings,
            "rule": "wiki/decisions.md; ^## DEC-nnn headings, including one commented template",
        },
        "docs": {
            "files": len(docs),
            "bytes": sum(doc_sizes),
            "median_bytes": median,
            "rule": "top-level wiki/docs/*.md; subfolders not counted",
        },
    }


def format_report(result: Dict[str, Any]) -> str:
    headers = ["repository", "calls (asked+assumed)", "bytes", "tokens(~)"] + [FACT_LABELS[name] for name, _ in FACTS]
    rows = [headers]
    for repo in result["repos"]:
        calls = "%d (%d+%d)" % (repo["call_count"], repo["asked_calls"], repo["assumed_calls"])
        row = [repo["repository"], calls, str(repo["bytes"]), str(repo["estimated_tokens"])]
        row += [repo["facts"][name] for name, _ in FACTS]
        rows.append(row)
    widths = [max(len(row[index]) for row in rows) for index in range(len(headers))]
    lines = ["  ".join(value.ljust(widths[index]) for index, value in enumerate(row)).rstrip() for row in rows]
    lines.append("")
    lines.append("calls = asked + assumed. tokens(~) = characters / 4, an estimate and not a tokenizer. No agent ran.")
    return "\n".join(lines)


def format_calls(result: Dict[str, Any]) -> str:
    lines = ["repository  call  chars"]
    for repo in result["repos"]:
        for call in repo["calls"]:
            lines.append("%s  %s%s  %d" % (repo["repository"], call["label"],
                                          " (assumed)" if call["assumed"] else "", call["chars"]))
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--ref", default="",
                        help="lliki commit to measure (extracted with git archive; default: working tree)")
    parser.add_argument("--profile", choices=[profile["name"] for profile in CALL_PROFILES], default="",
                        help="measure the calls of this contract version instead of the one the measured contract asks for")
    parser.add_argument("--sizes", metavar="REF", default="",
                        help="print the sizes read from a commit and exit")
    parser.add_argument("--json", dest="json_path", help="write the full result as JSON")
    parser.add_argument("--calls", action="store_true", help="also print the characters of every call")
    args = parser.parse_args(argv)

    try:
        if args.sizes:
            print(json.dumps(measure_sizes(args.sizes, label=args.sizes), indent=2, sort_keys=True))
            return 0
        with tempfile.TemporaryDirectory(prefix="lliki-handover-source-") as source_temp:
            if args.ref:
                commit = resolve_ref(args.ref)
                source = extract_ref(commit, Path(source_temp))
                label = args.ref
                uncommitted = False
            else:
                commit = resolve_ref("HEAD")
                source = REPO / "src"
                label = "working-tree"
                uncommitted = working_tree_uncommitted(REPO)
            result = measure_all(source, commit, label, uncommitted_changes=uncommitted, profile_name=args.profile)
    except BenchError as exc:
        print("lliki: %s" % exc, file=sys.stderr)
        return 2

    print(format_report(result))
    source_note = format_source(result)
    if source_note:
        print()
        print(source_note)
    if args.calls:
        print()
        print(format_calls(result))
    if args.json_path:
        Path(args.json_path).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
