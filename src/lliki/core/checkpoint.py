"""The last checkpoint of a task, and the work since then, from Git and local records (DEC-082).

The last checkpoint is the last handover save of the task (``task standby``, ``block``,
``complete`` and ``cancel`` save one), else the commit where ``task start`` ran, or what
:func:`started` takes for it when that is not known. This is the only
definition; every view that says "since" uses it. Read-only.

Which commits since then are the task's own is not written in Git: a merge or a rebase brings in
other work. :func:`work` sorts them by what this clone knows:

* **own**: this branch's reflog says that they were made, or picked by a rebase, on this branch;
* **other**: they came from another branch: by a merge, as the new base of a rebase, by a fast
  forward, or they are on main. They are counted, never named as work of the task;
* **unsure**: nothing says which, for example in a fresh clone, which has no reflog. They are
  listed, and ``unsure`` counts them, so a view can say so.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence, Set, Tuple

from . import change, completion, frontmatter, localstate
from .fsutil import read_regular_text
from .gitinfo import _git, git_info, run_git
from .tasks import TaskRecord

SAVED, STARTED, BRANCHED, FILED, UNKNOWN = "save", "start", "branch", "file", "unknown"
MAX_RANGE = 2000  # commits looked at; more is no single task
MAX_MOVES = 1000  # reflog entries
MAX_REBASES = 20
_COMMIT = re.compile(r"[0-9a-f]{7,64}")
# The subject of a reflog entry that made the commit it names.
_MADE = re.compile(r"(?:commit|cherry-pick|revert|am)\b|(?:merge|pull)\b.{0,1000}: Merge made by|(?:pull[^:]{0,200} )?rebase[^:]{0,40}\((?:pick|reword|edit|squash|fixup|continue)\)")
_ONTO = re.compile(r"(?:pull|rebase)[^:]{0,200}: .{0,1000} onto ([0-9a-f]{40,64})\Z")
_START = re.compile(r"(?:pull[^:]{0,200} )?rebase[^:]{0,40}\(start\)")
_LEFT = re.compile(r"checkout: |" + _START.pattern)
_FORWARD = re.compile(r"(?:pull|merge)\b.{0,1000}: Fast-forward\Z")


class Checkpoint(NamedTuple):
    kind: str
    commit: Optional[str]  # the full id, also when it is not in this history
    notes: Tuple[str, ...]  # what makes it less than certain
    inside: bool = True  # the commit is in this history
    first: Optional[str] = None  # FILED: the first commit that counts; ``commit`` is the one before it, if any


class Work(NamedTuple):
    commits: List[str]  # own and unsure, newest first
    other: int
    unsure: int
    minimum: bool = False  # there are more commits than MAX_RANGE, so every count is at least this


def _resolve(root: Path, value: object) -> Optional[str]:
    if not isinstance(value, str) or not _COMMIT.fullmatch(value):
        return None
    return _git(root, "rev-parse", "--verify", "--quiet", f"{value}^{{commit}}")


def _inside(root: Path, commit: str, end: str) -> bool:
    return _git(root, "merge-base", "--is-ancestor", commit, end) is not None


def started(root: Path, record: TaskRecord, text: str, end: str) -> Checkpoint:
    """Where ``task start`` ran, by the commit saved in the task file ``text``. Without one, as for a
    task that started before the first commit: the first commit that has the task file. When no commit
    has it, the start is unknown: where the branch left main or master, or all commits when the work
    is on that branch, has no commit of its own, or there is no such branch."""
    saved = str(frontmatter.parse(text).get(completion.BASE_KEY) or "")
    commit = _resolve(root, saved)
    if commit is not None:
        inside = _inside(root, commit, end)
        # A rebase gives the start commit a new id. The old one still tells which commits are older.
        return Checkpoint(STARTED, commit, () if inside else ("the start commit was rewritten or is on another branch",), inside)
    why = "the start commit is gone" if saved else "no start commit was saved"
    added = _git(root, "log", "--diff-filter=A", "--no-renames", "--no-show-signature", "--no-color", "--format=%H", end, "--",
                 f":(literal){record.path.relative_to(root).as_posix()}")
    if added and added.split():
        first = added.split()[-1]
        return Checkpoint(FILED, _resolve_parent(root, first), (why,), first=first)
    branch = _git(root, "symbolic-ref", "--quiet", "HEAD") or _rebasing(root)
    if branch not in ("refs/heads/main", "refs/heads/master"):
        try:
            base = change.find_base(root, None)
            if base.commit != end:  # else the branch has nothing of its own yet
                return Checkpoint(BRANCHED, base.commit, (f"{why}, so the start is unknown: this is where the branch left {base.name}",))
        except (OSError, ValueError):
            pass
    return Checkpoint(UNKNOWN, None, (f"{why}, so the start is unknown: these are the last commits of the branch",))


def _resolve_parent(root: Path, commit: str) -> Optional[str]:
    return _git(root, "rev-parse", "--verify", "--quiet", f"{commit}^1^{{commit}}")


def last(root: Path, record: TaskRecord, text: str, end: str) -> Checkpoint:
    """The last checkpoint of ``record``; ``text`` is its file and ``end`` the current commit."""
    note = ""
    try:
        saved = localstate.read(root, localstate.HANDOVER, localstate.task_key(record.task_id))
    except ValueError:
        saved, note = None, "the last handover save cannot be read"
    if saved is not None and saved.get("task_id") == record.task_id:
        commit = _resolve(root, saved.get("commit"))
        if commit is not None:
            inside = _inside(root, commit, end)
            return Checkpoint(SAVED, commit, () if inside else ("that save is from another branch or was rewritten",), inside)
        note = "the commit of the last save is gone" if saved.get("commit") else "the last save names no commit"
    start = started(root, record, text, end)
    return start._replace(notes=((note,) if note else ()) + start.notes)


# --------------------------------------------------------------- the work since then

def _list(root: Path, *args: str) -> Optional[List[str]]:
    output = _git(root, "rev-list", *args, "--")
    return None if output is None else output.split()


def _range(root: Path, point: Checkpoint, end: str) -> Optional[List[str]]:
    """The commits after ``point``, newest first. When it is not in this history, the commits that
    are new compared with it: one that a rebase copied has the same change and is not new."""
    if point.commit is None:
        return _list(root, f"-n{MAX_RANGE + 1}", end)
    if not point.inside:
        sides = _git(root, "rev-list", "--count", "--left-right", f"{point.commit}...{end}", "--")
        if sides is not None and all(int(side) <= 300 for side in sides.split()):  # it compares every change
            found = _list(root, "--right-only", "--cherry-pick", f"{point.commit}...{end}")
            if found is not None:
                return found
    return _list(root, f"-n{MAX_RANGE + 1}", f"{point.commit}..{end}")


def _moves(root: Path, branch: str, since: Optional[str]) -> List[Tuple[str, str]]:
    """``(new commit, subject)`` of each move of ``branch``, newest first, back to ``since``."""
    output = _git(root, "log", "-g", f"-n{MAX_MOVES}", "--no-show-signature", "--no-color", "--format=%H %gs", branch, "--")
    moves = [(line[:line.find(" ")], line[line.find(" ") + 1:]) for line in (output or "").split("\n") if " " in line]
    oldest = max((number for number, move in enumerate(moves) if move[0] == since), default=len(moves))
    return moves[:oldest]


def _rebasing(root: Path) -> Optional[str]:
    """The branch of a rebase that has not finished: HEAD is detached until it has."""
    info = git_info(root)
    for folder in ("rebase-merge", "rebase-apply") if info is not None else ():
        try:
            name = read_regular_text(info.git_dir / folder / "head-name").strip()
        except (OSError, ValueError):
            continue
        if name.startswith("refs/heads/"):
            return name
    return None


def _trunks(root: Path, branch: str) -> List[str]:
    """main and master, here and on the remote, unless the work is on that branch itself."""
    own = branch[len("refs/heads"):]  # "/topic"
    found = [name for name in ("refs/heads/main", "refs/heads/master", "refs/remotes/origin/main", "refs/remotes/origin/master")
             if not own or not name.endswith(own)]
    return [name for name in found if _git(root, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}") is not None]


def work(root: Path, point: Checkpoint, end: str) -> Optional[Work]:
    """The commits since ``point``, sorted as the module docstring says. ``None`` when Git does not answer."""
    everything = _range(root, point, end)
    if everything is None:
        return None
    if not everything:
        return Work([], 0, 0)
    minimum, everything = len(everything) > MAX_RANGE, everything[:MAX_RANGE]
    span = (f"{point.commit}..{end}",) if point.commit else (end,)
    branch = _git(root, "symbolic-ref", "--quiet", "HEAD")
    if branch is not None:
        moves = _moves(root, branch, point.commit)
    else:
        # The reflog of HEAD also has what was committed here on other branches, so only its entries
        # since the last checkout count, and the first one tells where that led.
        branch, moves = _rebasing(root) or "HEAD", _moves(root, "HEAD", point.commit)
        moves = moves[:next((number for number, move in enumerate(moves) if _LEFT.match(move[1])), -1) + 1]
    made = {commit for commit, subject in moves if _MADE.match(subject)}
    tips: List[str] = []
    rebases = 0
    for number, (commit, subject) in enumerate(moves):
        onto = _ONTO.match(subject)
        if onto is not None:
            tips.append(onto.group(1))
            # What was picked is this branch's work, unless other work had come in before.
            if rebases < MAX_REBASES and not any(_FORWARD.match(older) for _, older in moves[number + 1:]):
                made.update(_list(root, f"-n{MAX_RANGE}", "--first-parent", f"{onto.group(1)}..{commit}") or ())
            rebases += 1
        elif _FORWARD.match(subject) or _START.match(subject):
            tips.append(commit)
    line = _list(root, f"-n{MAX_RANGE}", "--first-parent", *span)
    # A tip that is gone would stop the whole question, so each one is checked.
    known = [tip for tip in dict.fromkeys(tips[:100]) if _resolve(root, tip)] + _trunks(root, branch)
    apart = _list(root, f"-n{MAX_RANGE}", *span, "--not", *known) if known else None
    straight = set(everything if line is None else line)
    new = set(everything if apart is None else apart)
    own = [commit for commit in everything if commit in made or (commit in straight and commit in new)]
    return Work(own, len(everything) - len(own), sum(commit not in made for commit in own), minimum)


def files(root: Path, commits: Iterable[str]) -> Optional[List[str]]:
    """The files these commits changed, relative to the top of the repository, sorted. Of a merge only
    what differs from both sides, so the merged work is not in it. ``None`` when Git does not answer."""
    wanted = "".join(f"{commit}\n" for commit in commits)
    if not wanted:
        return []
    done = run_git(root, "diff-tree", "--stdin", "--root", "-r", "-c", "--no-renames", "--no-ext-diff", "--name-only",
                   "--no-commit-id", "-z", timeout=60, input=wanted.encode("ascii"))
    if done is None or done.returncode != 0:
        return None
    return sorted({name for name in done.stdout.decode("utf-8", errors="replace").split("\0") if name})


# --------------------------------------------------------------- is the note older

def candidates(root: Path, start: Checkpoint, end: str) -> List[str]:
    """The commits that can be later than the note, newest first: all since the task started, also
    those that are other work, because the code changed with them too. Not only those since the last
    save: a save keeps the note and its age. When the start is not known, all commits."""
    return (_range(root, start, end) if start.kind == STARTED else _list(root, f"-n{MAX_RANGE}", end)) or []


def later(root: Path, noted_ns: int, newest: Sequence[str], edited: Iterable[str]) -> Dict[str, int]:
    """How many of the commits ``newest`` (see :func:`candidates`) and of the ``edited`` files (relative
    to the top of the repository) are later than a note written at ``noted_ns``. File times are a
    hint (DEC-067), so a view says "may".

    ``deleted`` counts the files that may have been deleted later. A deletion has no time, but the
    folder it was in does: one that did not change after the note lost nothing after it.

    A commit time has whole seconds. In the same second the time of the reflog decides, which Git
    writes with the newest commit. An edit counts after two seconds, the step of some file systems."""
    found = {"commits": 0, "edits": 0, "deleted": 0}
    info = git_info(root)
    if info is None or noted_ns <= 0:
        return found
    if newest:
        output = run_git(root, "log", "--no-walk=unsorted", "--stdin", "--no-show-signature", "--format=%ct %P",
                         input="".join(f"{commit}\n" for commit in newest).encode("ascii"))
        facts = [line.split() for line in (output.stdout.splitlines() if output is not None and output.returncode == 0 else []) if line]
        times = [int(fact[0]) for fact in facts]
        merges = {commit for commit, fact in zip(newest, facts) if len(fact) > 2}
        second = noted_ns // 10**9
        after = [commit for commit, time in zip(newest, times) if time > second]
        if not after and times and times[0] == second:
            try:
                after = newest[:1] if (info.git_dir / "logs" / "HEAD").stat().st_mtime_ns > noted_ns else []
            except OSError:
                pass
        # A commit of task records alone changes no code. Only the first ones are looked at one by one.
        # A merge brings in code whose own commits can be older than the note.
        found["commits"] = len(after[20:]) + sum(commit in merges or bool(changed_names(files(root, [commit]) or ()))
                                                 for commit in after[:20])
    for name in edited:
        path = info.toplevel / name
        try:
            found["edits"] += path.lstat().st_mtime_ns > noted_ns + 2 * 10**9
        except (FileNotFoundError, NotADirectoryError):
            found["deleted"] += _folder_time(path, info.toplevel) > noted_ns + 2 * 10**9
        except (OSError, ValueError):
            found["deleted"] += 1  # nobody can tell
    return found


def _folder_time(path: Path, top: Path) -> int:
    """When the nearest folder above ``path`` that still exists last gained or lost an entry."""
    for folder in path.parents:
        try:
            return folder.stat().st_mtime_ns
        except (FileNotFoundError, NotADirectoryError):
            if folder == top:
                break
        except OSError:
            break
    return 2 ** 63


def changed_names(names: Iterable[str]) -> Set[str]:
    """Those of ``names`` that are no task or record file: lliki writes these itself."""
    return {name for name in names if not any(f"/{name}".find(f"/{record}") >= 0 for record in change.RECORD_FILES)}
