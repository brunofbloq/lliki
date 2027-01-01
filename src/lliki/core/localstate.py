"""Local, never-tracked metadata for task handover and private evidence (DEC-031).

Location: ``<git-common-dir>/lliki/{handover,evidence}/<task-key>.json`` (the
same private directory DEC-011 allows for the task counter), so the data is
invisible to Git by construction. Outside a Git repository the fallback is
the self-excluding ``.lliki-state/`` directory already used by recovery
backups (it carries its own ``.gitignore`` containing ``*``). Nothing here is
ever written under ``wiki/`` or into a tracked file.

Files are small JSON documents keyed by task id, written atomically while
holding a per-file lock. Only a missing file means that nothing was recorded.
Everything else that cannot be read is an error, and nothing overwrites it. When a
repository is there and Git does not answer, its records cannot be reached: that is
:class:`Unavailable`, never a second store in ``.lliki-state/`` (DEC-086).
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import stat
from pathlib import Path
from typing import Any, Dict, List, Optional

from .backups import STATE_DIRNAME
from .fsutil import atomic_write, file_lock, read_regular_bytes
from .gitinfo import git_info, no_answer

SCHEMA_VERSION = 1
HANDOVER = "handover"
EVIDENCE = "evidence"
# State of one worktree, not of the clone: kept in the worktree's own Git directory (DEC-067).
WORKTREE_HANDOVER = "worktree-handover"
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")


class Unavailable(ValueError):
    """A Git repository is there and Git does not answer. The message has no path."""


def state_base(root: Path) -> Path:
    """``<git-common-dir>/lliki`` or, without Git, ``<root>/.lliki-state``."""
    info = git_info(root)
    if info is not None:
        return info.common_dir / "lliki"
    reason = no_answer(root)
    if reason is not None:
        raise Unavailable("the local records are in the Git repository of this folder, and Git does not answer "
                          f"({reason}), so they cannot be read or written")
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


def relative(root: Path, kind: str, key: str) -> str:
    """The file below the Git directory, or below the root without Git. Never the absolute path,
    which holds the name of the home folder."""
    return f"{STATE_DIRNAME if git_info(root) is None else 'lliki'}/{kind if kind != WORKTREE_HANDOVER else HANDOVER}/{key}.json"


def shown(root: Path, kind: str, key: str) -> str:
    """:func:`relative` in a message, with the folder it starts from. Messages end up in shared output."""
    place = "" if git_info(root) is None else f" in the {'Git directory of this worktree' if kind == WORKTREE_HANDOVER else 'common Git directory'}"
    return relative(root, kind, key) + place


def present(path: Path) -> bool:
    """Something has this name, also a folder or a dangling link, or nobody can tell. Only a
    missing file means that nothing was recorded. A file in the place of its folder is no such file."""
    try:
        os.lstat(path)
    except FileNotFoundError:
        pass
    except OSError:
        return True
    else:
        return True
    for folder in path.parents:  # Windows reports a file in the place of a folder as "not found" too
        try:
            return not stat.S_ISDIR(os.stat(folder).st_mode)
        except FileNotFoundError:
            if os.path.lexists(folder):
                return True  # a dangling link
        except OSError:
            return True
    return False


def keys(root: Path, kind: str, pattern: str = r".+") -> List[str]:
    """The keys of the stored files of this kind that fit ``pattern``, sorted. ``OSError`` when their
    folder is there and cannot be listed."""
    folder = _path(root, kind, "x").parent
    try:
        names = os.listdir(folder)
    except FileNotFoundError:
        if present(folder):
            raise
        return []
    return sorted(name[:-len(".json")] for name in names if name.endswith(".json") and re.fullmatch(pattern, name[:-len(".json")]))


def read(root: Path, kind: str, key: str) -> Optional[Dict[str, Any]]:
    """The stored object, or ``None`` when there is no file. ``ValueError``, with a message that can
    be shared, for everything that cannot be read, a folder in its place included."""
    path = _path(root, kind, key)
    if not present(path):
        return None
    try:
        data = json.loads(read_regular_bytes(path).decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError):  # the last one: deeply nested JSON
        raise ValueError(f"Local state file is unreadable: {shown(root, kind, key)} (move it aside to start fresh)") from None
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"Local state file has an unknown format: {shown(root, kind, key)} (move it aside to start fresh)")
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
