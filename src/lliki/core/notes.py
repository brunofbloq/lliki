"""Notes operations over wiki/notes (list/show/append/search)."""
from __future__ import annotations

import glob
import os
import re
from datetime import date
from pathlib import Path
from typing import List, Optional, Sequence

from .. import JSON_SCHEMA_VERSION
from . import docappend, frontmatter
from .creation import CreateOptions, create as create_markdown
from .indexing import refresh_folder
from .fsutil import atomic_write, file_lock, read_text_exact, safe_join

NOTES_DIR = "wiki/notes"

def notes_dir(root: Path) -> Path:
    path = safe_join(root, NOTES_DIR, label="notes folder")
    if not path.is_dir():
        raise FileNotFoundError(f"Missing {NOTES_DIR} (run lliki init/update first)")
    return path


_BACKUP = re.compile(r"\.bak(?:\.|$)", re.IGNORECASE)  # name.bak.<stamp>.md, name.BAK.md, ...
_H1 = re.compile(r"^#[ \t]+(.+?)[ \t#]*$")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_PRIVATE_VALUES = {"true", "yes", "1"}


def is_note_file(path: Path) -> bool:
    """A user note: a regular ``*.md`` file directly in ``wiki/notes`` that is not
    a generated index, a hidden/temporary file or a backup copy."""
    name = path.name
    return (
        name.lower().endswith(".md")
        and not name.startswith(".")
        and not name.endswith("-index.md")
        and not _BACKUP.search(name)
        and not path.is_symlink()
        and path.is_file()
    )


def _first_h1(body: str) -> str:
    in_fence = False
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if not in_fence:
            match = _H1.match(line)
            if match:
                return match.group(1).strip()
    return ""


def _describe_note(root: Path, path: Path) -> dict:
    text = path.read_bytes().decode("utf-8", errors="replace").lstrip("\ufeff")
    front, body = frontmatter.split(text)
    data = frontmatter.parse(text) if front is not None else {}
    title = _first_h1(body) or frontmatter.scalar(data, "title").strip() or path.stem
    created = frontmatter.scalar(data, "created").strip()
    match = _DATE.match(created) or _DATE.match(path.stem)  # metadata first, then a date-prefixed file name
    updated = _DATE.match(frontmatter.scalar(data, "updated").strip())
    return {
        "path": path.relative_to(root).as_posix(),
        "name": path.stem,
        "filename": path.name,
        "title": title,
        "created": match.group(0) if match else None,
        "updated": updated.group(0) if updated else None,
        "tags": frontmatter.tag_list(data),
        "private": frontmatter.scalar(data, "private").strip().lower() in _PRIVATE_VALUES,
    }


def list_folder_documents(root: Path, folder_rel: str, *, tags: Sequence[str] = (), visibility: str = "all") -> dict:
    """Every user document directly in ``folder_rel`` (a ``wiki/<folder>``): indexed
    or not, private or not, read from the folder itself and never from its
    generated index. Read-only. Shared by ``notes list`` and ``explore list``.

    ``tags``: each must be present (case-insensitive). ``visibility``: ``all``,
    ``private`` or ``public``. Order is deterministic: creation date (undated
    first), then file name. Returns ``{"filter", "location", "count",
    "documents", "warnings"}``.
    """
    if visibility not in {"all", "private", "public"}:
        raise ValueError(f"Unknown visibility {visibility!r}; choose all, private or public")
    directory = safe_join(root, folder_rel, label="wiki folder")
    if not directory.is_dir():
        raise FileNotFoundError(f"Missing {folder_rel} (run lliki init/update first)")
    wanted = [tag.strip().lower() for tag in tags if tag and tag.strip()]
    entries: List[dict] = []
    warnings: List[str] = []
    for path in sorted(directory.glob("*")):
        if not is_note_file(path):
            continue
        try:
            entry = _describe_note(root, path)
        except OSError as exc:
            warnings.append(f"{path.relative_to(root).as_posix()}: unreadable ({exc.strerror or exc})")
            continue
        if visibility == "private" and not entry["private"]:
            continue
        if visibility == "public" and entry["private"]:
            continue
        have = {tag.lower() for tag in entry["tags"]}
        if any(tag not in have for tag in wanted):
            continue
        entries.append(entry)
    entries.sort(key=lambda e: (e["created"] or "", e["filename"].lower(), e["filename"]))
    return {
        "filter": {"tags": wanted, "visibility": visibility},
        "location": folder_rel + "/",
        "count": len(entries),
        "documents": entries,
        "warnings": warnings,
    }


def list_notes(root: Path, *, tags: Sequence[str] = (), visibility: str = "all") -> dict:
    """Every user note in ``wiki/notes`` (see :func:`list_folder_documents`)."""
    data = list_folder_documents(root, NOTES_DIR, tags=tags, visibility=visibility)
    return {
        "schema_version": JSON_SCHEMA_VERSION,
        "filter": data["filter"],
        "location": data["location"],
        "count": data["count"],
        "notes": data["documents"],
        "warnings": data["warnings"],
    }


def find_document(root: Path, query: str, folder: str = NOTES_DIR) -> Path:
    if folder == "wiki/tasks":
        from .tasks import find_task
        return find_task(root, query).path
    directory = notes_dir(root) if folder == NOTES_DIR else safe_join(root, folder, label="wiki folder")
    noun = "note" if folder == NOTES_DIR else "document"
    if query.lower().endswith(".md"):
        query = query[:-3]  # the file name printed by `notes list` works as well as the bare name
    if not query or "/" in query or "\\" in query or ".." in query or "\x00" in query or os.path.isabs(query):
        raise ValueError(f"Invalid {noun} name: {query!r} (use a {noun} name, not a path)")
    exact = directory / f"{query}.md"
    if exact.exists():
        if exact.is_symlink():
            raise ValueError(f"Refusing to use symlinked {noun}: {exact.name}")
        if folder != NOTES_DIR and not is_note_file(exact):
            raise ValueError(f"Invalid document: {query}")
        return exact
    matches = sorted(
        path
        for path in directory.glob(f"*{glob.escape(query)}*.md")
        if not path.name.endswith("-index.md") and not path.is_symlink()
        and (folder == NOTES_DIR or is_note_file(path))
    )
    if not matches:
        raise FileNotFoundError(f"No {noun} matching: {query}")
    if len(matches) > 1:
        names = ", ".join(path.stem for path in matches)
        raise ValueError(f"Ambiguous {noun} '{query}'; matches: {names}")
    return matches[0]


def show_note(root: Path, query: str) -> str:
    return find_document(root, query).read_text(encoding="utf-8")


def append_to_note(root: Path, query: str, content: str, *, heading: Optional[str] = None) -> str:
    return append_to_document(root, find_document(root, query), content, heading)


def append_to_document(root: Path, path: Path, content: str, heading: Optional[str]) -> str:
    if path.name.lower().endswith("-index.md"):
        raise ValueError(f"Refusing to append to a generated index: {path.name}")
    content = content.strip()
    with file_lock(path):
        _append_locked(path, content, heading)
    refresh_folder(root, path.parent)
    return path.relative_to(root).as_posix()


def _append_locked(path: Path, content: str, heading: Optional[str]) -> None:
    """The note-specific shaping of the text (a heading section, or bullets for
    plain text); the write itself is the shared byte-preserving append."""
    existing = read_text_exact(path)
    if path.parent.name != "notes":
        docappend.check_regions(existing, path.name)
        if "\x00" in existing:
            raise ValueError("Cannot append to a binary document")
        if heading is not None:
            docappend.heading_line(heading)
    if heading:
        title = heading.strip()
        block = f"## {title}\n\n{content}" if f"## {title}" not in existing else content
    elif content.startswith("#"):
        block = content
    else:
        block = "- " + content.replace("\n", "\n- ")
    atomic_write(path, docappend.append_to_text(existing, block, date.today()))


def search_notes(root: Path, term: str) -> List[dict]:
    lowered = term.lower()
    results: List[dict] = []
    for path in sorted(notes_dir(root).glob("*.md")):
        if path.name.endswith("-index.md"):
            continue
        name_hit = lowered in path.stem.lower()
        lines = [
            f"{number}: {line.strip()}"
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
            if lowered in line.lower()
        ]
        if name_hit or lines:
            results.append({"path": path.relative_to(root).as_posix(), "matches": lines[:10]})
    return results


def new_note(root: Path, title: str, tags: Optional[list[str]] = None, dry_run: bool = False) -> dict:
    return create_markdown(root, CreateOptions(kind="note", text=title, tags=tags, dry_run=dry_run))
