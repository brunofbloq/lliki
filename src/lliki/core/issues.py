"""Known issues: ``wiki/tasks/known-issues.md`` (DEC-052, DEC-057, DEC-059).

One list of open issues, as level-2 entries (``## KI-001: Title``) followed by a
bullet list of bold labels. The file is parsed with the scanner of
:mod:`lliki.core.records`, so headings inside fenced code or HTML comments (the
template entry) are never entries. Unlike decisions and lessons the list is not
append-only: :func:`resolve` deletes an entry after writing the fix to a task. A
number is not used again while any task, or the list of another worktree, names it.
"""
from __future__ import annotations

import os
import re
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import JSON_SCHEMA_VERSION
from . import patching, records
from .docappend import append_to_text, touch_updated
from .fsutil import NotRegularFile, atomic_write, file_lock, markdown_files, read_regular_bytes, read_text_exact
from .gitinfo import linked_worktrees
from .tasks import TaskRecord, canonical_status, find_task, load_tasks, shared_link

ISSUE = records.RecordKind(
    "issue", "issues", "KI", "wiki/tasks/known-issues.md",
    ("Found in", "Impact", "Reproduce", "Workaround"),
    (("Impact", "impact"), ("Reproduce", "reproduce"), ("Workaround", "workaround")),
)
_REFERENCE = re.compile(r"\bKI-(\d{1,4})\b")


def references(text: str) -> List[str]:
    """Issue ids named in ``text`` outside fenced code and HTML comments, in order, deduplicated."""
    scanned = records.scan(text)
    found: List[str] = []
    for line in (line for line, outside in zip(scanned.visible, scanned.structural) if outside):
        for match in _REFERENCE.finditer(line):
            ident = ISSUE.format_id(int(match.group(1)))
            if ident not in found:
                found.append(ident)
    return found


def unresolved(text: str) -> List[str]:
    """:func:`references` without the issues ``text`` itself records as resolved (:func:`resolve`)."""
    done = {ISSUE.format_id(int(number)) for number in re.findall(r"^- Resolved KI-(\d{1,4}):", text, re.MULTILINE)}
    return [ident for ident in references(text) if ident not in done]


UNREADABLE = f"{ISSUE.path} cannot be read, so open issues may be missing here"


def readable(root: Path) -> bool:
    """False when the list is there and :func:`read_entries` is empty only because nobody can read it."""
    path = root / ISSUE.path
    try:
        read_regular_bytes(path).decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return not os.path.lexists(path)
    return not path.is_symlink()


def read_entries(root: Path) -> List["tuple[records.Entry, str]"]:
    """``(entry, text)`` for every listed issue; empty when the file is missing,
    is not a regular file, or is not readable UTF-8."""
    path = root / ISSUE.path
    if path.is_symlink() or not path.is_file():
        return []
    try:
        text = read_regular_bytes(path).decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    scanned = records.scan(text)
    return [(entry, "\n".join(scanned.visible[entry.start:entry.end]).strip("\n"))
            for entry in records.parse_entries(ISSUE, scanned)]


# ----------------------------------------------------------------- new/resolve

OWNER_FIELD = "Task"
_OPEN_STATUSES = ("planned", "active", "standby", "blocked")


def _highest_used(root: Path) -> int:
    """The highest issue number named in a task file here, or listed in another worktree.
    A file that cannot be read stops the command: a number that only it names would be given twice."""
    texts: List[str] = []
    paths = [(path, "") for path in markdown_files(root / "wiki" / "tasks")]
    paths += [(tree / ISSUE.path, f" in the worktree {tree.name}") for tree in linked_worktrees(root)]
    for path, where in paths:
        if path.is_symlink() or path.is_dir() or not path.exists():
            continue
        try:
            texts.append(read_regular_bytes(path).decode("utf-8", errors="replace"))
        except OSError as exc:
            reason = exc if isinstance(exc, NotRegularFile) else f"a file in wiki/tasks cannot be read ({exc.strerror})"
            raise records.RecordError(f"No issue number can be given{where}: {reason}") from exc
    return max((int(ident.split("-")[1]) for text in texts for ident in references(text)), default=0)


def create(root: Path, *, title: str, found_in: Optional[str] = None, impact: Optional[str] = None,
           reproduce: Optional[str] = None, workaround: Optional[str] = None, body: Optional[str] = None,
           dry_run: bool = False, today: Optional[date] = None) -> Dict[str, Any]:
    """Add a confirmed issue. It needs a way to reproduce it, so the list cannot fill with guesses."""
    known = records.parse_body(ISSUE, body)[0] if body and body.strip() else {}
    if not (reproduce or known.get("Reproduce") or "").strip():
        raise records.RecordError("Give --reproduce: the command or steps that show the issue (only confirmed issues are listed)")
    values = {"Impact": impact or "", "Reproduce": reproduce or "", "Workaround": workaround or ""}
    if found_in:
        values["Found in"] = f"{shared_link(find_task(root, found_in))} ({(today or date.today()).isoformat()})"
    return records.create_record(root, ISSUE, title=title, values=values, body=body, dry_run=dry_run,
                                 today=today, used=_highest_used(root))


def owner(root: Path, entry: "records.Entry") -> Optional[TaskRecord]:
    """The task that works on the issue, or ``None``."""
    match = re.search(r"\[\[tasks/([^\]|#]+)", entry.field(OWNER_FIELD))
    if not match:
        return None
    return next((task for task in load_tasks(root) if task.path.stem == match.group(1)), None)


def owned_by(root: Path, record: TaskRecord) -> List["records.Entry"]:
    """Listed issues whose ``Task`` field names ``record``."""
    return [entry for entry, _ in read_entries(root)
            if f"[[tasks/{record.path.stem}]]" in entry.field(OWNER_FIELD)]


def check_unowned(root: Path, ref: str) -> "records.Entry":
    """The issue ``ref``, refused when an unfinished task already works on it."""
    entry = records._find_entry(records.load(root, ISSUE), ref)
    current = owner(root, entry)
    if current is not None and canonical_status(current.status) in _OPEN_STATUSES:
        raise records.RecordError(f"{entry.id} already has a task: {current.task_id} ({current.status})")
    return entry


def assign(root: Path, ref: str, task_path: Path) -> None:
    """Write ``- **Task:** [[tasks/...]]`` in the entry, replacing an earlier one."""
    path = root / ISSUE.path
    line = f"- **{OWNER_FIELD}:** [[tasks/{task_path.stem}]]"
    with file_lock(path):
        loaded = records.load(root, ISSUE)
        records._check_markers(loaded)
        entry = records._find_entry(loaded, ref)
        lines = loaded.text.split("\n")
        ending = "\r" if lines[entry.start].endswith("\r") else ""
        old = next((i for i in range(entry.start + 1, entry.end)
                    if re.match(rf"^[-*][ \t]+\*\*{OWNER_FIELD}:?\*\*", lines[i])), None)
        if old is not None:
            lines[old] = line + ending
        else:
            if entry.end == len(lines):  # the last line has no newline yet
                lines[entry.end - 1] += ending
                ending = ""
            lines.insert(entry.end, line + ending)
        atomic_write(path, "\n".join(lines))


def _without(text: str, entry: "records.Entry") -> str:
    lines = text.split("\n")
    end = entry.end
    while end < len(lines) and not lines[end].strip():
        end += 1
    if end == len(lines):  # keep the final newline
        return "\n".join(lines[:entry.start]).rstrip("\r\n") + ("\r\n" if lines[entry.start].endswith("\r") else "\n")
    return "\n".join(lines[:entry.start] + lines[end:])


def _with_result(text: str, note: str, today: date) -> str:
    """``note`` at the end of the task's Result section, or in a new one."""
    from .lifecycle import _locate_section

    located = _locate_section(text, "Result")
    if located is None:
        return append_to_text(text, f"## Result\n\n{note}", today)
    newline = patching.detect_newline(text)
    start, end = located
    body = text[start:end].rstrip()
    joined = newline if body.rsplit("\n", 1)[-1].startswith("- ") else newline * 2
    head = text[:start].rstrip("\r\n") if not body.strip() else text[:start] + body
    tail = text[end:]
    return touch_updated(head + joined + note + newline + (newline + tail if tail else ""), today)


def resolve(root: Path, ref: str, task: str, *, note: Optional[str] = None, dry_run: bool = False,
            today: Optional[date] = None) -> Dict[str, Any]:
    """Record the fix in ``task``, then delete the entry (that order: a stop in
    between leaves the issue listed, never lost)."""
    from . import verify

    today = today or date.today()
    record = find_task(root, task)
    path = root / ISSUE.path
    if note is not None:
        note = records._one_line(note, "--note")
        records._check_text("--note", note)
    warnings: List[str] = []
    states = verify.status(root, record)
    counts = states["counts"]
    if not states["checks"]:
        warnings.append(f"{record.task_id} has no recorded check on this machine, so nothing here shows that the fix works")
    elif counts["failed"] or counts["outdated"]:
        warnings.append(f"{record.task_id} has {counts['failed']} failed and {counts['outdated']} outdated check(s)")
    with file_lock(path), file_lock(record.path):
        loaded = records.load(root, ISSUE)
        entry = records._find_entry(loaded, ref)
        records._check_markers(loaded)
        try:
            patching.check(read_text_exact(record.path), record.path.relative_to(root).as_posix())
        except patching.DamagedMarkers as exc:
            raise records.RecordError(str(exc)) from None
        line = f"- Resolved {entry.id}: {entry.title}" + (f" ({note})" if note else "")
        if not dry_run:
            atomic_write(record.path, _with_result(read_text_exact(record.path), line, today))
            atomic_write(path, _without(loaded.text, entry))
    return {
        "schema_version": JSON_SCHEMA_VERSION, "ok": True, "command": "issues resolve", "id": entry.id,
        "title": entry.title, "task": record.task_id, "path": ISSUE.path, "recorded_in": record.path.relative_to(root).as_posix(),
        "dry_run": dry_run, "warnings": warnings,
    }
