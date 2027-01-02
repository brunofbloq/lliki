"""Completion evidence: which commits and files a task covers (DEC-062).

``lliki task complete`` writes one managed block into the task file, and
``lliki task evidence capture`` writes it again, for example for a commit range:

* the commits of the task, as :func:`checkpoint.scope` finds them from the commit saved by
  ``task start`` (front matter ``base_commit``); with a given base, every commit since then;
* each changed file with its Git hash, so a later reader sees which one moved on.
  A commit hash alone misses uncommitted edits and is lost in a squash or rebase;
* how many recorded checks hold (their commands only when recorded with ``--shared``);
* what was not verified, in the author's words.

It records what the author worked on and what ran. It does not show that the work
is right. Task and record files are left out: they change with every task.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Set, Tuple

from . import change, verify
from .fsutil import file_lock, read_text_exact
from .gitinfo import _git, git_info
from .patching import TASK_COMPLETION, append_block, extract_section, locate_section, marker_pair, naming, read_section, remove_section, replace_section
from .tasks import TaskRecord

SECTION_ID = TASK_COMPLETION
BASE_KEY = "base_commit"
MAX_FILES = 30
HASH_LENGTH = 12
DELETED = "deleted"
NOT_STATED = "not stated"
_FILE = re.compile(r"^  - `(?P<path>.+)` @ `(?P<hash>[0-9a-f]+|deleted)`$")
_RANGE = re.compile(r"^(- Commits: (?:`([0-9a-f]{7,64})` to |none after |every commit up to )`([0-9a-f]{7,64})`)(, with uncommitted changes)?",
                    re.MULTILINE)
_NOT_VERIFIED = re.compile(r"^- Not verified: (.*)$", re.MULTILINE)


class Captured(NamedTuple):
    start: str
    end: str
    uncommitted: bool
    note: str
    files: List[Tuple[str, str]]  # (path, Git hash or "deleted")
    others: bool = False  # the range also has files of other work, which are left out
    unsure: bool = False  # some of the files may be other work


def head(root: Path) -> Optional[str]:
    """The current commit, or ``None`` outside Git or before the first commit."""
    return _git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}") if git_info(root) is not None else None


def section_level(text: str) -> int:
    """Heading level of the task's own sections. A lower heading would put a block
    at the end of the file inside the last section."""
    from .lifecycle import _headings

    for _, _, level, title in _headings(text):
        if title.lower() in {"goal", "validation", "result"}:
            return level
    return 2


def _commit(root: Path, ref: str) -> str:
    from . import checkpoint

    commit = checkpoint.resolve_ref(root, ref)
    if commit is None:
        raise change.ChangeError(f"No such commit: {ref}{change.cut_hint(root)}")
    return commit


def capture(root: Path, record: TaskRecord, text: str, *, base: Optional[str] = None,
            commit: Optional[str] = None) -> Captured:
    """The files that the task changed: up to the working tree, or up to ``commit``. With ``base``,
    every file that differs from that commit."""
    from . import checkpoint  # it reads this module

    current = head(root)
    if current is None:
        raise change.ChangeError("Completion evidence needs a Git repository with a commit")
    end = _commit(root, commit) if commit else current
    others = unsure = False
    note = ""
    if base:
        start = _commit(root, base)
        changes = change.changed_files(root, change.Base("start", start), end if commit else None, private=True)
    else:
        scope = checkpoint.scope(root, record, text, end, worktree=not commit)
        start, unsure = scope.base, bool(scope.work.unsure or scope.mixed)
        changes = checkpoint.changes(root, scope)
        others = any(item.path not in scope.names for item in change.changed_files(root, change.Base("", start), end, private=True))
        note = "; ".join(checkpoint.remarks(scope))
    private = change.private_among(root, [item.path for item in changes], start)
    changes = [item for item in changes if item.path not in private and not item.path.startswith(change.RECORD_FILES)]
    names = {item.path for item in changes if item.status != "deleted"}
    hashes = _hashes_at(root, end, names) if commit else verify.Files(root)._as_git_stores(names)
    return Captured(start, end, not commit and change.uncommitted(root), note,
                    [(item.path, hashes.get(item.path, DELETED)) for item in changes], others, unsure)


def _hashes_at(root: Path, commit: str, names: Set[str]) -> Dict[str, str]:
    listed = _git(root, "ls-tree", "-r", "-z", commit, "--", ".")
    if listed is None:
        raise change.ChangeError("Git could not list the files of the commit")
    # "100644 blob <hash>" then a tab and the path
    found = {path: meta.split()[2] for meta, _, path in (line.partition("\t") for line in listed.split("\0")) if path}
    return {name: found[name] for name in names if name in found}


def _fingerprint(files: List[Tuple[str, str]]) -> str:
    joined = "".join(f"{path}\0{value}\n" for path, value in files)
    return hashlib.sha256(joined.encode("utf-8", "surrogateescape")).hexdigest()[:HASH_LENGTH]


def _checks_line(root: Path, record: TaskRecord, text: str) -> str:
    checks = verify.status(root, record, text=text)["checks"]
    if not checks:
        return "see Recorded checks" if verify.has_lines(text) else "none recorded"
    counts = {state: sum(1 for item in checks if item["state"] == state) for state in verify.STATES}
    line = ", ".join(f"{count} {state}" for state, count in counts.items() if count)
    private = sum(1 for item in checks if not item["shared"])
    if private < len(checks):
        line += " (see Recorded checks)"
    if private:
        line += f"; {private} recorded privately, without a line in this file"
    hinted = [verify.skip_note(item) for item in checks if verify.says_skipped(item)]
    if hinted:
        line += f"; {len(hinted)} check{'s' if len(hinted) != 1 else ''} ({hinted[0]})"
    return line


def render(root: Path, record: TaskRecord, text: str, captured: Captured, not_verified: Optional[str]) -> str:
    """The block. ``not_verified`` ``None`` keeps what the block already says."""
    from . import checkpoint

    if not_verified is None:
        old = _NOT_VERIFIED.search(extract_section(text, SECTION_ID) or "")
        not_verified = old.group(1).strip() if old else NOT_STATED
    begin, end = marker_pair(SECTION_ID)
    start_id, end_id = captured.start[:HASH_LENGTH], captured.end[:HASH_LENGTH]
    commits = f"`{start_id}` to `{end_id}`" if start_id != end_id else f"none after `{start_id}`"
    if captured.start == checkpoint.empty_tree(root):
        commits = f"every commit up to `{end_id}`"
    if captured.uncommitted:
        commits += ", with uncommitted changes"
    lines = [begin, "#" * section_level(text) + " Completion Evidence", "", f"- Commits: {commits}"
             + (f" ({captured.note})" if captured.note else "")]
    lines.append(f"- Files changed: {len(captured.files)}"
                 + (f", fingerprint `{_fingerprint(captured.files)}`" if captured.files else ""))
    # A name that would break the line or the block is counted, not listed.
    listed = [item for item in captured.files if not verify.breaks_markdown(item[0])][:MAX_FILES]
    lines += [f"  - `{path}` @ `{value[:HASH_LENGTH]}`" for path, value in listed]
    if len(captured.files) > len(listed):
        span = start_id if captured.uncommitted else f"{start_id} {end_id}"
        shown = f"lliki task summary {record.task_id} --json" if captured.others else f"git diff --stat {span}"
        lines.append(f"  - and {len(captured.files) - len(listed)} more (`{shown}`)")
    lines += [f"- Checks: {_checks_line(root, record, text)}", f"- Not verified: {not_verified}", end]
    return "\n".join(lines)


def clean_statement(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = " ".join(value.split())
    if not value or any(token in value for token in ("<!--", "-->", "--!>")):
        raise change.ChangeError("--not-verified must be one line of text without comment markers")
    return value


def insert(text: str, block: str) -> str:
    if locate_section(text, SECTION_ID) is None:
        return append_block(text, block)
    return replace_section(text, block, SECTION_ID)[0]


def record_evidence(root: Path, record: TaskRecord, *, base: Optional[str] = None, commit: Optional[str] = None,
                    not_verified: Optional[str] = None, dry_run: bool = False) -> Dict[str, Any]:
    """``lliki task evidence capture``: write or replace the block."""
    from .backups import safe_update

    statement = clean_statement(not_verified)
    with file_lock(record.path), naming(record.path.resolve().relative_to(root.resolve()).as_posix()):
        text = read_text_exact(record.path)
        captured = capture(root, record, text, base=base, commit=commit)
        block = render(root, record, text, captured, statement)
        updated = insert(text, block)
        if updated != text and not dry_run:
            safe_update(root, record.path, updated, operation="task-evidence")
    return {
        "schema_version": 1, "ok": True, "command": "evidence capture", "task": record.task_id,
        **summary(captured), "block": block, "changed": updated != text, "dry_run": dry_run, "warnings": [],
    }


def summary(captured: Captured) -> Dict[str, Any]:
    return {"start": captured.start, "end": captured.end, "uncommitted": captured.uncommitted, "files": len(captured.files)}


# ------------------------------------------------------------------- reading

def has_block(text: str) -> bool:
    return read_section(text, SECTION_ID) is not None


def recorded_range(text: str) -> Optional[Tuple[str, Optional[str], str, bool]]:
    """``(start of the commits line, commit before the first, last commit, with uncommitted changes)``
    of the block in ``text``."""
    match = _RANGE.search(read_section(text, SECTION_ID) or "")
    if match is None:
        return None
    none_after = match.group(3) if "none after" in match.group(1) else None
    return match.group(1), match.group(2) or none_after, match.group(3), bool(match.group(4))


def _listed(section: str) -> Tuple[int, Dict[str, str]]:
    """How many files the block counts, and the hash of each one that it lists."""
    listed = {match.group("path"): match.group("hash")
              for match in (_FILE.match(line.rstrip("\r")) for line in section.split("\n")) if match}
    total = re.search(r"^- Files changed: (\d{1,9})\b", section, re.MULTILINE)
    return int(total.group(1)) if total else len(listed), listed


def not_in_evidence(text: str, names: List[str]) -> List[str]:
    """Those of ``names`` that the block in ``text`` does not list. Nothing when its list is cut and the numbers agree."""
    total, listed = _listed(read_section(text, SECTION_ID) or "")
    return [name for name in names if name not in listed] if total == len(listed) or len(names) > total else []


def moved_on(root: Path, text: str) -> Optional[Dict[str, Any]]:
    """``{"files", "listed", "changed"}`` for the block in ``text``: the listed files that
    are different now. ``None`` without a block. Finished work may move on, so this
    is information and never a warning."""
    section = read_section(text, SECTION_ID)
    if not section:
        return None
    total, listed = _listed(section)
    # The task file may come from someone else: look only inside the repository.
    inside = {name for name in listed if not name.startswith("/") and ".." not in Path(name).parts}
    present = {name for name in inside if (root / name).is_file() and not (root / name).is_symlink() or verify.submodule(root, name)}
    now = verify.Files(root)._as_git_stores(present) if git_info(root) is not None else {}
    changed = sorted(name for name, known in listed.items() if not now.get(name, DELETED).startswith(known))
    return {"files": total, "listed": len(listed), "changed": changed}


def line(state: Dict[str, Any]) -> str:
    text = f"{state['files']} file{'' if state['files'] == 1 else 's'} in the completion evidence"
    changed = state["changed"]
    if not changed:
        return text + (": all unchanged since" if state["listed"] == state["files"] else ": the listed ones are unchanged since")
    more = f" and {len(changed) - 3} more" if len(changed) > 3 else ""
    return f"{text}: {len(changed)} changed since ({', '.join(changed[:3])}{more})"


def shorten(root: Path, text: str) -> str:
    """``text`` with the block replaced by its commits line and one state line, for the token-limited export."""
    try:
        span = locate_section(text, SECTION_ID)
        state = moved_on(root, text)
    except ValueError:  # damaged markers: show the text as it is
        return text
    if span is None or state is None:
        return text
    section = text[span[0]:span[1]]
    kept = [item.rstrip("\r") for item in section.split("\n") if re.match(r"^(#|- (Commits|Checks|Not verified): )", item)]
    kept.insert(2, f"- Files: {line(state)}")
    return text[:span[0]] + "\n".join([kept[0], "", *kept[1:]]) + text[span[1]:]


def without(text: str, section_id: str = SECTION_ID) -> str:
    """``text`` without the block, for looking up what the task links to."""
    try:
        return remove_section(text, section_id)[0]
    except ValueError:
        return text
