"""The short status of plain ``lliki`` and ``lliki status`` (DEC-078): checks that need attention
and the next command.

The task named in the scratchpad can be out of date at that moment, so no line names it or its
title (DEC-069 did; DEC-078 removes those lines). Read-only and offline: it reads the scratchpad,
one task file and the recorded checks, and never runs a stored command. It must work in any
folder, so an unreadable part becomes a line of text and not an error.
Of a private task only the number and state of its checks are shown.
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Tuple

from . import verify
from .gitinfo import git_info
from .masking import cut
from .paths import LEGACY_WIKI_INDEX_RELATIVE_PATH, WIKI_INDEX_RELATIVE_PATH
from .tasks import (
    FINISHED_STATUSES,
    NoActiveTask,
    TaskRecord,
    canonical_status,
    require_active_task,
)

MAX_CHECKS = 5
MAX_COMMAND = 100
RERUN_REMARK = ("It asks before it runs the stored commands. Without a terminal or in agent mode, "
                "read them with `lliki task verify status`, then add --yes.")
NEXT_CONTEXT = "lliki context"
# Said by `lliki status` when a recorded check needs attention or carries the skipped mark: its
# exit code is about the wiki, not the recorded checks (DEC-080).
WIKI_ONLY_NOTE = "The exit code covers only the wiki, not the recorded checks."
# The four commands plain `lliki` lists, always all four and in this order. `lliki search` needs a
# text (it without one exits 2), so its line shows the placeholder TEXT.
DAILY_COMMANDS = (
    ("lliki context", "pick up the work"),
    ("lliki search TEXT", "find something in the wiki"),
    ("lliki task", "list, start and finish tasks"),
    ("lliki notes", "capture and list notes"),
)


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_COMMAND else cut(text, MAX_COMMAND - 3) + "..."


def _next_for_checks(root: Path, record: TaskRecord, lines: List[str]) -> Tuple[str, str, bool]:
    """Add the lines about the checks; return the next command, a remark about it and whether a
    check needs attention, carries the skipped mark or cannot be read (never hidden)."""
    try:
        checks = verify.status(root, record)["checks"]
    except (OSError, ValueError):
        lines.append("Checks: unknown; `lliki task verify status` says why")
        return NEXT_CONTEXT, "", True
    if not checks:
        lines.append("Checks: none recorded on this machine")
        watch = "" if git_info(root) is not None else "--watch PATH "  # without Git nothing lists the files
        return f"lliki task verify run {watch}-- COMMAND", "", False
    attention = [check for check in checks if check["state"] != "valid"]
    hinted = sum(1 for check in checks if verify.says_skipped(check))
    mark = f" ({verify.skip_count_text(hinted)})" if hinted else ""
    if not attention:
        lines.append(f"Checks: {len(checks)} recorded, all valid{mark}")
        return NEXT_CONTEXT, "", bool(hinted)
    lines.append(f"Checks: {len(checks)} recorded, {len(attention)} failed or outdated{mark}")
    private = record.private
    for check in attention[:MAX_CHECKS]:
        check = verify.shareable(check)  # before it is cut: half a secret is not recognized
        command = "" if private else f"  {_short(check['command_text'])}{verify.in_folder(check['cwd'])}"
        lines.append(f"  {check['number']}  {check['state']:<8}{command}".rstrip())
    if len(attention) > MAX_CHECKS:
        lines.append(f"  and {len(attention) - MAX_CHECKS} more (`lliki task verify status`)")
    return "lliki task verify rerun", RERUN_REMARK, True


def _no_task_problems(exc: NoActiveTask) -> List[str]:
    """A line for a scratchpad that cannot be read or names the wrong things; nothing was read there.

    A missing task is no problem, so only a real one is reported. The line never says there is
    no active task, which can be false."""
    if exc.reason.endswith(" names no task") or exc.reason.endswith(" does not exist"):
        return []
    return [f"Warning: {exc.reason}"]


def has_wiki_folder(root: Path) -> bool:
    """True when ``root`` has a ``wiki/`` folder, with or without its index file (TASK-150)."""
    return (root / "wiki").is_dir()


def has_wiki(root: Path) -> bool:
    """True when ``root`` holds a wiki: a wiki index, current or legacy."""
    return any((root / name).is_file() for name in (WIKI_INDEX_RELATIVE_PATH, LEGACY_WIKI_INDEX_RELATIVE_PATH))


def status_lines(root: Path) -> Tuple[List[str], bool]:
    """The short status lines for ``root``, and whether ``lliki status`` must say that its exit
    code covers only the wiki: a recorded check failed, is outdated or passed with a skipped mark,
    or the checks cannot be read. What follows ``Next: `` runs as printed; words in capitals are
    placeholders. When the `wiki/` folder is there but its index file is missing, the first line
    says that `wiki/wiki-index.md` is missing (the folder is there) and the next step is
    `lliki update`, which restores the managed file without a prompt (the doctor hint says the
    same); a folder without a `wiki/` folder gets `lliki init` (TASK-150, TASK-149)."""
    if not has_wiki(root):
        if has_wiki_folder(root):
            return [f"{WIKI_INDEX_RELATIVE_PATH} is missing.", "Next: lliki update"], False
        return ["No lliki wiki in this folder.", "Next: lliki init"], False
    try:
        record = require_active_task(root)
    except NoActiveTask as exc:
        return _no_task_problems(exc) + ["Next: lliki tasks"], False
    status = canonical_status(record.status)
    lines: List[str] = []
    following, remark, noted = "lliki tasks", "", False
    if status not in FINISHED_STATUSES:
        checks_next, checks_remark, noted = _next_for_checks(root, record, lines)
        if status == "active":
            following, remark = checks_next, checks_remark
        else:  # planned, standby or blocked: pick up the work without naming the task
            following = NEXT_CONTEXT
    return lines + [f"Next: {following}"] + ([f"  {remark}"] if remark else []), noted


def short_status(root: Path) -> List[str]:
    """The lines for the checks and ``Next:`` at ``root``, without logo, version or commands: the
    one function that makes the short status for plain ``lliki`` and ``lliki status``."""
    return status_lines(root)[0]


def daily_commands() -> List[str]:
    """The four commands plain ``lliki`` lists, one per line, the same in every case."""
    width = max(len(name) for name, _ in DAILY_COMMANDS) + 2
    return [f"{name:<{width}}{text}" for name, text in DAILY_COMMANDS]
