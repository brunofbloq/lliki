"""``lliki task summary``: one short page for the reviewer of a change (DEC-060, DEC-083).

Built from the task file, the local records and Git, without running a check. It reports facts
and gaps; it does not say whether the change is good, and "valid" says only that a check need not
run again. Which files belong to the task is decided in :func:`checkpoint.scope` alone.

The page is made to be shared: private files are counted, worktrees and folders outside the
repository are not named, and its commands have no path: they run in the project folder.
"""
from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

from . import capture, change, checkpoint, completion, contrast, criteria, issues, patching, records, verify
from .fences import unclosed
from .fsutil import is_markdown
from .gitinfo import _git, no_answer
from .indexing import is_private_document
from .lifecycle import _locate_section, _summary_key
from .masking import cut
from .tasks import TaskFileError, TaskRecord, read_task

SCHEMA_VERSION = 1
MAX_GOAL = 500
MAX_LISTED = 8
MAX_FILES = 5  # in each of the lists of files
_DECISION = re.compile(r"\bDEC-(\d{1,4})\b")


def _goal(text: str) -> str:
    """First paragraph of the Goal section, or of the task text."""
    located = _locate_section(text, "Goal")
    if located is not None:
        body = _summary_key(text[located[0]:located[1]])
    elif criteria.unread(text, "Goal"):
        return ""  # summarize says why
    else:
        body = re.sub(r"\A---\n.*?\n---\n", "", text.replace("\r\n", "\n"), flags=re.DOTALL)
        body = re.sub(r"<!--.*?-->", "", body, flags=re.DOTALL)
        body = "\n".join(line for line in body.split("\n") if not line.startswith("#")).strip()
    first = " ".join(body.split("\n\n", 1)[0].split())
    return first if len(first) <= MAX_GOAL else first[:MAX_GOAL].rsplit(" ", 1)[0] + " ..."


def _decisions(root: Path, text: str) -> List[Dict[str, str]]:
    wanted = {int(number) for number in _DECISION.findall(text)}
    path = root / records.DECISION.path
    if not wanted or not path.is_file() or is_private_document(path):
        return []
    return [{"id": entry.id, "title": entry.title, "status": entry.status}
            for entry in records.load(root, records.DECISION).entries if entry.number in wanted]


class _Compared(NamedTuple):
    base: change.Base
    items: List[change.ChangedFile]
    scope: Dict[str, Any]


def _short(commit: str) -> str:
    return commit[:completion.HASH_LENGTH]


def _compare(root: Path, record: TaskRecord, text: str, base_ref: Optional[str], since: Optional[str]) -> _Compared:
    """The changed files, private ones included, and how they were found."""
    if base_ref is not None:
        base = change.find_base(root, base_ref)
        end = completion.head(root) or ""
        in_range, loose = change.changed_files(root, base, end, private=True), _uncommitted(root, end)
        return _Compared(base, change.changed_files(root, base, private=True), {
            "range_files": len(in_range), "uncommitted_files": loose,
            "mode": "base", "start": base.commit, "range": f"{_short(base.commit)}..{_short(end)}", "end": end, "commits": None, "other": 0,
            "between": 0, "unsure": 0, "minimum": False, "mixed_tasks": [], "uncommitted": change.uncommitted(root), "mixed_files": [], "later": 0,
            "later_uncommitted": False, "finished": False, "notes": []})
    head = completion.head(root)
    if head is None:
        reason = no_answer(root)
        raise change.ChangeError(f"A summary needs Git, and Git does not answer here ({reason})" if reason
                                 else "A summary needs a Git repository with a commit")
    start = None
    if since is not None:
        start = checkpoint.resolve_ref(root, since)
        if start is None:
            raise change.ChangeError(f"No such commit: {since}{change.cut_hint(root)}")
    done = checkpoint.finish(root, record, text, head)
    notes: Tuple[str, ...] = (done.note,) if done and done.note else ()
    later, later_uncommitted = 0, False
    if start is not None or done is None:
        found = checkpoint.scope(root, record, text, head, since=start)
        # Of a completed task, one note: what is later than its end is not told apart at all.
        if start is not None and done is not None and done.known and _later_work(root, done.end, start, head):
            notes, found = ("the task is completed, and changes after its end are listed too",), found._replace(mixed=())
    else:
        found = checkpoint.scope(root, record, text, done.end, worktree=done.worktree, finished=done if done.known else None)
        if not done.worktree:
            span = f"{done.end}..{head}"  # Git answers both without a limit
            code = _code(root, span)
            later = int(_git(root, "rev-list", "--count", span, "--") or 0) if code else 0
            later_uncommitted = change.uncommitted(root)
    root_commit = found.base == checkpoint.empty_tree(root)
    in_range = [item for item in change.changed_files(root, change.Base("", found.base), found.end, private=True) if item.path in found.names]
    return _Compared(change.Base("the last review" if since else "the start of the task", found.base), checkpoint.changes(root, found), {
        "mode": "since" if since else "task", "start": found.base, "range_files": len(in_range),
        "uncommitted_files": _uncommitted(root, found.end) if found.worktree else 0, "mixed_tasks": list(found.mixed),
        "range": _short(found.end) if root_commit else f"{_short(found.base)}..{_short(found.end)}",
        "end": found.end, "commits": len(found.work.commits), "other": found.work.other, "between": found.between,
        "unsure": found.work.unsure, "minimum": found.work.minimum, "uncommitted": found.worktree and change.uncommitted(root),
        "mixed_files": sorted(found.shared), "later": later, "later_uncommitted": later_uncommitted,
        "finished": start is None and done is not None and done.known, "notes": [*notes, *checkpoint.remarks(found)]})


def _code(root: Path, *span: str) -> bool:
    """Whether a commit of ``span`` changed more than task records."""
    return bool(_git(root, "rev-list", "-n1", *span, "--", ".", *(f":(exclude){name.rstrip('/')}" for name in change.RECORD_FILES)))


def _later_work(root: Path, ended: str, since: str, head: str) -> bool:
    return _code(root, head, f"^{ended}", f"^{since}") or bool(_uncommitted(root, head))


def _uncommitted(root: Path, end: str) -> int:
    """Files with uncommitted changes, without the task records, which ``task complete`` itself has just changed."""
    return sum(not item.path.startswith(change.RECORD_FILES)
               for item in change.changed_files(root, change.Base("", end), private=True))


def _order(item: change.ChangedFile) -> Tuple[bool, bool, str]:
    """Code first, then tests, then text: a list is cut at the end."""
    return is_markdown(item.path), change.is_test(item.path), item.path


def _shared_checks(root: Path, record: TaskRecord, text: str) -> Optional[List[Dict[str, Any]]]:
    from . import takeover  # it loads the export, which most commands do not need

    try:
        return takeover._shared_checks(root, record, text)
    except verify.HiddenLines:
        return None


def _failures(root: Path, record: TaskRecord) -> Optional[Dict[str, Any]]:
    try:
        checks: Optional[List[Dict[str, Any]]] = verify._load(root, record)
    except (OSError, ValueError):
        checks = None
    try:
        return capture.task_failures(root, record.task_id, checks)
    except (OSError, ValueError):
        return None


def _count(number: int, one: str, many: str) -> str:
    return f"{number} {one if number == 1 else many}"


def summarize(root: Path, record: TaskRecord, *, base_ref: Optional[str] = None, since: Optional[str] = None,
              damaged_checks: bool = False) -> Dict[str, Any]:
    """``damaged_checks``: say that the recorded checks cannot be read, instead of stopping there."""
    record, text = read_task(record)
    if record.private:
        raise change.ChangeError(f"{record.task_id} is private; a summary is made to be shared")
    root = root.resolve()
    base, every, scope = _compare(root, record, text, base_ref, since)
    try:
        state = verify.status(root, record, [item.path for item in every], text=text)
    except (OSError, ValueError):
        if not damaged_checks:
            raise
        state = None
    checks = state["checks"] if state else []
    texts = {item.number: item.text for item in criteria.read(text)}
    wanted = [{**row, "text": texts.get(row["number"], "")} for row in state["criteria"]] if state else None
    lost = sum(check["criteria_lost"] for check in checks)
    named_files = [item.path for item in every] + [name for check in checks for name in check["changed"]]
    private = change.private_among(root, named_files, scope["start"])
    files = [item for item in every if item.path not in private]
    scope["mixed_files"] = [name for name in scope["mixed_files"] if name not in private]
    work = [item for item in files if not item.path.startswith(change.RECORD_FILES)]
    # The author's list tells other work apart where the commits do not, as after a squash.
    scope["not_in_evidence"] = completion.not_in_evidence(text, [item.path for item in work]) if scope["finished"] else []
    allowed = change.allowed_paths(text)
    outside = change.outside([item.path for item in files], allowed) if allowed else []
    for check in checks:
        check["changed_private"] = sum(name in private for name in check["changed"])
        check["changed"] = [name for name in check["changed"] if name not in private]
        if check.get("contrast"):
            holds = contrast.still_holds(root, check["contrast"])
            check["contrast"] = {**check["contrast"], "holds": holds}
            check["contrast"].pop("files", None)
    shared = _shared_checks(root, record, text)
    checks = [verify.shareable(check) for check in checks]
    missing: List[str] = []
    counts = state["counts"] if state else {name: 0 for name in verify.STATES}
    if state is None:
        unreadable = verify.unreadable_checks(record.task_id)
        missing.append(unreadable[0].upper() + unreadable[1:] + ", so nobody can tell which changed files they watched")
    elif not checks:
        missing.append("No check is recorded on this machine"
                       + (", although the task describes a validation" if state["unrecorded"] else ""))
    if counts["failed"]:
        missing.append(f"{counts['failed']} recorded check(s) failed")
    if counts["outdated"]:
        missing.append(f"{counts['outdated']} recorded check(s) passed before the code they read changed")
    skipped = sum(verify.says_skipped(check) for check in checks)
    if skipped:
        missing.append(f"{skipped} recorded check(s) passed, but the tests or checks in them were skipped")
    hidden_goal = None if _locate_section(text, "Goal") else criteria.unread(text, "Goal")
    if hidden_goal:
        missing.append(f"The goal cannot be read: {hidden_goal.reason}")
    hidden_criteria = criteria.problem(text)
    if hidden_criteria:
        missing.append(hidden_criteria[0].upper() + hidden_criteria[1:])
    unlinked = sum(not row["checks"] for row in wanted or ())
    if unlinked and checks:  # without any check the line above says it for all of them
        missing.append(f"{unlinked} of {_count(len(wanted or ()), 'acceptance criterion', 'acceptance criteria')} without a check "
                       "that the author linked on this machine")
    if lost:
        missing.append(verify.lost_text(lost))
    wrong = patching.problem(text)
    if wrong:
        missing.append(f"In the task file {wrong}. What stands there is shown as far as it can be read; {patching.REPAIR}")
    if shared is None:
        missing.append("The check lines in the task file cannot be read: the code block opened in line "
                       f"{unclosed(text)} is never closed")
    strange = sum(not item["readable"] for item in shared or ())
    if strange:
        missing.append(f"{_count(strange, 'line', 'lines')} about checks in the task file cannot be read, so a failure can be there")
    known = [item for item in shared or () if item["readable"]]
    failed_there = sum(not item["result"].startswith("passed") for item in known)
    if failed_there:
        missing.append(f"{failed_there} check(s) failed according to the task file, without a "
                       + ("record on this machine" if all(item["cwd"] for item in known) else "record on this machine that is surely the same"))
    code = [item for item in files if not item.path.startswith("wiki/") and not change.is_test(item.path)]
    if code and not any(change.is_test(item.path) for item in files):
        missing.append("No test file changed")
    # A summary is made to be shared, so a list marked private is left out.
    listed = {} if is_private_document(root / issues.ISSUE.path) else \
        {entry.id: entry.title for entry, _ in issues.read_entries(root)}
    named = issues.unresolved(text)
    if named and not issues.readable(root):
        missing.append(issues.UNREADABLE)
    ident = shlex.quote(record.task_id)
    option = f" --base {shlex.quote(base_ref)}" if base_ref is not None else f" --since {shlex.quote(since)}" if since is not None else ""
    unwatched = set(state["unwatched"]) if state else None  # None: the checks cannot be read, so nobody can tell
    return {
        "schema_version": SCHEMA_VERSION, "ok": True, "command": "task summary",
        "task": {"id": record.task_id, "title": record.title, "status": record.status,
                 "path": record.path.resolve().relative_to(root).as_posix()},
        "base": {"name": base.name, "commit": base.commit},
        "scope": scope,
        "goal": _goal(text),
        "decisions": _decisions(root, text),
        "open_issues": [{"id": ident, "title": listed[ident]} for ident in named if ident in listed],
        "checks": checks,
        "criteria": wanted,
        "shared_checks": shared,
        "repeat": {"numbers": [check["number"] for check in checks if check["state"] != "valid"],
                   "command": f"lliki task verify rerun {ident}", "command_all": f"lliki task verify rerun {ident} --all"} if checks else None,
        "failures": _failures(root, record),
        "missing": missing,
        "files": {
            "count": len(files), "added_lines": sum(item.added or 0 for item in files),
            "removed_lines": sum(item.removed or 0 for item in files),
            "tests": sum(1 for item in files if change.is_test(item.path)),
            "private": len(every) - len(files),
        },
        "changed_files": [item._asdict() for item in sorted(files, key=_order)],
        "unwatched": [item.path for item in sorted(work, key=_order) if item.path in unwatched] if unwatched is not None else None,
        "unwatched_private": sum(item.path in private and item.path in unwatched for item in every) if unwatched is not None else None,
        "allowed_paths": allowed,
        "outside": outside,
        "full_command": f"lliki task summary {ident}{option} --json",
        "warnings": [],
    }


class _Lists:
    """Lists with a limit. A cut one says how many entries are missing, and the page then names the
    command that prints all of them."""

    def __init__(self) -> None:
        self.cut = False

    def capped(self, items: List[str], limit: int = MAX_LISTED) -> List[str]:
        more = len(items) - limit
        self.cut = self.cut or more > 0
        return items[:limit] + ([f"- and {more} more"] if more > 0 else [])

    def code(self, text: str) -> str:
        """``text`` as Markdown code, also when it holds backticks or line breaks."""
        text = " ".join(text.split())
        if len(text) > 160:
            self.cut = True
            text = cut(text, 157) + "..."
        fence = "`" * (max((len(run) for run in re.findall(r"`+", text)), default=0) + 1)
        pad = " " if "`" in text else ""
        return f"{fence}{pad}{text}{pad}{fence}"


def _place(cwd: Optional[str], lists: _Lists) -> str:
    return "" if cwd in (None, ".") else f" in {lists.code(cwd)}"


def _check_rows(data: Dict[str, Any], lists: _Lists) -> List[str]:
    """A failed or outdated check is always a row; only the valid ones are cut."""
    rows: Dict[bool, List[str]] = {True: [], False: []}
    for check in sorted(data["checks"], key=lambda check: ("failed", "outdated", "valid").index(check["state"])):
        where = f"{check['commit'] or 'no commit'}{' with uncommitted changes' if check['uncommitted'] else ''}"
        extra = "; ".join(part for part in (check.get("reason"), verify.skip_text(check)) if part)
        # The state says it already, except for a run that did not end or has more to say.
        result = "" if check["result"] in ("passed", "failed") and not extra else f"{check['result']}{f' ({extra})' if extra else ''} "
        row = (f"- {check['state']}: {lists.code(check['command_text'])}{_place(check['cwd'], lists)} "
               f"({result}at {where}, {check['recorded'][:10]})")
        names = [lists.code(name) for name in check["changed"][:3]]
        if len(check["changed"]) > 3:
            lists.cut = True
            names.append(f"and {len(check['changed']) - 3} more")
        if check["changed_private"]:
            names.append(_count(check["changed_private"], "private file", "private files"))
        if names:
            row += f"; changed: {', '.join(names)}".replace(", and ", " and ")
        found = check.get("contrast")
        if found:
            row += f"\n  - {contrast.describe(found)}" + ("" if found["holds"] else " (outdated: the tests changed since)")
        rows[check["state"] == "valid"].append(row)
    for item in data["shared_checks"] or ():  # the result text starts with its state
        if not item["readable"]:
            rows[False].append(f"- {verify.UNREADABLE} in the task file: {lists.code(item['command_text'])}")
            continue
        rows[item["result"].startswith("passed")].append(
            f"- no record on this machine, the task file says: {lists.code(item['command_text'])}"
            f"{_place(item['cwd'], lists)}: {item['result']}")
    return rows[False] + lists.capped(rows[True], max(MAX_LISTED - len(rows[False]), 1))


def _criterion_lines(data: Dict[str, Any], lists: _Lists) -> List[str]:
    """The criteria with the checks that the author linked. Nothing when there is no link: one line under
    "Missing or open" says that. Only the ones without a check and the valid ones are cut."""
    if not data["criteria"] or not verify.links(data["checks"]):
        return []
    from .contextexport import one_line  # most commands do not need the export

    commands = {check["number"]: lists.code(check["command_text"]) + _place(check["cwd"], lists) for check in data["checks"]}
    order = list(verify.LINK_WORDS)
    first: List[str] = []
    rest: Dict[Optional[str], List[str]] = {None: [], "valid": []}
    for row in sorted(data["criteria"], key=lambda row: order.index(row["state"])):
        text = one_line(row["text"])
        lists.cut = lists.cut or text.endswith("[cut]")
        line = f"- {verify.LINK_WORDS[row['state']]}: {row['number']}. {text}"
        if row["checks"]:
            line += f" (linked by the author: {', '.join(commands[number] for number in row['checks'])})"
        rest.get(row["state"], first).append(line)
    return ["**Acceptance criteria**", "", *first, *lists.capped(rest[None]), *lists.capped(rest["valid"]), "",
            "_A link is a statement of the author. lliki does not judge whether the check shows the criterion._", ""]


def _scope_lines(data: Dict[str, Any], lists: _Lists) -> List[str]:
    """Which commits the files come from, what is not in them, and the line above the list of the files."""
    scope, files = data["scope"], data["files"]
    lines = []
    if scope["mode"] != "base":
        title = "Later commits" if scope["mode"] == "since" else "Commits"
        lines = [f"**{title}:** {_range_text(scope)}" + (f", and {_count(scope['uncommitted_files'], 'uncommitted file', 'uncommitted files')}"
                                                         if scope["uncommitted_files"] else "")]
        notes = []
        for key, what in (("mixed_files", "other work changed these files too, and their line counts include it"),
                          ("not_in_evidence", "may be other work, because the completion evidence does not list them")):
            if scope[key]:
                more = len(scope[key]) - 3
                lists.cut = lists.cut or more > 0
                notes.append(f"{what}: {', '.join(lists.code(name) for name in scope[key][:3])}" + (f" and {more} more" if more > 0 else ""))
        if scope["later"] or scope["later_uncommitted"]:
            parts = ([_count(scope["later"], "commit", "commits")] if scope["later"] else []) + (["uncommitted changes"] if scope["later_uncommitted"] else [])
            notes.append(f"{' and '.join(parts)} after the end of the task not counted: `lliki task summary {shlex.quote(data['task']['id'])} "
                         f"--since {_short(scope['end'])}`")
        lines += [*(f"- {note}" for note in (*scope["notes"], *notes)), ""]
    tests = "" if "No test file changed" in data["missing"] else f", {files['tests']} of them tests"
    private = f", and {_count(files['private'], 'private file', 'private files')} not named" if files["private"] else ""
    # The comparison with a given base has no list of commits, so it names the base.
    against = f", compared with {data['base']['name']}" if scope["mode"] == "base" else ""
    return lines + [f"**Files:** {files['count']} changed (+{files['added_lines']}, -{files['removed_lines']}){tests}{private}{against}"]


def _range_text(scope: Dict[str, Any], files: str = "") -> str:
    """``"`a..b` (2 commits)"``, with the number of ``files`` in that range."""
    if scope["commits"] == 0:
        return f"none after `{_short(scope['end'])}`"
    counts = [] if scope["commits"] is None else [("at least " if scope["minimum"] else "") + _count(scope["commits"], "commit", "commits")]
    counts += [files] if files else []
    return f"`{scope['range']}` ({', '.join(counts)})"


def _failure_lines(data: Dict[str, Any], lists: _Lists) -> List[str]:
    found = data["failures"]
    title = "**Captured failures that never passed"
    if found is None:
        return [f"{title}:** the captured commands on this machine cannot be read (`lliki capture list`)", ""]
    rows = []
    for item in found["never_passed"]:
        where = ", outside the repository" if item["cwd"] is None else "" if item["cwd"] == "." else f",{_place(item['cwd'], lists)}"
        rows.append(f"- {lists.code(item['command_text'])}: exit {item['exit_code']}, {item['time']}{where}"
                    + (", in another worktree" if item["other_worktree"] else "")
                    + (f"; {capture.UNORDERED}" if item["pass_reported"] else ""))
    rows = lists.capped(rows)
    if found["unreadable"]:
        rows.append(f"- the captured commands of {_count(found['unreadable'], 'worktree', 'worktrees')} cannot be read (`lliki capture list`)")
    elif not rows and not found["without_task"]:
        return [f"{title}:** none is recorded on this machine", ""]
    elif not rows:
        rows.append("- none is recorded on this machine")
    if found["without_task"]:
        rows.append(f"- {found['without_task']} more captured without a task (`lliki capture list`)")
    return [f"{title}**", "", *rows, ""]


def render(data: Dict[str, Any]) -> str:
    task = data["task"]
    lists = _Lists()
    lines = [f"## {task['id']}: {task['title']}", ""]
    if data["goal"]:
        lines += [data["goal"], ""]
    if data["decisions"]:
        lines += ["**Decisions that apply**", ""]
        lines += lists.capped([f"- {item['id']}: {item['title']}"
                               + ("" if item["status"].casefold().startswith("accepted") or not item["status"] else f" ({item['status']})")
                               for item in data["decisions"]])
        lines.append("")
    lines += ["**Checks**", "", *(_check_rows(data, lists) or ["- none recorded"])]
    repeat = data["repeat"]
    if repeat:
        again = len(repeat["numbers"])
        lines.append((f"- repeat the {again} failed or outdated: `{repeat['command']}`; all: " if again
                      else "- repeat all: ") + f"`{repeat['command_all']}` (`--yes` answers its question)")
    lines += ["", *_criterion_lines(data, lists)]
    gaps = lists.capped([f"- {item}" for item in data["missing"]]
                        + [f"- Open issue {item['id']}: {item['title']}" for item in data["open_issues"]])
    if gaps:
        lines += ["**Missing or open**", "", *gaps, ""]
    lines += _failure_lines(data, lists)
    lines += _scope_lines(data, lists)
    lines += ["", *lists.capped([f"- {lists.code(item['path'])}"
                                 + (" (deleted)" if item["status"] == "deleted" else " (new)" if item["status"] == "added" else "")
                                 for item in data["changed_files"]], MAX_FILES)]
    if lines[-1]:
        lines.append("")
    unwatched, hidden = data["unwatched"], data["unwatched_private"]
    if unwatched or hidden:
        lines += ["**Not watched by a valid check**", ""]
        if any(check["state"] == "valid" and not verify.says_skipped(check) for check in data["checks"]):
            lines += lists.capped([f"- {lists.code(path)}" for path in unwatched], MAX_FILES)
            lines += [f"- {_count(hidden, 'private file', 'private files')}"] if hidden else []
        else:
            lines.append(f"- all {len(unwatched) + hidden} changed: no valid check ran its tests")
        lines.append("")
    if data["outside"]:
        lines += ["**Outside the paths this task may change**", "",
                  *lists.capped([f"- {lists.code(path)}" for path in data["outside"]], MAX_FILES), ""]
    if lists.cut:
        lines += [f"All entries of the lists that are cut here: `{data['full_command']}`", ""]
    lines.append("_Valid: the check passed on this machine and the files it watched are unchanged, so it can be skipped. "
                 "It does not mean that somebody looked at the code._")
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------- the block of task complete

def review(root: Path, record: TaskRecord, *, base: Optional[str] = None, not_verified: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """What a reviewer needs to begin: the commits, the open points and the command that shows the rest.
    ``None`` for a private task. It never stops the completion."""
    unread = None
    try:
        record = read_task(record)[0]
    except TaskFileError as exc:
        unread = str(exc)
    if record.private:
        return None
    command = f"lliki task summary {shlex.quote(record.task_id)}"
    if base is not None:
        command += f" --base {_short(checkpoint.resolve_ref(root, base) or base)}"
    result: Dict[str, Any] = {"task": record.task_id, "title": "" if unread else record.title, "range": None, "commits": None, "uncommitted": None,
                              "files": None, "uncommitted_files": None, "commits_text": None, "open_points": [], "command": command}
    points: List[str] = result["open_points"]
    if unread:
        points.append(f"the summary cannot be made: {unread}")
        return result
    try:
        data = summarize(root, record, base_ref=base, damaged_checks=True)
    except (OSError, ValueError) as exc:  # the text of an OSError has a path
        result["title"] = "" if isinstance(exc, TaskFileError) else result["title"]
        points.append("the summary cannot be made" + (f": {exc}" if isinstance(exc, change.ChangeError) else ""))
        return result
    scope, failures = data["scope"], data["failures"]
    loose = scope["uncommitted_files"]
    result.update(range=scope["range"], commits=scope["commits"], uncommitted=scope["uncommitted"], files=scope["range_files"],
                  uncommitted_files=loose, commits_text=_range_text(scope, _count(scope["range_files"], "file", "files")))
    if loose:
        points.append(f"{_count(loose, 'uncommitted file is', 'uncommitted files are')} not in this range: commit "
                      f"{'it' if loose == 1 else 'them'} first")
    points += scope["notes"]
    points += [item[0].lower() + item[1:] for item in data["missing"]]
    if data["unwatched"] or data["unwatched_private"]:  # None when the checks cannot be read, which has its own line
        points.append(f"{_count(len(data['unwatched']) + data['unwatched_private'], 'changed file', 'changed files')} that no valid check watched")
    if failures is None or failures["unreadable"]:
        points.append("captured commands on this machine cannot be read")
    told = sum(item["pass_reported"] for item in failures["never_passed"]) if failures else 0
    if failures and len(failures["never_passed"]) > told:
        points.append(f"{_count(len(failures['never_passed']) - told, 'captured failure', 'captured failures')} that never passed")
    if told:
        points.append(f"{_count(told, 'captured failure', 'captured failures')} with a later reported pass, the order is not known")
    if data["outside"]:
        points.append(f"{_count(len(data['outside']), 'file', 'files')} outside the paths the task may change")
    points += [f"open issue {item['id']}" for item in data["open_issues"]]
    points.append(f"not verified: {completion.clean_statement(not_verified) or completion.NOT_STATED}")
    return result


def render_review(data: Dict[str, Any]) -> str:
    lines = [data["task"] + (f": {data['title']}" if data["title"] else "")]
    if data["commits_text"]:
        lines.append(f"- Commits: {data['commits_text']}")
    lines += ["- Open points:", *(f"  - {point}" for point in data["open_points"])]
    lines.append(f"- In the project folder: `{data['command']}`")
    return "\n".join(lines)
