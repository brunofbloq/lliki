"""Exploratory documents over wiki/exploratory (list)."""
from __future__ import annotations

from pathlib import Path
from typing import Sequence

from .. import JSON_SCHEMA_VERSION
from .notes import list_folder_documents

EXPLORATORY_DIR = "wiki/exploratory"


def list_exploratory(root: Path, *, tags: Sequence[str] = (), visibility: str = "all") -> dict:
    """Every exploratory document in ``wiki/exploratory``, indexed or not,
    private ones included and marked. Same conventions as ``list_notes``:
    read from the folder (never from the generated index), generated indexes,
    hidden/temporary files, backups and symlinks skipped, deterministic order.
    Read-only."""
    data = list_folder_documents(root, EXPLORATORY_DIR, tags=tags, visibility=visibility)
    return {
        "schema_version": JSON_SCHEMA_VERSION,
        "filter": data["filter"],
        "location": data["location"],
        "count": data["count"],
        "exploratory": data["documents"],
        "warnings": data["warnings"],
    }
