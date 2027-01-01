"""Minimal, read-mostly Git integration (offline, no network).

Git is resolved through the ``git`` executable so worktrees and ``.git`` files
(``gitdir:`` pointers) work; nothing here assumes ``.git`` is a directory.
Every function degrades to "not a repository" when Git is unavailable.

All of lliki runs Git through :func:`run_git`, so the repository is the one that
contains the given folder, not the one a Git hook left in ``GIT_DIR`` (DEC-071).
"""
from __future__ import annotations

import os
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Dict, FrozenSet, Iterator, List, Optional, Sequence

from .backups import find_git_dir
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


# Variables that point Git at a repository, or at a part of one. Configuration
# (``GIT_CONFIG_*``, which can hold ``safe.directory``) and the limits of the search
# (``GIT_CEILING_DIRECTORIES``) name no repository and stay.
_REPOSITORY_VARIABLES = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_IMPLICIT_WORK_TREE", "GIT_PREFIX", "GIT_NAMESPACE",
    "GIT_SHALLOW_FILE", "GIT_GRAFT_FILE", "GIT_REPLACE_REF_BASE",
)
# Only these get the index of a commit in progress. ``git worktree add`` would overwrite it.
_INDEX_READERS = {"ls-files", "status", "diff", "check-ignore"}


def clean_environment() -> Dict[str, str]:
    """A copy of the environment without repository variables, so Git finds the repository from
    its folder. Also for a user's command that runs in another checkout than the user's own."""
    return {name: value for name, value in os.environ.items() if name not in _REPOSITORY_VARIABLES}


def _environment(root: Path, args: Sequence[str]) -> Dict[str, str]:
    """The environment for ``git -C root args``: the repository that contains ``root``."""
    env = clean_environment()
    index = os.environ.get("GIT_INDEX_FILE") if _INDEX_READERS.intersection(args[:2]) else None
    if not (index or os.environ.get("GIT_DIR")):
        return env
    info = git_info(root)
    if info is None:
        return env
    if info.declared:
        env.update(GIT_DIR=str(info.git_dir), GIT_WORK_TREE=str(info.toplevel))
    if index:
        # Relative to the folder lliki was started in, which is where a hook runs.
        path = Path(os.path.abspath(index))
        if path.parent.resolve() == info.git_dir:
            env["GIT_INDEX_FILE"] = str(path)
    return env


def _run(root: Path, args: Sequence[str], env: Dict[str, str], timeout: float,
         input: Optional[bytes] = None) -> Optional["subprocess.CompletedProcess[bytes]"]:
    try:
        return subprocess.run(["git", "-C", str(root), *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=timeout, check=False, env=env, input=input)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def run_git(root: Path, *args: str, timeout: float = 15.0,
            input: Optional[bytes] = None) -> Optional["subprocess.CompletedProcess[bytes]"]:
    """Run ``git -C root args`` in the repository that contains ``root``, whatever
    repository the inherited environment names. ``None`` when Git cannot run."""
    return _run(root, args, _environment(root, args), timeout, input)


def _text(completed: Optional["subprocess.CompletedProcess[bytes]"]) -> Optional[str]:
    if completed is None or completed.returncode != 0:
        return None
    return completed.stdout.decode("utf-8", errors="replace").strip("\r\n")


def _git(root: Path, *args: str, timeout: float = 15.0) -> Optional[str]:
    return _text(run_git(root, *args, timeout=timeout))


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
    completed = run_git(worktree, "--no-optional-locks", "status", "--porcelain=v1", "-z", "--untracked-files=all")
    if completed is None or completed.returncode != 0:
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
    completed = run_git(info.toplevel, "--no-optional-locks", "diff", "--quiet", "--no-ext-diff",
                        "--no-textconv", ref, "--", f":(literal){relative}")
    return {0: "unchanged", 1: "changed"}.get(completed.returncode) if completed is not None else None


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
    # Found only through GIT_DIR, with a work tree that contains the folder ("dotfiles" style).
    declared: bool = False


def _query(root: Path, env: Dict[str, str]) -> Optional[GitInfo]:
    def ask(*args: str) -> Optional[str]:
        return _text(_run(root, ("rev-parse", *args), env, 15.0))

    output = ask("--show-toplevel", "--git-common-dir", "--git-path", "info/exclude", "--absolute-git-dir")
    if not output:
        return None
    lines: List[Optional[str]] = [line.rstrip("\r") for line in output.split("\n")]
    if len(lines) != 4 or not all(lines):
        # A path containing a newline makes the combined output ambiguous;
        # fall back to the per-path calls.
        lines = [ask("--show-toplevel"), ask("--git-common-dir"), ask("--git-path", "info/exclude"),
                 ask("--absolute-git-dir")]
    paths = [_resolve(root, line) for line in lines if line]
    return GitInfo(*paths) if len(paths) == 4 else None


def _declared_repository(root: Path) -> Optional[GitInfo]:
    """The repository in ``GIT_DIR`` when its work tree, from ``GIT_WORK_TREE`` or
    ``core.worktree``, contains ``root``. ``GIT_DIR`` alone does not count: Git then takes
    any current folder as the work tree, so it says nothing about ``root``."""
    named, tree = os.environ.get("GIT_DIR"), os.environ.get("GIT_WORK_TREE")
    if not named:
        return None
    git_dir = Path(os.path.realpath(named))
    env = dict(clean_environment(), GIT_DIR=str(git_dir))
    if tree:
        env["GIT_WORK_TREE"] = os.path.realpath(tree)
    # Asked from the Git directory, Git answers with that folder when no work tree is set.
    info = _query(git_dir, env)
    root = Path(os.path.realpath(root))
    if info is None or info.toplevel == git_dir or info.toplevel not in (root, *root.parents):
        return None
    if any(os.path.lexists(folder / ".git") for folder in (root, *root.parents)):
        own = find_git_dir(root)  # a repository Git refused (owner, damage) is still not this one
        if own is None or own.resolve() != git_dir:
            return None
    return replace(info, declared=True)


def git_info(root: Path) -> Optional[GitInfo]:
    """Repository facts for ``root`` or ``None`` when it is not inside Git.

    Repository variables in the environment are ignored, except for a folder that only
    they connect to a repository (:func:`_declared_repository`).
    One ``git rev-parse`` call resolves all four paths, and a second one runs only when
    that finds nothing and ``GIT_DIR`` is set; inside
    :func:`git_info_cache` the result is reused for the same directory and for
    its repository top level.
    """
    cache = _GIT_INFO_CACHE
    key = os.path.realpath(str(root)) if cache is not None else None
    if cache is not None and key in cache:
        return cache[key]
    info = _query(root, clean_environment()) or _declared_repository(root)
    if cache is not None and key is not None:
        cache[key] = info
        if info is not None:
            cache[os.path.realpath(str(info.toplevel))] = info
    return info


def no_answer(root: Path) -> Optional[str]:
    """Why Git does not answer for ``root`` although a repository is there. ``None`` when it answers and
    when there is no repository: a folder without ``.git``, or one where Git itself says so."""
    if git_info(root) is not None:
        return None
    here = Path(os.path.abspath(root))
    place = next((folder for folder in (here, *here.parents) if os.path.lexists(folder / ".git")), None)
    if place is None:
        return None
    try:
        done = subprocess.run(["git", "-C", str(root), "rev-parse", "--git-dir"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.PIPE, timeout=15.0, check=False, env=dict(clean_environment(), LC_ALL="C"))
    except OSError:
        return "the program git cannot be started"
    except (ValueError, subprocess.SubprocessError):
        return "git does not end"
    if b"not a git repository" in done.stderr:
        git_dir = find_git_dir(place)
        # An empty or foreign ``.git`` is no repository. With lliki's records in it, or as a worktree or
        # submodule whose repository is somewhere else, it was one.
        lost = git_dir is None and (place / ".git").is_file()
        return "its .git is damaged or names a folder that is not here" if lost or git_dir is not None and os.path.lexists(git_dir / "lliki") else None
    if b"dubious ownership" in done.stderr:
        return "the folder belongs to another user, see git status"
    return "see git status"


def shallow_commits(root: Path) -> FrozenSet[str]:
    """The commits where the history of a shallow clone is cut: their parents are not here, so Git shows
    each of them as if it had created every file. Empty for a full clone."""
    info = git_info(root)
    try:
        return frozenset(read_text_exact(info.common_dir / "shallow").split()) if info is not None else frozenset()
    except FileNotFoundError:
        return frozenset()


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
