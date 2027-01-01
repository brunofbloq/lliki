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

:func:`scope` is the same for the whole task: what a reviewer reads, what the completion evidence
lists and what the notes of ``task complete`` look at (DEC-083).

A shallow clone ends at commits whose parents are not here. Git shows such a commit as if it had
created every file, so it is never the start of anything and its files are not listed: the views say
that the history is cut and how to get the rest (DEC-086). What lies after it is complete.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Sequence, Set, Tuple

from . import change, completion, frontmatter, localstate
from .fsutil import read_regular_text, read_text_exact
from .gitinfo import _git, git_info, run_git, shallow_commits
from .tasks import TaskRecord, canonical_status, load_tasks, shown_id

SAVED, STARTED, BRANCHED, FILED, UNKNOWN, SINCE = "save", "start", "branch", "file", "unknown", "since"
MAX_RANGE = 2000  # commits looked at; more is no single task
MAX_MOVES = 1000  # reflog entries
MAX_REBASES = 20
CUT = "the history of this clone is cut (shallow), `git fetch --unshallow` gets the rest"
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
    doubtful: FrozenSet[str] = frozenset()  # the commits that ``unsure`` counts
    cut: bool = False  # the range reaches a commit where a shallow clone is cut; that commit is left out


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
    shallow = shallow_commits(root)
    if saved and shallow:
        why = "the start commit is not in this clone"
    added = _git(root, "log", "--diff-filter=A", "--no-renames", "--no-show-signature", "--no-color", "--format=%H", end, "--",
                 f":(literal){record.path.relative_to(root).as_posix()}")
    if added and added.split():
        first = added.split()[-1]
        if first in shallow:  # it only looks as if it had created the file
            return Checkpoint(UNKNOWN, None, (f"{why}, so the start is unknown", CUT))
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
    shallow = shallow_commits(root)
    complete = [commit for commit in everything if commit not in shallow]
    cut, everything = len(complete) < len(everything), complete
    if not everything:
        return Work([], 0, 0, cut=cut)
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
    doubtful = frozenset(commit for commit in own if commit not in made)
    return Work(own, len(everything) - len(own), len(doubtful), minimum, doubtful, cut)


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


# --------------------------------------------------------------- the whole task

class Scope(NamedTuple):
    point: Checkpoint  # where the work starts
    base: str  # what to compare with: the commit before the first one of the task, or the empty tree
    end: str  # the last commit
    worktree: bool  # uncommitted changes belong to it too
    work: Work
    names: Set[str]  # files of the task's own commits, relative to the root
    shared: Set[str]  # those that other work between ``base`` and ``end`` changed too
    between: int  # commits on main or from other branches between ``base`` and ``end``
    notes: Tuple[str, ...]
    mixed: Tuple[str, ...] = ()  # tasks that ran on this branch at the same time


class Finish(NamedTuple):
    end: str
    worktree: bool
    note: str
    known: bool  # ``end`` is where the task ended, not only the current commit
    start: Optional[str] = None  # where the evidence begins: it also holds after a rebase and in a clone without a reflog


def empty_tree(root: Path) -> Optional[str]:
    """What the first commit of a repository is compared with. Its id depends on the hash of the repository."""
    done = run_git(root, "hash-object", "-t", "tree", "--stdin", input=b"")
    return done.stdout.decode("ascii", "replace").strip() if done is not None and done.returncode == 0 else None


def finish(root: Path, record: TaskRecord, text: str, head: str) -> Optional[Finish]:
    """Where a completed task ended, from its completion evidence; ``None`` for a task that is not
    completed. Work on the next task of the branch comes after it. With uncommitted changes, or after a
    rebase or squash, it is the commit that brought the evidence into the task file."""
    if canonical_status(str(frontmatter.parse(text).get("status") or "")) != "completed":
        return None
    try:
        block, there = completion.recorded_range(text), completion.has_block(text)
    except ValueError:  # duplicate or unbalanced markers
        block, there = None, True
    if block is None and there:
        return Finish(head, True, "the completion evidence cannot be read, so later work counts too", False)
    if block is None:
        return Finish(head, True, "the task has no completion evidence, so later work counts too", False)
    line, first, last_commit, dirty = block
    start = _resolve(root, first)

    def ended(end: str) -> Finish:
        return Finish(end, False, "", True, start if start is not None and _inside(root, start, end) else None)

    commit = _resolve(root, last_commit)
    if commit is not None and not dirty and _inside(root, commit, head):
        return ended(commit)
    brought = _brought(root, line, record.path.relative_to(root).as_posix(), head)
    if brought is not None and brought not in shallow_commits(root):
        return ended(brought)
    return Finish(head, True, "" if dirty else "the last commit of the task is not in this history, so later work counts too", False)


def scope(root: Path, record: TaskRecord, text: str, end: str, *, since: Optional[str] = None, worktree: bool = True,
          finished: Optional[Finish] = None) -> Scope:
    """The work of ``record`` up to ``end``, and with ``since`` only what came after that commit.

    ``finished``: ``end`` is where the task ended, and its evidence may say where it began. When none
    of the commits up to there is known as its own, as after a fast forward of another branch, all of
    them are ``unsure`` instead of left out."""
    point = started(root, record, text, end)
    recorded = finished.start if finished is not None and since is None else None
    if recorded and not (point.kind == STARTED and point.inside and point.commit and _inside(root, point.commit, recorded)):
        point = Checkpoint(STARTED, recorded, ())  # the evidence knows better than a start that is gone, or its author began earlier
    if since is not None:
        inside = _inside(root, since, end)
        if point.commit is not None and point.inside and inside and since != point.commit and _inside(root, since, point.commit):
            point = point._replace(notes=point.notes + ("the task started after the commit of --since",))
        else:
            point = Checkpoint(SINCE, since, () if inside else (
                "the commit of --since was rewritten or is on another branch, so a commit that changed since is listed as a whole",), inside)
    found: Optional[Work] = Work([], 0, 0) if point.kind == UNKNOWN else work(root, point, end)
    if found is None:
        raise change.ChangeError("Git could not list the commits of the task")
    kept = (_list(root, f"-n{MAX_RANGE}", f"{recorded}..{end}") or []) if recorded else []
    before = 0  # commits since the start that the author of the evidence left out
    if finished and since is None and found.other and not set(found.commits) & set(kept or found.commits):
        every = [commit for commit in kept or (_range(root, point, end) or [])[:MAX_RANGE] if commit not in shallow_commits(root)]
        if kept and recorded != point.commit:
            before = int(_git(root, "rev-list", "--count", f"{point.commit}..{recorded}", "--") or 0)
        found = Work(every, 0, len(every), found.minimum, frozenset(every), found.cut)
    notes = point.notes
    if point.kind == UNKNOWN:
        why = notes[0].split(",", 1)[0]
        notes = (f"{why}, so the start of the task is unknown and only uncommitted changes are listed: name the start with --base", *(note for note in notes if note == CUT))
    if point.kind == FILED:
        notes = (*notes[:-1], f"{notes[-1]}, so the work is counted from the first commit with the task file")
    if worktree and resolve_ref(root, "MERGE_HEAD") is not None:
        notes += ("a merge is not finished, so the uncommitted changes include the merged work",)
    if recorded and recorded != point.commit:  # what is known as other work is counted as it was before the completion
        inside_range = set(kept)
        before += sum(commit not in inside_range for commit in found.commits)
        doubtful = found.doubtful & inside_range
        found = found._replace(commits=[commit for commit in found.commits if commit in inside_range], unsure=len(doubtful), doubtful=doubtful)
    if before:
        notes += (f"{_commits(before)} between `task start` and this range not counted, `--base COMMIT` counts them",)
    mixed = _mixed(root, record, found.commits, end) if point.kind in (STARTED, SINCE) else ()  # else the own start is not certain
    names = files(root, found.commits)
    base, other = _base(root, point, found.commits, end)
    touched = files(root, other)
    if names is None or touched is None or base is None:
        raise change.ChangeError("Git could not list the files of the task")
    own = change.below(root, names)
    return Scope(point, base, end, worktree, found, own, own & change.below(root, touched), len(other), notes, mixed)


def _commits(count: int) -> str:
    return f"{count} commit{'' if count == 1 else 's'}"


def remarks(found: Scope) -> List[str]:
    """What a reader has to know about the files of ``found``. The summary, the completion evidence and
    the block of ``task complete`` all say these lines, so none of them leaves out work in silence."""
    lines, least = [], "at least " if found.work.minimum else ""
    if found.work.unsure:
        which = "these" if found.work.unsure == len(found.work.commits) else f"{found.work.unsure} of these"
        lines.append(f"Git cannot tell whether {which} commits are other work, so their files are listed")
    if found.work.minimum:
        lines.append(f"only the newest {MAX_RANGE} commits were looked at, so files can be missing")
    if found.work.other:
        lines.append(f"{least}{_commits(found.work.other)} on main or from other branches not counted"
                     + (f" ({found.between} in this range)" if found.between else "") + ", `--base COMMIT` counts them")
    lines += found.notes
    if found.work.cut and CUT not in lines:
        lines.append(f"{CUT}, so commits are missing here")
    return lines + ([f"commits of {_few(found.mixed)} on this branch may be in here"] if found.mixed else [])


def _few(names: Sequence[str]) -> str:
    return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")


def _brought(root: Path, line: str, name: str, end: str) -> Optional[str]:
    """The commit that brought the text ``line`` into the file ``name``. A rebase keeps it findable."""
    found = _git(root, "log", f"-S{line}", "--no-renames", "--no-ext-diff", "--no-show-signature", "--no-color", "--format=%H",
                 end, "--", f":(literal){name}")
    return found.split()[-1] if found and found.split() else None


def _mixed(root: Path, record: TaskRecord, own: Sequence[str], end: str) -> Tuple[str, ...]:
    """The other tasks that certainly ran among the commits ``own`` of ``record``: each was started at one
    of them, and has a commit after that which is one of them too. Anything less certain is not named, as a
    start that a rebase replaced, or a task that was worked on in another branch. Nothing is left out for
    it: nobody can tell whose each commit is."""
    mine, found, head = set(own), [], resolve_ref(root, "HEAD") or end
    for other in load_tasks(root) if own else ():
        text = read_text_exact(other.path)
        saved = str(frontmatter.parse(text).get(completion.BASE_KEY) or "")
        begun = next((commit for commit in own if commit.startswith(saved)), None) if _COMMIT.fullmatch(saved) else None
        if other.path == record.path or begun is None or begun == end:
            continue
        done = finish(root, other, text, head)
        first, last_one = (done.start or begun, done.end) if done is not None and done.known else (begun, end)
        after = mine & set(_list(root, last_one, f"^{first}", f"^{begun}") or ())  # its evidence may name a later start
        if after and _started_here(root, other, saved, mine, end, head):
            found.append(shown_id(other))
    return tuple(found)


def _started_here(root: Path, other: TaskRecord, saved: str, mine: Set[str], end: str, head: str) -> bool:
    """Whether ``other`` started on the branch of the commits ``mine``, and not on one that left it there."""
    brought = _brought(root, f'{completion.BASE_KEY}: "{saved}"', other.path.relative_to(root).as_posix(), head)
    if brought is None or brought in mine:
        return True  # the start is not committed yet, so it was made in this folder
    if brought in shallow_commits(root):
        return False  # nobody can tell
    return not _inside(root, brought, end) and end in (_list(root, "--first-parent", f"{saved}..{brought}") or ())


def changes(root: Path, found: Scope) -> List[change.ChangedFile]:
    """What the work of ``found`` changed, private documents included: its files as they differ from the base."""
    wanted = set(found.names)
    if found.worktree:
        wanted |= {item.path for item in change.changed_files(root, change.Base("", found.end), private=True)}
    items = change.changed_files(root, change.Base("", found.base), None if found.worktree else found.end, private=True)
    return [item for item in items if item.path in wanted]


def resolve_ref(root: Path, name: str) -> Optional[str]:
    return None if name.startswith("-") else _git(root, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}")


def _base(root: Path, point: Checkpoint, own: List[str], end: str) -> Tuple[Optional[str], List[str]]:
    """The commit before the first one in ``own``, and the commits of other work after it. A commit that
    is not after the parent of the oldest one, by a side branch, moves it back to the start."""
    if not own:
        return end, []
    starts = [_resolve_parent(root, own[-1])]
    if point.commit is not None:
        starts.append(point.commit if point.inside else _git(root, "merge-base", point.commit, end))
    starts.append(None)
    for start in starts:
        span = _list(root, f"{start}..{end}" if start else end)
        if start is None and span is not None and shallow_commits(root) & set(span):
            raise change.ChangeError(f"Git cannot tell what the task changed: {CUT}")  # the empty tree is not what was before
        if span is not None and set(own) <= set(span):
            mine = set(own)
            return start or empty_tree(root), [commit for commit in span if commit not in mine]
    return None, []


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
