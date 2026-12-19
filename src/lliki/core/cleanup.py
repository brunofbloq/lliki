"""Conservative discovery and removal of lliki-owned operational artifacts.

Ownership rules (nothing is ever deleted by file-name suffix alone):

* backups: only files with a valid ``<backup>.lliki.json`` ownership sidecar
  whose recorded hash still matches the backup;
* temporary files: only names in lliki's strict
  ``.<orig>.lliki-<pid>-<epoch>-<16hex>.tmp`` format that are regular files and
  older than the active-operation window;
* locks: only ``.<name>.lliki.lock`` files whose content carries the lliki
  owner marker and that are older than the stale-lock window.

Everything else that merely *looks* like a lliki artifact (legacy
``*.bak.*`` / ``*.BAK`` files without metadata, matched case-insensitively, legacy fixed-name ``.lliki.tmp`` files,
files with invalid metadata, symlinks) is reported for manual review and never
touched. Symlinks are never followed. Original destinations missing, pending
operations and active locks keep their backups ("needed recovery").
"""
from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from .backups import (
    DEFAULT_RETENTION_DAYS,
    SIDECAR_SUFFIX,
    STATE_DIRNAME,
    read_metadata,
    sha256_of,
    sidecar_for,
    state_dir,
)
from .fsutil import (
    LEGACY_TEMP_NAME,
    LOCK_STALE_SECONDS,
    LOCK_SUFFIX,
    TEMP_NAME,
    PathSafetyError,
    display_path,
    inspect_lock,
    lock_path_for,
    safe_join,
)

TEMP_MIN_AGE_SECONDS = 3600.0
# Case-insensitive: ``name.bak.<stamp>``, ``name.BAK`` and ``name.BAK.<x>`` are
# all candidates for manual review (never deletion without ownership metadata).
_LEGACY_BACKUP = re.compile(r"\.bak(?:\.|$)", re.IGNORECASE)
_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}
_DAY = 86400.0


def _is_regular(path: Path) -> bool:
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False


def _scan_directories(root: Path) -> Iterator[Path]:
    """Directories lliki writes into: the root itself (non-recursive), the wiki
    and .claude trees, and the backup state directory. Symlinked directories are
    never entered."""
    yield root
    for name in ("wiki", ".claude"):
        top = root / name
        if top.is_symlink() or not top.is_dir():
            continue
        for current, dirs, _files in os.walk(top, followlinks=False):
            dirs[:] = [d for d in dirs if d not in _SKIP_DIRS and not (Path(current) / d).is_symlink()]
            yield Path(current)
    state = state_dir(root)
    backups = state / "backups"
    if backups.is_dir() and not backups.is_symlink() and not state.is_symlink():
        yield backups


def _item(root: Path, kind: str, code: str, path: Path, action: str, reason: str, *extra: Path) -> Dict[str, Any]:
    return {
        "kind": kind,
        "code": code,
        "path": display_path(root, path),
        "action": action,  # remove | skip | manual-review
        "reason": reason,
        "_paths": [path, *extra],
    }


def _evaluate_backup(root: Path, sidecar: Path, retention_seconds: float, now: float) -> Dict[str, Any]:
    meta = read_metadata(sidecar)
    if meta is None:
        return _item(root, "backup", "invalid-backup-metadata", sidecar, "manual-review",
                     "ownership metadata is invalid or unrecognized")
    backup = sidecar.parent / meta["backup"]
    age = now - float(meta["created"])
    if not os.path.lexists(backup):
        if age >= retention_seconds:
            return _item(root, "backup", "expired-backup", sidecar, "remove",
                         "orphaned ownership metadata (backup file already gone) past retention")
        return _item(root, "backup", "orphaned-backup-metadata", sidecar, "skip", "backup file missing; within retention")
    if not _is_regular(backup):
        return _item(root, "backup", "invalid-backup-metadata", backup, "manual-review",
                     "backup is not a regular file (symlinks are never followed)")
    try:
        intact = sha256_of(backup) == meta["sha256"]
    except OSError as exc:
        return _item(root, "backup", "invalid-backup-metadata", backup, "manual-review", f"unreadable: {exc}")
    if not intact:
        return _item(root, "backup", "invalid-backup-metadata", backup, "manual-review",
                     "content hash does not match ownership metadata")
    try:
        original = safe_join(root, meta["original"], label="original path")
    except PathSafetyError as exc:
        return _item(root, "backup", "invalid-backup-metadata", backup, "manual-review", f"unsafe original path: {exc}")
    original_exists = _is_regular(original)
    original_unchanged = False
    if original_exists:
        try:
            original_unchanged = sha256_of(original) == meta["sha256"]
        except OSError:
            original_exists = False
    if meta["status"] == "pending" and not original_unchanged:
        return _item(root, "backup", "recoverable-operation", backup, "skip",
                     f"interrupted operation on {meta['original']}; backup retained for recovery", sidecar)
    if age < retention_seconds:
        return _item(root, "backup", "retained-backup", backup, "skip", "within retention period", sidecar)
    if not original_exists:
        return _item(root, "backup", "recoverable-operation", backup, "skip",
                     f"original {meta['original']} is missing; backup retained as recovery", sidecar)
    lock = lock_path_for(original)
    if os.path.lexists(lock):
        return _item(root, "backup", "active-operation", backup, "skip",
                     f"{meta['original']} is locked by an active operation", sidecar)
    return _item(root, "backup", "expired-backup", backup, "remove",
                 f"owned backup of {meta['original']} older than retention", sidecar)


def _evaluate_temp(root: Path, path: Path, now: float) -> Dict[str, Any]:
    if path.is_symlink() or not _is_regular(path):
        return _item(root, "temporary", "unrecognized-temp", path, "manual-review",
                     "not a regular file (symlinks are never followed)")
    match = TEMP_NAME.match(path.name)
    if not match:
        return _item(root, "temporary", "abandoned-temp", path, "manual-review",
                     "legacy fixed-name temporary file; ownership cannot be proven")
    age = min(now - int(match.group("ts")), now - path.stat().st_mtime)
    if age < TEMP_MIN_AGE_SECONDS:
        return _item(root, "temporary", "active-temp", path, "skip", "recent; may belong to an active operation")
    return _item(root, "temporary", "abandoned-temp", path, "remove", "abandoned lliki temporary file")


def _evaluate_lock(root: Path, path: Path, now: float) -> Dict[str, Any]:
    if path.is_symlink() or not _is_regular(path):
        return _item(root, "lock", "stale-lock", path, "manual-review", "not a regular file")
    verdict, reason = inspect_lock(path, LOCK_STALE_SECONDS, now)
    if verdict == "abandoned":
        return _item(root, "lock", "stale-lock", path, "remove", f"stale lliki lock; {reason}")
    if verdict in {"recent", "active"}:
        return _item(root, "lock", "active-lock", path, "skip", reason)
    return _item(root, "lock", "stale-lock", path, "manual-review", reason)

def scan_artifacts(
    root: Path,
    *,
    retention_days: float = DEFAULT_RETENTION_DAYS,
    backups: bool = True,
    temporary: bool = True,
    now: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """Read-only classification of lliki-owned artifacts. Never modifies anything."""
    if retention_days < 0:
        raise ValueError("--retention-days must not be negative")
    now = time.time() if now is None else now
    retention_seconds = retention_days * _DAY
    items: List[Dict[str, Any]] = []
    seen: set = set()
    for directory in _scan_directories(root):
        try:
            names = sorted(os.listdir(directory))
        except OSError:
            continue
        for name in names:
            path = directory / name
            if path in seen or not os.path.lexists(path):
                continue
            seen.add(path)
            if name.endswith(SIDECAR_SUFFIX) and _LEGACY_BACKUP.search(name):
                if backups:
                    if path.is_symlink():
                        items.append(_item(root, "backup", "invalid-backup-metadata", path, "manual-review",
                                           "metadata is a symlink"))
                    else:
                        items.append(_evaluate_backup(root, path, retention_seconds, now))
            elif _LEGACY_BACKUP.search(name) and not name.endswith(SIDECAR_SUFFIX):
                if backups and not os.path.lexists(sidecar_for(path)):
                    items.append(_item(root, "backup", "legacy-backup", path, "manual-review",
                                       "legacy backup candidate without lliki ownership metadata; "
                                       "ownership cannot be proven, review manually"))
            elif name.startswith(".") and (TEMP_NAME.match(name) or LEGACY_TEMP_NAME.match(name)):
                if temporary:
                    items.append(_evaluate_temp(root, path, now))
            elif name.startswith(".") and name.endswith(LOCK_SUFFIX):
                if temporary:
                    items.append(_evaluate_lock(root, path, now))
    return items


def _remove(item: Dict[str, Any]) -> Optional[str]:
    """Unlink the item's files (regular, non-symlink only). Returns an error or None."""
    for path in item["_paths"]:
        if not os.path.lexists(path):
            continue
        if not _is_regular(path):
            return f"refusing to remove non-regular file {path}"
        try:
            os.unlink(path)
        except OSError as exc:
            return str(exc)
    return None


def run_cleanup(
    root: Path,
    *,
    backups: bool = True,
    temporary: bool = True,
    retention_days: float = DEFAULT_RETENTION_DAYS,
    dry_run: bool = False,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Identify and (unless ``dry_run``) remove expired, lliki-owned artifacts.

    Idempotent: a second run finds nothing left to remove.
    """
    items = scan_artifacts(root, retention_days=retention_days, backups=backups, temporary=temporary, now=now)
    report: List[Dict[str, Any]] = []
    for item in items:
        entry = {key: value for key, value in item.items() if key != "_paths"}
        if item["action"] == "remove":
            if dry_run:
                entry["status"] = "would-remove"
            else:
                error = _remove(item)
                entry["status"] = "failed" if error else "removed"
                if error:
                    entry["reason"] = f"{item['reason']}; {error}"
        elif item["action"] == "manual-review":
            entry["status"] = "manual-review"
        else:
            entry["status"] = "skipped"
        report.append(entry)
    summary = {
        key: sum(1 for entry in report if entry["status"] == key)
        for key in ("removed", "would-remove", "skipped", "manual-review", "failed")
    }
    return {
        "root": str(root),
        "dry_run": dry_run,
        "retention_days": retention_days,
        "items": report,
        "summary": summary,
        "ok": summary["failed"] == 0,
    }


def tracked_operation_files(root: Path) -> List[str]:
    """Git-tracked files that look like lliki operational artifacts (doctor)."""
    try:
        result = subprocess.run(
            ["git", "ls-files", "-z"], cwd=str(root), capture_output=True, text=True, timeout=15, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if result.returncode != 0:
        return []
    tracked: List[str] = []
    for entry in result.stdout.split("\0"):
        if not entry:
            continue
        name = entry.rsplit("/", 1)[-1]
        if (
            entry.startswith(STATE_DIRNAME + "/")
            or name.endswith(SIDECAR_SUFFIX)
            or TEMP_NAME.match(name)
            or LEGACY_TEMP_NAME.match(name)
            or (name.startswith(".") and name.endswith(LOCK_SUFFIX))
        ):
            tracked.append(entry)
    return tracked
