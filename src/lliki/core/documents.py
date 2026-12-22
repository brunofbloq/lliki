"""Compatibility adapter for title-only creation."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from .creation import CreateOptions, create

_DOC_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def create_document(
    root: Path,
    kind: str,
    title: str,
    *,
    tags: Optional[list[str]] = None,
    doc_id: Optional[str] = None,
    private: Optional[bool] = None,
    index: Optional[bool] = None,
    dry_run: bool = False,
) -> dict:
    if kind not in ("note", "task", "exploratory"):
        raise ValueError(f"Unknown document kind: {kind}")
    if doc_id is not None and not _DOC_ID.fullmatch(doc_id):
        raise ValueError(f"Invalid document id {doc_id!r}: use letters, digits, '.', '_' and '-' only")
    # Legacy new has always shared and indexed title-only documents.
    return create(root, CreateOptions(
        kind=kind, title=title, title_only=True, tags=tags, dry_run=dry_run,
        prefix="LLIKI" if kind == "task" else None, task_id=doc_id,
        private=False if private is None else private,
        index=not private if index is None else index,
    ))
