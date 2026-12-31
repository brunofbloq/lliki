"""What plain ``lliki`` prints (DEC-069): the active task, checks that need attention, the next command.

Read-only and offline: it reads the scratchpad, one task file and the recorded
checks, and never runs a stored command. It must work in any folder, so an
unreadable part becomes a line of text and not an error.
Nobody asked it for a private task, so of one it shows the id and the state only.
"""
from __future__ import annotations

import shlex
from pathlib import Path
from typing import List, Tuple

from . import verify
from .gitinfo import git_info
from .paths import LEGACY_WIKI_INDEX_RELATIVE_PATH, WIKI_INDEX_RELATIVE_PATH
from .tasks import (
    FINISHED_STATUSES,
    NoActiveTask,
    TaskRecord,
    active_task_ids,
    canonical_status,
    require_active_task,
    shown_id,
    shows_as_private,
    task_label,
)

MAX_CHECKS = 5
MAX_COMMAND = 100
RERUN_REMARK = ("It asks before it runs the stored commands. Without a terminal or in agent mode, "
                "read them with `lliki task verify status`, then add --yes.")


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_COMMAND else text[: MAX_COMMAND - 3] + "..."


def _with_id(command: str, record: TaskRecord) -> str:
    """``lliki task COMMAND ID``, or the task list when the id may not be shown in full."""
    task_id = shown_id(record)
    return f"lliki task {command} {shlex.quote(task_id)}" if task_id == record.task_id else "lliki tasks"


def _next_for_checks(root: Path, record: TaskRecord, lines: List[str]) -> Tuple[str, str]:
    """Add the lines about the checks; return the next command and a remark about it."""
    try:
        checks = verify.status(root, record)["checks"]
    except (OSError, ValueError):
        lines.append("Checks: unknown; `lliki task verify status` says why")
        return _with_id("show", record), ""
    if not checks:
        lines.append("Checks: none recorded on this machine")
        watch = "" if git_info(root) is not None else "--watch PATH "  # without Git nothing lists the files
        return f"lliki task verify run {watch}-- COMMAND", ""
    attention = [check for check in checks if check["state"] != "valid"]
    if not attention:
        lines.append(f"Checks: {len(checks)} recorded, all valid")
        return "lliki task complete", "Only when the acceptance criteria are met."
    lines.append(f"Checks: {len(checks)} recorded, {len(attention)} failed or outdated")
    private = shows_as_private(record)
    for check in attention[:MAX_CHECKS]:
        command = "" if private else f"  {_short(check['command_text'])}"
        lines.append(f"  {check['number']}  {check['state']:<8}{command}".rstrip())
    if len(attention) > MAX_CHECKS:
        lines.append(f"  and {len(attention) - MAX_CHECKS} more (`lliki task verify status`)")
    return "lliki task verify rerun", RERUN_REMARK


def overview(root: Path) -> List[str]:
    """The lines to print for the repository at ``root``. What follows ``Next: `` runs as printed;
    words in capitals are placeholders."""
    if not any((root / name).is_file() for name in (WIKI_INDEX_RELATIVE_PATH, LEGACY_WIKI_INDEX_RELATIVE_PATH)):
        return ["No lliki wiki in this folder.", "Next: lliki init"]
    try:
        record = require_active_task(root)
    except NoActiveTask as exc:
        marked = active_task_ids(root)
        return [f"No active task: {exc.reason}", *([f"Marked active: {marked}"] if marked else []), "Next: lliki tasks"]
    status = canonical_status(record.status)
    lines = [f"Active task: {task_label(record)}" + ("" if status == "active" else f"  [{status}]")]
    following, remark = "lliki tasks", ""
    if status not in FINISHED_STATUSES:
        for_checks = _next_for_checks(root, record, lines)
        if status == "active":
            following, remark = for_checks
        elif status == "planned":
            following = _with_id("start", record)
        elif status in {"standby", "blocked"}:
            following = _with_id("resume", record)
    return lines + [f"Next: {following}"] + ([f"  {remark}"] if remark else [])
