from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from .core import capture
from .core.context import scratchpad_route
from .core.doctor import run_doctor
from .core.fsutil import read_regular_text
from .core.indexing import refresh_indexes
from .core.paths import WIKI_INDEX_RELATIVE_PATH, scratchpad_path


def _read_input() -> Dict[str, Any]:
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _session_context(root: Path) -> Optional[str]:
    mode, active_task = scratchpad_route(root)
    path = scratchpad_path(root)
    if mode != "resume" or not active_task or not path.exists():
        return None
    try:
        scratchpad = read_regular_text(path)
    except (UnicodeDecodeError, OSError):
        return None
    return (
        "Lliki scratchpad handover (local, non-authoritative):\n"
        f"- Active task: {active_task}\n\n"
        + scratchpad.strip()
    )


def _capture_command(root: Path, data: Dict[str, Any], failed: bool) -> None:
    """Store a shell command that failed, or note that an earlier failure now passes.
    Skipped when the exit code is unknown or the command still runs in the background."""
    tool = data.get("tool_input")
    command = tool.get("command") if isinstance(tool, dict) else None
    if data.get("tool_name") != "Bash" or not isinstance(command, str) or not command.strip():
        return
    cwd = data.get("cwd")
    folder = Path(cwd) if isinstance(cwd, str) and cwd else None
    if failed:
        match = re.match(r"Exit code (\d+)(?:\r?\n|\Z)", str(data.get("error") or ""))
        if data.get("is_interrupt") or match is None or not capture.worth_keeping(command, int(match.group(1))):
            return
        capture.record(root, command, int(match.group(1)), data["error"][match.end():], cwd=folder)
        return
    response = data.get("tool_response")
    response = response if isinstance(response, dict) else {}
    if not (tool.get("run_in_background") or response.get("backgroundTaskId") or response.get("interrupted")):
        output = "\n".join(str(response.get(name) or "") for name in ("stdout", "stderr"))
        capture.record(root, command, 0, output, cwd=folder)


def run_hook(event: str, root: Optional[Path] = None) -> int:
    root = (root or Path.cwd()).resolve()
    data = _read_input()  # Consume Claude hook input even when no fields are needed.
    try:
        if event == "claude-session-start":
            context = _session_context(root)
            if context:
                print(json.dumps({
                    "hookSpecificOutput": {
                        "hookEventName": "SessionStart",
                        "additionalContext": context[:2000],
                    },
                    "suppressOutput": True,
                }))
        elif event in {"claude-task-completed", "claude-stop"}:
            refresh_indexes(root, ["tasks"], dry_run=False)
            run_doctor(root)
        elif event in {"claude-command-failed", "claude-command-passed"}:
            if (root / WIKI_INDEX_RELATIVE_PATH).is_file():
                _capture_command(root, data, event == "claude-command-failed")
        else:
            raise ValueError(f"Unknown hook event: {event}")
    except Exception as exc:  # Hooks must not break the coding session.
        print(f"lliki hook warning: {exc}", file=sys.stderr)
    return 0
