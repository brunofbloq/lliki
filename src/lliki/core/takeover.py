"""What an agent needs to continue the work: the plain ``lliki context`` view (TASK-136).

:func:`collect` reads the task file, the scratchpad, Git and the local records; it runs no
check and writes nothing. :func:`render` is the text view. It shows the next action and the
blocker, which are private local notes, and marks them. :func:`public` is the part for
``context --json``: it only says whether they are written.

Every list has a limit, and a cut list says how many entries are missing and which command
shows them. What cannot be read is named as missing, never skipped. A command between backticks
runs as it is printed, in the folder where the view was printed.
"""
from __future__ import annotations

import os
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from . import capture, change, checkpoint, completion, criteria, frontmatter, lifecycle, patching, verify
from .context import SCRATCHPAD_SECTIONS, _not_regular, scratchpad_problem, scratchpad_route
from .contextexport import decision_line, estimate_tokens, one_line as _line, short_decisions
from .criteria import sections
from .fsutil import is_markdown, read_regular_text, read_text_exact
from .gitinfo import _git, git_info, linked_worktrees, run_git, uncommitted_paths
from .indexing import is_private_document
from .links import ENDINGS
from .paths import SCRATCHPAD_RELATIVE_PATH, TASKS_INDEX_RELATIVE_PATH, WIKI_INDEX_RELATIVE_PATH, scratchpad_path
from .tasks import TaskRecord, canonical_status, load_tasks, parse_frontmatter, parse_task_text, shown_id, shown_path, task_label

HERE, ELSEWHERE, MARKED = "scratchpad", "other-worktree", "task-file"
MAX_ITEMS = 5
MAX_FILES = 8
MAX_NOTE = 600
MAX_PATH = 1000  # somebody has to open it, so only an impossible one is cut
_OPEN_STATUSES = ("active", "blocked", "standby")
_LINK = re.compile(r"\[\[([^\[\]|#\n]{1,300})")


# --------------------------------------------------------------------- text

def _linked(rows: Optional[List[Dict[str, Any]]], shown: Sequence[criteria.Criterion]) -> Dict[str, Any]:
    """What the criteria gain when the author linked a check to one: the state of the linked checks for
    each criterion in ``shown``, and the counts of all of them. Nothing without a link."""
    if not rows:
        return {}
    states = {row["number"]: row["state"] for row in rows}
    counts = {state or "none": list(states.values()).count(state) for state in verify.LINK_WORDS}
    numbers = {item.number for item in shown}
    return {"linked": {"counts": counts, "items": [states.get(item.number) for item in shown],
                       "hidden": any(state != "valid" for number, state in states.items() if number not in numbers)}}


def _criteria_lines(work: Dict[str, Any]) -> List[str]:
    """The open criteria. With links each has the state of its linked check in front, and the first line
    counts all criteria, so that a ticked or cut one without a passed check is not lost."""
    found, hidden = work["criteria"], work["unread"].get("criteria")
    if not found["total"]:
        return ["Open criteria: " + hidden.replace("the acceptance criteria ", "", 1) if hidden else "Open criteria: none written"]
    head, marks = f"Open criteria: {found['open']} of {found['total']}", [""] * len(found["items"])
    if "linked" in found:
        linked = found["linked"]
        counts = [f"{linked['counts'][state or 'none']} {word.replace('check ', '')}" for state, word in verify.LINK_WORDS.items()
                  if linked["counts"][state or "none"]]
        head += f" (checks linked by the author, all {found['total']}: {', '.join(counts)}" + (
            f"; {_status_command(work)})" if linked["hidden"] else ")")
        marks = [f"[{verify.LINK_WORDS[state]}] " for state in linked["items"]]
    return [head, *(f"- {mark}{item}" for mark, item in zip(marks, found["items"])),
            *_more(len(found["items"]), found["open"], _export(work)), *([f"- {hidden}"] if hidden else [])]


def _goal(body: str) -> str:
    """The first paragraph, marked when more text follows. Empty when none is written."""
    lines = body.strip().split("\n")
    end = next((number for number, line in enumerate(lines) if not line.strip()), len(lines))
    first = _line("\n".join(lines[:end]), 400)
    return first + (" [cut]" if first and end < len(lines) and not first.endswith("[cut]") else "")


def _note(body: Optional[str], default: str = "") -> Optional[str]:
    """A scratchpad section, or ``None`` when nothing or only the ``default`` text is written there."""
    if body is None or body.strip().lower() in lifecycle._NONE or body.split() == default.split():
        return None
    return _line(body[2:] if body.startswith("- ") else body, MAX_NOTE)


def _unread(body: str, parts: Dict[str, str], note: str, notes: Dict[str, str]) -> Tuple[Dict[str, str], Dict[str, str]]:
    """``(why, text)`` of the sections that a code block can hide. ``text`` has what stands below the heading
    of a note in that block: shown with the reason, because pasted text can hold such a heading too."""
    why: Dict[str, str] = {}
    shown: Dict[str, str] = {}
    hidden = None if "goal" in parts else criteria.unread(body, "goal")
    if hidden:
        why["goal"] = f"cannot be read: {hidden.reason}"
    problem = criteria.problem(body)
    if problem:
        why["criteria"] = problem
    for name in ("next action", "blocker"):
        hidden = None if name in notes else criteria.unread(note, name, SCRATCHPAD_SECTIONS)
        if hidden:
            why[name.replace(" ", "_")] = f"cannot be read for certain: {hidden.reason}"
            shown[name] = hidden.text or ""
    return why, shown


# ------------------------------------------------------------------- facts

def _elsewhere(root: Path) -> List[Tuple[Path, str]]:
    """``(worktree, task file)`` for each other worktree of the clone with an active task."""
    here = root.resolve()
    named = set()
    for worktree in linked_worktrees(root):
        try:
            other = worktree.resolve()
            scratch = other / SCRATCHPAD_RELATIVE_PATH
            # Foreign input: no link is followed and the size is bounded, as in lifecycle.
            if (other == here or lifecycle._linked_part(other, SCRATCHPAD_RELATIVE_PATH) is not None
                    or not scratch.is_file() or scratch.stat().st_size > lifecycle._FOREIGN_READ_LIMIT):
                continue
        except OSError:
            continue
        rel = scratchpad_route(other)[1]
        if rel and lifecycle._linked_part(other, rel) is None:
            named.add(rel)
    return [(Path(found), rel) for rel in sorted(named) for found in lifecycle.other_worktrees_active(root, rel)]


def _private_blobs(base: Path, specs: Sequence[str]) -> Dict[str, Optional[bool]]:
    """Whether each object that Git knows as a ``spec`` has the private mark. ``None`` when it is
    missing; a spec without an answer is not in the result."""
    done = run_git(base, "cat-file", "--batch", timeout=60,
                   input="".join(spec + "\n" for spec in specs).encode("utf-8", "replace")) if specs else None
    found: Dict[str, Optional[bool]] = {}
    data, position = done.stdout if done is not None else b"", 0
    for spec in specs:
        end = data.find(b"\n", position)
        head = data[position:end].split(b" ") if end >= 0 else []
        position = end + 1
        if len(head) == 3 and head[1] == b"blob" and head[2].isdigit():
            content = data[position:position + int(head[2])]
            position += len(content) + 1
            encoding = "utf-16" if content[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
            found[spec] = frontmatter.is_private(content.decode(encoding, "replace"))
        elif head and head[-1] == b"missing":
            found[spec] = None
        else:
            break  # not the expected answer: what follows stays unknown
    return found


def _deleted_private(base: Path, names: Sequence[str]) -> Set[str]:
    """Those of the deleted files ``names`` whose version in the last commit or in the index is
    private. One that Git cannot show counts as private."""
    asked = [name for name in names if "\n" not in name]
    known = _private_blobs(base, [f"{where}:./{name}" for name in asked for where in ("HEAD", "")])
    answers = {name: [known.get(f"{where}:./{name}") for where in ("HEAD", "")] for name in asked}
    return {name for name in names
            if True in answers.get(name, []) or all(item is None for item in answers.get(name, []))}


def _moved_private(base: Path, commits: Sequence[str]) -> Dict[str, bool]:
    """For each file that ``commits`` deleted or renamed: whether its text was private. The new name of
    a renamed private file counts too."""
    done = run_git(base, "diff-tree", "--stdin", "--root", "-r", "-M", "--diff-filter=DR", "--raw", "--no-abbrev", "--no-ext-diff",
                   "--no-commit-id", "-z", timeout=60, input="".join(f"{commit}\n" for commit in reversed(commits)).encode("ascii"))
    if done is None or done.returncode != 0:
        return {}
    tokens = iter(done.stdout.decode("utf-8", errors="replace").split("\0"))
    moves = []
    for token in tokens:
        meta = token.split(" ")
        if len(meta) == 5:
            old = next(tokens, "")
            moves.append((meta[2], old, next(tokens, "") if meta[4].startswith("R") else old))
    marks = _private_blobs(base, list(dict.fromkeys(blob for blob, old, _ in moves if is_markdown(old))))
    found: Dict[str, bool] = {}
    for blob, old, new in moves:  # the oldest first, so a file that moved twice keeps its mark
        private = _in_private_place(old) or found.get(old, False) or (is_markdown(old) and marks.get(blob) is not False)
        found[old] = private
        if new != old:
            found[new] = private
    return found


def _commits(root: Path, record: TaskRecord, text: str, renamed: Set[Path]) -> Tuple[Dict[str, Any], List[str]]:
    """The commits and their files since the last checkpoint, as :mod:`checkpoint` defines it, and
    the commits that can be later than the note."""
    data: Dict[str, Any] = {"since": None, "checkpoint": checkpoint.UNKNOWN, "note": "", "count": None, "latest": [],
                            "earlier": 0, "other": 0, "unsure": 0, "minimum": False, "files": {"count": None, "private": 0, "records": 0, "names": []}}
    info = git_info(root)
    if info is None:
        return {**data, "note": "not a Git repository, or Git does not answer"}, []
    end = completion.head(root)
    if end is None:
        return {**data, "note": "no commit yet"}, []
    try:
        point, start = checkpoint.last(root, record, text, end), checkpoint.started(root, record, text, end)
    except ValueError:
        point = start = checkpoint.Checkpoint(checkpoint.UNKNOWN, None, ("the start of the task is not known",))
    candidates = checkpoint.candidates(root, start, end)
    shown = point.first or point.commit
    data.update(checkpoint=point.kind, note="; ".join(point.notes), since=shown[:7] if shown else None)
    work = checkpoint.work(root, point, end)
    listed = None if work is None else "" if not work.commits else _git(
        root, "log", "--no-walk=unsorted", "--no-show-signature", "--no-color", "--format=%h %s", *work.commits[:MAX_ITEMS], "--")
    if work is None or listed is None:
        return {**data, "note": "Git could not list the commits"}, candidates
    if point.kind == checkpoint.SAVED:
        whole = checkpoint.work(root, start, end)
        data["earlier"] = None if whole is None else len(set(whole.commits) - set(work.commits))
    if work.cut and checkpoint.CUT not in point.notes:
        data["note"] = "; ".join([*point.notes, checkpoint.CUT])
    data.update(count=len(work.commits), other=work.other, unsure=work.unsure, minimum=work.minimum,
                latest=[_line(line, 100) for line in listed.split("\n") if line])
    names = checkpoint.files(root, work.commits)
    if names is not None:
        plain = sorted(checkpoint.changed_names(names))
        moved = _moved_private(info.toplevel, work.commits)
        open_names = [name for name in plain if name in moved and not moved[name] and not os.path.lexists(info.toplevel / name)]
        private = _private_paths(info.toplevel, [name for name in plain if name not in open_names], renamed)
        private |= {name for name in plain if moved.get(name)}
        data["files"] = {"count": len(names), "private": len(private), "records": len(names) - len(plain),
                         "names": [_line(name) for name in plain if name not in private][:MAX_FILES]}
    return data, candidates


def _in_private_place(name: str) -> bool:
    folded = "/" + name.lower()
    parts = folded.split("/")
    if "/wiki/notes/" in folded and parts[-1] == f"{parts[-2]}-index.md":
        return False  # generated and tracked; no private note is in it
    return "/wiki/notes/" in folded or "/wiki/raw/" in folded


def _renamed_private(root: Path) -> Set[Path]:
    """Files that Git reports as renamed from a private place or from a private document."""
    info = git_info(root)
    done = run_git(root, "--no-optional-locks", "status", "--find-renames", "--porcelain=v1", "-z",
                   "--untracked-files=no") if info is not None else None
    if info is None or done is None or done.returncode != 0:
        return set()
    old_names: Dict[str, str] = {}
    entries = iter(done.stdout.decode("utf-8", errors="replace").split("\0"))
    for entry in entries:
        if entry[:1] in ("R", "C") or entry[1:2] in ("R", "C"):
            old_names[entry[3:]] = next(entries, "")
    marked = _deleted_private(info.toplevel, [old for old in old_names.values() if is_markdown(old)])
    return {info.toplevel / new for new, old in old_names.items() if _in_private_place(old) or old in marked}


def _private_paths(base: Path, names: Sequence[str], renamed: Set[Path]) -> Set[str]:
    """Those of ``names``, relative to ``base``, that are counted and never named: everything in the
    notes and raw folders of a wiki, Markdown files with the private mark, and the files ``renamed``
    from one of these."""
    private, deleted = set(), []
    for name in names:
        folded = name.lower()
        if _in_private_place(name) or base / name in renamed:
            private.add(name)
        elif is_markdown(folded):
            if not os.path.lexists(base / name):
                deleted.append(name)
            elif is_private_document(base / name):
                private.add(name)
    return private | _deleted_private(base, deleted)


def _uncommitted(root: Path, renamed: Set[Path]) -> Dict[str, Any]:
    info = git_info(root)
    names = uncommitted_paths(root) if info is not None else None
    if info is None or names is None:
        return {"count": None, "private": 0, "files": []}
    private = _private_paths(info.toplevel, names, renamed)
    shown = [_line(name) for name in names if name not in private]
    return {"count": len(names), "private": len(private), "files": shown[:MAX_FILES]}


def _shared_checks(root: Path, record: TaskRecord, text: str) -> List[Dict[str, Any]]:
    """The lines that ``verify run --shared`` wrote for checks without a record on this machine, and the
    lines there whose form lliki does not know: a failure can be in them."""
    return [{"command_text": capture.shown(item.command), "result": item.result, "cwd": item.cwd, "readable": item.result != verify.UNREADABLE}
            for item in verify.shared_elsewhere(root, record, text)]


def _checks(root: Path, record: TaskRecord, text: str, warnings: List[str], renamed: Set[Path]) -> Dict[str, Any]:
    """``text``: the task file, from the reading that the rest of the view shows."""
    data: Dict[str, Any] = {"counts": None, "attention": [], "shared_passed": 0, "skipped": 0, "criteria": None}
    attention = []
    try:
        state = verify.status(root, record, text=text)
    except (OSError, ValueError):
        state = None
        warnings.append(verify.UNREADABLE_CHECKS)  # fixed words: no path, no error text
    if state is not None:
        data["counts"] = state["counts"]
        data["criteria"] = state["criteria"] if verify.links(state["checks"]) else None
        for check in state["checks"]:
            if verify.says_skipped(check):
                data["skipped"] += 1
            if check["state"] != "valid":
                private = _private_paths(root, check["changed"], renamed)
                attention.append({"state": check["state"], "command_text": capture.shown(check["command"]), "cwd": check["cwd"],
                                  "changed": [name for name in check["changed"] if name not in private]})
    wrong = patching.problem(text)
    if wrong:
        warnings.append(f"in the task file {wrong}. What stands there is shown as far as it can be read; {patching.REPAIR}")
    try:
        shared = _shared_checks(root, record, text)
    except verify.HiddenLines as exc:
        shared = []
        warnings.append(f"the shared check lines of the task file cannot be read: {exc}")
    for item in shared:
        if verify.result_says_skipped(item["result"]):
            data["skipped"] += 1
        if item["result"].startswith("passed"):
            data["shared_passed"] += 1
        else:
            attention.append({"state": "failed" if item["readable"] else "cannot be read", "command_text": item["command_text"], "cwd": item["cwd"],
                              "changed": [], "shared": True})
    attention.sort(key=lambda item: item["state"] == "outdated")
    data["attention_count"] = len(attention)
    data["attention"] = attention[:MAX_ITEMS]
    return data


def _last_failed(viewer: Path, root: Path, record: TaskRecord) -> Dict[str, Any]:
    """See :func:`capture.last_failed`. Worktrees are named as seen from ``viewer``."""
    try:
        checks: Optional[List[Dict[str, Any]]] = verify._load(root, record)
    except (OSError, ValueError):
        checks = None
    found = capture.last_failed(viewer, record.task_id, checks)
    last = found["last"]
    if last is not None:
        found["other_task"] = last["task"] != record.task_id
        found["hidden"] = record.private or (found["other_task"] and last["task"] is not None and _is_private_task(viewer, last["task"]))
    return found


def _is_private_task(root: Path, ident: str) -> bool:
    try:
        return any(record.private for record in load_tasks(root) if record.task_id == ident)
    except (OSError, ValueError):
        return True


def _note_age(root: Path, record: TaskRecord, rel: str, commits: Sequence[str]) -> Dict[str, int]:
    """What is later than the note. A restored note keeps the time of its last edit."""
    try:
        written = lifecycle.note_time_ns(root, record, rel)
    except (OSError, ValueError):
        return {}
    return checkpoint.later(root, written, commits, checkpoint.changed_names(uncommitted_paths(root) or ()))


def _tokens(root: Path, relative: str) -> Optional[int]:
    try:
        return None if lifecycle._linked_part(root, relative) else estimate_tokens(read_regular_text(root / relative))
    except (OSError, ValueError):
        return None


def _files(root: Path, record: TaskRecord, rel: str, text: str) -> Tuple[List[Dict[str, Any]], int]:
    """The task file and the wiki pages it links, except tasks and record files: ``(first ones, all)``."""
    names = [] if record.private else [rel]
    for target in _LINK.findall(text):
        name = "wiki/" + target.strip().replace("\\", "/").lstrip("/")
        name = name if is_markdown(name) else next((name + end for end in ENDINGS if (root / (name + end)).is_file()), name + ".md")
        if (name in names or ".." in name.split("/") or name.startswith("wiki/raw/") or name.startswith(change.RECORD_FILES)
                or not (root / name).is_file() or is_private_document(root / name)):
            continue
        names.append(name)
    return [{"path": name, "estimated_tokens": _tokens(root, name)} for name in names[:MAX_ITEMS]], len(names)


# ------------------------------------------------------------------ collect

def _open_tasks(root: Path) -> Tuple[List[TaskRecord], bool]:
    try:
        return [record for record in load_tasks(root) if canonical_status(record.status) in _OPEN_STATUSES], True
    except (OSError, ValueError):
        return [], False


def _describe(root: Path, rel: str, source: str, here: Path, viewer: Path) -> Optional[Dict[str, Any]]:
    """The state of the task file ``rel`` of the worktree ``root``, seen from ``viewer``. Of a private task only the id,
    the own notes and counts."""
    try:
        exact = read_text_exact(root / rel)
        text = exact.replace("\r\n", "\n").replace("\r", "\n")
        record = parse_task_text(root / rel, text)
        reason = str(frontmatter.scalar(frontmatter.parse(text), "status_reason") or "")
    except (OSError, ValueError):
        return None
    if record is None:
        return None
    body = "" if record.private else text
    parts = sections(body)
    wanted = criteria.read(body)
    still_open = [item for item in wanted if item.open]
    notes: Dict[str, str] = {}
    note = ""
    if source != MARKED:
        try:
            note = read_regular_text(scratchpad_path(root))
            notes = sections(note)
        except (OSError, ValueError):
            pass
    default = sections(lifecycle._fresh_active(record, "", ""))["next action"]
    files, file_count = _files(root, record, rel, body)
    warnings: List[str] = []
    renamed = _renamed_private(root)
    checks = _checks(root, record, exact, warnings, renamed)
    rows = checks.pop("criteria")
    commits, candidates = _commits(root, record, text, renamed)
    unread, hidden_notes = _unread(body, parts, note, notes)
    notes.update(hidden_notes)
    next_action, blocker = _note(notes.get("next action"), default), _note(notes.get("blocker"))
    work = {
        "record": record, "root": root, "source": source, "option": _option(root, here), "here": here,
        "viewer_option": _option(viewer, here),
        "status": canonical_status(record.status), "status_reason": "" if record.private else _line(reason, MAX_NOTE),
        "goal": _goal(parts.get("goal", "")),
        "criteria": {"open": len(still_open), "total": len(wanted), "items": [_line(item.text) for item in still_open[:MAX_ITEMS]],
                     **_linked(None if record.private else rows, still_open[:MAX_ITEMS])},
        "next_action": next_action, "blocker": blocker,
        "default_note": (notes.get("next action") or "").split() == default.split(),
        "unread": unread,
        "no_blocker": (next_action is not None or "blocker" in unread) and blocker is None and bool((notes.get("blocker") or "").strip()),
        "later": _note_age(root, record, rel, candidates) if next_action or blocker else {},
        "commits": commits, "uncommitted": _uncommitted(root, renamed),
        "checks": checks, "last_failed": _last_failed(viewer, root, record),
        "decisions": short_decisions(root, body), "files": files, "file_count": file_count, "warnings": warnings,
    }
    if record.private:
        work["commits"]["latest"], work["commits"]["files"]["names"], work["uncommitted"]["files"] = [], [], []
    return work


def _scratchpad_trouble(root: Path) -> Optional[str]:
    """Why the scratchpad does not say which task is active, or ``None`` when it names one, names
    none or does not exist."""
    path = scratchpad_path(root)
    if not path.exists():
        return f"{SCRATCHPAD_RELATIVE_PATH} cannot be read" if os.path.lexists(path) else None
    reason = scratchpad_problem(root)
    return None if reason is None or reason.endswith("names no task") else reason


def collect(root: Path, active: Optional[str], here: Optional[Path] = None) -> Dict[str, Any]:
    """``active``: the task file the scratchpad names, as :func:`context.scratchpad_route` gives it.
    ``here``: the root that a command without ``--root`` uses, for the commands to print."""
    root = root.resolve()
    here = here.resolve() if here else root
    data: Dict[str, Any] = {"root": root, "here": here, "option": _option(root, here), "work": None, "elsewhere": [],
                            "open": [], "readable": True, "trouble": None, "repair": "the scratchpad", "warnings": []}
    if not (root / "wiki").is_dir():
        return data
    warnings = data["warnings"]
    data["elsewhere"] = _elsewhere(root)
    data["trouble"] = _scratchpad_trouble(root)
    # A FIFO or a folder in place of the task file: the scratchpad itself is right.
    task_broken = bool(active) and data["trouble"] is not None and data["trouble"] == _not_regular(root / str(active))
    if data["trouble"] is None and active:
        data["work"] = _describe(root, active, HERE, here, root)
        if data["work"] is not None:
            data["elsewhere"] = [found for found in data["elsewhere"] if found[1] == active]
            warnings += data["work"]["warnings"]
            return data
        task_broken = True
    if active and task_broken:
        # Without a readable mark the file counts as private, and its name repeats the title.
        name = shown_path(root, active) if is_private_document(root / active) else active
        data["repair"] = f"the task file {name}"
        data["trouble"] = f"{data['repair']} cannot be read as a task"
    data["open"], data["readable"] = _open_tasks(root)
    if not data["readable"]:
        warnings.append("not every task file can be read, so open tasks may be missing")
    if data["trouble"]:
        warnings.insert(0, f"the active task is not known: {data['trouble']}")
        return data
    stray = lifecycle.stray_note(root)
    if stray:
        warnings.append(f"{stray}, so they are not shown here. Add the line - **File:** `wiki/tasks/NAME.md` below ## Task")
    marked = [record for record in data["open"] if canonical_status(record.status) == "active"]
    if len(data["elsewhere"]) == 1:
        worktree, rel = data["elsewhere"][0]
        data["work"] = _describe(worktree.resolve(), rel, ELSEWHERE, here, root)
        if data["work"] is None:
            warnings.append("the active task of another worktree cannot be read")
    elif data["elsewhere"]:
        warnings.append(f"{len(data['elsewhere'])} other worktrees have an active task, none is named in the scratchpad here")
    elif len(marked) == 1 and data["readable"]:
        data["work"] = _describe(root, marked[0].path.relative_to(root).as_posix(), MARKED, here, root)
    elif len(marked) > 1:
        warnings.append(f"{len(marked)} tasks are marked active, none is named in the scratchpad")
    if data["work"] is not None:
        warnings += data["work"]["warnings"]
    return data


def public(data: Dict[str, Any]) -> Dict[str, Any]:
    """The keys that ``context --json`` adds: ``work`` with a task to continue, and ``warnings`` when
    there are some. They hold no private text and no path outside the repository."""
    found: Dict[str, Any] = {"warnings": data["warnings"]} if data["warnings"] else {}
    work = data["work"]
    if work is None:
        return found
    record, checks, failed = work["record"], work["checks"], work["last_failed"]
    last = failed["last"]
    found["work"] = {
        "task": {"id": shown_id(record), "title": None if record.private else record.title, "status": work["status"],
                 "private": record.private},
        "source": work["source"],
        "worktree": _line(work["root"].name) if work["source"] == ELSEWHERE else None,
        "goal": work["goal"], "criteria": work["criteria"],
        "next_action": {"written": None if "next_action" in work["unread"] else work["next_action"] is not None},
        "note_may_be_older": any(work["later"].values()), "blocker": {"written": None if "blocker" in work["unread"] else work["blocker"] is not None},
        **({"unread": work["unread"]} if work["unread"] else {}),
        "private_notes_command": "lliki context --no-json",
        "commits": work["commits"], "uncommitted": work["uncommitted"],
        "checks": {"counts": checks["counts"], "attention_count": checks["attention_count"], "attention": [
            {"state": item["state"], "shared": bool(item.get("shared")), "cwd": item["cwd"],
             "command_text": None if record.private else item["command_text"]} for item in checks["attention"]],
            **({"skipped": checks["skipped"]} if checks["skipped"] else {})},
        "last_failed": {key: last[key] for key in ("source", "number", "exit_code", "reason", "time", "worktree", "pass_reported")} if last else None,
        "failures": {"more": failed["more"], "readable": failed["readable"], "recorded_here": failed["records"]},
        "decisions": work["decisions"][:MAX_ITEMS], "decision_count": len(work["decisions"]),
        "files": work["files"], "file_count": work["file_count"],
    }
    return found


# ------------------------------------------------------------------- render

def _clean(path: Path) -> str:
    """A path to show: control characters replaced, spaces kept."""
    return "".join(char if char.isprintable() else "?" for char in str(path))


def _near(path: Path) -> str:
    """``path`` from the current folder when that is shorter, which also keeps the name of the home
    folder out. The whole path on another drive. Never the start of an option or of ``~``."""
    whole = _clean(path)
    try:
        relative = _clean(Path(os.path.relpath(path, Path.cwd().resolve())))
    except (OSError, ValueError):
        return whole
    relative = os.path.join(os.curdir, relative) if relative[:1] in ("-", "~") else relative
    return relative if len(relative) < len(whole) else whole


def _quoted(path: Path) -> str:
    return subprocess.list2cmdline([_near(path)]) if os.name == "nt" else shlex.quote(_near(path))


def _option(root: Path, here: Path) -> str:
    """`` --root PATH`` when a command without it would read another repository or worktree."""
    return "" if root.resolve() == here else f" --root {_quoted(root)}"


def _known(record: TaskRecord) -> bool:
    """Whether the shown id finds the task. A private file without an id is known by its name only."""
    return shown_id(record) == record.task_id


def _ident(record: TaskRecord) -> str:
    return shlex.quote(record.task_id)


def _takeover_line(data: Dict[str, Any], worktree: Path, record: TaskRecord) -> str:
    """How to take the task over. ``--from-worktree`` accepts linked worktrees only."""
    root = data["root"]
    if _clean(worktree) != str(worktree):
        return f"its folder name has control characters, so no command can be printed: {_clean(worktree)}"
    if not _known(record):
        return f"it is private and has no id, so use its file name: {_near(worktree)}"
    if not (root / record.path.relative_to(worktree)).is_file():
        return f"its file is not here yet, so commit it there and merge it first: {_near(worktree)}"
    resume = f"lliki task resume {_ident(record)}"
    if worktree.resolve() in {path.resolve() for path in linked_worktrees(root, include_main=False)}:
        return f"`{resume} --from-worktree {_quoted(worktree)}{data['option']}`"
    return f"`lliki task standby {_ident(record)}{_option(worktree, data['here'])}`, then `{resume}{data['option']}`"


def _more(shown: int, total: int, where: str, minimum: bool = False) -> List[str]:
    return [f"- {_at_least(total - shown, minimum)} more: {where}"] if total > shown else []


def _at_least(count: int, minimum: bool) -> str:
    return f"at least {count}" if minimum else str(count)


def _export(work: Dict[str, Any]) -> str:
    record = work["record"]
    chosen = f"--task {_ident(record)}" if _known(record) else "--format markdown"
    return f"`lliki context {chosen}{' --include-private' if record.private else ''}{work['option']}`"


def _status_command(work: Dict[str, Any]) -> str:
    if work["source"] == MARKED and not _known(work["record"]):
        return f"`lliki task list{work['option']}`"
    ident = f" {_ident(work['record'])}" if _known(work["record"]) else ""  # else the task of that scratchpad
    return f"`lliki task verify status{ident}{work['option']}`"


def _check_lines(work: Dict[str, Any]) -> List[str]:
    checks, private = work["checks"], work["record"].private
    counts = checks["counts"]
    head = []
    if counts is None:
        head.append(f"the local records cannot be read, see {_status_command(work)}")
    elif any(counts.values()):
        head += [f"{counts[state]} {state}" + (" (need no rerun; not a review)" if state == "valid" else "")
                 for state in ("failed", "outdated", "valid") if counts[state]]
    else:
        head.append("none recorded on this machine")
    if checks["skipped"]:
        head.append(verify.skip_count_text(checks["skipped"]))
    if checks["shared_passed"]:
        head.append(f"{checks['shared_passed']} passed elsewhere by the task file and may be outdated")
    lines = ["Checks: " + ", ".join(head)]
    for item in checks["attention"]:
        command = "(command not shown: private task)" if private else _line(item["command_text"], 120) + (f" {_line(verify.in_folder(item['cwd']), 80)}" if item["cwd"] not in (None, ".") else "")
        changed = item["changed"][:2] if item["state"] == "outdated" and not private else []
        extra = f" (changed: {', '.join(_line(name, 80) for name in changed)}" + (
            f" and {len(item['changed']) - 2} more)" if len(item["changed"]) > 2 else ")") if changed else ""
        lines.append(f"- {item['state']}: {command}{extra}" + (" (from the task file)" if item.get("shared") else ""))
    return lines + _more(len(checks["attention"]), checks["attention_count"],
                         f"failed or outdated, see {_status_command(work)}")


def _failed_lines(work: Dict[str, Any]) -> List[str]:
    failed, option = work["last_failed"], work["viewer_option"]
    last = failed["last"]
    gap = [] if failed["readable"] else ["some local records cannot be read, so a later failure may be missing"]
    if last is None:
        if gap:
            lines = ["Last failure: unknown, some local records cannot be read"]
        elif not failed["records"]:  # without notes one line says this for all of them
            lines = [] if work["source"] == MARKED else [
                "Last failure: unknown, no records on this machine (they do not travel)"]
        else:
            lines = []
        return lines + _more(0, failed["more"], f"failed in other worktrees for other tasks, `lliki capture list{option}`")
    folder, code = last["folder"], last["exit_code"]
    facts = [f"exit {code}" if code else _line(last["reason"], 80),
             f"{last['time'][:16].replace('T', ' ')} UTC" if last["time"] else "time unknown"]
    if folder != ".":
        facts.append("outside the repository" if os.path.isabs(folder) else f"in {_line(folder, 80)}")
    if failed["other_task"]:
        facts.append("not in this task")
    if last["source"] == "check":
        facts += ([f"in worktree {last['worktree']}"] if last["worktree"] else []) + [f"check {last['number']}"]
    else:
        facts.append(_failure_command(work))
    if last["pass_reported"]:
        facts.append(capture.UNORDERED)
    command = "not shown, private task" if failed["hidden"] else _line(last["command"], 120)
    return [f"Last failure ({', '.join(facts)}): {command}", *(f"- {item}" for item in gap),
            *_more(0, failed["more"], f"`lliki capture list{option}`")]


def _note_lines(work: Dict[str, Any]) -> List[str]:
    """The next action and the blocker. "not written" is not "none": nobody said that there is none."""
    if work["source"] == MARKED:
        last = work["last_failed"]
        both = "" if last["last"] or last["records"] or not last["readable"] else ", last failure"
        return [f"Next action, blocker{both}: unknown, local notes and records do not travel"]
    missing = "not written" + (", still the default text" if work["default_note"] else "")
    why = work["unread"]
    action, blocker = work["next_action"], work["blocker"] or ("none" if work["no_blocker"] else None)
    if action is None and work["blocker"] is None and not (why and work["no_blocker"]) and why.get("next_action") == why.get("blocker"):
        return [f"Next action, blocker (private, local): {why.get('blocker', missing)}"]

    def said(name: str, text: Optional[str], otherwise: str) -> str:
        return (text or otherwise) if name not in why else why[name] + (f". The text there: {text}" if text else "")

    counts = {word: f"{work['later'][key]} {word}{'' if work['later'][key] == 1 else 's'}" for key, word in
              (("commits", "commit"), ("edits", "edited file"), ("deleted", "deleted file")) if work["later"].get(key)}
    lost = counts.pop("deleted file", None)
    later = [f"{' and '.join(counts.values())} came later"] if counts else []
    later += [f"{lost} at an unknown time"] if lost else []
    age = f"; may be older than the code, {', '.join(later)}" if later else ""
    return [f"Next action (private, local{age}): {said('next_action', action, missing)}",
            f"Blocker (private, local): {said('blocker', blocker, 'not written')}"]


def _commit_lines(work: Dict[str, Any], git: str) -> List[str]:
    commits, private = work["commits"], work["record"].private
    count, files, least = commits["count"], commits["files"], commits["minimum"]
    point = {checkpoint.SAVED: "the last save ", checkpoint.BRANCHED: "the branch point "}.get(commits["checkpoint"], "the start ")
    since = f" since {point}{commits['since']}" if commits["since"] else ""
    if commits["checkpoint"] == checkpoint.FILED:
        since = f" from {commits['since']} on, the first with the task file"
    line = f"Commits{since}: {'unknown' if count is None else _at_least(count, least) if count or least else 'none'}"
    if commits["unsure"]:
        line += f" ({'' if commits['unsure'] == count else str(commits['unsure']) + ' of them '}may be other work, Git cannot tell)"
    if commits["other"]:
        line += f", and {_at_least(commits['other'], least)} on main or from other branches"
    notes = [commits["note"]] if commits["note"] else []
    if commits["earlier"] != 0:  # None: nobody knows how many
        notes.append(("" if commits["earlier"] is None else f"{commits['earlier']} ") + "earlier" + ("" if private else f": `{git} log --oneline`"))
    lines = [line + (f" ({'; '.join(notes)})" if notes else "")]
    lines += [f"- {item}" for item in commits["latest"]]
    lines += _more(len(commits["latest"]), 0 if private else count or 0, f"`{git} log --oneline`", least)
    if not count:
        return lines
    if files["count"] is None:
        return lines + ["Files: unknown, Git does not answer"]
    if private:
        return lines + [f"Files: {_at_least(files['count'], least)}"]
    rest = files["count"] - files["records"] - files["private"] - len(files["names"])
    names = files["names"] + ([f"{_at_least(rest, least)} more (`{git} log --name-only`)"] if rest else [])
    names += [f"{files[key]} {text}" for key, text in (("private", "private file(s)"), ("records", "task record(s)")) if files[key]]
    return lines + [f"Files: {', '.join(names) or 'none'}"]


def _cut(*lines: str) -> bool:
    return any("[cut]" in line for line in lines)


def _cut_line(places: Sequence[Tuple[str, Sequence[str], str]]) -> List[str]:
    """One line for everything that this view marks with ``[cut]``: ``places`` holds what the lines
    are about, the lines as they are printed, and what shows them in full."""
    found = [f"{name} {where}".strip() for name, lines, where in places if _cut(*lines)]
    return ["[cut] in full: " + ", ".join(found)] if found else []


def _notes_place(work: Dict[str, Any]) -> str:
    return _near(scratchpad_path(work["root"])) if work["option"] else SCRATCHPAD_RELATIVE_PATH


def _failure_command(work: Dict[str, Any]) -> str:
    last = work["last_failed"]["last"]
    if last is None or last["source"] == "check":
        return _status_command(work)
    place = f" --worktree {shlex.quote(last['worktree'])}" if last["worktree"] else ""
    return f"`lliki capture show {last['number']}{place}{work['viewer_option']}`"


def _work_lines(data: Dict[str, Any]) -> List[str]:
    work = data["work"]
    record: TaskRecord = work["record"]
    option, private = work["option"], record.private
    git = f"git -C {_quoted(work['root'])}" if option else "git"
    lines = [f"{_line(task_label(record))} [{work['status']}]"]
    if work["source"] == ELSEWHERE:
        lines.append(f"Active in another worktree, this is the state there. Take over (uncommitted files stay there): "
                     f"{_takeover_line(data, work['root'], record)}")
    elif work["source"] == MARKED:
        lines.append("No scratchpad names a task here, and this is the only one marked active"
                     + (f". Continue: `lliki task resume {_ident(record)}{option}`" if _known(record) else ""))
    else:
        lines += [f"Also active in another worktree: {_near(path)}" for path, _ in data["elsewhere"][:MAX_ITEMS]]
        lines += _more(MAX_ITEMS, len(data["elsewhere"]), f"`{git} worktree list`")
    lines += [f"Warning: {item}" for item in data["warnings"]]
    about = [lines[0]]  # what the task file says
    if private:
        about.append("Goal, criteria, decisions and names: not shown, the task is private")
    else:
        about.append(f"Goal: {work['goal'] or work['unread'].get('goal', 'none written')}")
        about += _criteria_lines(work)
    if work["status_reason"]:
        about.append(f"Reason for the status: {work['status_reason']}")
    notes, commits = _note_lines(work), _commit_lines(work, git)
    files = work["uncommitted"]
    if files["count"] is None:
        uncommitted = "Uncommitted: unknown, Git does not answer here"
    elif private:
        uncommitted = f"Uncommitted: {files['count'] or 'no'} file(s)"
    else:
        names = list(files["files"]) + ([f"{files['private']} private file(s)"] if files["private"] else [])
        rest = files["count"] - files["private"] - len(files["files"])
        uncommitted = f"Uncommitted: {', '.join(names) or 'none'}" + (f" and {rest} more: `{git} status --short -uall`" if rest else "")
    checks, failed = _check_lines(work), _failed_lines(work)
    decisions, named, whole = work["decisions"], [], []
    if decisions:
        example = next((f" (`lliki decisions show {item['id']}{option}`)" for item in decisions if item["title"] is not None), "")
        shown = [(item["id"], f"- {decision_line(item)}") for item in decisions[:MAX_ITEMS]]
        named = [f"Decisions named in the task{example}:", *(line for _, line in shown), *_more(MAX_ITEMS, len(decisions), _export(work))]
        whole = [f"`lliki decisions show {ident}{option}`" for ident, line in shown if _cut(line)]
    read = ["Read: " + _file_list(work["files"])
            + (f" and {work['file_count'] - len(work['files'])} more linked in the task" if work["file_count"] > len(work["files"]) else "")
            ] if work["files"] else []
    lines += about[1:] + notes + commits + [uncommitted] + checks + failed + named + read
    lines += _cut_line([
        ("task", about + read, _export(work)), ("notes", notes, _notes_place(work)),
        # --stat would cut long names again.
        ("commits", commits, f"`{git} log --name-only`" if _cut(commits[-1]) else f"`{git} log`"),
        ("uncommitted", [uncommitted], f"`{git} status --short -uall`"), ("checks", checks, _status_command(work)),
        ("last failure", failed, _failure_command(work)), ("decisions", named, ", ".join(whole))])
    # The task file of this worktree is in the list to read already.
    more = ([] if work["files"] and not option else [_export(work)]) + _decision_list(work["root"], option)
    return lines + (["More: " + ", ".join(more)] if more else [])


def _decision_list(root: Path, option: str) -> List[str]:
    return [f"`lliki decisions --brief{option}`"] if (root / "wiki" / "decisions.md").is_file() else []


def _file_list(items: List[Dict[str, Any]]) -> str:
    """``a.md (~210 tokens), b.md (~40)``."""
    parts = []
    for number, item in enumerate(items):
        size = item["estimated_tokens"]
        parts.append(f"{_line(item['path'], MAX_PATH)} (" + ("size unknown)" if size is None else f"~{size}{'' if number else ' tokens'})"))
    return ", ".join(parts)


def _no_work_lines(data: Dict[str, Any]) -> List[str]:
    root, option = data["root"], data["option"]
    if not (root / "wiki").is_dir():
        return ["No lliki wiki in this folder, so there is no task to continue. Start with `lliki init`"]
    lines = [f"Warning: {item}" for item in data["warnings"]]
    if data["trouble"]:  # every command for a task would stop at the scratchpad, so none is printed
        lines.append(f"Repair {data['repair']} first. None of the tasks below is known to be the active one")
    elif not data["elsewhere"] and not any(canonical_status(record.status) == "active" for record in data["open"]):
        lines.append("No active task in this worktree")
    cut: List[str] = []  # the lists that hold the titles in full
    if data["elsewhere"]:
        lines.append("Active in other worktrees:")
        for path, rel in data["elsewhere"][:MAX_ITEMS]:
            try:
                record = parse_frontmatter(path / rel)
            except (OSError, ValueError):
                record = None
            label = _line(task_label(record)) if record is not None else "a task that cannot be read"
            if _cut(label):
                cut.append(f"`lliki task list{_option(path, data['here'])}`")
            lines.append(f"- {label}: " + (_near(path) if data["trouble"] or record is None else _takeover_line(data, path, record)))
        lines += _more(MAX_ITEMS, len(data["elsewhere"]), f"`git{'' if not option else ' -C ' + _quoted(root)} worktree list`")
    named = {rel for _, rel in data["elsewhere"]}
    tasks = [record for record in data["open"] if record.path.relative_to(root).as_posix() not in named]
    if tasks:
        lines.append("Open tasks:")
        for record in tasks[:MAX_ITEMS]:
            command = "" if data["trouble"] or not _known(record) else f": `lliki task resume {_ident(record)}{option}`"
            label = _line(task_label(record))
            if _cut(label):
                cut.append(f"`lliki task list{option}`" if data["readable"] else "the task files")
            lines.append(f"- {label} [{canonical_status(record.status)}]{command}")
        lines += _more(MAX_ITEMS, len(tasks), f"`lliki task list{option}`" if data["readable"] and not data["trouble"] else "see the task files")
    if git_info(root) is None:
        lines.append("Commits and uncommitted files: unknown, not a Git repository or Git does not answer")
    elif completion.head(root) is None:
        lines.append("Commits: none yet")
    starts = [name for name in (WIKI_INDEX_RELATIVE_PATH, TASKS_INDEX_RELATIVE_PATH) if (root / name).is_file()]
    if starts:
        lines.append("Start with: " + _file_list([{"path": name, "estimated_tokens": _tokens(root, name)} for name in starts]))
    lines += ["[cut] in full: " + ", ".join(dict.fromkeys(cut))] if cut else []
    more = [] if data["trouble"] else ([f"`lliki task list{option}`"] if data["readable"] else []) + _decision_list(root, option)
    return lines + (["More: " + ", ".join(more)] if more else [])


def render(mode: str, data: Dict[str, Any]) -> str:
    return "\n".join([f"mode: {mode}"] + (_work_lines(data) if data["work"] else _no_work_lines(data)))
