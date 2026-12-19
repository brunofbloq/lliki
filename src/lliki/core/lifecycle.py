"""Human-supervised task lifecycle (LLIKI-073 / F12).

``lliki task start|standby|block|resume|complete|reopen|cancel`` change a task's
``status`` in its own front matter and keep the local scratchpad route in step,
so an interrupted task can be suspended, recovered or completed without
hand-editing Markdown. Every command is explicit and one-shot: nothing monitors
agents, and nothing here decides that work is correct. In particular
**completing a task never implies its acceptance criteria or validation
passed**; the command only records the human decision and warns when the task
has no recorded validation.

Scratchpad policy (roadmap 1.4, DEC-030):

* the scratchpad names at most one active task;
* ``standby``/``block``/``complete``/``cancel`` of the scratchpad's task first
  save the scratchpad text as a local, task-scoped handover snapshot
  (``localstate``, DEC-031), then clear the active designation;
* ``start``/``resume``/``reopen`` (to active) restore that snapshot when one
  exists; activating a task while another one owns the scratchpad is refused
  unless ``--standby-current`` is given, and unsaved scratchpad content is
  never overwritten without being preserved as a snapshot first.

Order of effects: snapshot, task file, scratchpad, tasks index. A repeat of an
interrupted command completes the remaining effects (all steps are idempotent).
"""
from __future__ import annotations

import hashlib
import re
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import frontmatter, localstate
from .backups import safe_update
from .context import scratchpad_route
from .fsutil import atomic_write, file_lock, read_text_exact
from .indexing import refresh_folder
from .paths import SCRATCHPAD_RELATIVE_PATH, scratchpad_path
from .tasks import CANONICAL_STATUSES, TaskRecord, canonical_status, find_task, load_tasks

SCHEMA_VERSION = 1
MAX_REASON = 500

# command -> {current canonical status: resulting status}
TRANSITIONS: Dict[str, Dict[str, str]] = {
    "start": {"planned": "active"},
    "resume": {"standby": "active", "blocked": "active"},
    "standby": {"active": "standby", "blocked": "standby"},
    "block": {"planned": "blocked", "active": "blocked", "standby": "blocked"},
    "complete": {"active": "completed", "standby": "completed", "blocked": "completed"},
    "cancel": {"planned": "cancelled", "active": "cancelled", "standby": "cancelled", "blocked": "cancelled"},
    "reopen": {"completed": "active", "cancelled": "planned"},
}
# Target status when the task is already there (an idempotent repeat).
TARGET = {"start": "active", "resume": "active", "standby": "standby", "block": "blocked",
          "complete": "completed", "cancel": "cancelled"}
# ``reopen`` of a task that is already open is an idempotent no-op.
REOPEN_NOOP = {"active", "planned"}
HINTS = {
    ("start", "standby"): "use `lliki task resume` to restore the saved handover",
    ("start", "blocked"): "use `lliki task resume` once the blocker is gone",
    ("start", "completed"): "use `lliki task reopen`",
    ("start", "cancelled"): "use `lliki task reopen`",
    ("resume", "planned"): "use `lliki task start`",
    ("resume", "completed"): "use `lliki task reopen`",
    ("resume", "cancelled"): "use `lliki task reopen`",
    ("standby", "planned"): "a task that was never started has nothing to suspend",
    ("complete", "planned"): "start the task first",
    ("cancel", "completed"): "a completed task cannot be cancelled; reopen it first",
}

_SECTION = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
_TASK_FILE_LINE = re.compile(r"^- \*\*File:\*\*\s*`([^`]+)`\s*$", re.MULTILINE)
MARKER = "<!-- lliki:handover task={id} -->"
_MARKER_RE = re.compile(r"<!-- lliki:handover task=")
_NONE = {"", "none", "none.", "- none", "- none."}

INACTIVE_SCRATCHPAD = (
    "# Active Task Scratchpad\n\n"
    "> Local, ignored checkpoint for one active task. Keep only state, next action, blocker.\n\n"
    "## Task\n\nNo active task.\n\n## Current State\n\nNone.\n\n## Next Action\n\nNone.\n\n## Blocker\n\n- None.\n"
)


class LifecycleError(ValueError):
    """Usage or environment problem (exit code 2)."""


class Refused(Exception):
    """A valid request that the lifecycle rules do not allow (exit code 1)."""

    def __init__(self, message: str, result: Dict[str, Any]):
        super().__init__(message)
        self.result = result


# ------------------------------------------------------------ scratchpad text

def _section_body(text: str, heading: str) -> str:
    matches = list(_SECTION.finditer(text))
    for index, match in enumerate(matches):
        if match.group(1).strip().lower() == heading.lower():
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            return text[match.end():end].strip()
    return ""


def _is_inert(text: str) -> bool:
    """True when the scratchpad holds no unsaved working state: the inactive
    template, or the recovery pointer written by ``standby``/``block``."""
    if _TASK_FILE_LINE.search(_section_body(text, "Task")):
        return False
    if _MARKER_RE.search(text):
        return True
    for heading in ("Current State", "Next Action", "Blocker"):
        body = _section_body(text, heading).strip().lower()
        if body not in _NONE:
            return False
    return True


def _read_scratchpad(root: Path) -> Optional[str]:
    path = scratchpad_path(root)
    if not path.is_file():
        return None
    try:
        return read_text_exact(path).replace("\r\n", "\n")
    except ValueError:
        raise LifecycleError(f"{SCRATCHPAD_RELATIVE_PATH} is not valid UTF-8; fix or remove it first") from None


def _fresh_active(record: TaskRecord, rel: str, state: str) -> str:
    return (
        "# Active Task Scratchpad\n\n"
        "> Local, ignored checkpoint for one active task. Keep only state, next action, blocker.\n\n"
        f"## Task\n\n- **File:** `{rel}`\n- **ID:** {record.task_id}\n- **Title:** {record.title}\n\n"
        f"## Current State\n\n{state}\n\n"
        "## Next Action\n\nRead the task, verify the repository state and continue from the acceptance criteria.\n\n"
        "## Blocker\n\n- None.\n"
    )


def _pointer(record: TaskRecord, status: str, reason: Optional[str]) -> str:
    verb = {"standby": "Standby", "blocked": "Blocked"}.get(status, status.title())
    why = f" Reason: {reason}." if reason else ""
    restore = ("Recovery context is saved locally; run `lliki task resume {id}` to restore it."
               .format(id=record.task_id))
    blocker = f"- {record.task_id} blocked: {reason or 'no reason given'}" if status == "blocked" else "- None."
    return (
        "# Active Task Scratchpad\n\n"
        "> Local, ignored checkpoint for one active task. Keep only state, next action, blocker.\n\n"
        "## Task\n\nNo active task.\n\n"
        f"## Current State\n\n{MARKER.format(id=record.task_id)}\n{verb}: {record.task_id} - {record.title}.{why} {restore}\n\n"
        "## Next Action\n\nNone.\n\n"
        f"## Blocker\n\n{blocker}\n"
    )


def _with_task_section(text: str, record: TaskRecord, rel: str) -> str:
    """Make sure restored text designates ``record`` as the active task."""
    body = f"## Task\n\n- **File:** `{rel}`\n- **ID:** {record.task_id}\n- **Title:** {record.title}\n\n"
    matches = list(_SECTION.finditer(text))
    for index, match in enumerate(matches):
        if match.group(1).strip().lower() == "task":
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            current = _TASK_FILE_LINE.search(text[match.end():end])
            if current and current.group(1).replace("\\", "/") == rel:
                return text
            rest = text[end:].lstrip("\n")
            joined = text[:match.start()] + body + rest
            return joined if rest else joined.rstrip("\n") + "\n"
    heading = re.search(r"^# .*\n", text)
    insert_at = heading.end() if heading else 0
    return text[:insert_at] + "\n" + body + text[insert_at:].lstrip("\n")


# ----------------------------------------------------------------- front matter

def _literal_like(text: str, key: str, value: str) -> str:
    """Format ``value`` like the existing ``key`` line (quoted or bare)."""
    for line in (frontmatter.locate(text).lines if frontmatter.locate(text) else []):
        match = re.match(rf"^{re.escape(key)}[ \t]*:[ \t]*(.*)$", line.rstrip("\r"))
        if match:
            return frontmatter.quote(value) if match.group(1).strip().startswith(('"', "'")) else value
    return frontmatter.quote(value)


def _clean_reason(reason: Optional[str]) -> Optional[str]:
    if reason is None:
        return None
    text = " ".join(reason.split())
    if not text:
        raise LifecycleError("--reason must not be empty")
    if len(text) > MAX_REASON:
        raise LifecycleError(f"--reason is longer than {MAX_REASON} characters")
    return text


def _changes(text: str, command: str, target: str, reason: Optional[str], today: str) -> Dict[str, Optional[str]]:
    changes: Dict[str, Optional[str]] = {
        "status": target,
        "updated": _literal_like(text, "updated", today),
    }
    keep_reason = target in {"standby", "blocked"} or (target == "cancelled" and reason)
    changes["status_reason"] = frontmatter.quote(reason) if (keep_reason and reason) else None
    changes["completed"] = _literal_like(text, "completed", today) if target == "completed" else None
    return changes


def _has_validation(text: str) -> bool:
    block = frontmatter.locate(text)
    body = text[block.end:] if block else text
    match = re.search(r"^#{1,6}\s+Validation\s*$", body, re.MULTILINE)
    if not match:
        return False
    rest = body[match.end():]
    nxt = re.search(r"^#{1,6}\s+\S", rest, re.MULTILINE)
    section = rest[: nxt.start()] if nxt else rest
    return bool(re.sub(r"<!--.*?-->", "", section, flags=re.DOTALL).strip())


# ------------------------------------------------------------------ transitions

def _result(record: TaskRecord, rel: str, command: str, before: str, after: str, **extra: Any) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "ok": True,
        "command": command,
        "task": {"id": record.task_id, "title": record.title, "path": rel},
        "from": before,
        "to": after,
        "changed": False,
        "idempotent": False,
        "reason": None,
        "scratchpad": {"action": "unchanged", "active_task": None},
        "handover": {"saved": False, "restored": False, "orphan_saved": False, "location": None},
        "index": None,
        "dry_run": False,
        "warnings": [],
        "validation_checked": False,
    }
    data.update(extra)
    return data


def allowed_commands(status: str) -> List[str]:
    return sorted(command for command, table in TRANSITIONS.items() if status in table)


def resolve_target(root: Path, ref: Optional[str], command: str) -> TaskRecord:
    """The task for ``ref``; ``standby``/``complete`` default to the
    scratchpad's task when exactly that one is unambiguous."""
    if ref:
        return find_task(root, ref)
    if command not in {"standby", "complete"}:
        raise LifecycleError(f"`lliki task {command}` needs an explicit task id")
    mode, active = scratchpad_route(root)
    if mode != "resume" or not active:
        raise LifecycleError(f"No active task in the scratchpad: give a task id to `lliki task {command}`")
    return find_task(root, Path(active).stem)


def _active_rel(root: Path) -> Optional[str]:
    mode, active = scratchpad_route(root)
    return active if mode == "resume" else None


def _save_snapshot(root: Path, record: TaskRecord, rel: str, status: str, reason: Optional[str], text: str, kind: str = "task") -> str:
    key = localstate.task_key(record.task_id) if kind == "task" else "orphan-" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    localstate.write(root, localstate.HANDOVER, key, {
        "kind": kind,
        "task_id": record.task_id,
        "path": rel,
        "saved_status": status,
        "reason": reason,
        "saved_on": date.today().isoformat(),
        "scratchpad": text,
    })
    return key


def _snapshot(root: Path, record: TaskRecord) -> Optional[Dict[str, Any]]:
    data = localstate.read(root, localstate.HANDOVER, localstate.task_key(record.task_id))
    if data and data.get("task_id") == record.task_id and isinstance(data.get("scratchpad"), str):
        return data
    return None


def handover_available(root: Path, record: TaskRecord) -> bool:
    try:
        return _snapshot(root, record) is not None
    except ValueError:
        return False


def transition(
    root: Path,
    command: str,
    ref: Optional[str] = None,
    *,
    reason: Optional[str] = None,
    standby_current: bool = False,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Apply one lifecycle command; see the module docstring.

    Raises :class:`LifecycleError` (usage/environment) or :class:`Refused`
    (transition not allowed; nothing was changed).
    """
    if command not in TRANSITIONS:
        raise LifecycleError(f"Unknown lifecycle command {command!r}")
    reason = _clean_reason(reason)
    record = resolve_target(root, ref, command)
    rel = record.path.relative_to(root).as_posix()
    before = canonical_status(record.status)
    if before not in CANONICAL_STATUSES:
        raise Refused(
            f"{record.task_id} has an unknown status {record.status!r}; set it to one of "
            f"{', '.join(CANONICAL_STATUSES)} first",
            _result(record, rel, command, before, before, ok=False, error="unknown-status"),
        )
    table = TRANSITIONS[command]
    target = table.get(before)
    already = before == TARGET.get(command) or (command == "reopen" and before in REOPEN_NOOP)
    if target is None and not already:
        hint = HINTS.get((command, before))
        allowed = ", ".join(allowed_commands(before)) or "none"
        message = f"{record.task_id} is {before}: `{command}` is not allowed ({'; '.join(filter(None, [hint, f'allowed: {allowed}']))})"
        raise Refused(message, _result(record, rel, command, before, before, ok=False, error="transition-not-allowed",
                                       allowed=allowed_commands(before)))
    final = before if already else target
    activating = final == "active" and command in {"start", "resume", "reopen"} and not (command == "reopen" and already)
    active_rel = _active_rel(root)
    owns = active_rel == rel
    result = _result(record, rel, command, before, final, reason=reason, dry_run=dry_run, idempotent=already)
    result["scratchpad"]["active_task"] = active_rel

    switched: Optional[Dict[str, Any]] = None
    if activating and active_rel and not owns:
        other = find_task(root, Path(active_rel).stem)
        if not standby_current:
            raise Refused(
                f"{other.task_id} is the active task in the scratchpad: run `lliki task standby` first, "
                f"or pass --standby-current to suspend it and continue with {record.task_id}",
                _result(record, rel, command, before, before, ok=False, error="another-task-active",
                        active_task={"id": other.task_id, "path": active_rel}),
            )
        switched = transition(root, "standby", other.task_id, reason=reason or f"Switched to {record.task_id}", dry_run=dry_run)
        result["switched"] = {"standby": other.task_id}
        result["handover"]["saved"] = True
        active_rel, owns = None, False  # the standby above cleared the designation

    today = date.today().isoformat()

    task_path = record.path
    with file_lock(task_path):
        text = read_text_exact(task_path)
        try:
            if already and not _reason_changes(text, final, reason):
                new_text = text  # equivalent repeat: no write, no timestamp churn
            else:
                new_text = frontmatter.update(text, _changes(text, command, final, reason, today))
        except frontmatter.FrontMatterError as exc:
            raise LifecycleError(f"{rel}: {exc}; edit the front matter by hand, nothing was changed") from None
        result["changed"] = new_text != text

        scratch_text = _read_scratchpad(root)
        new_scratch: Optional[str] = None
        action = "unchanged"
        warnings: List[str] = result["warnings"]
        snapshot_status = before

        if activating:
            if not owns:
                previous = scratch_text
                if previous is not None and not _is_inert(previous) and not dry_run:
                    # Unsaved working state that belongs to no known task: keep it.
                    _save_snapshot(root, record, rel, "orphan", None, previous, kind="orphan")
                    result["handover"]["orphan_saved"] = True
                    warnings.append("the previous scratchpad content was saved as a local handover snapshot before replacing it")
                elif previous is not None and not _is_inert(previous):
                    result["handover"]["orphan_saved"] = True
                snap = _snapshot(root, record)
                if snap is not None:
                    new_scratch = _with_task_section(snap["scratchpad"], record, rel)
                    result["handover"]["restored"] = True
                    action = "restored"
                else:
                    state = f"{'Reopened' if command == 'reopen' else 'Resumed' if command == 'resume' else 'Started'} on {today} via `lliki task {command}`."
                    if command == "resume":
                        state += " No saved recovery context was found; verify the repository state."
                    new_scratch = _fresh_active(record, rel, state)
                    action = "claimed"
                result["scratchpad"]["active_task"] = rel
        elif owns and final in {"standby", "blocked", "completed", "cancelled"}:
            if scratch_text is not None and not dry_run:
                _save_snapshot(root, record, rel, final if not already else snapshot_status, reason, scratch_text)
            result["handover"]["saved"] = True
            new_scratch = _pointer(record, final, reason) if final in {"standby", "blocked"} else INACTIVE_SCRATCHPAD
            action = "cleared"
            result["scratchpad"]["active_task"] = None
        if result["handover"]["saved"] or result["handover"]["restored"] or result["handover"]["orphan_saved"]:
            result["handover"]["location"] = localstate.describe_location(root)

        if final == "completed" and not already:
            warnings.append("completing a task does not verify its acceptance criteria or validation: "
                            "run the checks and record the results in the task")
            if not _has_validation(text):
                warnings.append(f"{rel} has no recorded validation (empty or missing Validation section)")
        result["scratchpad"]["action"] = action

        if not dry_run:
            if new_text != text:
                safe_update(root, task_path, new_text, operation="task-lifecycle")
            if new_scratch is not None and new_scratch != scratch_text:
                path = scratchpad_path(root)
                path.parent.mkdir(parents=True, exist_ok=True)
                with file_lock(path):
                    atomic_write(path, new_scratch)
                result["changed"] = True
            elif new_scratch is not None:
                result["scratchpad"]["action"] = "unchanged"
            if result["changed"] or switched is not None:
                result["index"] = refresh_folder(root, task_path.parent) or "unchanged"
    if already and not result["changed"] and switched is None:
        result["idempotent"] = True
    return result


def _reason_changes(text: str, status: str, reason: Optional[str]) -> bool:
    """For a repeat of an equivalent transition: does a newly given reason differ?"""
    if reason is None or status not in {"standby", "blocked", "cancelled"}:
        return False
    return frontmatter.scalar(frontmatter.parse(text), "status_reason") != reason


# ------------------------------------------------------------------ list / show

def _front(record: TaskRecord) -> Dict[str, Any]:
    try:
        return frontmatter.parse(read_text_exact(record.path))
    except ValueError:
        return {}


def describe(root: Path, record: TaskRecord) -> Dict[str, Any]:
    rel = record.path.relative_to(root).as_posix()
    status = canonical_status(record.status)
    front = _front(record)
    return {
        "id": record.task_id,
        "title": record.title,
        "status": status,
        "status_raw": record.status if record.status != status else None,
        "priority": record.priority,
        "path": rel,
        "private": record.private,
        "updated": record.updated,
        "reason": frontmatter.scalar(front, "status_reason") or None,
        "active": rel == _active_rel(root),
    }


def list_tasks(root: Path, status: Optional[str] = None) -> Dict[str, Any]:
    wanted = None
    if status:
        wanted = canonical_status(status)
        if wanted not in CANONICAL_STATUSES:
            raise LifecycleError(f"Unknown status {status!r}; choose from: {', '.join(CANONICAL_STATUSES)} "
                                 "(aliases done, todo, in-progress, canceled also work)")
    tasks = [describe(root, record) for record in load_tasks(root)]
    if wanted:
        tasks = [task for task in tasks if task["status"] == wanted]
    return {"schema_version": SCHEMA_VERSION, "filter": wanted, "count": len(tasks), "tasks": tasks}


def show_task(root: Path, ref: str) -> Dict[str, Any]:
    record = find_task(root, ref)
    data = describe(root, record)
    data["schema_version"] = SCHEMA_VERSION
    data["allowed"] = allowed_commands(data["status"])
    data["handover_available"] = handover_available(root, record)
    from . import evidence

    data["evidence"] = evidence.summary(root, record)
    return data


def format_result(result: Dict[str, Any]) -> str:
    task = result["task"]
    if result["idempotent"] and not result["changed"]:
        head = f"{task['id']} is already {result['to']}: nothing to do."
    else:
        verb = "Would change" if result["dry_run"] else "Changed"
        head = f"{verb} {task['id']}: {result['from']} -> {result['to']}." if result["from"] != result["to"] \
            else f"Updated {task['id']} ({result['to']})."
    lines = [head]
    if result["reason"]:
        lines.append(f"  reason: {result['reason']}")
    scratch = result["scratchpad"]
    labels = {
        "claimed": f"  scratchpad: {task['id']} is now the active task",
        "restored": f"  scratchpad: {task['id']} is active again; saved recovery context restored",
        "cleared": "  scratchpad: active task cleared; recovery context saved locally",
    }
    if scratch["action"] in labels:
        lines.append(labels[scratch["action"]])
    if result.get("switched"):
        lines.append(f"  suspended {result['switched']['standby']} first (--standby-current)")
    for warning in result["warnings"]:
        lines.append(f"  WARNING: {warning}")
    return "\n".join(lines)
