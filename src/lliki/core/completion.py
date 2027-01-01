"""Completion evidence: which commits and files a task covers (DEC-062).

``lliki task complete`` writes one managed block into the task file, and
``lliki task evidence capture`` writes it again, for example for a commit range:

* the commits, from the one saved by ``task start`` (front matter ``base_commit``);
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
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

from . import change, verify
from .fsutil import file_lock, read_text_exact
from .gitinfo import _git, git_info
from .patching import append_block, extract_section, locate_section, marker_pair, remove_section, replace_section
from .tasks import TaskRecord

SECTION_ID = "task-completion"
BASE_KEY = "base_commit"
MAX_FILES = 30
HASH_LENGTH = 12
DELETED = "deleted"
NOT_STATED = "not stated"
_FILE = re.compile(r"^  - `(?P<path>.+)` @ `(?P<hash>[0-9a-f]+|deleted)`$")
_NOT_VERIFIED = re.compile(r"^- Not verified: (.*)$", re.MULTILINE)


class Captured(NamedTuple):
    start: str
    end: str
    uncommitted: bool
    note: str
    files: List[Tuple[str, str]]  # (path, Git hash or "deleted")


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


def _base(root: Path, record: TaskRecord, text: str, ref: Optional[str], end: str) -> Tuple[str, str]:
    """``(start commit, note)``. The saved commit counts only when it is in this history."""
    from . import frontmatter

    if ref:
        commit = None if ref.startswith("-") else _git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
        if commit is None:
            raise change.ChangeError(f"No such commit: {ref}")
        return commit, ""
    saved = str(frontmatter.parse(text).get(BASE_KEY) or "")
    if re.fullmatch(r"[0-9a-f]{7,64}", saved):
        commit = _git(root, "rev-parse", "--verify", "--quiet", f"{saved}^{{commit}}")
        if commit and _git(root, "merge-base", "--is-ancestor", commit, end) is not None:
            return commit, ""
        note = "the commit saved by `task start` is not in this history, so the branch point is used"
    else:
        note = "no commit was saved by `task start`, so the branch point is used"
    return change.find_base(root, None).commit, note


def capture(root: Path, record: TaskRecord, text: str, *, base: Optional[str] = None,
            commit: Optional[str] = None) -> Captured:
    """The files that changed since the start: up to the working tree, or up to ``commit``."""
    current = head(root)
    if current is None:
        raise change.ChangeError("Completion evidence needs a Git repository with a commit")
    if commit:
        end = None if commit.startswith("-") else _git(root, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}")
        if end is None:
            raise change.ChangeError(f"No such commit: {commit}")
    else:
        end = current
    start, note = _base(root, record, text, base, end)
    if commit:
        raw = _git(root, "diff", "--no-ext-diff", "--no-renames", "--relative", "--raw", "--no-abbrev", "-z", start, end, "--", ".")
        if raw is None:
            raise change.ChangeError("Git could not compare the two commits")
        tokens = raw.split("\0")
        # ":100644 100644 <old> <new> M" then the path
        found = {path: (DELETED if meta.endswith("D") else meta.split()[3]) for meta, path in zip(tokens[0::2], tokens[1::2])}
        dirty = False
    else:
        changes = change.changed_files(root, change.Base("start", start))
        names = {item.path for item in changes if item.status != "deleted"}
        hashes = verify.Files(root)._as_git_stores(names)
        found = {item.path: hashes.get(item.path, DELETED) for item in changes}
        dirty = change.uncommitted(root)
    kept = [(path, value) for path, value in sorted(found.items()) if not path.startswith(change.RECORD_FILES)
            and not change.hidden(root, path)]
    return Captured(start, end, dirty, note, kept)


def _fingerprint(files: List[Tuple[str, str]]) -> str:
    joined = "".join(f"{path}\0{value}\n" for path, value in files)
    return hashlib.sha256(joined.encode("utf-8", "surrogateescape")).hexdigest()[:HASH_LENGTH]


def _checks_line(root: Path, record: TaskRecord, text: str) -> str:
    checks = verify.status(root, record)["checks"]
    if not checks:
        shared = extract_section(text, verify.SECTION_ID)
        return "see Recorded checks" if shared else "none recorded"
    counts = {state: sum(1 for item in checks if item["state"] == state) for state in verify.STATES}
    line = ", ".join(f"{count} {state}" for state, count in counts.items() if count)
    private = sum(1 for item in checks if not item["shared"])
    if private < len(checks):
        line += " (see Recorded checks)"
    if private:
        line += f"; {private} recorded privately, without `--shared`"
    hinted = [verify.skip_note(item) for item in checks if verify.says_skipped(item)]
    if hinted:
        line += f"; {len(hinted)} check{'s' if len(hinted) != 1 else ''} ({hinted[0]})"
    return line


def render(root: Path, record: TaskRecord, text: str, captured: Captured, not_verified: Optional[str]) -> str:
    """The block. ``not_verified`` ``None`` keeps what the block already says."""
    if not_verified is None:
        old = _NOT_VERIFIED.search(extract_section(text, SECTION_ID) or "")
        not_verified = old.group(1).strip() if old else NOT_STATED
    begin, end = marker_pair(SECTION_ID)
    start_id, end_id = captured.start[:HASH_LENGTH], captured.end[:HASH_LENGTH]
    commits = f"`{start_id}` to `{end_id}`" if start_id != end_id else f"none after `{start_id}`"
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
        lines.append(f"  - and {len(captured.files) - len(listed)} more (`git diff --stat {span}`)")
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
    with file_lock(record.path):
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

def moved_on(root: Path, text: str) -> Optional[Dict[str, Any]]:
    """``{"files", "listed", "changed"}`` for the block in ``text``: the listed files that
    are different now. ``None`` without a block. Finished work may move on, so this
    is information and never a warning."""
    section = extract_section(text, SECTION_ID)
    if not section:
        return None
    listed = {match.group("path"): match.group("hash")
              for match in (_FILE.match(line.rstrip("\r")) for line in section.split("\n")) if match}
    total = re.search(r"^- Files changed: (\d+)", section, re.MULTILINE)
    # The task file may come from someone else: look only inside the repository.
    inside = {name for name in listed if not name.startswith("/") and ".." not in Path(name).parts}
    present = {name for name in inside if (root / name).is_file() and not (root / name).is_symlink()}
    now = verify.Files(root)._as_git_stores(present) if git_info(root) is not None else {}
    changed = sorted(name for name, known in listed.items() if not now.get(name, DELETED).startswith(known))
    return {"files": int(total.group(1)) if total else len(listed), "listed": len(listed), "changed": changed}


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


def without(text: str) -> str:
    """``text`` without the block, for looking up what the task links to."""
    try:
        return remove_section(text, SECTION_ID)[0]
    except ValueError:
        return text
