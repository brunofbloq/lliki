"""Shared document factory for lliki task/notes/explore creation commands.

Deterministic: slug, dates, front matter, template rendering, safe creation,
parent folder index refresh. No LLM.
"""
from __future__ import annotations

import os
import re
from datetime import date
from pathlib import Path
from typing import Optional

from .indexing import refresh_folder
from .fsutil import atomic_write, file_lock, safe_join
from .resources import read_template
from .tasks import load_tasks

KINDS = {
    "task": {"folder": "tasks", "template": "content/task.md"},
    "note": {"folder": "notes", "template": "content/note.md"},
    "exploratory": {"folder": "exploratory", "template": "content/exploratory.md"},
}

_SLUG_STRIP = re.compile(r"[^a-z0-9]+")


def slugify(title: str) -> str:
    slug = _SLUG_STRIP.sub("-", title.lower()).strip("-")
    if not slug:
        raise ValueError(f"Title produces an empty slug: {title!r}")
    return slug


_DOC_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def next_task_id(root: Path, prefix: str = "LLIKI") -> str:
    """Next free ``<prefix>-NNN`` id.

    Considers both front-matter ids and file-name prefixes (including
    duplicates), so an id is never reused even when metadata and file name
    disagree. Callers that create documents must hold the creation lock.
    """
    numbers = []
    pattern = re.compile(rf"^{re.escape(prefix)}-(\d+)")
    for task in load_tasks(root):
        for candidate in (task.task_id, task.path.stem):
            match = pattern.match(candidate)
            if match:
                numbers.append(int(match.group(1)))
    return f"{prefix}-{(max(numbers) + 1) if numbers else 1:03d}"


def _render(kind: str, template: str, doc_id: str, title: str, today: str, tags: Optional[list[str]]) -> str:
    return template.format(
        id=doc_id,
        kind=kind,
        title=title.replace('"', "'"),
        created=today,
        updated=today,
        tags=", ".join(f'"{tag}"' for tag in (tags or [])),
    )


def create_document(
    root: Path,
    kind: str,
    title: str,
    *,
    tags: Optional[list[str]] = None,
    doc_id: Optional[str] = None,
    dry_run: bool = False,
) -> dict:
    if kind not in KINDS:
        raise ValueError(f"Unknown document kind: {kind}")
    spec = KINDS[kind]
    if doc_id is not None and not _DOC_ID.match(doc_id):
        raise ValueError(f"Invalid document id {doc_id!r}: use letters, digits, '.', '_' and '-' only")
    folder = safe_join(root, f"wiki/{spec['folder']}", label="wiki folder")
    if not folder.is_dir():
        raise FileNotFoundError(f"Missing wiki folder: wiki/{spec['folder']} (run lliki init/update first)")
    today = date.today().isoformat()
    template = read_template(spec["template"])

    def build() -> tuple[Path, str, str]:
        if kind == "note":
            stem, ident = f"{today}-{slugify(title)}", None
        elif kind == "task":
            ident = doc_id or next_task_id(root)
            stem = f"{ident}-{slugify(title)}"
        else:
            stem, ident = slugify(title), None
        target = folder / f"{stem}.md"
        return target, ident or stem, _render(kind, template, ident or stem, title, today, tags)

    if dry_run:
        target, ident, _ = build()
        if os.path.lexists(target):
            raise FileExistsError(f"Refusing to overwrite existing document: {target.relative_to(root)}")
        return {"path": target.relative_to(root).as_posix(), "id": ident, "index_refreshed": spec["folder"], "dry_run": True}

    # The id is allocated and the file created exclusively while holding the
    # folder creation lock, so concurrent creators get distinct ids and never
    # overwrite each other's document.
    with file_lock(folder / "create-document"):
        target, ident, content = build()
        try:
            atomic_write(target, content, exclusive=True)
        except FileExistsError:
            raise FileExistsError(f"Refusing to overwrite existing document: {target.relative_to(root)}") from None
    refresh_folder(root, folder)
    return {
        "path": target.relative_to(root).as_posix(),
        "id": ident,
        "index_refreshed": spec["folder"],
        "dry_run": False,
    }