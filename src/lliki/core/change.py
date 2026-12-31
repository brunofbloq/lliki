"""What a change contains, compared with a base commit (DEC-060). Read-only Git queries."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Sequence

from .fsutil import read_regular_bytes
from .gitinfo import _git, git_info
from .indexing import is_private_document

_BASES = ("main", "master", "origin/main", "origin/master")
_TEST_FOLDERS = {"test", "tests", "__tests__", "spec", "specs"}
_TEST_NAME = re.compile(r"^(test_.+|.+[_.-](test|tests|spec)|conftest)\.[A-Za-z0-9]+$|^.+(Test|Tests|Spec)\.(java|kt|cs|swift|scala)$")
RECORD_FILES = ("wiki/tasks/", "wiki/decisions.md", "wiki/lessons_learned.md")


class ChangeError(ValueError):
    """Invalid request; exit code 2."""


class ChangedFile(NamedTuple):
    path: str
    status: str  # added | modified | deleted
    added: Optional[int]  # lines; None for a binary file
    removed: Optional[int]


class Base(NamedTuple):
    name: str  # as given, or the branch that was found
    commit: str  # the fork point


def find_base(root: Path, ref: Optional[str]) -> Base:
    """The commit where this work left ``ref`` (default: the first of main, master and their remotes)."""
    if git_info(root) is None:
        raise ChangeError("A change can only be compared inside a Git repository")
    for name in [ref] if ref else _BASES:
        if name.startswith("-") or _git(root, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}") is None:
            continue
        fork = _git(root, "merge-base", "HEAD", name)
        if fork:
            return Base(name, fork.strip())
        raise ChangeError(f"{name} and the current commit have no common history")
    raise ChangeError(f"No such commit: {ref}" if ref else "No main or master branch found; name the base with --base REF")


def changed_files(root: Path, base: Base) -> List[ChangedFile]:
    """Files that differ between ``base`` and the working tree, new untracked files included."""
    names = _git(root, "diff", "--no-ext-diff", "--no-renames", "--relative", "--name-status", "-z", base.commit, "--", ".")
    numbers = _git(root, "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--relative", "--numstat", "-z", base.commit, "--", ".")
    fresh = _git(root, "ls-files", "-z", "--others", "--exclude-standard", "--", ".")
    if names is None or numbers is None or fresh is None:
        raise ChangeError("Git could not compare the change with its base")
    counts: Dict[str, "tuple[Optional[int], Optional[int]]"] = {}
    for line in numbers.split("\0"):
        parts = line.split("\t", 2)
        if len(parts) == 3:
            counts[parts[2]] = (None, None) if parts[0] == "-" else (int(parts[0]), int(parts[1]))
    found: Dict[str, ChangedFile] = {}
    tokens = names.split("\0")
    for status, path in zip(tokens[0::2], tokens[1::2]):
        word = {"A": "added", "D": "deleted"}.get(status[:1], "modified")
        found[path] = ChangedFile(path, word, *counts.get(path, (None, None)))
    for path in fresh.split("\0"):
        if path and path not in found:
            try:
                data = read_regular_bytes(root / path)
            except OSError:
                continue
            lines = None if b"\0" in data[:8000] else len(data.splitlines())
            found[path] = ChangedFile(path, "added", lines, None if lines is None else 0)
    return [found[path] for path in sorted(found) if not hidden(root, path)]


def hidden(root: Path, path: str) -> bool:
    """A private wiki document: what is made from a change is shared, so it is not named."""
    return path.startswith("wiki/") and path.endswith(".md") and is_private_document(root / path)


def is_test(path: str) -> bool:
    """A test file, or a helper or data file in a test folder, by common naming."""
    parts = path.split("/")
    return any(part.lower() in _TEST_FOLDERS for part in parts[:-1]) or bool(_TEST_NAME.match(parts[-1]))


# -------------------------------------------------------------- allowed paths

def allowed_paths(text: str) -> List[str]:
    """Patterns of the task's ``Allowed Paths`` section: the backticked text of each bullet."""
    from .lifecycle import _locate_section

    located = _locate_section(text, "Allowed Paths")
    if located is None:
        return []
    body = re.sub(r"<!--.*?-->", "", text[located[0]:located[1]], flags=re.DOTALL)
    found = []
    for line in body.splitlines():
        if re.match(r"^\s*[-*]\s", line):
            found += [item.strip().replace("\\", "/") for item in re.findall(r"`([^`]+)`", line)]
    return [item[2:] if item.startswith("./") else item for item in found if item.strip()]


def _pattern(value: str) -> "re.Pattern[str]":
    """``src/auth`` and ``src/auth/`` cover the folder; ``*`` stays inside one folder, ``**`` does not."""
    value = value.strip("/")
    out = ""
    index = 0
    while index < len(value):
        if value.startswith("**/", index):
            out += "(?:.*/)?"
            index += 3
        elif value.startswith("**", index):
            out += ".*"
            index += 2
        elif value[index] == "*":
            out += "[^/]*"
            index += 1
        elif value[index] == "?":
            out += "[^/]"
            index += 1
        else:
            out += re.escape(value[index])
            index += 1
    return re.compile(out + r"(?:/.*)?\Z")


def outside(paths: Sequence[str], allowed: Sequence[str]) -> List[str]:
    """The ``paths`` no pattern covers. Task and record files are always allowed."""
    patterns = [_pattern(item) for item in allowed]
    return [path for path in paths
            if not path.startswith(RECORD_FILES) and not any(pattern.match(path) for pattern in patterns)]


def uncommitted(root: Path) -> bool:
    """Whether a file other than a task or record file has uncommitted changes."""
    output = _git(root, "ls-files", "-z", "--modified", "--others", "--exclude-standard", "--", ".") or ""
    staged = _git(root, "diff", "--no-ext-diff", "--cached", "--name-only", "--relative", "-z", "--", ".") or ""
    return any(name and not name.startswith(RECORD_FILES) for name in (output + "\0" + staged).split("\0"))
