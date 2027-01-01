"""Shared discovery and metadata model for wiki knowledge documents.

Used by ``lliki search``, ``lliki doctor --stale`` and ``lliki doc``; WP05
(context export) builds on ``selection_policy``. Read-only and deterministic:
no file modification dates, no inference, stdlib only.

Excluded from discovery, always: ``wiki/raw`` (private imported evidence,
DEC-022), ``wiki/templates``, ``wiki/docs/examples`` (copyable fixtures with
their own nested wiki), hidden and ``.backup`` folders, backup files,
symlinks and the local scratchpad. Private documents (``private: true``) are
excluded unless ``include_private`` is set.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from . import frontmatter
from .fsutil import NotRegularFile, is_markdown, read_regular_bytes
from .indexing import RAW_FOLDER, is_examples_path, is_index_file, is_private_document
from .tasks import IGNORED_TASK_FILENAMES

SCOPES = ("docs", "notes", "tasks", "exploratory", "decisions", "lessons", "wiki", "index")
DEFAULT_SCOPES = tuple(name for name in SCOPES if name != "index")
SCOPE_ALIASES = {
    "doc": "docs", "documentation": "docs", "note": "notes", "task": "tasks",
    "explore": "exploratory", "decision": "decisions", "lesson": "lessons",
    "indexes": "index",
}
REVISION_STATUSES = ("current", "stale", "revision-needed")
UNSPECIFIED = "unspecified"
MAX_BYTES = 2 * 1024 * 1024  # larger files are skipped with a warning

_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")


class KnowledgeError(ValueError):
    """Invalid user input (unknown scope, bad revision status)."""


def normalize_scopes(values: Optional[Iterable[str]]) -> Tuple[str, ...]:
    if not values:
        return DEFAULT_SCOPES
    chosen: List[str] = []
    for value in values:
        for part in str(value).split(","):
            name = part.strip().lower()
            if not name:
                continue
            name = SCOPE_ALIASES.get(name, name)
            if name not in SCOPES:
                raise KnowledgeError(f"Unknown scope {part.strip()!r}; choose from: {', '.join(SCOPES)}")
            if name not in chosen:
                chosen.append(name)
    return tuple(chosen) or DEFAULT_SCOPES


def normalize_revision_statuses(values: Optional[Iterable[str]]) -> Tuple[str, ...]:
    chosen: List[str] = []
    for value in values or ():
        for part in str(value).split(","):
            name = part.strip().lower().replace("_", "-")
            if not name:
                continue
            if name not in REVISION_STATUSES + (UNSPECIFIED,):
                raise KnowledgeError(
                    f"Unknown revision status {part.strip()!r}; choose from: "
                    f"{', '.join(REVISION_STATUSES + (UNSPECIFIED,))}"
                )
            if name not in chosen:
                chosen.append(name)
    return tuple(chosen)


@dataclass
class Revision:
    status: str  # current | stale | revision-needed | unspecified
    reason: str = ""
    last_reviewed: str = ""
    updated: str = ""
    invalid: str = ""  # raw value of an unrecognised revision_status (treated as unspecified)

    def as_dict(self) -> Dict[str, str]:
        return {
            "status": self.status,
            "reason": self.reason,
            "last_reviewed": self.last_reviewed,
            "updated": self.updated,
        }


def revision_from(front: Dict[str, frontmatter.Value]) -> Revision:
    raw = frontmatter.scalar(front, "revision_status").strip().lower().replace("_", "-")
    status, invalid = UNSPECIFIED, ""
    if raw in REVISION_STATUSES:
        status = raw
    elif raw:
        invalid = frontmatter.scalar(front, "revision_status").strip()
    return Revision(
        status=status,
        reason=frontmatter.scalar(front, "revision_reason"),
        last_reviewed=frontmatter.scalar(front, "last_reviewed"),
        updated=frontmatter.scalar(front, "updated"),
        invalid=invalid,
    )


def selection_policy(status: str, *, explicit: bool = False) -> Dict[str, object]:
    """Context-selection policy for a revision status (roadmap 1.8).

    current: eligible. unspecified: eligible, validity not guaranteed.
    revision-needed: eligible with a warning. stale: excluded from automatic
    selection; returned, with a warning, only when explicitly requested.
    """
    if status == "stale":
        return {
            "eligible": explicit,
            "guaranteed": False,
            "warning": "stale knowledge: may be outdated" if explicit else None,
        }
    if status == "revision-needed":
        return {"eligible": True, "guaranteed": False, "warning": "revision needed: verify before relying on it"}
    if status == UNSPECIFIED:
        return {"eligible": True, "guaranteed": False, "warning": None}
    return {"eligible": True, "guaranteed": True, "warning": None}


@dataclass
class KnowledgeDocument:
    path: Path
    rel: str  # posix path relative to the repository root
    scope: str
    text: str
    front: Dict[str, frontmatter.Value]
    title: str
    tags: List[str]
    private: bool
    revision: Revision
    body_offset: int = 0  # number of lines occupied by front matter
    lines: List[str] = field(default_factory=list)

    @property
    def doc_id(self) -> str:
        return frontmatter.scalar(self.front, "id")

    @property
    def doc_type(self) -> str:
        return frontmatter.scalar(self.front, "type")

    @property
    def status(self) -> str:
        return frontmatter.scalar(self.front, "status")


def scope_of(wiki: Path, path: Path) -> str:
    parts = path.relative_to(wiki).parts
    if is_index_file(path):
        return "index"
    if len(parts) == 1:
        if path.name == "decisions.md":
            return "decisions"
        if path.name == "lessons_learned.md":
            return "lessons"
        return "wiki"
    first = parts[0]
    return first if first in {"docs", "notes", "tasks", "exploratory"} else "wiki"


def _title_of(front: Dict[str, frontmatter.Value], body: str, stem: str) -> str:
    title = frontmatter.scalar(front, "title").strip()
    if title:
        return title
    for line in body.split("\n"):
        match = _HEADING.match(line.rstrip("\r"))
        if match:
            return match.group(1).strip()
    return stem


def load_document(root: Path, path: Path, scope: str, text: str) -> KnowledgeDocument:
    text = text.lstrip("\ufeff")
    front = frontmatter.parse(text)
    block = frontmatter.locate(text)
    body = text[block.end:] if block else text
    offset = text[:block.end].count("\n") if block else 0
    return KnowledgeDocument(
        path=path,
        rel=path.relative_to(root).as_posix(),
        scope=scope,
        text=text,
        front=front,
        title=_title_of(front, body, path.stem),
        tags=frontmatter.tag_list(front),
        private=frontmatter.is_private(text),
        revision=revision_from(front),
        body_offset=offset,
        lines=text.split("\n"),
    )


def iter_markdown(root: Path) -> List[Tuple[Path, str]]:
    """``(path, scope)`` of every candidate wiki Markdown file, sorted by path."""
    wiki = root / "wiki"
    found: List[Tuple[Path, str]] = []
    if not wiki.is_dir() or wiki.is_symlink():
        return found
    for current, dirs, files in os.walk(wiki):
        here = Path(current)
        top = here.relative_to(wiki).parts[:1]
        dirs[:] = sorted(
            name for name in dirs
            if not name.startswith(".")
            and name != ".backup"
            and not (here == wiki and name in {"templates", RAW_FOLDER})
            and not (here / name).is_symlink()
            and not is_examples_path(wiki, here / name)
        )
        for name in sorted(files):
            path = here / name
            if not is_markdown(name) or ".bak." in name or path.is_symlink():
                continue
            if top == ("tasks",) and here.name == "tasks" and name in IGNORED_TASK_FILENAMES and not name.endswith("-index.md"):
                continue  # scratchpad and retired local task state
            found.append((path, scope_of(wiki, path)))
    return sorted(found, key=lambda item: item[0].relative_to(root).as_posix())


def discover(
    root: Path,
    scopes: Optional[Sequence[str]] = None,
    *,
    include_private: bool = False,
    name_private: Optional[bool] = None,
) -> Tuple[List[KnowledgeDocument], List[str]]:
    """Load documents in ``scopes`` (default: every scope except ``index``).

    Returns ``(documents, warnings)``; unreadable, non-UTF-8 and oversized
    files are skipped with a warning (never read partially, never modified).
    A warning names a private file only with ``name_private`` (default: ``include_private``).
    """
    if name_private is None:
        name_private = include_private
    wanted = set(normalize_scopes(scopes))
    documents: List[KnowledgeDocument] = []
    warnings: List[str] = []

    def skip(path: Path, rel: str, why: str) -> None:
        if name_private or not is_private_document(path):
            warnings.append(f"skipped {rel}: {why}")

    for path, scope in iter_markdown(root):
        if scope not in wanted:
            continue
        rel = path.relative_to(root).as_posix()
        try:
            if path.stat().st_size > MAX_BYTES:
                skip(path, rel, f"larger than {MAX_BYTES // 1024} KiB")
                continue
            text = read_regular_bytes(path).decode("utf-8")
        except UnicodeDecodeError:
            skip(path, rel, "not valid UTF-8")
            continue
        except NotRegularFile as exc:  # also without name_private: `shown` hides a private name
            warnings.append(f"skipped {exc.shown.relative_to(root).as_posix()}: {exc.advice}")
            continue
        except OSError as exc:
            skip(path, rel, str(exc.strerror or exc))
            continue
        document = load_document(root, path, scope, text)
        if document.private and not include_private:
            continue
        documents.append(document)
    return documents, warnings
