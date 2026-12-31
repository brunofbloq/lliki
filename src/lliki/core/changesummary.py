"""``lliki task summary``: one short page for the reviewer of a change (DEC-060).

Built from the task file, the recorded checks and Git, without running a check. It
reports facts and gaps; it does not say whether the change is good.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import change, contrast, issues, records, verify
from .fsutil import read_text_exact
from .indexing import is_private_document
from .lifecycle import _locate_section, _summary_key
from .tasks import TaskRecord

SCHEMA_VERSION = 1
MAX_GOAL = 500
MAX_LISTED = 8
_DECISION = re.compile(r"\bDEC-(\d{1,4})\b")


def _goal(text: str) -> str:
    """First paragraph of the Goal section, or of the task text."""
    located = _locate_section(text, "Goal")
    if located is not None:
        body = _summary_key(text[located[0]:located[1]])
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


def summarize(root: Path, record: TaskRecord, *, base_ref: Optional[str] = None) -> Dict[str, Any]:
    if record.private:
        raise change.ChangeError(f"{record.task_id} is private; a summary is made to be shared")
    root = root.resolve()
    base = change.find_base(root, base_ref)
    text = read_text_exact(record.path)
    files = change.changed_files(root, base)
    allowed = change.allowed_paths(text)
    outside = change.outside([item.path for item in files], allowed) if allowed else []
    state = verify.status(root, record)
    checks = state["checks"]
    for check in checks:
        check["changed"] = [name for name in check["changed"] if not change.hidden(root, name)]
        if check.get("contrast"):
            holds = contrast.still_holds(root, check["contrast"])
            check["contrast"] = {**check["contrast"], "holds": holds}
            check["contrast"].pop("files", None)
    missing: List[str] = []
    counts = state["counts"]
    if not checks:
        missing.append("No check is recorded on this machine"
                       + (", although the task describes a validation" if state["unrecorded"] else ""))
    if counts["failed"]:
        missing.append(f"{counts['failed']} recorded check(s) failed")
    if counts["outdated"]:
        missing.append(f"{counts['outdated']} recorded check(s) passed before the code they read changed")
    code = [item for item in files if not item.path.startswith("wiki/") and not change.is_test(item.path)]
    if code and not any(change.is_test(item.path) for item in files):
        missing.append("No test file changed")
    # A summary is made to be shared, so a list marked private is left out.
    listed = {} if is_private_document(root / issues.ISSUE.path) else \
        {entry.id: entry.title for entry, _ in issues.read_entries(root)}
    named = issues.unresolved(text)
    return {
        "schema_version": SCHEMA_VERSION, "ok": True, "command": "task summary",
        "task": {"id": record.task_id, "title": record.title, "status": record.status,
                 "path": record.path.resolve().relative_to(root).as_posix()},
        "base": {"name": base.name, "commit": base.commit},
        "goal": _goal(text),
        "decisions": _decisions(root, text),
        "open_issues": [{"id": ident, "title": listed[ident]} for ident in named if ident in listed],
        "checks": checks,
        "missing": missing,
        "files": {
            "count": len(files), "added_lines": sum(item.added or 0 for item in files),
            "removed_lines": sum(item.removed or 0 for item in files),
            "tests": sum(1 for item in files if change.is_test(item.path)),
        },
        "allowed_paths": allowed,
        "outside": outside,
        "warnings": [],
    }


def _capped(items: List[str]) -> List[str]:
    more = len(items) - MAX_LISTED
    return items[:MAX_LISTED] + ([f"- and {more} more"] if more > 0 else [])


def _code(text: str) -> str:
    """``text`` as Markdown code, also when it holds backticks or line breaks."""
    text = " ".join(text.split())
    if len(text) > 160:
        text = text[:157] + "..."
    fence = "`" * (max((len(run) for run in re.findall(r"`+", text)), default=0) + 1)
    pad = " " if "`" in text else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def render(data: Dict[str, Any]) -> str:
    task = data["task"]
    lines = [f"## {task['id']}: {task['title']}", ""]
    if data["goal"]:
        lines += [data["goal"], ""]
    if data["decisions"]:
        lines += ["**Decisions that apply**", ""]
        lines += _capped([f"- {item['id']}: {item['title']}"
                          + ("" if item["status"].casefold().startswith("accepted") or not item["status"] else f" ({item['status']})")
                          for item in data["decisions"]])
        lines.append("")
    lines += ["**Checks**", ""]
    rows = []
    for check in data["checks"]:
        where = f"{check['commit'] or 'no commit'}{' with uncommitted changes' if check['uncommitted'] else ''}"
        extra = "; ".join(part for part in (check.get("reason"), verify.skip_text(check)) if part)
        why = f" ({extra})" if extra else ""
        row = f"- {check['state']}: {_code(check['command_text'])} ({check['result']}{why} at {where}, {check['recorded'][:10]})"
        if check["changed"]:
            row += f"; changed since: {', '.join(_code(name) for name in check['changed'][:3])}"
            row += f" and {len(check['changed']) - 3} more" if len(check["changed"]) > 3 else ""
        found = check.get("contrast")
        if found:
            row += f"\n  - {contrast.describe(found)}" + ("" if found["holds"] else " (outdated: the tests changed since)")
        rows.append(row)
    lines += _capped(rows) or ["- none recorded"]
    lines.append("")
    gaps = [f"- {item}" for item in data["missing"]]
    gaps += [f"- Open issue {item['id']}: {item['title']}" for item in data["open_issues"]]
    if gaps:
        lines += ["**Missing or open**", "", *_capped(gaps), ""]
    files = data["files"]
    lines += [f"**Files:** {files['count']} changed (+{files['added_lines']}, -{files['removed_lines']}), "
              f"{files['tests']} of them tests, compared with {data['base']['name']}", ""]
    if data["outside"]:
        lines += ["**Outside the paths this task may change**", "",
                  *_capped([f"- {_code(path)}" for path in data["outside"]]), ""]
    lines.append("_Checks are records from one machine: valid means it passed and the files it watches are unchanged._")
    return "\n".join(lines) + "\n"
