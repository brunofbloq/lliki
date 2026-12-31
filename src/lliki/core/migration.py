"""Deterministic 0.3 -> 0.4+ layout migration.

Renames legacy index files to their named-index equivalents. The old generated
task dashboard and the standalone resume file are superseded by ``tasks-index.md``
(collection + generated Current Task route), so they are preserved in the
ignored ``.backup`` directory instead of rewritten.
Idempotent: running it twice is a no-op.
"""
from __future__ import annotations

from pathlib import Path
from typing import List

from .paths import (
    DOCS_INDEX_RELATIVE_PATH,
    EXPLORATORY_INDEX_RELATIVE_PATH,
    LEGACY_DOCS_INDEX_RELATIVE_PATH,
    LEGACY_EXPLORATORY_INDEX_RELATIVE_PATH,
    LEGACY_WIKI_INDEX_RELATIVE_PATH,
    WIKI_INDEX_RELATIVE_PATH,
)
from .fsutil import PathSafetyError, move_no_clobber, read_regular_bytes, safe_join, unique_sibling
from .tasks import migrate_task_backups


def _rename(root: Path, old: str, new: str, actions: List[str], *, dry_run: bool) -> None:
    old_path = safe_join(root, old, label="migration source")
    new_path = safe_join(root, new, label="migration destination")
    if not old_path.exists() or new_path.exists():
        return
    if not dry_run:
        move_no_clobber(old_path, new_path)
    actions.append(f"migrated {old} -> {new}")


def _retire(root: Path, path: Path, actions: List[str], *, dry_run: bool) -> None:
    if not path.exists():
        return
    backup = safe_join(root, f"wiki/tasks/.backup/{path.name}", label="migration backup")
    if path.is_symlink():
        raise PathSafetyError(f"Refusing to migrate symlink: {path}")
    if backup.exists():
        # Never delete the source unless an identical copy is already preserved;
        # otherwise keep both under a unique name.
        if read_regular_bytes(backup) == read_regular_bytes(path):
            if not dry_run:
                path.unlink()
            actions.append(f"removed {path.relative_to(root).as_posix()} (identical copy already in wiki/tasks/.backup/)")
            return
        backup = unique_sibling(backup)
    if not dry_run:
        backup.parent.mkdir(parents=True, exist_ok=True)
        move_no_clobber(path, backup)
    actions.append(f"moved {path.relative_to(root).as_posix()} to wiki/tasks/.backup/{backup.name} (superseded by tasks-index.md)")


def migrate_legacy_layout(root: Path, *, dry_run: bool = False) -> List[str]:
    actions: List[str] = []
    _rename(root, LEGACY_WIKI_INDEX_RELATIVE_PATH, WIKI_INDEX_RELATIVE_PATH, actions, dry_run=dry_run)
    _rename(root, LEGACY_DOCS_INDEX_RELATIVE_PATH, DOCS_INDEX_RELATIVE_PATH, actions, dry_run=dry_run)
    _rename(root, LEGACY_EXPLORATORY_INDEX_RELATIVE_PATH, EXPLORATORY_INDEX_RELATIVE_PATH, actions, dry_run=dry_run)

    tasks = root / "wiki" / "tasks"
    _retire(root, tasks / "dashboard.md", actions, dry_run=dry_run)
    _retire(root, tasks / "resume.md", actions, dry_run=dry_run)
    moved_backups = migrate_task_backups(tasks, dry_run=dry_run)
    actions.extend(f"moved stray backup {path}" for path in moved_backups)
    return actions
