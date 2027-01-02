"""Centralised recovery-backup lifecycle.

Every backup lliki creates has an ownership sidecar (``<backup>.lliki.json``)
recording the original destination, a content hash and the operation. Cleanup
and doctor identify owned backups *only* through that metadata, never by file
name suffix alone.

Where backups live:
* callers may pass ``backup_dir`` (e.g. ``wiki/tasks/.backup``, kept for
  compatibility with earlier versions and already ignored by Git);
* otherwise ``<git-dir>/lliki/backups`` (correct for worktrees and non-standard
  layouts; never tracked), falling back to a self-ignoring ``.lliki-state/``
  directory in the repository root when no Git directory exists.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import secrets
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from .fsutil import atomic_write, display_path, open_regular, read_regular_bytes, refuse_damaged, safe_relative

STATE_DIRNAME = ".lliki-state"
SIDECAR_SUFFIX = ".lliki.json"
SCHEMA_VERSION = 1
DEFAULT_RETENTION_DAYS = 7


# ---------------------------------------------------------------- state dir

def find_git_dir(root: Path) -> Optional[Path]:
    """Locate the Git administrative directory for ``root`` without running git.

    Handles ordinary repos (``.git/``), worktrees and submodules (``.git`` file
    containing ``gitdir: <path>``) and repositories where ``root`` is a
    sub-directory.
    """
    for candidate in [root, *root.parents]:
        dot_git = candidate / ".git"
        if dot_git.is_dir():
            return dot_git
        if dot_git.is_file():
            try:
                text = dot_git.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                return None
            if text.startswith("gitdir:"):
                target = Path(text.split(":", 1)[1].strip())
                if not target.is_absolute():
                    target = candidate / target
                if target.is_dir():
                    return target.resolve()
            return None
    return None


def state_dir(root: Path) -> Path:
    git_dir = find_git_dir(root)
    return (git_dir / "lliki") if git_dir else (root / STATE_DIRNAME)


def default_backup_dir(root: Path) -> Path:
    return state_dir(root) / "backups"


def _ensure_state(root: Path, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    if find_git_dir(root) is None:
        marker = root / STATE_DIRNAME / ".gitignore"
        if not marker.exists():
            with contextlib.suppress(OSError):
                atomic_write(marker, "*\n")  # self-excluding: never reaches Git


# ----------------------------------------------------------------- metadata

def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open_regular(path) as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sidecar_for(backup: Path) -> Path:
    return backup.with_name(backup.name + SIDECAR_SUFFIX)


def read_metadata(sidecar: Path) -> Optional[Dict[str, Any]]:
    """Return validated metadata or ``None`` when ownership cannot be proven."""
    try:
        data = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("owner") != "lliki" or data.get("schema") != SCHEMA_VERSION:
        return None
    if data.get("backup") != sidecar.name[: -len(SIDECAR_SUFFIX)]:
        return None
    if data.get("status") not in {"pending", "complete"}:
        return None
    if not isinstance(data.get("original"), str) or not isinstance(data.get("sha256"), str):
        return None
    if not isinstance(data.get("created"), (int, float)):
        return None
    try:
        safe_relative(data["original"], label="original path")
    except ValueError:
        return None
    return data


# ------------------------------------------------------------------ backups

def create_backup(root: Path, path: Path, *, backup_dir: Optional[Path] = None, operation: str = "update") -> Path:
    """Copy ``path`` into the backup directory with ownership metadata
    (status ``pending`` until :func:`finish_backup`)."""
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Cannot back up non-regular file: {path}")
    if backup_dir is None:
        backup_dir = default_backup_dir(root)
        _ensure_state(root, backup_dir)
    else:
        backup_dir.mkdir(parents=True, exist_ok=True)
    data = read_regular_bytes(path)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup: Optional[Path] = None
    for _ in range(100):
        candidate = backup_dir / f"{path.name}.bak.{stamp}-{secrets.token_hex(3)}"
        try:
            with open(candidate, "xb") as handle:
                handle.write(data)
                handle.flush()
                with contextlib.suppress(OSError):
                    os.fsync(handle.fileno())
            backup = candidate
            break
        except FileExistsError:
            continue
    if backup is None:
        raise FileExistsError(f"Could not allocate a unique backup name for {path.name}")
    meta = {
        "schema": SCHEMA_VERSION,
        "owner": "lliki",
        "backup": backup.name,
        "original": display_path(root, path),
        "root": str(root),
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "created": time.time(),
        "operation": operation,
        "status": "pending",
    }
    try:
        atomic_write(sidecar_for(backup), json.dumps(meta, indent=2) + "\n", exclusive=True)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(backup)
        raise
    return backup


def finish_backup(backup: Path) -> None:
    sidecar = sidecar_for(backup)
    meta = read_metadata(sidecar)
    if meta is None:
        return
    meta["status"] = "complete"
    atomic_write(sidecar, json.dumps(meta, indent=2) + "\n")


def discard_backup(backup: Path) -> None:
    for item in (sidecar_for(backup), backup):
        with contextlib.suppress(OSError):
            os.unlink(item)


def backup_file(path: Path, backup_dir: Optional[Path] = None, *, root: Optional[Path] = None, operation: str = "update") -> Path:
    """Compatibility wrapper: back up ``path`` and mark the backup complete.

    ``root`` defaults to the file's directory (so sidecar paths stay valid) when
    the caller does not know the repository root.
    """
    root = root or path.parent
    backup = create_backup(root, path, backup_dir=backup_dir, operation=operation)
    finish_backup(backup)
    return backup


def safe_update(
    root: Path,
    path: Path,
    content: str,
    *,
    backup_dir: Optional[Path] = None,
    operation: str = "update",
) -> Optional[Path]:
    """Replace ``path`` with ``content``.

    * identical content -> no write and no backup (returns ``None``);
    * existing different content -> recovery backup first, then atomic replace;
    * a failure *before* replacement discards the now-unnecessary backup, a
      failure after possible modification retains it (recovery is kept).
    The caller is responsible for holding any lock around read-modify-write.
    """
    encoded = content.encode("utf-8")
    backup: Optional[Path] = None
    if path.exists():
        if read_regular_bytes(path) == encoded:
            return None
        refuse_damaged(path)  # before the backup, which would only go again
        backup = create_backup(root, path, backup_dir=backup_dir, operation=operation)
    try:
        atomic_write(path, content)
    except BaseException:
        if backup is not None:
            try:
                unchanged = path.exists() and sha256_of(path) == sha256_of(backup)
            except OSError:
                unchanged = False
            if unchanged:
                discard_backup(backup)
        raise
    if backup is not None:
        finish_backup(backup)
    return backup
