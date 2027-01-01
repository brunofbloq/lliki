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
Before the first effect, every file the command will write is preflighted: a
symlink (or other non-regular file) there is refused with nothing changed, so a
refused command never leaves the task active without its scratchpad.
"""
from __future__ import annotations

import hashlib
import json
import re
from contextlib import nullcontext
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import docappend, docrefs, frontmatter, localstate, patching
from .backups import safe_update
from .change import RECORD_FILES, below, hidden
from .context import not_regular_scratchpad, scratchpad_route
from .fsutil import atomic_write, file_lock, is_link_like, markdown_files, read_text_exact
from .gitinfo import linked_worktrees, uncommitted_paths
from .indexing import refresh_folder
from .paths import SCRATCHPAD_RELATIVE_PATH, index_path_for, scratchpad_path
from .tasks import (
    CANONICAL_STATUSES,
    TaskRecord,
    canonical_status,
    find_task,
    load_tasks,
    shown_id,
    shown_path,
)

SCHEMA_VERSION = 1
# Largest task file read from another linked worktree (only its status is needed).
_FOREIGN_READ_LIMIT = 1_000_000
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
_TASK_ID_LINE = re.compile(r"^- \*\*ID:\*\*[ \t]*(\S+)[ \t]*$", re.MULTILINE)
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
    if not path.exists() or path.is_dir():  # a folder is refused by _preflight_writes
        return None
    try:
        return read_text_exact(path).replace("\r\n", "\n")
    except ValueError:
        raise LifecycleError(f"{SCRATCHPAD_RELATIVE_PATH} is not valid UTF-8; fix or remove it first") from None


def stray_note(root: Path) -> Optional[str]:
    """What is wrong when the scratchpad holds working state without the line that names its task
    (KI-001), else ``None``."""
    if _active_rel(root) is not None:
        return None
    try:
        text = _read_scratchpad(root)
    except (OSError, LifecycleError):
        return None
    return None if text is None or _is_inert(text) else _unnamed(text)


def _unnamed(text: str) -> str:
    found = _TASK_ID_LINE.findall(_section_body(text, "Task"))
    names = " and ".join("".join(char for char in ident[:60] if char.isprintable()) for ident in found[:3])
    return f"{SCRATCHPAD_RELATIVE_PATH} holds notes " + (
        f"and names {names} by the ID line only, without the - **File:** line" if names else "but names no task")


def _names_by_id(text: str, record: TaskRecord) -> bool:
    """Without a usable file line, the ID line below ``## Task`` still says whose note it is."""
    found = _TASK_ID_LINE.findall(_section_body(text, "Task"))
    return len(found) == 1 and found[0].lower() == record.task_id.lower()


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


# --------------------------------------------------------------- completion summaries

_FENCE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")
_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$")


class _SummaryConflict(Exception):
    """The target section already has different content; nothing was changed."""

    def __init__(self, field: str, section: str, rel: str):
        self.field = field
        self.section = section
        self.rel = rel
        super().__init__(
            f"{rel} already has content in its {section} section; refusing to overwrite it. "
            f"Edit the {section} section by hand (or append to it), or omit the summary option."
        )

    @property
    def report(self) -> Dict[str, Any]:
        return {"action": "conflict", "section": self.section}


def _headings(text: str) -> List[Tuple[int, int, int, str]]:
    """ATX headings outside the front matter and fenced code blocks.

    Returns ``(line_start, after_line, level, title)`` tuples in file order."""
    block = frontmatter.locate(text)
    body_start = block.end if block else 0
    headings: List[Tuple[int, int, int, str]] = []
    fence: Optional[Tuple[str, int]] = None
    offset = 0
    for line in text.splitlines(keepends=True):
        line_start = offset
        offset += len(line)
        if offset <= body_start:
            continue
        stripped = line.rstrip("\r\n")
        fence_match = _FENCE.match(stripped)
        if fence is not None:
            if (
                fence_match
                and fence_match.group(1)[0] == fence[0]
                and len(fence_match.group(1)) >= fence[1]
                and stripped.strip().strip(fence[0]) == ""
            ):
                fence = None
            continue
        if fence_match:
            fence = (fence_match.group(1)[0], len(fence_match.group(1)))
            continue
        match = _HEADING.match(stripped)
        if match:
            headings.append((line_start, offset, len(match.group(1)), match.group(2).strip()))
    return headings


def _locate_section(text: str, title: str) -> Optional[Tuple[int, int]]:
    """``(after_heading_line, section_end)`` for the single ``title`` heading."""
    headings = _headings(text)
    matches = [index for index, heading in enumerate(headings) if heading[3].lower() == title.lower()]
    if not matches:
        return None
    if len(matches) > 1:
        raise LifecycleError(
            f"the task has {len(matches)} {title} headings; refusing to choose one. "
            f"Keep one {title} section and retry"
        )
    index = matches[0]
    _, after_line, level, _ = headings[index]
    end = len(text)
    for next_start, _, next_level, _ in headings[index + 1:]:
        if next_level <= level:
            end = next_start
            break
    return after_line, end


def _summary_key(text: str) -> str:
    """The comparable summary text of a section body (HTML comments ignored)."""
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).replace("\r\n", "\n").strip()


def _clean_summary(text: Optional[str], option: str) -> Optional[str]:
    if text is None:
        return None
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n").rstrip()
    if not normalized.strip():
        raise LifecycleError(f"{option} must not be empty")
    return normalized


def _read_summary_file(path: str, option: str) -> str:
    from .creation import read_file_text

    source = Path(path).expanduser()
    if not source.exists():
        raise FileNotFoundError(f"{option} file not found: {source}")
    if not source.is_file():
        raise LifecycleError(f"{option} must name a regular file: {source}")
    try:
        return read_file_text(str(source))
    except FileNotFoundError:
        raise FileNotFoundError(f"{option} file not found: {source}") from None
    except ValueError as exc:
        raise LifecycleError(f"{option} file is invalid: {exc}") from None


def _summary_entries(
    result: Optional[str], result_file: Optional[str], validation: Optional[str], validation_file: Optional[str]
) -> List[Tuple[str, str, str]]:
    entries: List[Tuple[str, str, str]] = []
    for field, title, text, file_path, text_opt, file_opt in (
        ("result", "Result", result, result_file, "--result", "--result-file"),
        ("validation", "Validation", validation, validation_file, "--validation", "--validation-file"),
    ):
        if text is not None and file_path is not None:
            raise LifecycleError(f"Use either {text_opt} or {file_opt}, not both")
        option = file_opt if file_path is not None else text_opt
        if file_path is not None:
            text = _read_summary_file(file_path, file_opt)
        cleaned = _clean_summary(text, option)
        if cleaned is not None:
            entries.append((field, title, cleaned))
    return entries


def _fill_section(text: str, title: str, content: str, field: str, rel: str) -> Tuple[str, str]:
    """Write ``content`` to the ``title`` section, refusing to overwrite content."""
    located = _locate_section(text, title)
    newline = patching.detect_newline(text)
    if located is None:
        docappend.check_regions(text, rel)
        return patching.append_block(text, f"## {title}\n\n{content}"), "appended"
    after_line, section_end = located
    body = text[after_line:section_end]
    existing = _summary_key(body)
    if existing:
        if existing == content.strip():
            return text, "unchanged"
        raise _SummaryConflict(field, title, rel)
    leftover = body.replace("\r\n", "\n").strip()
    head = text[:after_line]
    lead = ("" if head.endswith("\n") else newline) + newline
    inner = patching.with_newline(content, newline)
    if leftover:
        inner += newline + newline + leftover.replace("\n", newline)
    suffix = newline + (newline if section_end < len(text) else "")
    return text[:after_line] + lead + inner + suffix + text[section_end:], "updated"


def _apply_summary(text: str, entries: List[Tuple[str, str, str]], rel: str) -> Tuple[str, Dict[str, Any]]:
    report: Dict[str, Any] = {}
    current = text
    for field, title, content in entries:
        try:
            current, action = _fill_section(current, title, content, field, rel)
        except LifecycleError:
            raise
        except ValueError as exc:
            raise LifecycleError(f"{rel}: {exc}; nothing was changed") from None
        report[field] = {"action": action, "section": title}
    return current, report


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
        "handover": {"saved": False, "restored": False, "orphan_saved": False, "location": None,
                     "kept": None, "others": [], "orphan": None},
        "index": None,
        "advisories": [],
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
        problem = not_regular_scratchpad(root)
        raise LifecycleError(f"No active task in the scratchpad: give a task id to `lliki task {command}`"
                             + (f". {problem}" if problem else ""))
    return find_task(root, Path(active).stem)


def _active_rel(root: Path) -> Optional[str]:
    mode, active = scratchpad_route(root)
    return active if mode == "resume" else None


def _linked_part(worktree: Path, relative: str) -> Optional[Path]:
    """The first link on the way from ``worktree`` to ``relative``, the file included."""
    current = worktree
    for part in Path(relative).parts:
        current = current / part
        if is_link_like(current):
            return current
    return None


def other_worktrees_active(root: Path, rel: str) -> List[str]:
    """Other linked worktrees whose own scratchpad names ``rel`` as its active
    task and whose task file says ``active``.

    Read-only, and only to name them: a scratchpad that is a symlink, or sits in a
    linked folder, is skipped (never followed), and nothing from it is copied. Scratchpads are per
    worktree, so this is the only way to see unsaved work elsewhere."""
    here = root.resolve()
    found: List[str] = []
    for worktree in linked_worktrees(root):
        try:
            other = worktree.resolve()
        except OSError:
            continue
        if other == here:
            continue
        scratch = other / SCRATCHPAD_RELATIVE_PATH
        if _linked_part(other, SCRATCHPAD_RELATIVE_PATH) is not None or not scratch.is_file():
            continue
        mode, active = scratchpad_route(other)
        if mode != "resume" or active != rel:
            continue
        task_file = other / rel
        # Another worktree's file is foreign input: a FIFO or device would block the read,
        # and a link could point anywhere. Only a plain, bounded file is read.
        try:
            if task_file.is_symlink() or not task_file.is_file() or task_file.stat().st_size > _FOREIGN_READ_LIMIT:
                continue
            status = canonical_status(str(frontmatter.scalar(frontmatter.parse(read_text_exact(task_file)), "status")))
        except (OSError, ValueError):
            continue
        if status == "active":
            found.append(str(worktree))
    return found


def _orphan_key(text: str) -> str:
    return "orphan-" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _shown(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def _preflight_writes(
    root: Path, command: str, record: TaskRecord, rel: str, before: str, targets: List[Path]
) -> None:
    """Refuse before anything is written when a write target is a symlink or
    another non-regular file. Nothing is changed by a refusal."""
    for path in targets:
        if not path.is_symlink() and not (path.exists() and not path.is_file()):
            continue
        shown = _shown(root, path)
        data = _result(record, rel, command, before, before, ok=False,
                       error="unsafe-target", path=shown)
        if path.is_symlink():
            raise Refused(
                f"Refusing to write through symlink: {shown}. `lliki task {command}` changed nothing. "
                f"lliki never writes through a link, so {shown} must be a regular file: keep its content if "
                f"you need it (`cp -L {shown} <somewhere>`), replace the link (`rm {shown}`) and run the "
                "command again. Hand over work between worktrees with `lliki task standby` and "
                "`lliki task resume` instead of sharing a file (DEC-031).",
                data,
            )
        raise Refused(
            f"{shown} is not a regular file, so `lliki task {command}` cannot write it; move it aside, "
            "then run the command again. Nothing was changed.",
            data,
        )


TAKEOVER_LISTED_FILES = 10


class Takeover:
    """A validated ``--from-worktree`` source: read once, nothing written there."""

    def __init__(self, path: Path, text: str, uncommitted: Optional[List[str]], private: int):
        self.path = path
        self.text = text
        self.uncommitted = uncommitted
        self.private = private  # uncommitted private wiki files, counted and not named


def takeover_source(root: Path, rel: str, source: str) -> Takeover:
    """Validate ``lliki task resume TASK --from-worktree PATH`` before anything is written.

    Only a linked worktree of this repository can be a source, never this one, and
    its scratchpad must be a plain, bounded, UTF-8 file that names ``rel`` as its
    active task. A symlink, also one on a folder above the scratchpad, or another
    non-regular file is refused, not followed. The
    source's uncommitted files are listed by name only and never copied."""
    try:
        wanted = Path(source).expanduser().resolve()
    except (OSError, RuntimeError):
        raise Refused(f"cannot resolve --from-worktree {source!r}", _takeover_refusal(rel, "takeover-not-linked")) from None
    linked = {path.resolve() for path in linked_worktrees(root, include_main=False)}
    if wanted == root.resolve():
        raise Refused("--from-worktree names this worktree; a takeover needs another linked worktree",
                      _takeover_refusal(rel, "takeover-not-linked"))
    if wanted not in linked:
        raise Refused(f"{wanted} is not a linked worktree of this repository (see `git worktree list`); nothing was copied",
                      _takeover_refusal(rel, "takeover-not-linked"))
    scratch = wanted / SCRATCHPAD_RELATIVE_PATH
    link = _linked_part(wanted, SCRATCHPAD_RELATIVE_PATH)
    if link is not None:
        raise Refused(f"{link} is a symlink; it is refused and not followed, nothing was copied",
                      _takeover_refusal(rel, "takeover-unsafe-source"))
    if not scratch.is_file():
        raise Refused(f"{scratch} is missing or not a regular file; nothing was copied",
                      _takeover_refusal(rel, "takeover-unsafe-source"))
    if scratch.stat().st_size > _FOREIGN_READ_LIMIT:
        raise Refused(f"{scratch} is larger than {_FOREIGN_READ_LIMIT} bytes; nothing was copied",
                      _takeover_refusal(rel, "takeover-unsafe-source"))
    mode, active = scratchpad_route(wanted)
    if mode != "resume" or active != rel:
        raise Refused(f"the scratchpad in {wanted} does not name {rel} as its active task; nothing was copied",
                      _takeover_refusal(rel, "takeover-not-active"))
    try:
        text = read_text_exact(scratch).replace("\r\n", "\n")
    except ValueError:
        raise Refused(f"{scratch} is not valid UTF-8; nothing was copied",
                      _takeover_refusal(rel, "takeover-unsafe-source")) from None
    names = uncommitted_paths(wanted)
    shown = None if names is None else [name for name in names if not hidden(wanted, name)]
    return Takeover(wanted, text, shown, len(names or ()) - len(shown or ()))


def _takeover_refusal(rel: str, error: str) -> Dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "ok": False, "command": "resume", "error": error,
            "task": {"path": rel}, "changed": False}


def _private_files(count: int) -> str:
    return f"{count} private wiki file(s)"


def takeover_banner(takeover: Takeover, today: str) -> str:
    if takeover.uncommitted is None:
        listed = "unknown (Git did not answer)"
    elif not takeover.uncommitted and not takeover.private:
        listed = "none"
    else:
        shown = [f"`{name}`" for name in takeover.uncommitted[:TAKEOVER_LISTED_FILES]]
        extra = len(takeover.uncommitted) - TAKEOVER_LISTED_FILES
        if takeover.private:
            shown.append(_private_files(takeover.private))
        listed = ", ".join(shown) + (f" and {extra} more" if extra > 0 else "")
    return (f"Taken over from `{takeover.path}` on {today} with `lliki task resume --from-worktree`. This is that "
            "worktree's unsaved scratchpad, possibly outdated and not verified here: check it against the repository "
            f"and the task before acting on it. Uncommitted files there (listed, not copied): {listed}.")


def _with_banner_after_task(text: str, banner: str) -> str:
    matches = list(_SECTION.finditer(text))
    for index, match in enumerate(matches):
        if match.group(1).strip().lower() == "task":
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            return text[:end].rstrip("\n") + f"\n\n> {banner}\n\n" + text[end:].lstrip("\n")
    return f"> {banner}\n\n" + text


# The state text that `_fresh_active` gets when no handover is restored.
_GENERATED_STATE = re.compile(r"(?:Started|Resumed|Reopened) on \d{4}-\d{2}-\d{2} via `lliki task [a-z]+`\."
                              r"(?: No saved recovery context was found; verify the repository state\.)?")


def _work_hash(text: str) -> str:
    """Hash of the working state: without the Task section, which lliki writes (with the
    takeover banner), and without trailing spaces."""
    matches = list(_SECTION.finditer(text))
    for index, match in enumerate(matches):
        if match.group(1).strip().lower() == "task":
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            text = text[:match.start()] + text[end:]
            break
    plain = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    return hashlib.sha256(plain.encode("utf-8")).hexdigest()


class _Version:
    """One state of a task's working text. ``stamp`` orders the versions: the time of the
    last edit, but always later than the version it was made from, so file times (which a
    checkout or copy changes) never put a text behind its own source. ``ancestors`` tells
    whether two versions belong to one line; it is only used to warn, and bounded."""

    def __init__(self, stamp: int, work: str, ancestors: List[str]):
        self.stamp = stamp
        self.work = work
        self.ancestors = ancestors[-ANCESTORS_KEPT:]
        self.key = f"{stamp}-{work[:12]}"

    def fields(self) -> Dict[str, Any]:
        return {"edited_ns": self.stamp, "ancestors": self.ancestors}

    def continues(self, other: "_Version") -> bool:
        """Made from ``other``. Every text was made from the generated one (stamp 0). A text
        without a known source has only its file time, so its content is compared."""
        return (other.key in self.ancestors or (other.stamp == 0 and self.stamp > 0)
                or (not other.ancestors and any(key.endswith(f"-{other.work[:12]}") for key in self.ancestors)))


ANCESTORS_KEPT = 100


def _stored_version(data: Dict[str, Any], work: str, saved_ns: int) -> _Version:
    stamp, ancestors = data.get("edited_ns"), data.get("ancestors")
    if not isinstance(stamp, int):  # saved by 1.3.0 or older: the time of the save
        stamp = saved_ns
    known = [item for item in ancestors if isinstance(item, str)] if isinstance(ancestors, list) else []
    return _Version(stamp, work, known)


def _base_key(record: TaskRecord) -> str:
    return f"base-{localstate.task_key(record.task_id)}"


def _save_base(record: TaskRecord, worktree: Path, version: _Version) -> None:
    """Note which version ``worktree``'s scratchpad holds, in that worktree's Git directory:
    the note survives a move and is gone with the worktree. The scratchpad itself has no
    note: a restore is byte for byte, and an edit can replace the whole file."""
    localstate.write(worktree, localstate.WORKTREE_HANDOVER, _base_key(record),
                     dict(version.fields(), kind="base", task_id=record.task_id, work=version.work))


def _scratch_version(worktree: Path, record: TaskRecord, rel: str, text: str) -> _Version:
    """The version of the scratchpad ``text`` in ``worktree`` (this one or a takeover source)."""
    work = _work_hash(text)
    data = localstate.read(worktree, localstate.WORKTREE_HANDOVER, _base_key(record))
    base: Optional[_Version] = None
    if data is not None and data.get("task_id") == record.task_id and isinstance(data.get("work"), str) \
            and isinstance(data.get("edited_ns"), int):
        base = _stored_version(data, data["work"], 0)
        if base.work == work:
            return base  # nobody edited it, whatever the file time says
    state = _section_body(text, "Current State")
    if base is None and _GENERATED_STATE.fullmatch(state) and work == _work_hash(_fresh_active(record, rel, state)):
        return _Version(0, work, [])
    try:
        edited = scratchpad_path(worktree).stat().st_mtime_ns
    except OSError:
        edited = 0
    if base is None:
        return _Version(max(edited, 1), work, [])
    return _Version(max(edited, base.stamp + 1), work, [*base.ancestors, base.key])


def note_time_ns(worktree: Path, record: TaskRecord, rel: str) -> int:
    """When the text of ``worktree``'s scratchpad was last edited. A restore keeps the time of the
    text it restores; 0 for text that lliki wrote."""
    text = _read_scratchpad(worktree)
    return _scratch_version(worktree, record, rel, text).stamp if text is not None else 0


class _HandoverPlan:
    """What saving a task handover will write: ``main`` is the snapshot that `resume`
    restores (``None``: leave the saved one), ``kept`` the other text, if it differs, and
    ``relation`` how the two are related: "newer" (made from the saved one), "older" (the
    saved one was made from it), "same" (only lliki's own text differs), or "diverged" and
    "tie" for two lines of work, "tie" with the same edit time, or "unknown" when a text
    has no known source."""

    def __init__(self, main: Optional[Dict[str, Any]], kept_key: Optional[str] = None,
                 kept: Optional[Dict[str, Any]] = None, relation: str = "newer"):
        self.main = main
        self.kept_key = kept_key
        self.kept = kept
        self.relation = relation


def _saved_ns(root: Path, key: str) -> int:
    return localstate.state_path(root, localstate.HANDOVER, key).stat().st_mtime_ns


def _plan_snapshot(root: Path, record: TaskRecord, payload: Dict[str, Any]) -> _HandoverPlan:
    """Compare ``payload`` with the saved handover. All linked worktrees share one snapshot
    per task, so a different saved text is never dropped, and the one with the highest
    stamp is restored: an ancestor never replaces what was made from it. Equal stamps are
    decided by content ("tie"), not by the order of the saves. An unreadable snapshot raises
    ``ValueError``."""
    key = localstate.task_key(record.task_id)
    saved = localstate.read(root, localstate.HANDOVER, key)
    if saved is None:
        return _HandoverPlan(payload)
    text, saved_text = payload["scratchpad"], saved.get("scratchpad")
    relation, newer_saved = "newer", False
    if saved.get("task_id") == record.task_id and isinstance(saved_text, str):
        new = _stored_version(payload, _work_hash(text), 0)
        old = _stored_version(saved, _work_hash(saved_text), _saved_ns(root, key))
        saved = dict(saved, **old.fields())
        newer_saved = (old.stamp, old.work, saved_text) > (new.stamp, new.work, text)
        if saved_text == text:
            return _HandoverPlan(dict(payload, **old.fields()) if newer_saved else payload)
        relation = ("same" if new.key == old.key else "newer" if new.continues(old)
                    else "older" if old.continues(new) else "tie" if new.stamp == old.stamp
                    else "diverged" if new.ancestors and old.ancestors else "unknown")
        if relation in ("newer", "older"):  # also when the stamp of a text without a source says otherwise
            newer_saved = relation == "older"
    kept = dict(payload if newer_saved else saved, kind="kept")
    kept_text = kept.get("scratchpad")
    if not isinstance(kept_text, str):
        kept_text = json.dumps(kept, sort_keys=True)
    kept_key = f"kept-{key}-{hashlib.sha256(kept_text.encode('utf-8')).hexdigest()[:12]}"
    return _HandoverPlan(None if newer_saved else payload, kept_key, kept, relation)


def _handover_payload(root: Path, record: TaskRecord, rel: str, status: str, reason: Optional[str], text: str) -> Dict[str, Any]:
    from . import completion

    return {
        "kind": "task",
        "task_id": record.task_id,
        "path": rel,
        "commit": completion.head(root),  # the last checkpoint, see checkpoint.py
        "saved_status": status,
        "reason": reason,
        "saved_on": date.today().isoformat(),
        "scratchpad": text,
        **_scratch_version(root, record, rel, text).fields(),
    }


def _save_handover(root: Path, record: TaskRecord, payload: Dict[str, Any]) -> _HandoverPlan:
    """Save under the lock of the task's snapshot; the kept text is written first."""
    key = localstate.task_key(record.task_id)
    with localstate.lock_for(root, localstate.HANDOVER, key):
        plan = _plan_snapshot(root, record, payload)
        if plan.kept_key is not None and plan.kept is not None:
            existing = localstate.read(root, localstate.HANDOVER, plan.kept_key)
            if existing is None or existing.get("scratchpad") != plan.kept.get("scratchpad"):
                localstate.write(root, localstate.HANDOVER, plan.kept_key, plan.kept)
        if plan.main is not None:
            localstate.write(root, localstate.HANDOVER, key, plan.main, locked=True)
    return plan


def _kept_handovers(root: Path, record: TaskRecord) -> List[str]:
    """Paths of this task's other saved handovers, the one saved last first."""
    key = localstate.task_key(record.task_id)
    folder = localstate.state_path(root, localstate.HANDOVER, key).parent
    name = re.compile(re.escape(f"kept-{key}-") + r"[0-9a-f]{12}\.json")
    if not folder.is_dir():
        return []
    paths = [path for path in folder.iterdir() if name.fullmatch(path.name) and path.is_file()]
    return [str(path) for path in sorted(paths, key=lambda path: (-path.stat().st_mtime_ns, path.name))]


def _save_orphan(root: Path, record: TaskRecord, rel: str, text: str) -> None:
    localstate.write(root, localstate.HANDOVER, _orphan_key(text), {
        "kind": "orphan",
        "task_id": record.task_id,
        "path": rel,
        "saved_status": "orphan",
        "reason": None,
        "saved_on": date.today().isoformat(),
        "scratchpad": text,
    })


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
    result: Optional[str] = None,
    result_file: Optional[str] = None,
    validation: Optional[str] = None,
    validation_file: Optional[str] = None,
    from_worktree: Optional[str] = None,
    base: Optional[str] = None,
    not_verified: Optional[str] = None,
    pending: Optional[Tuple[TaskRecord, str]] = None,
) -> Dict[str, Any]:
    """Apply one lifecycle command; see the module docstring.

    ``from_worktree`` (``resume`` only) takes over another linked worktree's
    unsaved scratchpad explicitly; it is never automatic.

    ``result``/``result_file`` and ``validation``/``validation_file`` are only
    valid for ``complete`` and write the task's summary sections without
    overwriting existing content. ``base`` (start commit) and ``not_verified``
    are for the completion evidence that ``complete`` writes (DEC-062).

    Raises :class:`LifecycleError` (usage/environment) or :class:`Refused`
    (transition not allowed; nothing was changed).
    """
    from . import completion, verify

    if command not in TRANSITIONS:
        raise LifecycleError(f"Unknown lifecycle command {command!r}")
    if from_worktree is not None and command != "resume":
        raise LifecycleError("--from-worktree applies to `lliki task resume` only")
    if command != "complete" and any(
        value is not None for value in (result, result_file, validation, validation_file)
    ):
        raise LifecycleError(
            "summary options (--result/--result-file/--validation/--validation-file) "
            "are only supported by `lliki task complete`"
        )
    if command != "complete" and (base is not None or not_verified is not None):
        raise LifecycleError("--base and --not-verified are only supported by `lliki task complete`")
    not_verified = completion.clean_statement(not_verified)
    reason = _clean_reason(reason)
    summary_entries = (
        _summary_entries(result, result_file, validation, validation_file)
        if command == "complete" else []
    )
    if pending is None:
        record = resolve_target(root, ref, command)
    else:
        # Creation can check the rendered document before reserving its ID.
        if command != "start" or not dry_run or standby_current:
            raise LifecycleError("A pending task only supports a start preview")
        record = find_task(root, pending[0].task_id, candidate=pending[0])
    rel = record.path.relative_to(root).as_posix()
    for _field, _title, content in summary_entries:
        docappend.refuse_private(content, read_text_exact(record.path), rel, record.path)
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
    if active_rel is None and not activating and final in {"standby", "blocked", "completed", "cancelled"}:
        loose = _read_scratchpad(root)
        if loose is not None and not _is_inert(loose):
            if _names_by_id(loose, record):
                owns = True  # only its file line is missing, so the note is saved as usual
            elif command in {"standby", "block"} and not already and before == "active":
                raise Refused(
                    f"{_unnamed(loose)}, so they would not be saved with "
                    f"{record.task_id}. Add the line - **File:** `{rel}` below ## Task if they belong to it, or clear the "
                    "notes, then run the command again. Nothing was changed",
                    _result(record, rel, command, before, before, ok=False, error="scratchpad-names-no-task"))
    takeover: Optional[Takeover] = None
    if from_worktree is not None:
        if owns:
            raise Refused(
                f"this worktree already holds {record.task_id} as its active task; a takeover is not needed",
                _result(record, rel, command, before, before, ok=False, error="takeover-owned"),
            )
        takeover = takeover_source(root, rel, from_worktree)
    result = _result(record, rel, command, before, final, reason=reason, dry_run=dry_run, idempotent=already)
    # Another task is named as in plain `lliki`: only the id of a private one.
    result["scratchpad"]["active_task"] = shown_path(root, active_rel) if active_rel and not owns else active_rel

    other = find_task(root, Path(active_rel).stem) if activating and active_rel and not owns else None
    if other is not None and not standby_current:
        raise Refused(
            f"{shown_id(other)} is the active task in the scratchpad: run `lliki task standby` first, "
            f"or pass --standby-current to suspend it and continue with {record.task_id}",
            _result(record, rel, command, before, before, ok=False, error="another-task-active",
                    active_task={"id": shown_id(other), "path": shown_path(root, active_rel)}),
        )

    # Preflight every file this call will write, before the first effect.
    scratch_written = activating or (owns and final in {"standby", "blocked", "completed", "cancelled"})
    targets: List[Path] = [record.path]
    if scratch_written:
        targets.append(scratchpad_path(root))
        targets.append(localstate.state_path(root, localstate.HANDOVER, localstate.task_key(record.task_id)))
        targets += [localstate.state_path(tree, localstate.WORKTREE_HANDOVER, _base_key(record))
                    for tree in (root, takeover.path if takeover else root)]
    if not already or reason is not None:
        targets.append(index_path_for(record.path.parent))
    if other is not None:
        targets.append(other.path)
        targets.append(localstate.state_path(root, localstate.HANDOVER, localstate.task_key(other.task_id)))
    elif activating and not owns:
        previous = _read_scratchpad(root)
        if previous is not None and not _is_inert(previous):
            targets.append(localstate.state_path(root, localstate.HANDOVER, _orphan_key(previous)))
    _preflight_writes(root, command, record, rel, before, targets)
    if owns and scratch_written and not activating:
        leaving = _read_scratchpad(root)
        if leaving is not None:  # an unreadable saved handover stops here, before any write
            planned = _plan_snapshot(root, record, _handover_payload(root, record, rel, final, reason, leaving))
            if planned.kept_key is not None:
                _preflight_writes(root, command, record, rel, before,
                                  [localstate.state_path(root, localstate.HANDOVER, planned.kept_key)])

    switched: Optional[Dict[str, Any]] = None
    if other is not None:
        switched = transition(root, "standby", other.task_id, reason=reason or f"Switched to {shown_id(record)}", dry_run=dry_run)
        result["switched"] = {"standby": shown_id(other)}
        result["handover"]["saved"] = True
        result["handover"]["kept"] = switched["handover"]["kept"]
        result["warnings"].extend(w for w in switched["warnings"] if switched["handover"]["kept"])
        active_rel, owns = None, False  # the standby above cleared the designation

    captured: Optional[completion.Captured] = None
    given_base = base  # below, this name is used for the handover
    today = date.today().isoformat()
    claims = other_worktrees_active(root, rel) if activating and not owns else []

    task_path = record.path
    with nullcontext() if pending else file_lock(task_path):
        text = pending[1] if pending else read_text_exact(task_path)
        try:
            if summary_entries:
                try:
                    body_text, summary_report = _apply_summary(text, summary_entries, rel)
                except _SummaryConflict as conflict:
                    raise Refused(
                        str(conflict),
                        _result(record, rel, command, before, before, ok=False,
                                error="summary-conflict", summary={conflict.field: conflict.report},
                                dry_run=dry_run),
                    ) from None
                result["summary"] = summary_report
            else:
                body_text = text
            if final == "completed" and not already and completion.head(root) is not None:
                try:
                    captured = completion.capture(root, record, body_text, base=base)
                    body_text = completion.insert(
                        body_text, completion.render(root, record, body_text, captured, not_verified))
                    result["completion"] = completion.summary(captured)
                except (OSError, ValueError) as exc:
                    if base is not None:
                        raise
                    result["warnings"].append(f"no completion evidence was written: {exc}")
            elif command == "complete" and not already:
                if base is not None:
                    raise LifecycleError("--base requires a Git repository with a commit")
                if not_verified is not None:
                    result["warnings"].append(
                        "no completion evidence was written, including the --not-verified text: no Git HEAD")
            elif command == "complete" and (base is not None or not_verified is not None):
                raise LifecycleError("the completion evidence was not changed: use `lliki task evidence capture "
                                     f"{record.task_id}` for a completed task, inside a Git repository")
            body_changed = body_text != text
            reason_changes = _reason_changes(text, final, reason)
            if already and not reason_changes and not body_changed:
                new_text = text  # equivalent repeat: no write, no timestamp churn
            elif already and not reason_changes:
                new_text = frontmatter.update(body_text, {"updated": _literal_like(text, "updated", today)})
            else:
                changes = _changes(text, command, final, reason, today)
                started_at = completion.head(root) if command == "start" else None
                if started_at and not frontmatter.parse(text).get(completion.BASE_KEY):
                    changes[completion.BASE_KEY] = frontmatter.quote(started_at[:completion.HASH_LENGTH])
                new_text = frontmatter.update(body_text, changes)
        except frontmatter.FrontMatterError as exc:
            raise LifecycleError(f"{rel}: {exc}; edit the front matter by hand, nothing was changed") from None
        result["changed"] = new_text != text

        scratch_text = _read_scratchpad(root)
        new_scratch: Optional[str] = None
        base: Optional[_Version] = None
        action = "unchanged"
        warnings: List[str] = result["warnings"]
        snapshot_status = before

        if activating:
            if not owns:
                source = None if takeover is None else str(takeover.path)
                for shown in claims:
                    if source is not None and str(Path(shown).resolve()) == source:
                        continue  # named below, with the advice for a takeover
                    warnings.append(
                        f"{record.task_id} is also the active task in another worktree ({shown}). Its unsaved "
                        "scratchpad content stays there and was not copied here; run "
                        f"`lliki task standby {record.task_id}` in that worktree to save its handover"
                    )
                previous = scratch_text
                if previous is not None and not _is_inert(previous) and not dry_run:
                    # Unsaved working state that belongs to no known task: keep it.
                    _save_orphan(root, record, rel, previous)
                    key = _orphan_key(previous)
                    result["handover"].update(orphan_saved=True, orphan=localstate.relative(root, localstate.HANDOVER, key))
                    warnings.append("the previous scratchpad content was saved as a local handover snapshot before replacing it, "
                                    f"in {localstate.shown(root, localstate.HANDOVER, key)}")
                elif previous is not None and not _is_inert(previous):
                    result["handover"]["orphan_saved"] = True
                snap = _snapshot(root, record)
                if takeover is not None:
                    banner = takeover_banner(takeover, today)
                    new_scratch = _with_banner_after_task(_with_task_section(takeover.text, record, rel), banner)
                    base = _scratch_version(takeover.path, record, rel, takeover.text)
                    result["takeover"] = {
                        "from": str(takeover.path),
                        "uncommitted": takeover.uncommitted,
                        "local_snapshot_kept": snap is not None,
                        "unsaved": True,
                    }
                    if takeover.private:
                        result["takeover"]["uncommitted_private"] = takeover.private
                    if any(str(Path(shown).resolve()) == source for shown in claims):
                        warnings.append(
                            f"{record.task_id} was taken over from {takeover.path}, which still lists it as active and "
                            f"keeps its scratchpad; run `lliki task standby {record.task_id}` there to hand over fully. "
                            "Both worktrees save to the same handover: `lliki task resume` restores the text edited last, "
                            "the other is kept in its own file, so neither text is lost"
                        )
                    action = "taken-over"
                elif snap is not None:
                    new_scratch = _with_task_section(snap["scratchpad"], record, rel)
                    base = _stored_version(snap, _work_hash(snap["scratchpad"]),
                                           _saved_ns(root, localstate.task_key(record.task_id)))
                    result["handover"]["restored"] = True
                    result["handover"]["others"] = _kept_handovers(root, record)
                    action = "restored"
                else:
                    state = f"{'Reopened' if command == 'reopen' else 'Resumed' if command == 'resume' else 'Started'} on {today} via `lliki task {command}`."
                    if command == "resume":
                        state += " No saved recovery context was found; verify the repository state."
                    new_scratch = _fresh_active(record, rel, state)
                    action = "claimed"
                result["scratchpad"]["active_task"] = rel
        elif owns and final in {"standby", "blocked", "completed", "cancelled"}:
            if scratch_text is not None:
                payload = _handover_payload(root, record, rel, final if not already else snapshot_status, reason, scratch_text)
                saved = _plan_snapshot(root, record, payload) if dry_run else _save_handover(root, record, payload)
                if saved.kept_key is not None:
                    # The key is as 1.4.0 wrote it, with the whole path; the messages can be shared.
                    result["handover"]["kept"] = str(localstate.state_path(root, localstate.HANDOVER, saved.kept_key))
                    kept_path = localstate.shown(root, localstate.HANDOVER, saved.kept_key)
                    if saved.relation == "older" and payload["edited_ns"]:  # generated text needs no warning
                        warnings.append(
                            f"the saved handover of {record.task_id} continues from this worktree's text, so "
                            f"`lliki task resume` restores that one; this worktree's text is in {kept_path}"
                        )
                    elif saved.relation in ("diverged", "tie", "unknown"):
                        restored = "the text saved before" if saved.main is None else "this worktree's text"
                        why = "both have the same edit time" if saved.relation == "tie" else "by edit time"
                        order = "neither continues the other" if saved.relation == "diverged" else "their order is unknown"
                        warnings.append(
                            f"a different handover of {record.task_id} is already saved, and {order}. "
                            f"Both are kept: `lliki task resume` restores {restored} ({why}), the other is in {kept_path}"
                        )
            result["handover"]["saved"] = True
            new_scratch = _pointer(record, final, reason) if final in {"standby", "blocked"} else INACTIVE_SCRATCHPAD
            action = "cleared"
            result["scratchpad"]["active_task"] = None
        if result["handover"]["saved"] or result["handover"]["restored"] or result["handover"]["orphan_saved"]:
            result["handover"]["location"] = localstate.describe_location(root)

        if final == "completed" and not already:
            warnings.append("completing a task does not verify its acceptance criteria or validation: "
                            "run the checks and record the results in the task")
            if not _has_validation(new_text):
                warnings.append(f"{rel} has no recorded validation (empty or missing Validation section)")
            else:
                try:
                    recorded: Optional[bool] = verify.has_records(root, record, new_text)
                except (OSError, ValueError):
                    recorded = None  # never say "no check is recorded" for a record that cannot be read
                if recorded is None:
                    warnings.append(f"{rel} describes a validation, but {verify.unreadable_checks(record.task_id)}")
                elif not recorded:
                    warnings.append(f"{rel} describes a validation but no check is recorded: run it with "
                                    f"`lliki task verify run {record.task_id} --shared -- COMMAND`")
        result["scratchpad"]["action"] = action

        if not dry_run:
            if new_text != text:
                safe_update(root, task_path, new_text, operation="task-lifecycle")
            if activating and not owns:
                # Before the scratchpad: a note without its text is harmless, the reverse is not.
                if base is not None:
                    _save_base(record, root, base)
                    if takeover is not None:
                        _save_base(record, takeover.path, base)
                else:
                    localstate.delete(root, localstate.WORKTREE_HANDOVER, _base_key(record))
            if new_scratch is not None and new_scratch != scratch_text:
                path = scratchpad_path(root)
                path.parent.mkdir(parents=True, exist_ok=True)
                with file_lock(path):
                    atomic_write(path, new_scratch)
                result["changed"] = True
                if not activating:
                    localstate.delete(root, localstate.WORKTREE_HANDOVER, _base_key(record))
            elif new_scratch is not None:
                result["scratchpad"]["action"] = "unchanged"
            if result["changed"] or switched is not None:
                result["index"] = refresh_folder(root, task_path.parent) or "unchanged"
    if already and not result["changed"] and switched is None:
        result["idempotent"] = True
    if final == "completed" and not already:
        result["advisories"] = record_advisories(root, record) + completion_advisories(root, captured)
        if captured is not None and not dry_run:
            from . import changesummary

            result["review"] = changesummary.review(root, record, base=given_base, not_verified=not_verified)
    return result


def record_advisories(root: Path, record: TaskRecord) -> List[str]:
    """Recorded checks that no longer hold, and known issues this task was opened for. Runs nothing."""
    from . import capture, issues, verify

    notes: List[str] = []
    try:
        counts = verify.status(root, record)["counts"]
    except (OSError, ValueError):
        return [verify.unreadable_checks(record.task_id)]  # fixed words: no path, no error text
    if counts["failed"] or counts["outdated"]:
        notes.append(f"recorded checks: {counts['failed']} failed, {counts['outdated']} outdated "
                     f"(`lliki task verify status {record.task_id}`)")
    try:
        captured = capture.advisory(root, record.task_id)
    except (OSError, ValueError, KeyError) as exc:
        captured = f"the captured commands could not be read: {exc}"
    if captured:
        notes.append(captured)
    if not issues.readable(root):
        notes.append(issues.UNREADABLE)
    for entry in issues.owned_by(root, record):
        notes.append(f"{entry.id} is still listed: if this task fixed it, run "
                     f"`lliki issues resolve {entry.id} --task {record.task_id}`")
    return notes


def completion_advisories(root: Path, captured: Optional[completion.Captured]) -> List[str]:
    """Advisory notes for maintained docs in ``wiki/docs/``: a document that names a
    file of the completion evidence ``captured``, and documents with unticked
    checkboxes. Without evidence, as before the first commit, the uncommitted files count.
    Nothing is edited; a repository without Git gets only the checkbox notes."""
    if captured is not None:
        names = {path for path, _ in captured.files}
    else:  # the records themselves change on every completion: not evidence of stale docs
        names = {name for name in below(root, uncommitted_paths(root) or ()) if not name.startswith(RECORD_FILES) and not hidden(root, name)}
    changed = {(root / name).resolve() for name in names}
    verb = "may have changed" if captured is not None and captured.unsure else "changed"
    top_level = {entry.name for entry in root.iterdir()}
    notes: List[str] = []
    docs_dir = root / "wiki" / "docs"
    if not docs_dir.is_dir():
        return notes
    for doc in markdown_files(docs_dir):
        try:
            text = read_text_exact(doc)
        except (OSError, ValueError):
            continue
        if frontmatter.is_private(text):
            continue
        rel = doc.relative_to(root).as_posix()
        if changed:
            named = sorted({
                ref for ref, is_link in docrefs.path_references(text, top_level)
                if (root / ref).resolve() in changed or (is_link and (doc.parent / ref).resolve() in changed)
            })
            if named:
                notes.append(f"{rel} names {', '.join(named)}, which this task {verb}: check that the text still "
                             "describes it (nothing was edited)")
        boxes = docrefs.unticked_checkboxes(text)
        if boxes:
            notes.append(f"{rel} has {boxes} unticked checkbox(es): if the work is done, tick or remove them by hand")
    return notes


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
    data["active_in_other_worktrees"] = other_worktrees_active(root, data["path"])
    from . import evidence, verify

    data["evidence"] = evidence.summary(root, record)
    data["checks"] = verify.summary_line(root, record)
    return data


def _saved_text(handover: Dict[str, Any], path: str) -> str:
    """A saved text as :func:`localstate.shown` names it: this output is shared, the path holds the home folder."""
    place = f"{localstate.HANDOVER}/{Path(path).name}"
    return (f"lliki/{place} in the common Git directory" if str(handover["location"]).startswith("git ")
            else f"{localstate.STATE_DIRNAME}/{place}")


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
        "taken-over": f"  scratchpad: {task['id']} is active; the other worktree's unsaved scratchpad was copied in (possibly outdated, see the banner)",
        "cleared": "  scratchpad: active task cleared; recovery context saved locally",
    }
    if scratch["action"] in labels:
        lines.append(labels[scratch["action"]])
    handover = result["handover"]
    if handover["kept"]:
        lines.append(f"  other handover text {'would be kept' if result['dry_run'] else 'kept'} in: {_saved_text(handover, handover['kept'])}")
    if handover["others"]:
        more = len(handover["others"]) - 1
        lines.append(f"  restored the text with the latest edit time; other saved text: {_saved_text(handover, handover['others'][0])}"
                     + (f" (and {more} more beside it)" if more else ""))
    if result.get("switched"):
        lines.append(f"  suspended {result['switched']['standby']} first (--standby-current)")
    takeover = result.get("takeover")
    if takeover:
        lines.append(f"  taken over from: {takeover['from']} (unsaved; not verified here)")
        private = takeover.get("uncommitted_private", 0)
        if takeover["uncommitted"] is None:
            lines.append("  uncommitted there: unknown (Git did not answer); nothing was copied")
        elif takeover["uncommitted"] or private:
            names = takeover["uncommitted"] + ([_private_files(private)] if private else [])
            lines.append("  uncommitted there (listed, not copied): " + ", ".join(names))
        else:
            lines.append("  uncommitted there: none")
        if takeover["local_snapshot_kept"]:
            lines.append(f"  the saved handover of {task['id']} was not restored; the next save keeps both texts")
    for field, title in (("result", "Result"), ("validation", "Validation")):
        entry = (result.get("summary") or {}).get(field)
        if not entry:
            continue
        action = entry["action"]
        if action == "unchanged":
            lines.append(f"  summary: {title} section already matches (unchanged)")
        elif action == "updated":
            lines.append(f"  summary: {'would update' if result['dry_run'] else 'updated'} {title} section")
        elif action == "appended":
            lines.append(f"  summary: {'would add' if result['dry_run'] else 'added'} {title} section")
    written = result.get("completion")
    if written:
        lines.append(f"  evidence: {written['files']} changed file(s) since {written['start'][:12]}")
    for warning in result["warnings"]:
        lines.append(f"  WARNING: {warning}")
    for note in result.get("advisories") or []:
        lines.append(f"  NOTE: {note}")
    if result.get("review"):
        from . import changesummary

        lines += ["", "For the reviewer, to copy:", "", changesummary.render_review(result["review"])]
    return "\n".join(lines)
