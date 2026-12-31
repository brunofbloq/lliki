"""What plain ``lliki`` prints (DEC-069): the active task, checks that need attention, the next command.

Read-only and offline: it reads the scratchpad, one task file and the recorded
checks, and never runs a stored command. It must work in any folder, so an
unreadable part becomes a line of text and not an error.
"""
from __future__ import annotations

from pathlib import Path
from typing import List

from . import verify
from .paths import LEGACY_WIKI_INDEX_RELATIVE_PATH, WIKI_INDEX_RELATIVE_PATH
from .tasks import NoActiveTask, active_task_ids, canonical_status, require_active_task

MAX_CHECKS = 5
MAX_COMMAND = 100


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_COMMAND else text[: MAX_COMMAND - 3] + "..."


def _next_for_checks(root: Path, record, lines: List[str]) -> str:
    try:
        checks = verify.status(root, record)["checks"]
    except (OSError, ValueError) as exc:
        lines.append(f"Checks: unknown ({exc})")
        return "lliki task verify status"
    if not checks:
        lines.append("Checks: none recorded on this machine")
        return "lliki task verify run -- COMMAND"
    attention = [check for check in checks if check["state"] != "valid"]
    if not attention:
        lines.append(f"Checks: {len(checks)} recorded, all valid")
        return "lliki task complete   (when the acceptance criteria are met)"
    lines.append(f"Checks: {len(checks)} recorded, {len(attention)} failed or outdated")
    lines.extend(f"  {check['number']}  {check['state']:<8}  {_short(check['command_text'])}"
                 for check in attention[:MAX_CHECKS])
    if len(attention) > MAX_CHECKS:
        lines.append(f"  and {len(attention) - MAX_CHECKS} more (`lliki task verify status`)")
    return "lliki task verify rerun"


def overview(root: Path) -> List[str]:
    """The lines to print for the repository at ``root``."""
    lines: List[str] = []
    if not any((root / name).is_file() for name in (WIKI_INDEX_RELATIVE_PATH, LEGACY_WIKI_INDEX_RELATIVE_PATH)):
        return ["No lliki wiki in this folder.", "Next: lliki init"]
    try:
        record = require_active_task(root)
    except NoActiveTask as exc:
        lines.append(f"No active task: {exc.reason}")
        marked = active_task_ids(root)
        if marked:
            lines.append(f"Marked active: {marked}")
        return lines + ["Next: lliki tasks"]
    status = canonical_status(record.status)
    lines.append(f"Active task: {record.task_id}  {record.title}" + ("" if status == "active" else f"  [{status}]"))
    if status in {"completed", "cancelled"}:
        following = "lliki tasks"
    else:
        following = _next_for_checks(root, record, lines)
        if status == "planned":
            following = f"lliki task start {record.task_id}"
        elif status in {"standby", "blocked"}:
            following = f"lliki task resume {record.task_id}"
    return lines + [f"Next: {following}"]
