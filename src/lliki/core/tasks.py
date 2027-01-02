from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .frontmatter import is_private, legacy_block
from .fsutil import PathSafetyError, is_markdown, markdown_files, move_no_clobber, read_regular_bytes, read_regular_text, read_text_exact

SUPPORTED_STATUSES = {
    "active",
    "in-progress",
    "in_progress",
    "blocked",
    "standby",
    "planned",
    "todo",
    "backlog",
    "completed",
    "done",
    "cancelled",
    "canceled",
}
# Canonical lifecycle statuses (LLIKI-073); legacy aliases stay readable.
CANONICAL_STATUSES = ("planned", "active", "standby", "blocked", "completed", "cancelled")
FINISHED_STATUSES = ("completed", "cancelled")
STATUS_ALIASES = {
    "todo": "planned",
    "backlog": "planned",
    "in-progress": "active",
    "in_progress": "active",
    "done": "completed",
    "canceled": "cancelled",
}
# Non-task files that live in wiki/tasks/.
IGNORED_TASK_FILENAMES = {"scratchpad.md", "resume.md", "dashboard.md", "tasks-index.md", "known-issues.md"}
TASK_BACKUP_DIRNAME = ".backup"


@dataclass(frozen=True)
class TaskRecord:
    path: Path
    task_id: str
    title: str
    status: str
    priority: str
    updated: str
    private: bool = False

    @property
    def link(self) -> str:
        title = self.title
        if "[" in title or "]" in title:
            title = title.translate(str.maketrans("[]|#", "    ")).strip()
            if not title:
                return f"[[tasks/{self.path.stem}|{self.task_id}]]"
        return f"[[tasks/{self.path.stem}|{self.task_id} - {title}]]"


def parse_frontmatter(path: Path) -> Optional[TaskRecord]:
    text = read_regular_text(path)
    return parse_task_text(path, text)


def parse_task_text(path: Path, text: str) -> Optional[TaskRecord]:
    block = legacy_block(text)
    if block is None:
        return None
    data: Dict[str, str] = {}
    for line in block.splitlines():
        key, sep, value = line.partition(":")
        if sep:
            data[key.strip()] = value.strip().strip('"').strip("'")
    task_id = data.get("id", path.stem)
    title = data.get("title", path.stem.replace("-", " ").title())
    status = data.get("status", "planned").lower()
    return TaskRecord(
        path=path,
        task_id=task_id,
        title=title,
        status=status,
        priority=data.get("priority", "normal").lower(),
        updated=data.get("updated", ""),
        private=is_private(text),
    )


def canonical_status(value: str) -> str:
    """Canonical status for a raw ``status`` value. Unknown values are returned
    normalised but unchanged, so callers can report them."""
    key = (value or "").strip().lower().replace(" ", "-") or "planned"
    return STATUS_ALIASES.get(key, key)


class TaskFileError(ValueError):
    """The task file cannot be read now, or it holds another task. The text names no path."""


def read_task(record: TaskRecord) -> Tuple[TaskRecord, str]:
    """The task as its file is now, and the text of that one reading. What a command shows of a task
    file, and whether it may, come from the same reading: the file can change at any time (DEC-087)."""
    try:
        text = read_text_exact(record.path)
    except (OSError, ValueError):
        raise TaskFileError(f"the task file of {shown_id(record)} cannot be read") from None
    return same_task(record, text), text


def same_task(record: TaskRecord, text: str) -> TaskRecord:
    """The task that ``text``, a reading of the file of ``record``, describes."""
    now = parse_task_text(record.path, text.replace("\r\n", "\n").replace("\r", "\n"))
    if now is None or now.task_id != record.task_id:
        raise TaskFileError(f"the file of {shown_id(record)} does not hold that task any more")
    return now


class TaskLookupError(ValueError):
    """The task reference matches no task, or more than one."""


class NoActiveTask(TaskLookupError):
    """The scratchpad does not name exactly one task; ``reason`` says why."""

    def __init__(self, reason: str, marked: str = "") -> None:
        also = f" Marked active: {marked}." if marked else ""
        super().__init__(f"No active task: {reason}. Give a task id.{also}")
        self.reason = reason


def _no_wiki_note(root: Path) -> str:
    return "" if (root / "wiki").is_dir() else " (no wiki folder found here; run `lliki init`, or use --root)"


def find_task(root: Path, reference: str, *, candidate: Optional[TaskRecord] = None) -> TaskRecord:
    """Resolve a task by id (case-insensitive), file stem or repository path.

    Duplicate ids are reported, never guessed.
    """
    ref = (reference or "").strip().strip('"').replace("\\", "/")
    if not ref:
        raise TaskLookupError("Give a task id, e.g. TASK-042")
    if "/" in ref:
        for record in load_tasks(root):
            if record.path.relative_to(root).as_posix() == ref:
                return record
        raise TaskLookupError(f"No such task path: {reference}{_no_wiki_note(root)}")
    wanted = ref.lower()
    if wanted.endswith(".md"):
        wanted = wanted[:-3]
    records = load_tasks(root)
    if candidate is not None:
        if not _is_task_candidate(candidate.path) or not is_markdown(candidate.path):
            raise TaskLookupError(f"Not a task filename: {candidate.path.name}")
        records.append(candidate)
    matches = [
        record for record in records
        if record.task_id.lower() == wanted or record.path.stem.lower() == wanted
    ]
    if not matches:
        raise TaskLookupError(f"No such task: {reference}{_no_wiki_note(root)}")
    if len(matches) > 1:
        paths = ", ".join(sorted(m.path.relative_to(root).as_posix() for m in matches))
        raise TaskLookupError(f"Task id {reference} is ambiguous ({paths}); use the file name")
    return matches[0]


def _is_task_candidate(path: Path) -> bool:
    return (
        path.name not in IGNORED_TASK_FILENAMES
        and not path.name.endswith("-index.md")
        and ".backup" not in path.parts
        and ".bak." not in path.name
    )


def load_tasks(root: Path) -> List[TaskRecord]:
    task_dir = root / "wiki" / "tasks"
    if not task_dir.exists():
        return []
    records: List[TaskRecord] = []
    for path in markdown_files(task_dir):
        # A folder or a dangling link is no task record. A FIFO or a device stops the command, like
        # an unreadable file: its record would be missing from the result.
        if not _is_task_candidate(path) or path.is_dir() or not path.exists():
            continue
        record = parse_frontmatter(path)
        if record:
            records.append(record)
    priority_order = {"critical": 0, "high": 1, "normal": 2, "low": 3}
    return sorted(records, key=lambda r: (priority_order.get(r.priority, 9), r.task_id))


def active_task_record(root: Path) -> Optional[TaskRecord]:
    """The task referenced by the scratchpad, if any. Never inferred from
    priority or filename."""
    from .context import scratchpad_route

    mode, active_target = scratchpad_route(root)
    if mode != "resume" or not active_target:
        return None
    return parse_frontmatter(root / active_target)


def shown_id(record: TaskRecord) -> str:
    """The task id. A private task without one is known by its file name, which repeats the title."""
    if record.task_id != record.path.stem or not record.private:
        return record.task_id
    match = re.match(r"[A-Za-z]+-\d+(?![A-Za-z0-9])", record.task_id)
    return match.group(0) if match else "TASK"


def shown_path(root: Path, relative: str) -> str:
    """The path of a task file, or only the id of a private one."""
    try:
        record = parse_frontmatter(root / relative)
    except (OSError, ValueError):
        record = None
    if record is None:  # not readable as a task: the name says nothing about its privacy
        match = re.match(r"[A-Za-z]+-\d+(?![A-Za-z0-9])", Path(relative).stem)
        return match.group(0) if match else "TASK"
    return shown_id(record) if record.private else relative


def shared_link(record: TaskRecord) -> str:
    """How a shared file names the task: a link, or only the id of a private one (DEC-074)."""
    return shown_id(record) if record.private else f"[[tasks/{record.path.stem}]]"


def task_label(record: TaskRecord) -> str:
    """``TASK-042  Title``, or ``TASK-042  [private]``."""
    return f"{shown_id(record)}  " + ("[private]" if record.private else record.title)


def active_task_ids(root: Path, limit: int = 10) -> str:
    """Ids of the tasks whose status is active, to choose from. Never used to pick one."""
    try:
        ids = [shown_id(record) for record in load_tasks(root) if canonical_status(record.status) == "active"]
    except (OSError, ValueError):
        return ""
    more = f" and {len(ids) - limit} more" if len(ids) > limit else ""
    return ", ".join(ids[:limit]) + more


def require_active_task(root: Path) -> TaskRecord:
    """The one task this worktree's scratchpad names, or :class:`NoActiveTask`."""
    from .context import scratchpad_problem

    if not (root / "wiki").is_dir():
        raise NoActiveTask("no wiki folder found here; run `lliki init`, or use --root")
    reason = scratchpad_problem(root)
    if reason is None:
        try:
            record = active_task_record(root)
        except (OSError, ValueError):
            record = None
        if record is not None and _is_task_candidate(record.path):
            return record
        reason = "the file that wiki/tasks/scratchpad.md names cannot be read as a task"
    raise NoActiveTask(reason, active_task_ids(root))


def migrate_task_backups(task_dir: Path, *, dry_run: bool = False) -> list[str]:
    moved: list[str] = []
    if not task_dir.exists():
        return moved
    backup_dir = task_dir / TASK_BACKUP_DIRNAME
    for path in sorted(task_dir.glob("*.md.bak.*")):
        destination = backup_dir / path.name
        moved.append(destination.as_posix())
        if dry_run:
            continue
        if path.is_symlink():
            raise PathSafetyError(f"Refusing to migrate symlink: {path}")
        backup_dir.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            if read_regular_bytes(destination) == read_regular_bytes(path):
                path.unlink()
                continue
            raise FileExistsError(f"Refusing to overwrite existing backup: {destination}")
        move_no_clobber(path, destination)
    return moved
