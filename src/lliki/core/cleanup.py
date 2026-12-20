"""Conservative discovery and removal of lliki-owned operational artifacts.

Ownership rules (nothing is ever deleted by file-name suffix alone):

* backups: files with a valid ``<backup>.lliki.json`` ownership sidecar whose
  recorded hash still matches the backup, and (DEC-043) *legacy* backups that
  have no sidecar but carry lliki's exact historical name
  ``<base>.bak.<YYYYMMDD>-<HHMMSS>-<6 digits|6 hex>`` (``bak`` in any case) AND
  either sit in a lliki backup folder (``wiki/tasks/.backup``, the Git-private
  ``lliki/backups`` directory) or have their base file ``<base>`` as a regular
  file next to them. Their age comes from the timestamp in the name and the
  same retention period as sidecar-backed backups applies;
* temporary files: only names in lliki's strict
  ``.<orig>.lliki-<pid>-<epoch>-<16hex>.tmp`` format that are regular files and
  older than the active-operation window;
* locks: only ``.<name>.lliki.lock`` files whose content carries the lliki
  owner marker and that are older than the stale-lock window.

Everything else that merely *looks* like a lliki artifact (``*.bak.*`` /
``*.BAK`` files whose name is not the strict pattern, matched
case-insensitively, a strict name whose base file is missing outside a backup
folder, legacy fixed-name ``.lliki.tmp`` files, files with invalid metadata,
symlinks) is reported for manual review and never touched. Symlinks and
junctions are never followed or removed through. Original destinations missing,
pending operations and active locks keep their sidecar-backed backups ("needed
recovery").
"""
from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import time
from datetime import datetime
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
    is_link_like,
    lock_path_for,
    safe_join,
)

TEMP_MIN_AGE_SECONDS = 3600.0
# Case-insensitive: ``name.bak.<stamp>``, ``name.BAK`` and ``name.BAK.<x>`` are
# all candidates (manual review unless they match the strict pattern below).
_LEGACY_BACKUP = re.compile(r"\.bak(?:\.|$)", re.IGNORECASE)
# lliki's own historical backup names (DEC-043): ``patching.backup_file`` wrote
# ``<name>.bak.<%Y%m%d-%H%M%S-%f>`` (6 microsecond digits) and the current
# format is ``<name>.bak.<%Y%m%d-%H%M%S>-<token_hex(3)>`` (6 lowercase hex).
# Only ``bak`` is case-insensitive; ``x.BAK``, ``x.bak.1`` and ``x.bak.old`` do
# not match and stay manual-review.
_STRICT_LEGACY_BACKUP = re.compile(
    r"^(?P<base>.+)\.(?i:bak)\.(?P<date>\d{8})-(?P<time>\d{6})-(?P<tail>[0-9a-f]{6})$"
)
_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}
_DAY = 86400.0
_LEGACY_UNPROVEN = (
    "legacy backup candidate without lliki ownership metadata; "
    "ownership cannot be proven, review manually"
)


def _is_regular(path: Path) -> bool:
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False


def _scan_directories(root: Path) -> Iterator[Path]:
    """Directories lliki writes into: the root itself (non-recursive), the wiki
    and .claude trees, and the backup state directory. Symlinked directories
    (and Windows junctions where detectable) are never entered."""
    yield root
    for name in ("wiki", ".claude"):
        top = root / name
        if is_link_like(top) or not top.is_dir():
            continue
        for current, dirs, _files in os.walk(top, followlinks=False):
            dirs[:] = [d for d in dirs if d not in _SKIP_DIRS and not is_link_like(Path(current) / d)]
            yield Path(current)
    state = state_dir(root)
    backups = state / "backups"
    if backups.is_dir() and not is_link_like(backups) and not is_link_like(state):
        yield backups


def _backup_folders(root: Path) -> List[Path]:
    """The folders lliki itself writes recovery backups into."""
    return [root / "wiki" / "tasks" / ".backup", state_dir(root) / "backups"]


def _name_timestamp(match: "re.Match[str]") -> Optional[float]:
    """Epoch seconds encoded in a strict legacy name (local time, as written).

    ``ValueError`` (e.g. month 13) means lliki cannot have produced the name;
    ``OverflowError``/``OSError`` (year outside the platform range) only means
    the timestamp is unusable, so the caller falls back to the mtime."""
    stamp = datetime.strptime(match.group("date") + match.group("time"), "%Y%m%d%H%M%S")
    try:
        return stamp.timestamp()
    except (OverflowError, OSError):
        return None


def _evaluate_legacy_backup(
    root: Path,
    path: Path,
    in_backup_folder: bool,
    retention_seconds: float,
    now: float,
) -> Dict[str, Any]:
    """Classify a backup without ownership sidecar (DEC-043).

    Strict lliki name + (lliki backup folder | base file present) is proven
    lliki-owned and treated like an owned backup: removed once older than the
    retention period. Anything else stays manual-review."""
    if not _is_regular(path):
        return _item(root, "backup", "legacy-backup", path, "manual-review",
                     "legacy backup candidate is not a regular file (symlinks are never followed)")
    match = _STRICT_LEGACY_BACKUP.match(path.name)
    stamp: Optional[float] = None
    if match:
        try:
            stamp = _name_timestamp(match)
        except ValueError:
            match = None
    if not match:
        return _item(root, "backup", "legacy-backup", path, "manual-review", _LEGACY_UNPROVEN)
    base = match.group("base")
    if in_backup_folder:
        proof = "name pattern + lliki backup folder"
    elif _is_regular(path.parent / base):
        proof = "name pattern + base file present"
    else:
        return _item(root, "backup", "legacy-backup", path, "manual-review",
                     f"legacy backup candidate without lliki ownership metadata (name matches lliki's pattern "
                     f"but base file {base} is not present here); ownership cannot be proven, review manually")
    if stamp is None:
        try:
            stamp = os.lstat(path).st_mtime
        except OSError:
            return _item(root, "backup", "legacy-backup", path, "manual-review",
                         "legacy backup candidate cannot be aged (name timestamp unusable, mtime unreadable)")
    if now - stamp < retention_seconds:
        return _item(root, "backup", "retained-backup", path, "skip", "within retention period")
    return _item(root, "backup", "expired-backup", path, "remove", f"legacy lliki backup ({proof})")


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
    backup_folders = _backup_folders(root)
    for directory in _scan_directories(root):
        try:
            names = sorted(os.listdir(directory))
        except OSError:
            continue
        in_backup_folder = directory in backup_folders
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
                    items.append(_evaluate_legacy_backup(root, path, in_backup_folder, retention_seconds, now))
            elif name.startswith(".") and (TEMP_NAME.match(name) or LEGACY_TEMP_NAME.match(name)):
                if temporary:
                    items.append(_evaluate_temp(root, path, now))
            elif name.startswith(".") and name.endswith(LOCK_SUFFIX):
                if temporary:
                    items.append(_evaluate_lock(root, path, now))
    return items


def _remove(root: Path, item: Dict[str, Any]) -> Optional[str]:
    """Unlink the item's files (regular, non-symlink only). Returns an error or None."""
    for path in item["_paths"]:
        if not os.path.lexists(path):
            continue
        if not _is_regular(path):
            return f"refusing to remove non-regular file {path}"
        if path.parent != root and is_link_like(path.parent):
            return f"refusing to remove {path}: parent directory is a link"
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
                error = _remove(root, item)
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
