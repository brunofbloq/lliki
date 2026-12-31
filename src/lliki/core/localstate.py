"""Local, never-tracked metadata for task handover and private evidence (DEC-031).

Location: ``<git-common-dir>/lliki/{handover,evidence}/<task-key>.json`` (the
same private directory DEC-011 allows for the task counter), so the data is
invisible to Git by construction. Outside a Git repository the fallback is
the self-excluding ``.lliki-state/`` directory already used by recovery
backups (it carries its own ``.gitignore`` containing ``*``). Nothing here is
ever written under ``wiki/`` or into a tracked file.

Files are small JSON documents keyed by task id, written atomically while
holding a per-file lock. Unreadable or unrecognised files are reported as
``None``/errors, never overwritten silently.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, Optional

from .backups import STATE_DIRNAME
from .fsutil import atomic_write, file_lock
from .gitinfo import git_info

SCHEMA_VERSION = 1
HANDOVER = "handover"
EVIDENCE = "evidence"
# State of one worktree, not of the clone: kept in the worktree's own Git directory (DEC-067).
WORKTREE_HANDOVER = "worktree-handover"
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")


def state_base(root: Path) -> Path:
    """``<git-common-dir>/lliki`` or, without Git, ``<root>/.lliki-state``."""
    info = git_info(root)
    if info is not None:
        return info.common_dir / "lliki"
    return root / STATE_DIRNAME


def describe_location(root: Path) -> str:
    """Human-readable location for reports (never the file contents)."""
    return "git common directory (lliki/)" if git_info(root) is not None else f"{STATE_DIRNAME}/ (no Git repository)"


def task_key(task_id: str) -> str:
    """Filesystem-safe, collision-free file stem for a task id."""
    safe = _UNSAFE.sub("_", task_id).strip(".") or "task"
    if safe != task_id or safe.lower() in {"con", "prn", "aux", "nul"}:
        safe += "-" + hashlib.sha256(task_id.encode("utf-8")).hexdigest()[:8]
    return safe


def _path(root: Path, kind: str, key: str) -> Path:
    if kind == WORKTREE_HANDOVER:
        info = git_info(root)
        return (info.git_dir / "lliki" if info is not None else state_base(root)) / HANDOVER / f"{key}.json"
    return state_base(root) / kind / f"{key}.json"


def state_path(root: Path, kind: str, key: str) -> Path:
    """The file :func:`write` would use (for preflight checks; nothing is created)."""
    return _path(root, kind, key)


def _ensure_fallback_ignore(root: Path) -> None:
    if git_info(root) is None:
        marker = root / STATE_DIRNAME / ".gitignore"
        if not marker.exists():
            with contextlib.suppress(OSError):
                marker.parent.mkdir(parents=True, exist_ok=True)
                atomic_write(marker, "*\n")


def read(root: Path, kind: str, key: str) -> Optional[Dict[str, Any]]:
    path = _path(root, kind, key)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError):
        raise ValueError(f"Local state file is unreadable: {path} (move it aside to start fresh)") from None
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"Local state file has an unknown format: {path} (move it aside to start fresh)")
    return data


def write(root: Path, kind: str, key: str, payload: Dict[str, Any], *, locked: bool = False) -> Path:
    """Write atomically; pass ``locked=True`` when the caller holds :func:`lock_for`."""
    path = _path(root, kind, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    _ensure_fallback_ignore(root)
    data = dict(payload)
    data["schema_version"] = SCHEMA_VERSION
    text = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if locked:
        atomic_write(path, text)
    else:
        with file_lock(path):
            atomic_write(path, text)
    return path


def delete(root: Path, kind: str, key: str, *, locked: bool = False) -> bool:
    path = _path(root, kind, key)
    if not path.is_file():
        return False
    if locked:
        path.unlink()
    else:
        with file_lock(path):
            path.unlink()
    return True


def lock_for(root: Path, kind: str, key: str):
    """Context manager serialising read-modify-write cycles on one state file."""
    path = _path(root, kind, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    return file_lock(path)
