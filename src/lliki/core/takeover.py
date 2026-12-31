"""What an agent needs to continue the work: the plain ``lliki context`` view (TASK-136).

:func:`collect` reads the task file, the scratchpad, Git and the local records; it runs no
check and writes nothing. :func:`render` is the text view. It shows the next action and the
blocker, which are private local notes, and marks them. :func:`public` is the part for
``context --json``: it only says whether they are written.

Every list has a limit, and a cut list says how many entries are missing and which command
shows them. What cannot be read is named as missing, never skipped.
"""
from __future__ import annotations

import os
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import capture, change, changesummary, completion, frontmatter, lifecycle, verify
from .context import scratchpad_route
from .contextexport import estimate_tokens
from .fsutil import read_regular_text
from .gitinfo import _git, git_info, linked_worktrees, uncommitted_paths
from .indexing import is_private_document
from .patching import extract_section
from .paths import SCRATCHPAD_RELATIVE_PATH, TASKS_INDEX_RELATIVE_PATH, WIKI_INDEX_RELATIVE_PATH, scratchpad_path
from .tasks import TaskRecord, canonical_status, load_tasks, parse_frontmatter, shown_id, task_label

HERE, ELSEWHERE, MARKED = "scratchpad", "other-worktree", "task-file"
MAX_ITEMS = 5
MAX_FILES = 8
MAX_LINE = 160
MAX_NOTE = 600
_OPEN_STATUSES = ("active", "blocked", "standby")
_LINK = re.compile(r"\[\[([^\[\]|#\n]{1,300})")
_DECISION = re.compile(r"\bDEC-(\d{1,4})\b")
_BULLET = re.compile(r"^ {0,1}(?:[-*+]|\d{1,9}[.)])[ \t]+(.*)$")
_BOX = re.compile(r"^\[([ xX])\][ \t]+")


# --------------------------------------------------------------------- text

def _line(text: str, limit: int = MAX_LINE) -> str:
    """``text`` on one line, without control characters, and marked when it is cut."""
    text = " ".join("".join(char if char.isprintable() else " " for char in text).split())
    return text if len(text) <= limit else text[:limit].rstrip() + " [cut]"


def _without_comments(text: str) -> str:
    kept, position = [], 0
    while True:
        start = text.find("<!--", position)
        end = text.find("-->", start + 4) if start >= 0 else -1
        if end < 0:
            return "".join(kept) + text[position:]
        kept.append(text[position:start])
        position = end + 3


def sections(text: str) -> Dict[str, str]:
    """Body by lower-case heading, subsections included, outside fenced code. Of two headings
    with the same name the first one with text counts."""
    block = frontmatter.locate(text)
    lines = _without_comments((text[block.end:] if block else text).replace("\r\n", "\n")).split("\n")
    heads: List[Tuple[int, int, str]] = []
    fence = ""
    for number, line in enumerate(lines):
        start = line.lstrip(" ")
        mark = start[:3]
        if mark in ("```", "~~~"):
            fence = "" if fence == mark else fence or mark
        elif not fence and line.startswith("#"):
            title = line.lstrip("#")
            if title[:1] in (" ", "\t"):
                heads.append((number, len(line) - len(title), title.strip().lower()))
    found: Dict[str, str] = {}
    ends: Dict[int, int] = {}
    waiting: List[Tuple[int, int]] = []
    for number, level, _ in heads:
        while waiting and waiting[-1][1] >= level:
            ends[waiting.pop()[0]] = number
        waiting.append((number, level))
    for number, _, title in heads:
        if not found.get(title):
            found[title] = "\n".join(lines[number + 1:ends.get(number, len(lines))]).strip()
    return found


def _criteria(body: str) -> Tuple[List[str], int]:
    """``(open criteria, all criteria)``: the top-level list items without a ticked box."""
    items: List[List[str]] = []
    for line in body.split("\n"):
        match = _BULLET.match(line)
        if match:
            items.append([match.group(1)])
        elif items and line.strip():
            items[-1].append(line)
    texts = [" ".join(parts) for parts in items]
    still_open = []
    for text in texts:
        box = _BOX.match(text)
        if box is None or box.group(1) == " ":
            still_open.append(_line(text[box.end():] if box else text))
    return still_open, len(texts)


def _note(body: Optional[str]) -> Optional[str]:
    """A scratchpad section, or ``None`` when nothing is written there."""
    if body is None or body.strip().lower() in lifecycle._NONE:
        return None
    return _line(body[2:] if body.startswith("- ") else body, MAX_NOTE)


# ------------------------------------------------------------------- facts

def short_decisions(root: Path, text: str) -> List[Dict[str, Any]]:
    """``{id, title, status}`` of every decision that ``text`` names, by number. An id without an
    entry stays in the list, with ``None`` for title and status."""
    wanted = {int(number) for number in _DECISION.findall(text)}
    try:
        known = {item["id"]: item for item in changesummary._decisions(root, text)}
    except (OSError, ValueError):
        known = {}
    ids = [f"DEC-{number:03d}" for number in sorted(wanted)]
    return [known.get(ident) or {"id": ident, "title": None, "status": None} for ident in ids]


def decision_line(item: Dict[str, Any]) -> str:
    if item["title"] is None:
        return f"{item['id']}: not found in wiki/decisions.md"
    return f"{item['id']} [{_line(item['status'] or 'no status', 60)}] {_line(item['title'], 100)}"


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


def _commits(root: Path, record: TaskRecord, text: str) -> Dict[str, Any]:
    """The commits since the start commit that ``task start`` saved (TASK-137 defines a later point)."""
    data: Dict[str, Any] = {"since": None, "note": "", "count": None, "latest": []}
    if git_info(root) is None:
        return {**data, "note": "not a Git repository, or Git does not answer"}
    end = completion.head(root)
    if end is None:
        return {**data, "note": "no commit yet"}
    try:
        start, data["note"] = completion._base(root, record, text, None, end)
        span = f"{start}..{end}"
        data["since"] = start[:7]
    except (OSError, ValueError):
        span = end
        data["note"] = "the start of the task is not known, so these are the last commits of the branch"
    count = _git(root, "rev-list", "--count", span, "--")
    listed = _git(root, "log", f"-n{MAX_ITEMS}", "--no-show-signature", "--no-color", "--format=%h %s", span, "--")
    if count is None or listed is None:
        return {**data, "note": "Git could not list the commits"}
    data["count"] = int(count)
    data["latest"] = [_line(line, 100) for line in listed.split("\n") if line]
    return data


def _uncommitted(root: Path) -> Dict[str, Any]:
    info = git_info(root)
    names = uncommitted_paths(root) if info is not None else None
    if info is None or names is None:
        return {"count": None, "private": 0, "files": []}
    shown = []
    for name in names:  # relative to the top level, which can be above the wiki
        path = info.toplevel / name
        try:
            relative = path.relative_to(root.resolve()).as_posix()
        except ValueError:
            relative = ""
        if not (relative.startswith("wiki/raw/") or (
                relative.startswith("wiki/") and name.endswith(".md") and is_private_document(path))):
            shown.append(name)
    return {"count": len(names), "private": len(names) - len(shown), "files": [_line(name) for name in shown[:MAX_FILES]]}


def _shared_checks(text: str, local: List[str]) -> List[Dict[str, str]]:
    """The lines that ``verify run --shared`` wrote for commands without a record on this machine."""
    found = []
    for line in (extract_section(text, verify.SECTION_ID) or "").split("\n"):
        command, mark, result = line.rstrip("\r").partition("`: ")
        if mark and command.startswith("- `") and command[3:] not in local:
            found.append({"command_text": command[3:], "result": result})
    return found


def _checks(root: Path, record: TaskRecord, text: str) -> Dict[str, Any]:
    data: Dict[str, Any] = {"counts": None, "attention": [], "shared_passed": 0}
    attention = []
    local: List[str] = []
    try:
        state = verify.status(root, record)
    except (OSError, ValueError):
        state = None
    if state is not None:
        data["counts"] = state["counts"]
        local = [check["command_text"] for check in state["checks"]]
        for check in state["checks"]:
            if check["state"] != "valid":
                changed = [name for name in check["changed"] if not change.hidden(root, name)]
                attention.append({"state": check["state"], "command_text": check["command_text"], "changed": changed})
    for item in _shared_checks(text, local):
        if item["result"].startswith("passed"):
            data["shared_passed"] += 1
        else:
            attention.append({"state": "failed", "command_text": item["command_text"], "changed": [], "shared": True})
    attention.sort(key=lambda item: item["state"] != "failed")
    data["attention_count"] = len(attention)
    data["attention"] = attention[:MAX_ITEMS]
    return data


def _last_failed(root: Path) -> Dict[str, Any]:
    """The newest capture of this worktree that did not pass later. Other sources: TASK-137."""
    try:
        failing = [item for item in capture._load(root)["captures"] if item["state"] == capture.FAILING]
        if not failing:
            return {"readable": True, "count": 0}
        last = failing[-1]  # a repeated failure moves to the end
        return {"readable": True, "count": len(failing), "number": last["number"], "exit_code": last["exit_code"],
                "time": last["last"], "command": last["command"], "folder": last["cwd"], "task": last.get("task")}
    except (OSError, ValueError, KeyError, TypeError):
        return {"readable": False, "count": 0}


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
        name = name if name.endswith(".md") else name + ".md"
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


def _describe(root: Path, rel: str, source: str) -> Optional[Dict[str, Any]]:
    """The state of the task file ``rel`` of the worktree ``root``."""
    try:
        record = parse_frontmatter(root / rel)
        text = read_regular_text(root / rel)
        reason = str(frontmatter.scalar(frontmatter.parse(text), "status_reason") or "")
    except (OSError, ValueError):
        record, text, reason = None, "", ""
    if record is None:
        return None
    body = "" if record.private else text
    parts = sections(body)
    criteria, total = _criteria(parts.get("acceptance criteria", ""))
    notes: Dict[str, str] = {}
    if source != MARKED:
        try:
            notes = sections(read_regular_text(scratchpad_path(root)))
        except (OSError, ValueError):
            pass
    files, file_count = _files(root, record, rel, body)
    decisions = short_decisions(root, body)
    return {
        "record": record, "root": root, "source": source,
        "status": canonical_status(record.status),
        "status_reason": _line(reason, MAX_NOTE),
        "goal": _line(parts.get("goal", "").split("\n\n", 1)[0], 400),
        "criteria": {"open": len(criteria), "total": total, "items": criteria[:MAX_ITEMS]},
        "next_action": _note(notes.get("next action")), "blocker": _note(notes.get("blocker")),
        "commits": _commits(root, record, text), "uncommitted": _uncommitted(root),
        "checks": _checks(root, record, text), "last_failed": _last_failed(root),
        "decisions": decisions, "files": files, "file_count": file_count,
    }


def collect(root: Path, active: Optional[str]) -> Dict[str, Any]:
    """``active``: the task file the scratchpad names, as :func:`context.scratchpad_route` gives it."""
    root = root.resolve()
    data: Dict[str, Any] = {"root": root, "work": None, "elsewhere": [], "open": [], "readable": True, "unreadable": None}
    if not (root / "wiki").is_dir():
        return data
    data["elsewhere"] = _elsewhere(root)
    if active:
        data["elsewhere"] = [found for found in data["elsewhere"] if found[1] == active]
        data["work"] = _describe(root, active, HERE)
        data["unreadable"] = "the scratchpad" if data["work"] is None else None
        return data
    data["open"], data["readable"] = _open_tasks(root)
    if data["elsewhere"]:
        if len(data["elsewhere"]) == 1:
            worktree, rel = data["elsewhere"][0]
            data["work"] = _describe(worktree.resolve(), rel, ELSEWHERE)
            data["unreadable"] = "another worktree" if data["work"] is None else None
        return data
    marked = [record for record in data["open"] if canonical_status(record.status) == "active"]
    if len(marked) == 1:
        data["work"] = _describe(root, marked[0].path.relative_to(root).as_posix(), MARKED)
    return data


def public(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The ``work`` object of ``context --json``, or ``None`` without a task. It holds no private text."""
    work = data["work"]
    if work is None:
        return None
    record, checks, failed = work["record"], work["checks"], work["last_failed"]
    return {
        "task": {"id": shown_id(record), "title": None if record.private else record.title, "status": work["status"],
                 "private": record.private},
        "source": work["source"],
        "worktree": str(work["root"]) if work["source"] == ELSEWHERE else None,
        "goal": work["goal"], "criteria": work["criteria"],
        "next_action": {"written": work["next_action"] is not None}, "blocker": {"written": work["blocker"] is not None},
        "private_notes_command": "lliki context --no-json",
        "commits": work["commits"], "uncommitted": work["uncommitted"],
        "checks": {"counts": checks["counts"], "attention_count": checks["attention_count"], "attention": [
            {"state": item["state"], "shared": bool(item.get("shared")),
             "command_text": None if record.private else item["command_text"]} for item in checks["attention"]]},
        "last_failed": {"number": failed["number"], "exit_code": failed["exit_code"], "time": failed["time"]} if failed["count"] else None,
        "decisions": work["decisions"][:MAX_ITEMS], "decision_count": len(work["decisions"]),
        "files": work["files"], "file_count": work["file_count"],
    }


# ------------------------------------------------------------------- render

def _quoted(path: Path) -> str:
    return subprocess.list2cmdline([str(path)]) if os.name == "nt" else shlex.quote(str(path))


def _at(work: Dict[str, Any]) -> str:
    """The option that makes a command read the worktree the state is from."""
    return f" --root {_quoted(work['root'])}" if work["source"] == ELSEWHERE else ""


def _takeover_command(root: Path, worktree: Path, record: TaskRecord) -> str:
    """The commands that take the task over. ``--from-worktree`` accepts linked worktrees only."""
    ident = shown_id(record)
    linked = {path.resolve() for path in linked_worktrees(root, include_main=False)}
    if worktree.resolve() in linked:
        command = f"`lliki task resume {ident} --from-worktree {_quoted(worktree)}`"
    else:
        command = f"`lliki task standby {ident} --root {_quoted(worktree)}`, then `lliki task resume {ident}` here"
    if not (root / record.path.relative_to(worktree)).is_file():
        command += " (first commit the task file there and merge it: this worktree does not have it)"
    return command


def _more(shown: int, total: int, where: str) -> List[str]:
    return [f"- {total - shown} more: {where}"] if total > shown else []


def _check_lines(work: Dict[str, Any]) -> List[str]:
    checks, record = work["checks"], work["record"]
    status_command = f"`lliki task verify status {shown_id(record)}{_at(work)}`"
    counts = checks["counts"]
    shared_failed = sum(1 for item in checks["attention"] if item.get("shared"))
    head = []
    if counts is None:
        head.append(f"the local records cannot be read ({status_command})")
    elif any(counts.values()):
        head += [f"{counts[state]} {state}" + (" (can be skipped; not a review)" if state == "valid" else "")
                 for state in ("failed", "outdated", "valid") if counts[state]]
    else:
        head.append("none recorded on this machine")
    if shared_failed or checks["shared_passed"]:
        head.append("the task file has results from elsewhere"
                    + (f", {checks['shared_passed']} passed there and may be outdated" if checks["shared_passed"] else ""))
    lines = ["Checks: " + "; ".join(head)]
    for item in checks["attention"]:
        command = "(command not shown: private task)" if record.private else _line(item["command_text"], 120)
        changed = item["changed"][:2] if item["state"] == "outdated" else []
        extra = f" (changed: {', '.join(_line(name, 80) for name in changed)}" + (
            f" and {len(item['changed']) - 2} more)" if len(item["changed"]) > 2 else ")") if changed else ""
        lines.append(f"- {item['state']}: {command}{extra}" + (" (from the task file)" if item.get("shared") else ""))
    return lines + _more(len(checks["attention"]), checks["attention_count"],
                         f"failed or outdated, see {status_command} and the task file")


def _failed_lines(work: Dict[str, Any]) -> List[str]:
    failed, at = work["last_failed"], _at(work)
    if not failed["readable"]:
        return [f"Last failed command: the captures cannot be read (`lliki capture list{at}`)"]
    if not failed["count"]:
        return ["Last failed command: none captured in this worktree on this machine"]
    folder = failed["folder"]
    where = "" if folder == "." else ", outside the repository" if os.path.isabs(folder) else f", in {_line(folder, 80)}"
    other = ", not in this task" if failed["task"] != work["record"].task_id else ""
    more = f"; {failed['count'] - 1} more: `lliki capture list{at}`" if failed["count"] > 1 else ""
    when = str(failed["time"])[:16].replace("T", " ")
    return [f"Last failed command (exit {failed['exit_code']}, {when} UTC{where}{other}): {_line(failed['command'], 120)}"
            f" (`lliki capture show {failed['number']}{at}`{more})"]


def _work_lines(data: Dict[str, Any]) -> List[str]:
    work = data["work"]
    record: TaskRecord = work["record"]
    ident, private = shown_id(record), record.private
    export = f"`lliki context --task {ident}{_at(work)}`"
    git = f"git -C {_quoted(work['root'])}" if work["source"] == ELSEWHERE else "git"
    lines = [f"{_line(task_label(record))}  [{work['status']}]"]
    if work["source"] == ELSEWHERE:
        lines += [f"Active in another worktree: {work['root']} (the state below is from there)",
                  f"Take over: {_takeover_command(data['root'], work['root'], record)}. Uncommitted files stay there"]
    elif work["source"] == MARKED:
        lines += [f"No scratchpad names a task here. This is the only task marked active; continue it with `lliki task resume {ident}`"]
    elif data["elsewhere"]:
        lines += [f"This task is also active in another worktree: {path}" for path, _ in data["elsewhere"][:MAX_ITEMS]]
        lines += _more(MAX_ITEMS, len(data["elsewhere"]), "`git worktree list`")
    if private:
        lines.append("Goal, criteria and decisions: not shown, the task is private")
    else:
        lines.append(f"Goal: {work['goal'] or 'not written in the task file'}")
        criteria = work["criteria"]
        lines.append(f"Open criteria: {criteria['open']} of {criteria['total']}" if criteria["total"]
                     else "Open criteria: none listed in the task file")
        lines += [f"- {item}" for item in criteria["items"]]
        lines += _more(len(criteria["items"]), criteria["open"], export)
    if work["status_reason"]:
        lines.append(f"Reason for the status: {work['status_reason']}")
    if work["source"] == MARKED:
        lines.append("Next action, blocker: unknown, local notes do not travel between machines")
    else:
        lines.append(f"Next action (private, local note): {work['next_action'] or 'not written'}")
        lines.append(f"Blocker (private, local note): {work['blocker'] or 'none written'}")
    commits = work["commits"]
    span = f" since the start commit {commits['since']}" if commits["since"] else ""
    note = f" ({commits['note']})" if commits["note"] else ""
    lines.append(f"Commits{span}: {'unknown' if commits['count'] is None else commits['count'] or 'none'}{note}")
    lines += [f"- {item}" for item in commits["latest"]]
    lines += _more(len(commits["latest"]), commits["count"] or 0, f"`{git} log --oneline`")
    files = work["uncommitted"]
    if files["count"] is None:
        lines.append("Uncommitted files: unknown, Git does not answer here")
    else:
        names = list(files["files"]) + ([f"{files['private']} private file(s)"] if files["private"] else [])
        rest = files["count"] - files["private"] - len(files["files"])
        lines.append(f"Uncommitted files: {', '.join(names) or 'none'}" + (f" and {rest} more: `{git} status --short`" if rest else ""))
    lines += _check_lines(work) + _failed_lines(work)
    decisions = work["decisions"]
    if decisions:
        lines.append("Decisions named in the task (`lliki decisions show ID`):")
        lines += [f"- {decision_line(item)}" for item in decisions[:MAX_ITEMS]]
        lines += _more(MAX_ITEMS, len(decisions), export)
    if work["files"]:
        lines.append("Read when needed: " + ", ".join(_file(item) for item in work["files"])
                     + (f" and {work['file_count'] - len(work['files'])} more linked in the task" if work["file_count"] > len(work["files"]) else ""))
    if any("[cut]" in line for line in lines):
        lines.append(f"[cut] marks shortened text. In full: {export} (task), {SCRATCHPAD_RELATIVE_PATH} (notes), "
                     f"`lliki task verify status {ident}{_at(work)}` (checks), `{git} log` (commits)")
    lines.append(f"More: {export}, all decisions: `lliki decisions --brief`")
    return lines


def _file(item: Dict[str, Any]) -> str:
    size = item["estimated_tokens"]
    return f"{_line(item['path'], 200)} (" + ("size unknown)" if size is None else f"~{size} tokens)")


def _no_work_lines(data: Dict[str, Any]) -> List[str]:
    root = data["root"]
    if not (root / "wiki").is_dir():
        return ["No lliki wiki in this folder, so there is no task to continue. Start with `lliki init`"]
    lines = []
    if data["unreadable"]:
        lines.append(f"{data['unreadable'][0].upper()}{data['unreadable'][1:]} names a task whose file cannot be read as a task. "
                     "See `lliki doctor`")
    elif not data["elsewhere"]:
        lines.append("No active task in this worktree")
    if data["elsewhere"]:
        lines.append("Tasks active in other worktrees:")
        for path, rel in data["elsewhere"][:MAX_ITEMS]:
            try:
                record = parse_frontmatter(path / rel)
            except (OSError, ValueError):
                record = None
            if record is not None:
                lines.append(f"- {_line(task_label(record))}: {_takeover_command(root, path, record)}")
        lines += _more(MAX_ITEMS, len(data["elsewhere"]), "`git worktree list`")
    if not data["readable"]:
        lines.append("Not every task file can be read, so open tasks may be missing here. See `lliki doctor`")
    if data["open"]:
        lines.append("Open tasks (`lliki task resume ID`):")
        lines += [f"- {_line(task_label(record))}  [{canonical_status(record.status)}]" for record in data["open"][:MAX_ITEMS]]
        lines += _more(MAX_ITEMS, len(data["open"]), "`lliki task list`")
    if git_info(root) is None:
        lines.append("Commits and uncommitted files: unknown, not a Git repository or Git does not answer")
    elif completion.head(root) is None:
        lines.append("Commits: none yet")
    starts = [name for name in (WIKI_INDEX_RELATIVE_PATH, TASKS_INDEX_RELATIVE_PATH) if (root / name).is_file()]
    if starts:
        lines.append("Start with: " + ", ".join(_file({"path": name, "estimated_tokens": _tokens(root, name)}) for name in starts))
    lines.append("More: `lliki task list`, all decisions: `lliki decisions --brief`")
    return lines


def render(mode: str, data: Dict[str, Any]) -> str:
    return "\n".join([f"mode: {mode}"] + (_work_lines(data) if data["work"] else _no_work_lines(data)))
