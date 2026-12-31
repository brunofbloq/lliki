"""TASK-135: what an agent needs to take over work (fixture + measurement, no agent runs).

Not a unit test (the pattern is ``bench_*``). Builds five fixed repositories in a
temporary folder and, for each, runs the calls that today's agent instructions
(``CLAUDE.md`` in the repository) ask for in that situation. It reports the
number of calls, their bytes and a **characters / 4 estimated token** count, and
whether nine fixed facts are present in the output. No agent ran and tokens are
an estimate, not a tokenizer.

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

The calls for each repository live in ``CALLS_BY_SCENARIO`` as data, each with
the sentence of the agent contract that asks for it, so they can be updated when
the instructions change. A call is either a file read (``"kind": "read"``) or a
command (``"kind": "command"``); ``lliki`` commands run through the source tree
under test and ``git`` commands are read-only. Every call records its own
``chars`` (and ``bytes``) in ``--json``, so a later comparison shows which call
holds the difference.

Every fact has a fixed text that only its own source can print, and a test
removes each source in turn: that fact becomes missing and the others stay.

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
    PYTHONPATH=src python3 tests/bench_handover.py --json OUT.json

``--ref`` extracts another commit of lliki with ``git archive`` and measures it
with the same fixtures and calls, so TASK-142 can repeat the baseline.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import runpy
import subprocess
import sys
import tarfile
import tempfile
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

# Sizes read once from this repository at 8c7993e (89 task files, nearest-rank
# 75th percentile 5353 bytes; wiki/decisions.md 75 entries, 143062 bytes;
# wiki/docs 23 Markdown files totalling 197648 bytes, median 5427).
LARGE_TASK_BYTES = 5353
LARGE_DECISIONS_ENTRIES = 75
LARGE_DECISIONS_BYTES = 143062
LARGE_OTHER_TASKS = 20
LARGE_DOCS_FILES = 23
LARGE_DOCS_BYTES = 197648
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
# at 1.4.0 (8c7993e). Change these lists when the contract changes.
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
        {"kind": "read", "label": "read the scratchpad", "path": "wiki/tasks/scratchpad.md",
         "instruction": "2. Read `wiki/tasks/scratchpad.md` first.", "source": CONTRACT},
        {"kind": "read", "label": "read the wiki index", "path": "wiki/wiki-index.md",
         "instruction": "2. Start from `wiki/wiki-index.md`.", "source": CONTRACT},
        {"kind": "read", "label": "read the tasks index", "path": "wiki/tasks/tasks-index.md",
         "instruction": "3. Use a named folder index (docs-index, tasks-index, or exploratory-index) to find relevant context.", "source": CONTRACT},
        {"kind": "read", "label": "read the task", "path": TASK_PATH,
         "instruction": "4. Read only required pages and repository files.", "source": CONTRACT},
        {"kind": "command", "label": "git log", "argv": ["git", "log", "--oneline", "-5"],
         "instruction": "4. Verify the recorded repository snapshot before trusting handover state.", "source": CONTRACT},
        {"kind": "command", "label": "git status", "argv": ["git", "status", "--short"],
         "instruction": "4. Verify the recorded repository snapshot before trusting handover state.", "source": CONTRACT},
        {"kind": "read", "label": "read the focus doc", "path": FOCUS_DOC,
         "instruction": "4. Read only required pages and repository files.", "source": CONTRACT},
        {"kind": "command", "label": "check status", "argv": ["lliki", "task", "verify", "status", "TASK-001"],
         "instruction": "before repeating one, `lliki task verify status <id>` shows whether it still holds", "source": CONTRACT},
    ],
    "clone-other-machine": [
        {"kind": "read", "label": "read the contract", "path": "CLAUDE.md",
         "instruction": "For new work, a missing or inactive scratchpad, or a workstream switch: 1. Read this stable contract.", "source": CONTRACT},
        {"kind": "read", "label": "read the scratchpad", "path": "wiki/tasks/scratchpad.md",
         "instruction": "2. Read `wiki/tasks/scratchpad.md` first.", "source": CONTRACT},
        {"kind": "read", "label": "read the wiki index", "path": "wiki/wiki-index.md",
         "instruction": "2. Start from `wiki/wiki-index.md`.", "source": CONTRACT},
        {"kind": "read", "label": "read the tasks index", "path": "wiki/tasks/tasks-index.md",
         "instruction": "3. Use a named folder index (docs-index, tasks-index, or exploratory-index) to find relevant context.", "source": CONTRACT},
        {"kind": "read", "label": "read the task", "path": TASK_PATH,
         "instruction": "4. Read only required pages and repository files.", "source": CONTRACT},
        {"kind": "command", "label": "git log", "argv": ["git", "log", "--oneline", "-5"],
         "instruction": "4. Verify the recorded repository snapshot before trusting handover state.", "source": CONTRACT},
        {"kind": "command", "label": "git status", "argv": ["git", "status", "--short"],
         "instruction": "4. Verify the recorded repository snapshot before trusting handover state.", "source": CONTRACT},
        {"kind": "read", "label": "read the focus doc", "path": FOCUS_DOC,
         "instruction": "4. Read only required pages and repository files.", "source": CONTRACT},
        {"kind": "command", "label": "check status", "argv": ["lliki", "task", "verify", "status", "TASK-001"],
         "instruction": "before repeating one, `lliki task verify status <id>` shows whether it still holds", "source": CONTRACT},
    ],
    "review-finished-task": [
        {"kind": "read", "label": "read the contract", "path": "CLAUDE.md",
         "instruction": "1. Read this stable contract.", "source": CONTRACT},
        {"kind": "read", "label": "read the task", "path": TASK_PATH,
         "instruction": "4. Read only required pages and repository files.", "source": CONTRACT},
        {"kind": "command", "label": "git log", "argv": ["git", "log", "--oneline", "-5"],
         "instruction": "4. Verify the recorded repository snapshot before trusting handover state.", "source": CONTRACT},
        {"kind": "command", "label": "git status", "argv": ["git", "status", "--short"],
         "instruction": "4. Verify the recorded repository snapshot before trusting handover state.", "source": CONTRACT},
        {"kind": "command", "label": "task summary", "argv": ["lliki", "task", "summary", "TASK-001"],
         "instruction": "summarise a change for its reviewer: `lliki task summary <id>`", "source": CONTRACT},
        {"kind": "command", "label": "check status", "argv": ["lliki", "task", "verify", "status", "TASK-001"],
         "instruction": "before repeating one, `lliki task verify status <id>` shows whether it still holds", "source": CONTRACT},
    ],
}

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

    Only non-hidden Markdown files are touched; ``.git`` and local state are not.
    """
    for path in sorted(root.rglob("*.md")):
        relative = path.relative_to(root)
        if any(part.startswith(".") for part in relative.parts):
            continue
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        updated = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", FIXED_DATE, text)
        if updated != text:
            path.write_bytes(updated.encode("utf-8"))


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


def _write_large_task(task_path: Path) -> None:
    raw = task_path.read_bytes().decode("utf-8")
    match = re.match(r"\A---\n.*?\n---\n", raw, re.DOTALL)
    if not match:
        raise RuntimeError("task file has no front matter: %s" % task_path)
    front = raw[:match.end()]
    target = LARGE_TASK_BYTES - len(front.encode("utf-8")) - 1
    body = _pad_to_bytes(LARGE_TASK_BODY, target, "detail")
    data = (front + "\n" + body).encode("utf-8")
    if len(data) != LARGE_TASK_BYTES:
        raise RuntimeError("large task is %d bytes, expected %d" % (len(data), LARGE_TASK_BYTES))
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


def _write_large_project(root: Path, task_path: Path) -> None:
    _write_large_task(task_path)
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


def _task_body(omit_fact: Optional[str] = None) -> str:
    text = TASK_BODY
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
    if large:
        _write_large_project(root, task_path)
        _cli(env, root, "index", "tasks")
    else:
        _write_task_body(task_path, _task_body(omit_fact))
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
        _write_large_task(task_path)
    _freeze_tracked_dates(root)
    if large:
        _assert_large_sizes(root)
    _commit(env, root, "start TASK-001")

    _write(root, "src/widget.py", "VALUE = 'widget v2'\n")
    message = "COMMIT-135-ECHO change the widget" if omit_fact != "commits" else "change the widget"
    _commit(env, root, message)

    passed = _cli(env, root, "task", "verify", "run", "TASK-001",
                  "--watch", WATCHED_FILE, "--", "python", "-c", "print('check passed')")
    if passed.returncode != 0:
        raise RuntimeError("passing check did not pass")
    if omit_fact != "failed_checks":
        failed = _cli(env, root, "task", "verify", "run", "TASK-001",
                      "--watch", "src/widget.py", "--", "python", "-c", _FAILED_COMMAND, check=False)
        if failed.returncode != 1:
            raise RuntimeError("failing check did not fail: returncode %s" % failed.returncode)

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
        _build_work(repo, env, large=True)
        _write(repo, "wiki/tasks/scratchpad.md", SCRATCHPAD_BODY)
        _write(repo, UNCOMMITTED_FILE, "uncommitted work\n")
        return repo, env

    if name == "linked-worktree":
        _build_work(repo, env, omit_fact=omit_fact)
        _write(repo, "wiki/tasks/scratchpad.md", _scratchpad_text(omit_fact))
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


def evaluate_facts(outputs: Sequence[str]) -> Dict[str, str]:
    """Presence of each fixed fact value across the collected outputs."""
    combined = "\n".join(outputs)
    return {name: ("present" if marker in combined else "missing") for name, marker in FACTS}


def collect_readings(cwd: Path, env: Dict[str, str], base: Path,
                     calls: Sequence[Dict[str, str]]) -> List[Tuple[Dict[str, Any], str]]:
    """Run each call and return its record with normalized output."""
    readings: List[Tuple[Dict[str, Any], str]] = []
    for call in calls:
        record: Dict[str, Any] = {
            "label": call["label"],
            "kind": call["kind"],
            "instruction": call["instruction"],
            "source": call["source"],
        }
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
            # An agent sees both streams; count both.
            text = (result.stdout + result.stderr).decode("utf-8", "replace")
        normalized = normalize_output(text, base)
        record["bytes"] = len(normalized.encode("utf-8"))
        record["chars"] = len(normalized)
        record["missing_output"] = normalized == ""
        readings.append((record, normalized))
    return readings


def measure_repo(name: str, cwd: Path, env: Dict[str, str], base: Path) -> Dict[str, Any]:
    readings = collect_readings(cwd, env, base, CALLS_BY_SCENARIO[name])
    calls = [record for record, _ in readings]
    outputs = [text for _, text in readings]
    total_bytes = sum(record["bytes"] for record in calls)
    total_chars = sum(record["chars"] for record in calls)
    return {
        "repository": name,
        "call_count": len(calls),
        "calls": calls,
        "bytes": total_bytes,
        "chars": total_chars,
        "estimated_tokens": round(total_chars / 4.0, 1),
        "facts": evaluate_facts(outputs),
    }


def measure_all(source: Path, lliki_ref: str, temp_root: Optional[Path] = None) -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="lliki-handover-", dir=str(temp_root) if temp_root else None) as temp:
        root = Path(temp)
        repos = []
        for name in SCENARIOS:
            base = root / name
            cwd, env = build_scenario(name, base, source)
            repos.append(measure_repo(name, cwd, env, base))
    return {
        "schema_version": 1,
        "lliki_ref": lliki_ref,
        "machine_data": {"python": sys.version.split()[0], "platform": sys.platform},
        "note": "Estimated tokens = characters / 4, an estimate and not a tokenizer. No agent ran.",
        "repos": repos,
    }


def extract_ref(ref: str, dest: Path) -> Path:
    """Extract another commit of lliki with ``git archive`` and return its ``src``."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(
        ["git", "-C", str(REPO), "archive", "--format=tar", ref],
        capture_output=True, check=True,
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(path=str(dest))
    return dest / "src"


def format_report(result: Dict[str, Any]) -> str:
    headers = ["repository", "calls", "bytes", "tokens(~)"] + [FACT_LABELS[name] for name, _ in FACTS]
    rows = [headers]
    for repo in result["repos"]:
        row = [repo["repository"], str(repo["call_count"]), str(repo["bytes"]), str(repo["estimated_tokens"])]
        row += [repo["facts"][name] for name, _ in FACTS]
        rows.append(row)
    widths = [max(len(row[index]) for row in rows) for index in range(len(headers))]
    lines = ["  ".join(value.ljust(widths[index]) for index, value in enumerate(row)).rstrip() for row in rows]
    lines.append("")
    lines.append("tokens(~) = characters / 4, an estimate and not a tokenizer. No agent ran.")
    return "\n".join(lines)


def format_calls(result: Dict[str, Any]) -> str:
    lines = ["repository  call  chars"]
    for repo in result["repos"]:
        for call in repo["calls"]:
            lines.append("%s  %s  %d" % (repo["repository"], call["label"], call["chars"]))
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--ref", default="",
                        help="lliki commit to measure (extracted with git archive; default: working tree)")
    parser.add_argument("--json", dest="json_path", help="write the full result as JSON")
    parser.add_argument("--calls", action="store_true", help="also print the characters of every call")
    args = parser.parse_args(argv)

    with tempfile.TemporaryDirectory(prefix="lliki-handover-source-") as source_temp:
        if args.ref:
            source = extract_ref(args.ref, Path(source_temp))
            label = args.ref
        else:
            source = REPO / "src"
            label = "working-tree"
        result = measure_all(source, label)

    print(format_report(result))
    if args.calls:
        print()
        print(format_calls(result))
    if args.json_path:
        Path(args.json_path).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
