"""Explicit validity management for existing documents (LLIKI-072 / F14).

``lliki doc stale|revision-needed|reviewed`` records the human decision in
front matter (``revision_status``, ``revision_reason``, ``last_reviewed``).
Nothing is inferred from file modification dates, and ``updated`` is never
touched: it records content edits, not review decisions. Only existing
Markdown documents under ``wiki/`` are managed; content and unrelated
metadata are preserved byte-for-byte and the write is atomic with a recovery
backup.
"""
from __future__ import annotations

import os
import re
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Dict, Optional

from . import frontmatter
from .backups import safe_update
from .fsutil import PathSafetyError, file_lock, read_text_exact, safe_join
from .indexing import RAW_FOLDER, index_path, is_index_file, refresh_folder, wiki_base
from .patching import check_files
from .knowledge import Revision, revision_from
from .tasks import IGNORED_TASK_FILENAMES

SCHEMA_VERSION = 1
MAX_REASON = 500
STATES = {"stale": "stale", "revision-needed": "revision-needed", "reviewed": "current"}


class RevisionError(ValueError):
    """The document cannot be managed (not found, unsupported, unsafe)."""


def resolve_document(root: Path, value: str) -> Path:
    """Existing Markdown document under ``wiki/`` from a user-supplied path.

    Accepts repository-relative paths (``/`` or ``\\``), absolute paths inside
    the repository, and paths relative to ``wiki/``.
    """
    raw = value.strip().strip('"')
    if not raw or "\x00" in raw:
        raise RevisionError("Give the path of an existing document, e.g. wiki/docs/architecture.md")
    candidate = Path(raw.replace("\\", "/"))
    if candidate.is_absolute():
        try:
            relative = candidate.resolve().relative_to(root.resolve()).as_posix()
        except (ValueError, OSError):
            raise RevisionError(f"{value}: not inside the repository {root}") from None
    else:
        relative = PurePosixPath(raw.replace("\\", "/")).as_posix()
        if relative.startswith("./"):
            relative = relative[2:]
    options = [relative] if relative.startswith("wiki/") else [relative, f"wiki/{relative}"]
    path: Optional[Path] = None
    for option in options:
        try:
            target = safe_join(root, option, label="document")
        except PathSafetyError as exc:
            raise RevisionError(str(exc)) from None
        if target.exists() or os.path.lexists(target):
            path = target
            relative = option
            break
    if path is None:
        raise RevisionError(f"No such document: {value} (lliki doc manages existing documents only)")
    parts = PurePosixPath(relative).parts
    if parts[0] != "wiki" or path.suffix.lower() != ".md":
        raise RevisionError(f"{relative}: only Markdown documents under wiki/ can be managed")
    if parts[1:2] == (RAW_FOLDER,) or parts[1:2] == ("templates",) or ".backup" in parts or ".bak." in path.name:
        raise RevisionError(f"{relative}: raw sessions, templates and backups are not knowledge documents")
    if is_index_file(path) or (parts[1:2] == ("tasks",) and path.name in IGNORED_TASK_FILENAMES):
        raise RevisionError(f"{relative}: generated indexes and the scratchpad carry no revision state")
    if path.is_symlink() or not path.is_file():
        raise RevisionError(f"{relative}: not a regular file")
    return path


def _clean_reason(reason: str) -> str:
    text = " ".join(reason.split())
    if not text:
        raise RevisionError("--reason must not be empty")
    if len(text) > MAX_REASON:
        raise RevisionError(f"--reason is longer than {MAX_REASON} characters")
    return text


def _clean_date(value: Optional[str]) -> str:
    if value is None:
        return date.today().isoformat()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise RevisionError(f"--date must be YYYY-MM-DD, got {value!r}")
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise RevisionError(f"--date is not a valid calendar date: {value!r}") from None


def _changes(state: str, reason: Optional[str], reviewed_on: Optional[str]) -> Dict[str, Optional[str]]:
    if state == "reviewed":
        if reason is not None:
            raise RevisionError("--reason does not apply to 'reviewed' (a review clears the reason)")
        return {
            "revision_status": "current",
            "last_reviewed": frontmatter.quote(_clean_date(reviewed_on)),
            "revision_reason": None,
        }
    if reviewed_on is not None:
        raise RevisionError("--date applies only to 'reviewed'")
    changes: Dict[str, Optional[str]] = {"revision_status": STATES[state]}
    if reason is not None:
        changes["revision_reason"] = frontmatter.quote(_clean_reason(reason))
    return changes


def set_revision(
    root: Path,
    path_arg: str,
    state: str,
    *,
    reason: Optional[str] = None,
    reviewed_on: Optional[str] = None,
    dry_run: bool = False,
) -> Dict[str, object]:
    """Apply ``state`` (stale | revision-needed | reviewed) to one document.

    Idempotent: when the resulting text equals the current text nothing is
    written, no backup is made and ``changed`` is false.
    """
    if state not in STATES:
        raise RevisionError(f"Unknown state {state!r}")
    changes = _changes(state, reason, reviewed_on)
    path = resolve_document(root, path_arg)
    relative = path.relative_to(root).as_posix()

    def plan() -> tuple:
        text = read_text_exact(path)
        before = revision_from(frontmatter.parse(text))
        try:
            new_text = frontmatter.update(text, changes)
        except frontmatter.FrontMatterError as exc:
            raise RevisionError(f"{relative}: {exc}; edit the front matter by hand, nothing was changed") from None
        return text, before, new_text

    if dry_run:
        text, before, new_text = plan()
        folder_action = None
    else:
        with file_lock(path):
            text, before, new_text = plan()
            if new_text != text:
                check_files(root, [path, index_path(path.parent, wiki_base(root))])
                safe_update(root, path, new_text, operation="doc-revision")
        folder_action = None
        if new_text != text:
            folder_action = refresh_folder(root, path.parent) or "unchanged"
    after: Revision = revision_from(frontmatter.parse(new_text))
    return {
        "schema_version": SCHEMA_VERSION,
        "ok": True,
        "path": relative,
        "state": state,
        "changed": new_text != text,
        "dry_run": dry_run,
        "had_front_matter": frontmatter.locate(text) is not None,
        "previous": before.as_dict(),
        "revision": after.as_dict(),
        "index": folder_action,
    }
