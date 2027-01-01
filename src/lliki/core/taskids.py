"""Task identifier allocation (F07).

One numeric counter is shared by every prefix (``TASK-001``, ``BUG-002``,
``LLIKI-054`` ...). Its only persisted state is ``task-counter.json`` under
Git's common directory (``<git-common-dir>/lliki/``), guarded by a lock in
``<git-common-dir>/lliki/locks/`` (DEC-011). Outside a Git repository, or when
the wiki root is not the repository top level, nothing is persisted: the next
number is derived from the existing tasks on every creation.

Normal path: read the counter and compare it with a cheap directory listing
(file count and highest numeric file-name suffix). Any mismatch (merge, manual
edit, deleted file) triggers one reconciling scan of every task's metadata.
A recorded counter is never lowered implicitly, so deleted ids are not reused;
``rebuild`` recomputes it from the existing tasks on explicit request.
"""
from __future__ import annotations

import contextlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterator, List, Optional

from .fsutil import atomic_write, file_lock, markdown_files, open_regular
from .gitinfo import GitInfo, git_info, is_repository_root
from .tasks import _is_task_candidate, parse_frontmatter

COUNTER_NAME = "task-counter.json"
SCHEMA_VERSION = 1
_ID = re.compile(r"^([A-Za-z][A-Za-z0-9]*)-(\d+)$")
_STEM = re.compile(r"^([A-Za-z][A-Za-z0-9]*)-(\d+)(?:-|$)")


@dataclass
class Scan:
    highest: int = 0
    count: int = 0
    ids: Dict[str, List[str]] = field(default_factory=dict)  # id -> relative paths
    mismatches: List[str] = field(default_factory=list)

    @property
    def duplicates(self) -> Dict[str, List[str]]:
        return {key: sorted(paths) for key, paths in self.ids.items() if len(paths) > 1}


def is_task_id(value: str) -> bool:
    return _ID.fullmatch(value) is not None


def tasks_dir(root: Path) -> Path:
    return root / "wiki" / "tasks"


def task_files(root: Path) -> List[Path]:
    directory = tasks_dir(root)
    if not directory.is_dir():
        return []
    # A FIFO or a device keeps its number, like an unreadable file.
    return [p for p in markdown_files(directory) if p.exists() and not p.is_dir() and _is_task_candidate(p)]


def _number(pattern: "re.Pattern[str]", value: str) -> Optional[int]:
    match = pattern.match(value)
    return int(match.group(2)) if match else None


def quick_state(root: Path) -> tuple:
    """``(file_count, highest_number_in_file_names)`` from a directory listing only."""
    files = task_files(root)
    highest = 0
    for path in files:
        number = _number(_STEM, path.stem)
        if number is not None:
            highest = max(highest, number)
    return len(files), highest


def scan(root: Path) -> Scan:
    """Full metadata scan: front-matter ids and file-name prefixes."""
    result = Scan()
    for path in task_files(root):
        result.count += 1
        relative = path.relative_to(root).as_posix()
        stem_id = _STEM.match(path.stem)
        file_id = f"{stem_id.group(1)}-{stem_id.group(2)}" if stem_id else None
        try:
            record = parse_frontmatter(path)
        except (OSError, UnicodeDecodeError):
            record = None
        meta_id = record.task_id if record and is_task_id(record.task_id) else None
        for candidate in (meta_id, file_id):
            number = _number(_ID, candidate) if candidate else None
            if number is not None:
                result.highest = max(result.highest, number)
        identity = meta_id or file_id
        if identity:
            result.ids.setdefault(identity, []).append(relative)
        if meta_id and file_id and meta_id != file_id and (meta_id.upper() != file_id.upper()):
            # A file name that carries another id (for example after a manual rename).
            result.mismatches.append(f"{relative}: file name says {file_id}, front matter says {meta_id}")
    return result


@dataclass
class Counter:
    path: Optional[Path]  # None: not persisted (no Git / subdirectory wiki)
    lock_target: Optional[Path]
    highest: Optional[int] = None
    count: Optional[int] = None

    @property
    def persisted(self) -> bool:
        return self.path is not None


def counter_location(root: Path, info: Optional[GitInfo] = None) -> Counter:
    info = info if info is not None else git_info(root)
    if info is None or not is_repository_root(root, info):
        return Counter(None, None)
    base = info.common_dir / "lliki"
    return Counter(base / COUNTER_NAME, base / "locks" / "task-counter")


def read_counter(counter: Counter) -> Counter:
    if counter.path is None or not counter.path.is_file():
        return counter
    try:
        data = json.loads(counter.path.read_bytes().decode("utf-8-sig"))
        if data.get("schema_version") != SCHEMA_VERSION:
            raise ValueError("schema")
        highest, count = int(data["highest"]), int(data["count"])
        if highest < 0 or count < 0:
            raise ValueError("range")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        counter.highest = counter.count = None  # corrupt: reconcile and rewrite
        return counter
    counter.highest, counter.count = highest, count
    return counter


def write_counter(counter: Counter, highest: int, count: int) -> None:
    if counter.path is None:
        return
    payload = {"schema_version": SCHEMA_VERSION, "highest": highest, "count": count}
    atomic_write(counter.path, json.dumps(payload, indent=2) + "\n")


@dataclass
class Allocation:
    counter: Counter
    root: Path
    number: int = 0
    reconciled: bool = False
    warnings: List[str] = field(default_factory=list)

    def next_number(self, *, floor: int = 0) -> int:
        for path in task_files(self.root):
            if not path.is_file():
                open_regular(path).close()  # raises now: the index refresh would, after the task was written
        count, name_highest = quick_state(self.root)
        state = read_counter(self.counter)
        if (
            state.persisted
            and state.highest is not None
            and state.count == count
            and name_highest <= state.highest
        ):
            highest = state.highest
        else:
            found = scan(self.root)
            self.reconciled = True
            highest = max(found.highest, state.highest or 0)
            for key, paths in found.duplicates.items():
                self.warnings.append(f"duplicate task id {key}: {', '.join(paths)}")
        self.number = max(highest, floor) + 1
        return self.number

    def commit(self) -> None:
        """Persist the allocated number after the document exists."""
        if not self.counter.persisted or not self.number:
            return
        count, _ = quick_state(self.root)
        write_counter(self.counter, self.number, count)


@contextlib.contextmanager
def allocation(root: Path) -> Iterator[Allocation]:
    """Serialize id allocation. Holds the Git-resident counter lock when the
    counter is persisted; callers also hold the tasks folder creation lock."""
    counter = counter_location(root)
    if counter.lock_target is None:
        yield Allocation(counter, root)
        return
    with file_lock(counter.lock_target):
        yield Allocation(counter, root)


@contextlib.contextmanager
def peek(root: Path) -> Iterator[Allocation]:
    """Read-only allocation for dry runs: no lock, no directories, no writes."""
    yield Allocation(counter_location(root), root)


def format_id(prefix: str, number: int, width: int) -> str:
    return f"{prefix}-{number:0{width}d}"


def rebuild(root: Path, *, dry_run: bool = False) -> dict:
    """Recompute the counter from the existing tasks (this may lower it, so ids
    of deleted tasks can be handed out again; use deliberately)."""
    counter = counter_location(root)
    found = scan(root)
    report = {
        "persisted": counter.persisted,
        "highest": found.highest,
        "tasks": found.count,
        "previous": None,
        "duplicates": found.duplicates,
        "mismatches": found.mismatches,
        "path": str(counter.path) if counter.path else None,
        "dry_run": dry_run,
    }
    if counter.persisted:
        report["previous"] = read_counter(counter).highest
    if counter.persisted and not dry_run:
        with file_lock(counter.lock_target):
            write_counter(counter, found.highest, found.count)
    return report


def status(root: Path) -> dict:
    counter = read_counter(counter_location(root))
    found = scan(root)
    return {
        "persisted": counter.persisted,
        "path": str(counter.path) if counter.path else None,
        "recorded_highest": counter.highest,
        "scanned_highest": found.highest,
        "tasks": found.count,
        "next": max(found.highest, counter.highest or 0) + 1,
        "duplicates": found.duplicates,
        "mismatches": found.mismatches,
    }
