from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict

from .fences import level_two, scan, unread
from .fsutil import NotRegularFile, is_markdown, open_regular, read_regular_text
from .indexing import iter_wiki_dirs
from .paths import (
    DOCS_INDEX_RELATIVE_PATH,
    EXPLORATORY_INDEX_RELATIVE_PATH,
    NOTES_INDEX_RELATIVE_PATH,
    SCRATCHPAD_RELATIVE_PATH,
    TASKS_INDEX_RELATIVE_PATH,
    WIKI_INDEX_RELATIVE_PATH,
    index_name_for,
    scratchpad_path,
)

_TASK_FILE = re.compile(r"^- \*\*File:\*\*\s*`([^`]+)`\s*$", re.MULTILINE)
_NO_ACTIVE = re.compile(r"^\s*No active task\.\s*$", re.MULTILINE | re.IGNORECASE)

# The sections of the scratchpad: the text below one of them ends at the next.
SCRATCHPAD_SECTIONS = ("task", "current state", "next action", "blocker")

_CORE_COLLECTIONS = {
    "tasks": TASKS_INDEX_RELATIVE_PATH,
    "docs": DOCS_INDEX_RELATIVE_PATH,
    "exploratory": EXPLORATORY_INDEX_RELATIVE_PATH,
    "notes": NOTES_INDEX_RELATIVE_PATH,
}


def _section_text(text: str, heading: str) -> str | None:
    matches = level_two(text)
    for index, match in enumerate(matches):
        if match.title.lower() != heading.lower():
            continue
        start = match.end
        end = matches[index + 1].start if index + 1 < len(matches) else len(text)
        return text[start:end].strip()
    return None


def scratchpad_route(root: Path) -> tuple[str, str | None]:
    scratchpad = scratchpad_path(root)
    if not scratchpad.exists():
        return "new-work", None
    try:
        text = read_regular_text(scratchpad)
    except (UnicodeDecodeError, OSError):
        return "new-work", None
    task_section = _section_text(text, "Task")
    if not task_section or _NO_ACTIVE.search(task_section):
        return "new-work", None
    match = _TASK_FILE.search(task_section)
    if not match:
        return "new-work", None
    value = match.group(1).strip().replace("\\", "/")
    if not value.startswith("wiki/tasks/") or not is_markdown(value):
        return "new-work", None
    task_path = root / value
    if not task_path.exists():
        return "new-work", None
    return "resume", value


def _not_regular(path: Path) -> "str | None":
    try:
        open_regular(path).close()
    except NotRegularFile as exc:
        return str(exc)
    except OSError:
        pass
    return None


def not_regular_scratchpad(root: Path) -> "str | None":
    """What to do about a scratchpad that is a FIFO, a device or a folder; ``None`` for any other.
    :func:`scratchpad_route` treats it like an unreadable one, so a command that goes on says this."""
    return _not_regular(scratchpad_path(root))


def scratchpad_problem(root: Path) -> "str | None":
    """Why the scratchpad does not name exactly one task file, or ``None`` when it does.

    Stricter than :func:`scratchpad_route`, which only chooses what to read: a command
    that acts on the task must not pick one of several. The reason leaves the file names
    out, because they repeat the titles of private tasks."""
    scratchpad = scratchpad_path(root)
    if not scratchpad.exists():
        return f"{SCRATCHPAD_RELATIVE_PATH} does not exist"
    try:
        text = read_regular_text(scratchpad)
    except NotRegularFile as exc:
        return str(exc)
    except (UnicodeDecodeError, OSError):
        return f"{SCRATCHPAD_RELATIVE_PATH} cannot be read"
    named = sorted({value for part in re.split(r"(?m)^(?=##\s)", text) for value in _TASK_FILE.findall(_section_text(part, "Task") or "")})
    if len(named) > 1:
        return f"{SCRATCHPAD_RELATIVE_PATH} names more than one task"
    mode, target = scratchpad_route(root)
    if mode == "resume" and target and Path(target).parent.as_posix() == "wiki/tasks" and (root / target).is_file():
        return None
    if mode == "resume" and target and _not_regular(root / target):
        return _not_regular(root / target)
    hidden = unread(scan(text, comments=True), "Task")
    if hidden:
        return f"the Task section of {SCRATCHPAD_RELATIVE_PATH} cannot be read: {hidden.reason}"
    if named and not _NO_ACTIVE.search(_section_text(text, "Task") or ""):
        return f"{SCRATCHPAD_RELATIVE_PATH} names a file that is not a task here"
    return f"{SCRATCHPAD_RELATIVE_PATH} names no task"


def discover_collections(root: Path) -> Dict[str, str]:
    """Named folder indexes under wiki/, recursively. Custom folders appear
    automatically; the shared traversal skips excluded trees (hidden/backup,
    templates, raw, ``docs/examples`` fixtures and symlinks)."""
    collections: Dict[str, str] = {}
    wiki = root / "wiki"
    if not wiki.is_dir():
        return collections
    for directory in iter_wiki_dirs(wiki):
        if directory == wiki:
            continue
        name = "/".join(directory.relative_to(wiki).as_posix().split("/"))
        candidate = directory / index_name_for(directory)
        if candidate.exists():
            collections[name] = candidate.relative_to(root).as_posix()
    return collections


def context_routes(root: Path) -> Dict[str, Any]:
    def exists(relative: str) -> "str | None":
        return relative if (root / relative).exists() else None

    mode, active_target = scratchpad_route(root)
    collections = discover_collections(root)
    routes = {
        "mode": mode,
        "entry": exists(WIKI_INDEX_RELATIVE_PATH),
        "scratchpad": exists(SCRATCHPAD_RELATIVE_PATH),
        "active_task": active_target,
        "decisions": exists("wiki/decisions.md"),
        "lessons": exists("wiki/lessons_learned.md"),
        "collections": collections,
    }
    for key in _CORE_COLLECTIONS:
        routes[key] = collections.get(key) or exists(_CORE_COLLECTIONS[key])
    return routes
