"""Minimal, read-mostly Git integration (offline, no network).

Git is resolved through the ``git`` executable so worktrees and ``.git`` files
(``gitdir:`` pointers) work; nothing here assumes ``.git`` is a directory.
Every function degrades to "not a repository" when Git is unavailable.
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from .fsutil import atomic_write, file_lock, read_text_exact

EXCLUDE_HEADER = "# Lliki private documents (local; not shared)"


def _git(root: Path, *args: str, timeout: float = 15.0) -> Optional[str]:
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout.decode("utf-8", errors="replace").strip("\r\n")


def _resolve(root: Path, value: str) -> Path:
    path = Path(value)
    return (path if path.is_absolute() else root / path).resolve()


@dataclass(frozen=True)
class GitInfo:
    toplevel: Path
    common_dir: Path
    exclude_file: Path


def git_info(root: Path) -> Optional[GitInfo]:
    """Repository facts for ``root`` or ``None`` when it is not inside Git."""
    toplevel = _git(root, "rev-parse", "--show-toplevel")
    common = _git(root, "rev-parse", "--git-common-dir")
    exclude = _git(root, "rev-parse", "--git-path", "info/exclude")
    if not toplevel or not common or not exclude:
        return None
    return GitInfo(_resolve(root, toplevel), _resolve(root, common), _resolve(root, exclude))


def is_repository_root(root: Path, info: Optional[GitInfo]) -> bool:
    """True when ``root`` is the repository top level (the only layout the
    task counter supports; subdirectory wikis fall back to scanning)."""
    if info is None:
        return False
    try:
        return os.path.samefile(root, info.toplevel)
    except OSError:
        return False


def exclude_locally(root: Path, target: Path) -> Optional[str]:
    """Add ``target`` to ``.git/info/exclude`` (a local, untracked ignore file),
    so a private document is neither committed by accident nor disclosed in a
    tracked ``.gitignore``. Returns the exclude pattern, or ``None`` when not
    in a Git repository."""
    info = git_info(root)
    if info is None:
        return None
    try:
        relative = target.resolve().relative_to(info.toplevel).as_posix()
    except ValueError:
        return None
    pattern = "/" + relative
    for char in "*?[]!#":  # escape glob/comment characters in the literal path
        pattern = pattern.replace(char, "\\" + char)
    exclude = info.exclude_file
    with file_lock(exclude):
        existing = read_text_exact(exclude) if exclude.is_file() else ""
        lines = existing.splitlines()
        if pattern in lines:
            return pattern
        if EXCLUDE_HEADER not in lines:
            if existing and not existing.endswith("\n"):
                existing += "\n"
            existing += EXCLUDE_HEADER + "\n"
        atomic_write(exclude, existing + pattern + "\n")
    return pattern


def local_exclude_contains(root: Path, target: Path) -> bool:
    """True when ``.git/info/exclude`` already lists ``target`` (read-only)."""
    info = git_info(root)
    if info is None:
        return False
    try:
        relative = target.resolve().relative_to(info.toplevel).as_posix()
    except ValueError:
        return False
    pattern = "/" + relative
    for char in "*?[]!#":
        pattern = pattern.replace(char, "\\" + char)
    try:
        lines = read_text_exact(info.exclude_file).splitlines() if info.exclude_file.is_file() else []
    except (OSError, UnicodeDecodeError):
        return False
    return pattern in lines


def tracked_files(root: Path, folder: str = "wiki") -> List[str]:
    """Paths (relative to ``root``) of tracked files under ``folder``."""
    info = git_info(root)
    if info is None:
        return []
    out = _git(root, "ls-files", "-z", "--full-name", "--", folder)
    if not out:
        return []
    names = [n for n in out.split("\x00") if n]
    try:
        prefix = root.resolve().relative_to(info.toplevel).as_posix()
    except ValueError:
        return []
    if prefix in {"", "."}:
        return names
    return [n[len(prefix) + 1:] for n in names if n.startswith(prefix + "/")]
