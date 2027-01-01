from __future__ import annotations

import json
import os
import posixpath
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from . import criteria, docrefs, gitinfo, patching, records
from . import issues as issues_log
from .backups import state_dir
from .cleanup import scan_artifacts, tracked_operation_files
from .fences import level_two, scan, unread
from .frontmatter import is_private
from .fsutil import display_path, is_link_like, is_markdown, markdown_files, read_regular_text
from .gitignore import has_scratchpad_ignore, has_task_backup_ignore
from .gitinfo import local_exclude_contains, tracked_files
from .links import WIKI_LINK as _WIKI_LINK
from .links import linked_targets as _linked_targets
from .links import resolve_wiki_link as _resolve_wiki_link
from .links import visible_text as _visible_text
from .indexing import (
    RAW_FOLDER,
    index_path,
    is_examples_path,
    is_private_document,
    is_raw_path,
    iter_wiki_dirs,
    region_is_current,
)
from .paths import (
    RAW_RELATIVE_PATH,
    LEGACY_PATHS,
    LEGACY_SCRATCHPAD_RELATIVE_PATH,
    SCRATCHPAD_RELATIVE_PATH,
    WIKI_INDEX_RELATIVE_PATH,
    index_name_for,
    legacy_scratchpad_path,
    scratchpad_path,
)
from .agents import CLAUDE_SETTINGS, CONTRACTS, resolve_agents
from .frontmatter import legacy_block
from .patching import locate_section
from .resources import load_template_pack
from .tasks import (
    IGNORED_TASK_FILENAMES,
    SUPPORTED_STATUSES,
)

# Index-contract check codes (implementation plan section 21).
WIKI001 = "WIKI001-missing-folder-index"
WIKI002 = "WIKI002-broken-internal-link"
WIKI003 = "WIKI003-orphan-document"
WIKI004 = "WIKI004-legacy-path"
WIKI005 = "WIKI005-stale-generated-index"
WIKI006 = "WIKI006-incorrect-index-filename"
WIKI007 = "WIKI007-index-missing-child-link"

# Stable actionable hints per issue code (P0 item 3). ``fix_command`` is only
# present when a single command repairs the issue; the rest are manual hints.
_STATIC_HINTS: Dict[str, tuple] = {
    "missing-directory": ("Run `lliki update` to recreate the missing managed folder.", "lliki update"),
    "missing-file": ("Run `lliki update` to create the missing managed file.", "lliki update"),
    "needs-context": ("Fill the NEEDS_CONTEXT placeholders in the document, then run `lliki doctor` again.", None),
    "agent-markers-malformed": (
        "Repair or remove the duplicated, unbalanced or reversed lliki managed markers, then run `lliki update`.",
        None,
    ),
    "agent-contract-stale-reference": (
        "Create the referenced CLAUDE.md file or run `lliki update` to refresh the managed contract.",
        "lliki update",
    ),
    "claude-settings-invalid": (
        "Fix the JSON syntax in the Claude settings file or reinstall the integration with `lliki integration install`.",
        None,
    ),
    "incomplete-record-log": ("Close the unclosed HTML comment or code fence at the end of the log.", None),
    "known-issue-missing": (
        "Correct the issue number, or remove the reference if the issue was resolved.", None),
    "duplicate-record-id": ("Keep one entry per ID; renumber or merge the duplicate entry.", None),
    "missing-scratchpad": ("Run `lliki update` to recreate the scratchpad template.", "lliki update"),
    "non-utf8": ("Convert the file to UTF-8 text.", None),
    "scratchpad-missing-section": ("Add the missing scratchpad section from the lliki scratchpad template.", None),
    "scratchpad-oversized": ("Trim the scratchpad to the checklist sections; move detail into tasks or notes.", None),
    "scratchpad-multiple-tasks": ("Keep only the active task reference in the scratchpad.", None),
    "scratchpad-missing-task-reference": ("Reference the active task file (wiki/tasks/<task>.md) in the scratchpad.", None),
    "unclosed-code-block": ("Close the code block: what stands below its first line is read as code.", None),
    "scratchpad-missing-next-action": ("Record the next action in the scratchpad's Next Action section.", None),
    "scratchpad-too-many-findings": ("Keep at most five Confirmed Outcomes bullets in the scratchpad.", None),
    "scratchpad-too-many-blockers": ("Keep at most three Active Blockers bullets in the scratchpad.", None),
    "scratchpad-too-many-focus-paths": ("Keep at most eight Focus bullets in the scratchpad.", None),
    "scratchpad-too-many-experiments": ("Keep at most five Debug Experiments in the scratchpad.", None),
    "scratchpad-not-ignored": ("Run `lliki update` to add the scratchpad ignore entry.", "lliki update"),
    "task-backups-not-ignored": ("Run `lliki update` to add the task backup ignore entry.", "lliki update"),
    "legacy-scratchpad-present": ("Move useful notes into wiki/tasks/scratchpad.md and remove the legacy file.", None),
    "legacy-lliki-directory": ("Move anything useful out of .lliki and remove the legacy directory.", None),
    "legacy-runtime-reference": ("Replace the legacy .lliki runtime reference with the current wiki/tasks path.", None),
    "legacy-mutable-index-section": (
        "Remove the legacy mutable section from wiki/wiki-index.md; lliki maintains generated indexes.",
        None,
    ),
    "damaged-managed-markers": (f"Repair them by hand: {patching.REPAIR}. Until then lliki writes nothing to this file.", None),
    "duplicate-managed-marker": ("Keep exactly one lliki managed region for each marker id.", None),
    "duplicate-task-id": ("Give every task a unique id in its front matter.", None),
    "task-invalid-status": (
        "Set the task status to a supported value (planned, active, blocked, standby, completed, cancelled).",
        None,
    ),
    "private-not-a-note": (
        "To share such a file, remove `private` from its front matter and its line from .git/info/exclude. "
        "To keep it private, move its text to a note (`lliki note -n --private --file FILE`) and delete the file.",
        None,
    ),
    "task-evidence-missing": (
        "Restore the referenced evidence file or remove the reference with `lliki task evidence remove`.",
        None,
    ),
    "symlinked-location": ("Replace the symlink with a real directory inside the repository.", None),
    "invalid-location": ("Replace the file at this managed location with a directory.", None),
    "inaccessible-location": ("Grant read/write/execute permission or fix the unreadable file.", None),
    "invalid-state-directory": ("Move or remove the non-directory lliki state path so lliki can recreate it.", None),
    "missing-private-directory": ("Run `lliki update` to recreate the private directory.", "lliki update"),
    "recoverable-operation": ("Rerun the interrupted lliki command, or remove the leftover operation artifact.", None),
    "legacy-backup": ("Review the legacy backup, then remove it when no longer needed.", None),
    "abandoned-temp": ("Remove the abandoned lliki temporary file.", None),
    "stale-lock": (
        "Retry the command so lliki clears the stale lock, or remove the lock file when no writer is running.",
        None,
    ),
    "invalid-backup-metadata": ("Fix or remove the invalid backup metadata so recovery can proceed.", None),
    "revision-status-invalid": ("Set revision_status to current, stale or revision-needed.", None),
    "document-unreadable": ("Make the document readable as UTF-8 text.", None),
    "doc-missing-path": (
        "Point the reference at the current repository path, or write an illustrative path as a placeholder or inside an example.",
        None,
    ),
    "doc-missing-link": (
        "Point the link at the file or folder it means, or write an illustrative link as a placeholder or inside an example.",
        None,
    ),
    "doc-backing-missing": (
        "Point the backed-by marker at an existing repository file, or remove the marker.",
        None,
    ),
    "doc-backing-changed": (
        "Check the statement against the changed file, then update the marker's reviewed commit (or reword the statement).",
        None,
    ),
    "doc-backing-unknown-reference": (
        "Use a commit that exists in this repository in the marker's reviewed field.",
        None,
    ),
    "decision-option-without-reason": (
        "Give this rejected option its reason as `Option — why not: reason` (advisory; the entry is otherwise valid).",
        None,
    ),
    "decision-supersession-unmarked": (
        "Set the superseded entry's Status to `Superseded by DEC-nnn` (or `Accepted; partly superseded by DEC-nnn`).",
        None,
    ),
    WIKI002: ("Fix or remove the broken wiki link, or restore the target document.", None),
    WIKI004: ("Run `lliki update` to migrate legacy paths, or remove the superseded path.", "lliki update"),
    WIKI006: ("Remove or rename the stray index.md; each folder uses its named <folder>-index.md.", None),
}

_LEGACY_SCRATCHPAD_HEADINGS = (
    "## Task",
    "## Current Checkpoint",
    "## Confirmed Outcomes",
    "## Debug Experiments",
    "## Active Blockers",
    "## Focus",
    "## Remaining Validation",
    "## Next Action",
    "## Snapshot",
)
_CHECKPOINT_HEADINGS = ("## Task", "## Current State", "## Next Action", "## Blocker")
_LEGACY_INDEX_SECTIONS = (
    "## Project Snapshot",
    "## Active Route",
    "## Current Priorities",
    "## Project-Level Blockers",
    "## Recent Significant Changes",
)
_NO_ACTIVE = re.compile(r"^\s*No active task\.\s*$", re.MULTILINE | re.IGNORECASE)


def _section_text(text: str, heading: str) -> str | None:
    matches = level_two(text)
    for index, match in enumerate(matches):
        if match.title.lower() != heading.lower():
            continue
        start = match.end
        end = matches[index + 1].start if index + 1 < len(matches) else len(text)
        return text[start:end].strip()
    return None


def _scratchpad_is_inactive(text: str) -> bool:
    task_section = _section_text(text, "Task")
    return not task_section or bool(_NO_ACTIVE.search(task_section))


def _bullet_count(section: str | None) -> int:
    if not section:
        return 0
    return sum(1 for line in section.splitlines() if line.strip().startswith("- "))


def _issue(severity: str, code: str, path: str, detail: str | None = None) -> Dict[str, str]:
    item = {"severity": severity, "code": code, "path": path}
    if detail:
        item["detail"] = detail
    return item


def _wiki_folder_command(relative: str) -> str:
    """Suggested ``lliki index <folder>`` command for a path under ``wiki/`` (``fix_command``)."""
    parent = Path(relative).parent.as_posix()
    if parent.startswith("wiki/"):
        return f"lliki index {parent[len('wiki/'):]}"
    return "lliki index"


# The form the hint texts name for a refresh: `lliki status --fix` does the same, while
# `fix_command` keeps its `lliki index [folder]` value (DEC-081).
_REFRESH = "lliki status --fix"


def _issue_hint(issue: Dict[str, str]) -> tuple:
    """``(hint, fix_command)`` for a doctor issue; either may be ``None``."""
    code = issue.get("code", "")
    path = issue.get("path", "")
    detail = issue.get("detail") or ""
    if code in {WIKI001, WIKI003, WIKI005, WIKI007}:
        command = _wiki_folder_command(path)  # fix_command keeps `lliki index <folder>` (DEC-081)
        text = {
            WIKI001: f"Run `{_REFRESH}` to create the missing folder index.",
            WIKI003: f"Link the document from a folder index or run `{_REFRESH}` to add it.",
            WIKI005: f"Run `{_REFRESH}` to refresh the stale generated index.",
            WIKI007: f"Run `{_REFRESH}` to link the child folder index.",
        }[code]
        return text, command
    if code in {"private-document-tracked", "tracked-operation-file", "scratchpad-tracked"}:
        command = f"git rm --cached {path}"
        text = {
            "private-document-tracked": f"Run `{command}` to stop tracking the private document; the local file stays.",
            "tracked-operation-file": f"Run `{command}` to stop tracking the lliki operational file.",
            "scratchpad-tracked": f"Run `{command}` to stop tracking the local scratchpad.",
        }[code]
        return text, command
    if code == "task-missing-metadata":
        key = f" `{detail}:`" if detail else " the missing field"
        return f"Add{key} to the task's front matter.", None
    if code in {"document-stale", "document-revision-needed"}:
        command = f"lliki doc reviewed {path}"
        if code == "document-stale":
            return f"Review the document, then run `{command}`.", command
        return f"Revise the document, then run `{command}`.", command
    return _STATIC_HINTS.get(code, (None, None))


def apply_issue_hints(issues: List[Dict[str, str]]) -> None:
    """Add stable ``hint`` (and ``fix_command`` when known) to doctor issues in place."""
    for issue in issues:
        if "hint" in issue:
            continue
        hint, fix_command = _issue_hint(issue)
        if hint:
            issue["hint"] = hint
        if fix_command:
            issue["fix_command"] = fix_command


def _is_tracked(root: Path, relative_path: str) -> bool:
    return gitinfo._git(root, "ls-files", "--error-unmatch", relative_path) is not None


def _frontmatter_data(path: Path) -> dict[str, str] | None:
    text = read_regular_text(path)
    block = legacy_block(text)
    if block is None:
        return None
    data: dict[str, str] = {}
    for line in block.splitlines():
        key, sep, value = line.partition(":")
        if sep:
            data[key.strip()] = value.strip().strip('"').strip("'")
    return data


def _check_agent_contracts(root: Path, issues: List[Dict[str, str]]) -> None:
    """Read-only consistency checks for managed agent contract files."""
    for agent, (target, section_id) in CONTRACTS.items():
        path = root / target
        if not path.is_file():
            continue
        text = _read_safe(path)
        try:
            span = locate_section(text, section_id)
        except ValueError:
            issues.append(_issue("warning", "agent-markers-malformed", target, str(patching.problem(text))))
            continue
        if span is not None and agent != "claude" and "CLAUDE.md" in text and not (root / "CLAUDE.md").exists():
            issues.append(
                _issue("warning", "agent-contract-stale-reference", target, "references CLAUDE.md, which does not exist")
            )
    settings = root / CLAUDE_SETTINGS
    if settings.is_file():
        raw = _read_safe(settings)
        try:
            json.loads(raw)
        except ValueError:
            if "lliki integration hook" in raw:
                issues.append(_issue("warning", "claude-settings-invalid", CLAUDE_SETTINGS, "invalid JSON; hooks not parsed"))


def _check_record_ids(kind: records.RecordKind, text: str, issues: List[Dict[str, str]]) -> None:
    scanned = records.scan(text)
    if scanned.ends_in_comment or scanned.ends_in_fence:
        reason = "unclosed HTML comment" if scanned.ends_in_comment else "unclosed code fence"
        issues.append(_issue("warning", "incomplete-record-log", kind.path, reason))
    lines: Dict[str, List[int]] = {}
    for entry in records.parse_entries(kind, scanned):
        lines.setdefault(entry.id, []).append(entry.start + 1)
    for ident, locations in lines.items():
        if len(locations) > 1:
            detail = f"{ident} on lines {', '.join(map(str, locations))}"
            issues.append(_issue("warning", "duplicate-record-id", kind.path, detail))


def _iter_wiki_markdown(wiki: Path, *, skip_templates: bool = False) -> List[Path]:
    """Every ``*.md`` file below ``wiki``, sorted, from one pruned walk.

    Pruning removes only the trees the callers already skipped: ``.backup``
    folders at any depth, the top-level ``raw`` tree, the ``docs/examples``
    fixture tree, plus the top-level ``templates`` tree when
    ``skip_templates`` is set. Other hidden folders are still entered (their
    documents stay covered) and symlinked folders are never entered, as
    before. A folder named ``*.md`` is traversed, not reported as a document.
    """
    skip = {"templates", RAW_FOLDER} if skip_templates else {RAW_FOLDER}
    found: List[Path] = []
    for current, dirs, files in os.walk(wiki, followlinks=False):
        here = Path(current)
        at_root = here == wiki
        dirs[:] = sorted(
            name
            for name in dirs
            if name != ".backup"
            and not (at_root and name in skip)
            and not is_examples_path(wiki, here / name)
        )
        found.extend(here / name for name in files if is_markdown(name))
    found.sort()
    return found


# Managed files reported as warnings, not errors, when missing: local state, and files a
# newer template pack added (repositories upgraded without `lliki update` are not broken).
_SOFT_MISSING_FILES = frozenset({SCRATCHPAD_RELATIVE_PATH, "wiki/tasks/known-issues.md"})


# ``_listing`` result when the folder cannot be read: tell nothing, so warn nothing.
_UNREADABLE_FOLDER = object()


def _normal(name: str) -> str:
    """A name in NFC, so NFC and NFD spellings of the same character compare equal."""
    return name if name.isascii() else unicodedata.normalize("NFC", name)


def _entry_is_link(entry: "os.DirEntry[str]") -> bool:
    """True for a symlink or (Python 3.12+) Windows junction, as :func:`is_link_like`."""
    return entry.is_symlink() or bool(getattr(entry, "is_junction", lambda: False)())


def _listing(root: Path, relative: str, cache: "Dict[str, Any]") -> Any:
    """``_normal(name) -> (name, is_link)`` for one folder (``""`` is the root),
    read at most once per run, or ``_UNREADABLE_FOLDER`` when its entries cannot be
    read."""
    if relative in cache:
        return cache[relative]
    directory = root / relative if relative else root
    try:
        with os.scandir(directory) as scan:
            entries = list(scan)
    except (FileNotFoundError, NotADirectoryError):
        value: Any = {}
    except OSError:
        value = _UNREADABLE_FOLDER
    else:
        value = {}
        for entry in entries:
            value.setdefault(_normal(entry.name), (entry.name, _entry_is_link(entry)))
    cache[relative] = value
    return value


def _exists_exact(root: Path, relative: str, cache: "Dict[str, Any]") -> bool:
    """True when every part of ``relative`` exists with exactly this case (in NFC),
    without following a link, so a case-insensitive filesystem gives the same answer
    as a case-sensitive one. A link component is treated as existing, never followed.
    ``cache`` holds the folder listings of one run."""
    current = ""
    for part in relative.split("/"):
        names = _listing(root, current, cache)
        if names is _UNREADABLE_FOLDER:
            return True  # cannot tell: do not warn
        found = names.get(_normal(part))
        if found is None:
            return False
        actual, linked = found
        if linked:
            return True
        current = f"{current}/{actual}" if current else actual
    return True


def _document_base(root: Path, document: Path) -> Optional[str]:
    """The document's folder relative to ``root`` as a posix path for link resolution."""
    try:
        return document.parent.relative_to(root).as_posix()
    except ValueError:
        return None


def _link_path(base: Optional[str], target: str) -> Optional[str]:
    """The repository-relative path of ``target``, read from the document folder
    ``base``, or ``None`` when it climbs out of the repository or names a generated,
    local or private-note location."""
    if base is None:
        return None
    joined = posixpath.normpath(f"{base}/{target}" if base not in {"", "."} else target)
    if joined in {"", ".", ".."} or joined.startswith("../"):
        return None  # leaves the repository: never followed
    if docrefs.is_never_checked(joined):
        return None
    if joined.startswith("wiki/notes/"):
        return None  # a private note can be present only where it lies
    return joined


def _submodule_paths(root: Path) -> "Set[str]":
    """Paths of the submodules (Git index entries of mode 160000), in NFC."""
    completed = gitinfo.run_git(root, "ls-files", "-z", "--stage", timeout=30)
    if completed is None or completed.returncode != 0:
        return set()
    found: Set[str] = set()
    for entry in completed.stdout.decode("utf-8", "surrogateescape").split("\0"):
        meta, sep, name = entry.partition("\t")
        if sep and meta.startswith("160000 "):
            found.add(_normal(name))
    return found


def _inside_submodule(relative: str, submodules: "Set[str]") -> bool:
    relative = _normal(relative)
    return any(relative == path or relative.startswith(path + "/") for path in submodules)


def _inside_link_or_nested_repo(root: Path, relative: str) -> bool:
    """True when a folder on the way to ``relative`` is a link or holds a ``.git`` entry:
    a path through a symlinked folder, a nested repository or a submodule, which
    ``git check-ignore`` refuses to answer."""
    current = root
    parts = relative.split("/")
    for index, part in enumerate(parts):
        current = current / part
        if is_link_like(current):
            return True
        if index < len(parts) - 1 and os.path.lexists(current / ".git"):
            return True
    return False


def _check_ignore(root: Path, names: "List[str]") -> "Tuple[Optional[Set[str]], bool]":
    """``(answers, retry)`` for one ``git check-ignore`` call: ``answers`` is ``None``
    when Git did not answer, and ``retry`` is False when it could not run or timed out."""
    completed = gitinfo.run_git(
        root, "check-ignore", "-z", "--stdin", timeout=30,
        input="\0".join(names).encode("utf-8", "surrogateescape"),
    )
    if completed is None:
        return None, False  # could not run or timed out: asking again cannot help
    if completed.returncode not in (0, 1):
        return None, True
    return {name for name in completed.stdout.decode("utf-8", "surrogateescape").split("\0") if name}, False


def _ignore_answers(root: Path, questions: "List[str]") -> "Set[str]":
    """Ignored names for ``questions``. One call normally; if Git refuses the question
    (a path it cannot judge), split it so one refused path does not lose the answers
    for the others."""
    answers, retry = _check_ignore(root, questions)
    if answers is not None:
        return answers
    if not retry or len(questions) <= 1:
        return set()
    middle = len(questions) // 2
    return _ignore_answers(root, questions[:middle]) | _ignore_answers(root, questions[middle:])


def _ignored_paths(root: Path, paths: "List[str]") -> "Set[str]":
    """The subset of ``paths`` that Git ignores. One call for all of them; ``<path>/any``
    is asked too only for a path without an extension, so an ignored folder counts but a
    whitelist such as ``*``, ``!*/``, ``!*.md`` does not hide a dead file. Paths through
    a symlinked folder or inside a submodule are left out, and there is no call when
    there is nothing to ask or Git is not available."""
    wanted = sorted(set(paths))
    if not wanted or gitinfo.git_info(root) is None:
        return set()
    submodules = _submodule_paths(root)
    owners: "Dict[str, List[str]]" = {}
    for target in wanted:
        if _inside_submodule(target, submodules) or _inside_link_or_nested_repo(root, target):
            continue
        questions = (target,) if "." in target.rsplit("/", 1)[-1] else (target, target + "/any")
        for question in questions:
            owners.setdefault(question, []).append(target)
    if not owners:
        return set()
    answers = _ignore_answers(root, sorted(owners))
    return {target for question in answers for target in owners.get(question, ())}


def run_doctor(root: Path) -> Dict[str, Any]:
    pack = load_template_pack()
    issues: List[Dict[str, str]] = []
    for directory in pack.directories:
        if not (root / directory).is_dir():
            issues.append(_issue("error", "missing-directory", directory))
    agents = resolve_agents(root, ("auto",))
    for item in pack.files:
        if item.agent and item.agent not in agents:
            continue  # only established (or default generic) agent contracts are expected
        path = root / item.target
        if not path.exists():
            if item.target == SCRATCHPAD_RELATIVE_PATH and has_scratchpad_ignore(root):
                continue  # ignored local state: absent in a clean clone is expected (DEC-038)
            # Files added by a newer template pack are missing in repositories that have not
            # run `lliki update` yet: not broken, so a warning (plain `doctor` keeps exit 0).
            severity = "warning" if item.target in _SOFT_MISSING_FILES else "error"
            detail = None
            if item.agent == "generic" and (agents - {"generic"}):
                # Claude-centric repository awaiting the shared neutral contract:
                # not broken, `lliki update` adds AGENTS.md without touching the rest.
                severity, detail = "warning", "run `lliki update` to add the neutral agent contract"
            issues.append(_issue(severity, "missing-file", item.target, detail))
            continue
        if item.needs_context:
            text = read_regular_text(path)
            if "NEEDS_CONTEXT: LLM_OR_HUMAN" in text or "Needs validation" in text:
                issues.append(_issue("warning", "needs-context", item.target))
    _check_agent_contracts(root, issues)

    scratchpad = scratchpad_path(root)
    if not scratchpad.exists():
        if not has_scratchpad_ignore(root):  # an ignored, absent scratchpad is normal (DEC-038)
            issues.append(_issue("warning", "missing-scratchpad", SCRATCHPAD_RELATIVE_PATH))
    else:
        try:
            scratchpad_text = read_regular_text(scratchpad)
        except UnicodeDecodeError:
            issues.append(_issue("warning", "non-utf8", SCRATCHPAD_RELATIVE_PATH))
            scratchpad_text = ""
        required = (_CHECKPOINT_HEADINGS if "## Current State" in scratchpad_text
                    else _LEGACY_SCRATCHPAD_HEADINGS)
        for heading in required:
            if heading not in scratchpad_text:
                issues.append(_issue("warning", "scratchpad-missing-section", SCRATCHPAD_RELATIVE_PATH, heading))
        if scratchpad.stat().st_size > 8192:
            issues.append(_issue("warning", "scratchpad-oversized", SCRATCHPAD_RELATIVE_PATH, str(scratchpad.stat().st_size)))
        task_refs = sorted({
            ref
            for ref in re.findall(r"wiki/tasks/[A-Za-z0-9_.-]+\.md", scratchpad_text)
            if Path(ref).name not in IGNORED_TASK_FILENAMES
        })
        if len(task_refs) > 1:
            issues.append(_issue("warning", "scratchpad-multiple-tasks", SCRATCHPAD_RELATIVE_PATH, ", ".join(task_refs)))
        inactive = _scratchpad_is_inactive(scratchpad_text)
        if not inactive and not task_refs:
            issues.append(_issue("warning", "scratchpad-missing-task-reference", SCRATCHPAD_RELATIVE_PATH))
        next_action = _section_text(scratchpad_text, "Next Action")
        found = scan(scratchpad_text, comments=True)
        hidden = unread(found, "Next Action") or unread(found, "Blocker") or unread(found, "Task")
        opened = found.opened
        if hidden or opened:
            issues.append(_issue("warning", "unclosed-code-block", SCRATCHPAD_RELATIVE_PATH,
                                 hidden.reason if hidden else f"the code block opened in line {opened} is never closed"))
        if not (hidden and next_action is None) and not inactive and (not next_action or next_action.strip().lower() in {"none.", "none", "- none.", "- none"}):
            issues.append(_issue("warning", "scratchpad-missing-next-action", SCRATCHPAD_RELATIVE_PATH))
        if _bullet_count(_section_text(scratchpad_text, "Confirmed Outcomes")) > 5:
            issues.append(_issue("warning", "scratchpad-too-many-findings", SCRATCHPAD_RELATIVE_PATH))
        if _bullet_count(_section_text(scratchpad_text, "Active Blockers")) > 3:
            issues.append(_issue("warning", "scratchpad-too-many-blockers", SCRATCHPAD_RELATIVE_PATH))
        if _bullet_count(_section_text(scratchpad_text, "Focus")) > 8:
            issues.append(_issue("warning", "scratchpad-too-many-focus-paths", SCRATCHPAD_RELATIVE_PATH))
        if len(re.findall(r"^###\s+", _section_text(scratchpad_text, "Debug Experiments") or "", re.MULTILINE)) > 5:
            issues.append(_issue("warning", "scratchpad-too-many-experiments", SCRATCHPAD_RELATIVE_PATH))
        if _is_tracked(root, SCRATCHPAD_RELATIVE_PATH):
            issues.append(_issue("warning", "scratchpad-tracked", SCRATCHPAD_RELATIVE_PATH))
    if not has_scratchpad_ignore(root):
        issues.append(_issue("warning", "scratchpad-not-ignored", ".gitignore"))
    if not has_task_backup_ignore(root):
        issues.append(_issue("warning", "task-backups-not-ignored", ".gitignore"))
    if legacy_scratchpad_path(root).exists():
        issues.append(_issue("warning", "legacy-scratchpad-present", LEGACY_SCRATCHPAD_RELATIVE_PATH))

    if (root / ".lliki").exists():
        issues.append(_issue("warning", "legacy-lliki-directory", ".lliki"))

    _check_filesystem_state(root, issues)
    _check_evidence(root, issues)

    wiki = root / "wiki"
    if wiki.exists():
        _check_index_contract(root, wiki, issues)

        record_logs = {kind.path: kind for kind in (*records.KINDS.values(), issues_log.ISSUE)}
        top_level = {entry.name for entry in root.iterdir()}
        listing_cache: Dict[str, Any] = {}
        missing_links: List[Tuple[str, str, str]] = []
        for path in _iter_wiki_markdown(wiki):
            if ".backup" in path.parts or is_raw_path(wiki, path):
                continue
            relative = path.relative_to(root).as_posix()
            try:
                text = read_regular_text(path)
            except UnicodeDecodeError:
                issues.append(_issue("warning", "non-utf8", relative))
                continue
            except OSError as exc:
                if relative not in record_logs:
                    raise
                issues.append(_issue("warning", "inaccessible-location", relative, str(exc)))
                continue
            if relative.startswith("wiki/tasks/") and relative != SCRATCHPAD_RELATIVE_PATH and relative not in record_logs:
                reason = criteria.hidden(text)
                if reason:
                    issues.append(_issue("warning", "unclosed-code-block", relative, reason))
            if relative in record_logs:
                _check_record_ids(record_logs[relative], text, issues)
            if relative == records.DECISION.path:
                for new_id, option in docrefs.options_without_reasons(text):
                    issues.append(_issue("info", "decision-option-without-reason", relative, f"{new_id}: {option}"))
                for new_id, target, _status in docrefs.unmarked_supersessions(text):
                    issues.append(_issue("warning", "decision-supersession-unmarked", relative,
                                         f"{new_id} supersedes {target}, whose Status does not say superseded"))
            if relative.startswith("wiki/docs/"):
                for files, reviewed in docrefs.backing_markers(text):
                    for name in files:
                        target = root / name
                        if Path(name).is_absolute() or ".." in Path(name).parts or not target.is_file():
                            issues.append(_issue("warning", "doc-backing-missing", relative, name))
                            continue
                        state = gitinfo.changed_since(root, reviewed, target)
                        if state == "changed":
                            issues.append(_issue("warning", "doc-backing-changed", relative,
                                                 f"{name} changed after its review at {reviewed}"))
                        elif state == "unknown-ref":
                            issues.append(_issue("info", "doc-backing-unknown-reference", relative,
                                                 f"{name}: reviewed commit {reviewed} is not in this repository"))
                for ref, is_link in docrefs.path_references(text, top_level):
                    if is_link:
                        continue  # relative Markdown links are checked for every shared wiki document below
                    if docrefs.is_never_checked(ref) or (root / ref).exists():
                        continue
                    issues.append(_issue("warning", "doc-missing-path", relative, ref))
            if not is_private(text):
                base = _document_base(root, path)
                for target in docrefs.relative_links(text):
                    joined = _link_path(base, target)
                    if joined is not None and not _exists_exact(root, joined, listing_cache):
                        missing_links.append((relative, target, joined))
            if ".lliki/state.json" in text or ".lliki/scratchpad.md" in text:
                issues.append(_issue("warning", "legacy-runtime-reference", relative))
            places = patching.regions(text)
            starts = [(mark.kind, mark.id) for mark in places.markers if mark.edge == "start"]
            for _, marker_id in sorted({item for item in starts if starts.count(item) > 1}):
                issues.append(_issue("warning", "duplicate-managed-marker", relative, marker_id))
            if places.damage:
                issues.append(_issue("warning", "damaged-managed-markers", relative, str(patching.problem(text, places))))
            for match in _WIKI_LINK.finditer(_visible_text(text)):
                target = match.group(1)
                if not _resolve_wiki_link(root, path, target):
                    issues.append(_issue("warning", WIKI002, relative, target))

        ignored = _ignored_paths(root, [joined for _, _, joined in missing_links])
        for relative, target, joined in missing_links:
            if joined not in ignored:
                issues.append(_issue("warning", "doc-missing-link", relative, target))

        # Legacy 0.3 paths that still exist after update (migration leftovers).
        for legacy, replacement in LEGACY_PATHS.items():
            if (root / legacy).exists() and not (root / replacement).exists():
                issues.append(_issue("warning", WIKI004, legacy, f"rename to {replacement} via lliki update"))
            elif (root / legacy).exists() and (root / replacement).exists():
                issues.append(_issue("warning", WIKI004, legacy, f"superseded by {replacement}; archive or remove"))

        index = root / WIKI_INDEX_RELATIVE_PATH
        if index.exists():
            index_text = read_regular_text(index)
            for section in _LEGACY_INDEX_SECTIONS:
                if section in index_text:
                    issues.append(_issue("warning", "legacy-mutable-index-section", WIKI_INDEX_RELATIVE_PATH, section))

        tasks_dir = wiki / "tasks"
        if tasks_dir.exists():
            seen_ids: dict[str, str] = {}
            for path in markdown_files(tasks_dir):
                if path.name in IGNORED_TASK_FILENAMES or path.name.endswith("-index.md"):
                    continue
                relative = path.relative_to(root).as_posix()
                try:
                    data = _frontmatter_data(path)
                except UnicodeDecodeError:
                    continue
                if data is None:
                    continue
                for key in ("id", "title", "status"):
                    if not data.get(key):
                        issues.append(_issue("warning", "task-missing-metadata", relative, key))
                task_id = data.get("id") or path.stem
                if task_id in seen_ids:
                    issues.append(_issue("warning", "duplicate-task-id", relative, f"{task_id} also in {seen_ids[task_id]}"))
                else:
                    seen_ids[task_id] = relative
                status = (data.get("status") or "").lower()
                if status and status not in SUPPORTED_STATUSES:
                    issues.append(_issue("warning", "task-invalid-status", relative, status))

        _check_issue_references(root, issues)
        _check_orphans(root, wiki, issues)
        _check_tracked_private(root, issues)
        _hide_private_names(root, wiki, issues)
    apply_issue_hints(issues)
    return {
        "root": str(root),
        "ok": not any(issue["severity"] == "error" for issue in issues),
        "issues": issues,
        "summary": {
            "errors": sum(1 for issue in issues if issue["severity"] == "error"),
            "warnings": sum(1 for issue in issues if issue["severity"] == "warning"),
        },
    }


_REPORTED_ARTIFACT_CODES = {
    "recoverable-operation",
    "legacy-backup",
    "abandoned-temp",
    "stale-lock",
    "invalid-backup-metadata",
}


def _check_issue_references(root: Path, issues: List[Dict[str, str]]) -> None:
    """Warn when an unfinished task names a known issue that is not listed.
    Finished tasks are skipped: a resolved entry leaves the list by design."""
    from .tasks import canonical_status, load_tasks

    try:
        records_found = load_tasks(root)
    except (OSError, UnicodeDecodeError):
        return
    if not issues_log.readable(root):
        return  # reported as a file that cannot be read; which issues it lists is not known
    listed = {entry.id for entry, _text in issues_log.read_entries(root)}
    for record in records_found:
        if record.private or canonical_status(record.status) in {"completed", "cancelled"}:
            continue
        try:
            text = read_regular_text(record.path)
        except (OSError, UnicodeDecodeError):
            continue
        for ident in issues_log.unresolved(text):
            if ident not in listed:
                issues.append(_issue("warning", "known-issue-missing",
                                     record.path.relative_to(root).as_posix(), ident))


def _check_evidence(root: Path, issues: List[Dict[str, str]]) -> None:
    """Warn about shared task evidence whose file no longer exists. Private
    references live in local metadata and are only checked by
    ``lliki task evidence list``."""
    from . import evidence
    from .tasks import load_tasks

    try:
        records = load_tasks(root)
    except (OSError, UnicodeDecodeError):
        return
    for record in records:
        if record.private:
            continue
        for path in evidence.shared_missing(root, record):
            issues.append(_issue("warning", "task-evidence-missing", record.path.relative_to(root).as_posix(), path))


def _check_filesystem_state(root: Path, issues: List[Dict[str, str]]) -> None:
    """Read-only filesystem diagnostics (WP01): reports, never repairs."""
    for relative in ("wiki", "wiki/tasks", "wiki/notes", "wiki/docs", "wiki/exploratory", RAW_RELATIVE_PATH):
        location = root / relative
        if location.is_symlink():
            issues.append(_issue("warning", "symlinked-location", relative, "managed location is a symlink; lliki will refuse to write through it"))
        elif location.exists() and not location.is_dir():
            issues.append(_issue("warning", "invalid-location", relative, "expected a directory"))
        elif location.is_dir() and not os.access(location, os.R_OK | os.W_OK | os.X_OK):
            issues.append(_issue("warning", "inaccessible-location", relative, "directory is not readable/writable"))
    for relative in load_template_pack().private_directories:
        # Local-only (DEC-040): absent in a clean clone, so a missing directory is
        # reported only where this checkout excluded it locally (lliki set it up).
        location = root / relative
        if not os.path.lexists(location) and local_exclude_contains(root, location):
            issues.append(_issue("warning", "missing-private-directory", relative, "run `lliki update` to recreate it"))
    state = state_dir(root)
    if state.exists() and (state.is_symlink() or not state.is_dir()):
        issues.append(_issue("warning", "invalid-state-directory", display_path(root, state), "local lliki state must be a real directory"))
    try:
        artifacts = scan_artifacts(root)
    except OSError as exc:
        issues.append(_issue("warning", "inaccessible-location", ".", str(exc)))
        artifacts = []
    for artifact in artifacts:
        if artifact["code"] in _REPORTED_ARTIFACT_CODES:
            issues.append(_issue("warning", artifact["code"], artifact["path"], artifact["reason"]))
    for tracked in tracked_operation_files(root):
        issues.append(_issue("warning", "tracked-operation-file", tracked, "lliki operational file is tracked by Git; lliki will not untrack it"))


def _check_index_contract(root: Path, wiki: Path, issues: List[Dict[str, str]]) -> None:
    """WIKI001/005/006/007: every wiki folder has a correctly named, current
    index that links its child folder indexes."""
    for directory in iter_wiki_dirs(wiki):
        expected = index_path(directory, wiki)
        if not expected.exists():
            if directory == wiki and (wiki / "index.md").exists():
                continue  # reported as WIKI004 legacy path
            relative = directory.relative_to(root).as_posix()
            issues.append(_issue("warning", WIKI001, f"{relative}/{index_name_for(directory)}"))
            continue
        if not region_is_current(root, directory):
            issues.append(_issue("warning", WIKI005, expected.relative_to(root).as_posix(), "run lliki status --fix"))
        # WIKI006: wrong index filename inside folder.
        for stray in directory.glob("index.md"):
            issues.append(_issue("warning", WIKI006, stray.relative_to(root).as_posix(), f"expected {expected.name}"))
        # WIKI007: index links each child folder index.
        links = _linked_targets(read_regular_text(expected))
        prefix = directory.relative_to(wiki).as_posix()
        prefix = "" if prefix == "." else prefix + "/"
        for child in sorted(
            p for p in directory.iterdir()
            if p.is_dir()
            and ".backup" not in p.parts
            and not p.name.startswith(".")
            and not is_raw_path(wiki, p)
            and not is_examples_path(wiki, p)
        ):
            child_target = f"{prefix}{child.name}/{Path(index_name_for(child)).stem}"
            if child_target not in links and f"{child.name}/{Path(index_name_for(child)).stem}" not in links:
                issues.append(_issue("warning", WIKI007, expected.relative_to(root).as_posix(), child_target))


_PRIVATE_LISTS = {"tasks": "lliki task list", "docs": "lliki doc list", "exploratory": "lliki explore list"}


def _same_document(base: str, name: str) -> bool:
    """True when a message's path end ``base`` is the file ``name``, a backup or a temp file of it."""
    return base == name or base.startswith((f"{name}.", f".{name}."))


def _fold(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _scrub_detail(issue: Dict[str, str], name: str, private: str) -> None:
    """Replace a path in ``issue``'s detail that can name ``private`` with ``a private file``,
    also when the name is written in another case or Unicode form."""
    detail = issue.get("detail")
    if not detail or _fold(name) not in _fold(detail):
        return
    normalized = unicodedata.normalize("NFC", detail)
    issue["detail"] = re.sub(
        r"\S*" + re.escape(unicodedata.normalize("NFC", name)),
        lambda match: "a private file" if _may_name(match.group(), private) else match.group(),
        normalized,
        flags=re.IGNORECASE,
    )


def _hide_private_names(root: Path, wiki: Path, issues: List[Dict[str, str]]) -> None:
    """Report an issue of a private file without its name or text. A private note keeps its
    name in a message about itself, as in 1.4.0; its name is hidden only in a message about
    another file. A file that Git already tracks keeps its name in ``private-document-tracked``:
    the advice needs it."""
    if not issues:
        return
    hidden = {path.relative_to(root).as_posix(): f"wiki/{folder}"
              for folder in _PRIVATE_LISTS for path in (wiki / folder).rglob("*")
              if is_markdown(path) and ".backup" not in path.parts and not is_examples_path(wiki, path) and is_private_document(path)}
    notes = sorted(
        path.relative_to(root).as_posix() for path in (wiki / "notes").rglob("*")
        if is_markdown(path) and ".backup" not in path.parts and not is_examples_path(wiki, path) and is_private_document(path)
    )
    backups = display_path(root, state_dir(root) / "backups")
    for issue in issues:
        if issue["code"] == "private-document-tracked":
            continue
        parent, _, base = issue["path"].rpartition("/")
        # A backup folder does not show which folder the original is in, so there the name decides.
        in_backups = parent == backups or ".backup" in parent.split("/")
        for private, folder in hidden.items():
            home, _, name = private.rpartition("/")
            # also a backup or temporary file of the document
            if (parent == home or in_backups) and _same_document(base, name):
                issue.update(path=folder, detail="in a private file")
            else:
                _scrub_detail(issue, name, private)
        for private in notes:
            home, _, name = private.rpartition("/")
            if (parent == home or in_backups) and _same_document(base, name):
                continue  # a message about the private note itself keeps its name
            _scrub_detail(issue, name, private)


def _may_name(text: str, private: str) -> bool:
    """Whether a path in a message can mean the file ``private``: its full path, or the end of it."""
    named = re.sub(r"[\\/]+", "/", text).lstrip("\"'`([<")
    named = re.sub(r"^(?:\.{1,2}/)+", "", named)
    named, private = _fold(named), _fold(private)
    return f"/{private}".endswith(f"/{named}") or named.endswith(f"/{private}")


def _check_orphans(root: Path, wiki: Path, issues: List[Dict[str, str]]) -> None:
    """WIKI003: content documents reachable from no folder index."""
    index_texts = {}
    for directory in iter_wiki_dirs(wiki):
        target = index_path(directory, wiki)
        if target.exists():
            try:
                index_texts[target] = _linked_targets(read_regular_text(target))
            except UnicodeDecodeError:
                continue
    all_index_links: set[str] = set()
    for links in index_texts.values():
        all_index_links.update(links)
    top = index_path(wiki, wiki)
    if top.exists():
        all_index_links.update(_linked_targets(_read_safe(top)))
    private = dict.fromkeys(_PRIVATE_LISTS, 0)
    for path in _iter_wiki_markdown(wiki, skip_templates=True):  # templates are not wiki pages
        if ".backup" in path.parts or ".bak." in path.name or is_raw_path(wiki, path):
            continue
        if path.name.endswith("-index.md") or path.name == "index.md":
            continue
        if path.name in IGNORED_TASK_FILENAMES:
            continue
        if is_private_document(path):
            folder = path.relative_to(wiki).parts[0]
            if folder in private:
                private[folder] += 1
            continue  # private documents are deliberately absent from tracked indexes
        if path == wiki / "wiki-rules.md" or path.name in {"decisions.md", "lessons_learned.md"}:
            continue
        stem = path.relative_to(wiki).with_suffix("").as_posix()
        if stem in all_index_links or path.stem in all_index_links:
            continue
        # also reachable when linked from any wiki document
        issues.append(_issue("warning", WIKI003, path.relative_to(root).as_posix()))
    # Info, not a warning: older versions created these files on request and they stay protected, so
    # `--strict` must not fail for them. Counted, not named: this output is often shared.
    for folder, count in private.items():
        if count:
            issues.append(_issue("info", "private-not-a-note", f"wiki/{folder}",
                                 f"{count} private file(s), but only notes can be private; "
                                 f"`{_PRIVATE_LISTS[folder]}` marks them"))


def _check_tracked_private(root: Path, issues: List[Dict[str, str]]) -> None:
    """Private documents that Git already tracks are reported, never untracked."""
    for relative in tracked_files(root, "wiki"):
        path = root / relative
        if is_examples_path(root / "wiki", path):
            continue
        if is_markdown(relative) and is_private_document(path):
            issues.append(_issue("warning", "private-document-tracked", relative,
                                 "private document is tracked by Git; lliki will not untrack it (git rm --cached to stop sharing)"))


def _read_safe(path: Path) -> str:
    try:
        return read_regular_text(path)
    except (UnicodeDecodeError, OSError):
        return ""
