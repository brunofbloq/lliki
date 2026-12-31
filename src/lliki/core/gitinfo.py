"""Minimal, read-mostly Git integration (offline, no network).

Git is resolved through the ``git`` executable so worktrees and ``.git`` files
(``gitdir:`` pointers) work; nothing here assumes ``.git`` is a directory.
Every function degrades to "not a repository" when Git is unavailable.
"""
from __future__ import annotations

import os
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Set

from .fsutil import atomic_write, file_lock, read_text_exact

EXCLUDE_HEADER = "# Lliki private documents (local; not shared)"

_GIT_INFO_CACHE: Optional[Dict[str, Optional["GitInfo"]]] = None


@contextmanager
def git_info_cache() -> Iterator[None]:
    """Memoise :func:`git_info` for one CLI invocation.

    The cache is scoped to the surrounding block so direct library callers keep
    fresh results; repository metadata can change between invocations (tests
    and scripts may run ``git init`` or add a worktree).
    """
    global _GIT_INFO_CACHE
    previous = _GIT_INFO_CACHE
    _GIT_INFO_CACHE = {}
    try:
        yield
    finally:
        _GIT_INFO_CACHE = previous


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


def _points_back(worktree: Path, record: Path) -> bool:
    """True when ``<worktree>/.git`` names ``record``. A record outlives a deleted
    worktree, and another repository can sit at that path since."""
    pointer = worktree / ".git"
    try:
        if pointer.is_symlink() or not pointer.is_file():
            return False
        with pointer.open("rb") as handle:
            key, _, value = handle.read(65536).decode("utf-8").partition(":")
        return key == "gitdir" and os.path.samefile(worktree / value.strip(), record)
    except (OSError, ValueError):
        return False


def linked_worktrees(root: Path, *, include_main: bool = True) -> List[Path]:
    """Worktree roots of the repository that contains ``root``: the main checkout
    (when the common directory is its ``.git`` and ``include_main``) and each
    linked worktree that still exists and still belongs to this repository. Read from Git's ``worktrees/*/gitdir``
    records, so no Git process runs (the cached :func:`git_info` supplies the
    common directory)."""
    info = git_info(root)
    if info is None:
        return []
    found: List[Path] = []
    if include_main and info.common_dir.name == ".git":
        found.append(info.common_dir.parent)
    records = info.common_dir / "worktrees"
    if records.is_dir():
        for entry in sorted(records.iterdir()):
            try:
                pointer = (entry / "gitdir").read_text(encoding="utf-8").strip()
            except (OSError, ValueError):
                continue
            if not pointer:
                continue
            # ``<worktree>/.git`` -> ``<worktree>``. ``git worktree add --relative-paths``
            # records it relative to the record's own folder.
            worktree = Path(pointer).parent
            if not worktree.is_absolute():
                worktree = Path(os.path.normpath(entry / worktree))
            if _points_back(worktree, entry):
                found.append(worktree)
    return [path for path in found if path.is_dir()]


def uncommitted_paths(worktree: Path) -> Optional[List[str]]:
    """Names of files with uncommitted changes in ``worktree`` (staged, unstaged or
    untracked), sorted. Names only: no file is read or copied. ``None`` when Git
    cannot answer. ``--no-optional-locks`` keeps the other worktree's index untouched."""
    try:
        completed = subprocess.run(
            ["git", "--no-optional-locks", "-C", str(worktree), "status", "--porcelain=v1", "-z",
             "--untracked-files=all"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15.0, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    names: List[str] = []
    tokens = completed.stdout.decode("utf-8", errors="replace").split("\0")
    index = 0
    while index < len(tokens):
        entry = tokens[index]
        index += 1
        if len(entry) < 4:
            continue
        if entry[0] in "RC" or entry[1] in "RC":
            index += 1  # a rename or copy is followed by its original path, which is not listed
        names.append(entry[3:])
    return sorted(set(names))


def changed_since(root: Path, ref: str, path: Path) -> Optional[str]:
    """Whether the file ``path`` differs from its content in commit ``ref``: ``"changed"``
    (also when ``ref`` does not hold it), ``"unchanged"``, ``"unknown-ref"`` when ``ref``
    is not a commit here, or ``None`` outside a Git worktree or when Git fails. The file on
    disk is compared, so uncommitted changes count and the history between does not. ``ref`` must be
    a plain name (no leading dash). Read-only."""
    info = git_info(root)
    if info is None:
        return None
    try:
        relative = path.resolve().relative_to(info.toplevel).as_posix()
    except ValueError:
        return None
    if not ref or ref.startswith("-") or _git(info.toplevel, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}") is None:
        return "unknown-ref"
    if _git(info.toplevel, "cat-file", "-e", f"{ref}:{relative}") is None:
        return "changed"  # `git diff` says nothing about an untracked file
    try:
        code = subprocess.run(
            ["git", "--no-optional-locks", "-C", str(info.toplevel), "diff", "--quiet", "--no-ext-diff",
             "--no-textconv", ref, "--", f":(literal){relative}"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15.0, check=False,
        ).returncode
    except (OSError, subprocess.SubprocessError):
        return None
    return {0: "unchanged", 1: "changed"}.get(code)


def changed_paths(root: Path) -> Optional[Set[Path]]:
    """Absolute paths changed in the working tree (staged, unstaged or untracked)
    or on this branch since it forked from ``main`` or ``master``. ``None``
    outside Git. Read-only."""
    info = git_info(root)
    if info is None:
        return None
    top = info.toplevel
    names: Set[str] = set()
    for line in (_git(top, "status", "--porcelain=v1", "--untracked-files=all") or "").splitlines():
        body = line[3:]
        if " -> " in body:
            body = body.split(" -> ", 1)[1]
        if body.strip():
            names.add(body.strip().strip('"'))
    for ref in ("main", "master"):
        base = _git(top, "merge-base", "HEAD", ref)
        if base:
            names.update(line.strip() for line in (_git(top, "diff", "--name-only", f"{base}...HEAD") or "").splitlines()
                         if line.strip())
            break
    return {(top / name).resolve() for name in names}


def _resolve(root: Path, value: str) -> Path:
    path = Path(value)
    return (path if path.is_absolute() else root / path).resolve()


@dataclass(frozen=True)
class GitInfo:
    toplevel: Path
    common_dir: Path
    exclude_file: Path
    # The Git directory of this worktree alone: ``worktrees/<name>`` in the common directory
    # for a linked one. It survives a move of the worktree, and Git deletes it with it.
    git_dir: Path


def git_info(root: Path) -> Optional[GitInfo]:
    """Repository facts for ``root`` or ``None`` when it is not inside Git.

    One ``git rev-parse`` call resolves all four paths; inside
    :func:`git_info_cache` the result is reused for the same directory and for
    its repository top level.
    """
    cache = _GIT_INFO_CACHE
    key = os.path.realpath(str(root)) if cache is not None else None
    if cache is not None and key in cache:
        return cache[key]
    output = _git(root, "rev-parse", "--show-toplevel", "--git-common-dir", "--git-path", "info/exclude",
                  "--absolute-git-dir")
    info: Optional[GitInfo] = None
    if output:
        lines = [line.rstrip("\r") for line in output.split("\n")]
        if len(lines) == 4 and all(lines):
            toplevel, common, exclude, own = lines
        else:
            # A path containing a newline makes the combined output ambiguous;
            # fall back to the per-path calls.
            toplevel = _git(root, "rev-parse", "--show-toplevel")
            common = _git(root, "rev-parse", "--git-common-dir")
            exclude = _git(root, "rev-parse", "--git-path", "info/exclude")
            own = _git(root, "rev-parse", "--absolute-git-dir")
        if toplevel and common and exclude and own:
            info = GitInfo(_resolve(root, toplevel), _resolve(root, common), _resolve(root, exclude), _resolve(root, own))
    if cache is not None and key is not None:
        cache[key] = info
        if info is not None:
            cache[os.path.realpath(str(info.toplevel))] = info
    return info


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
