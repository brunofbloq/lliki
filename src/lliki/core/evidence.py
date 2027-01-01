"""Task evidence references (LLIKI-073 / F15).

A task can reference existing repository files (logs, reports, session
copies, photos, anything) as *evidence*. Only the reference is managed here:

* the file itself is never created, modified, parsed, evaluated or deleted
  (``remove`` drops the reference only);
* a reference is a portable repository-relative path (``/`` separators);
* **shared** references live in a managed ``Evidence`` section of the task file
  as ordinary Markdown links relative to the task document, so they are
  tracked, reviewable and clickable;
* **private** references (the default, DEC-032) live only in local metadata
  keyed by task id (``localstate``, DEC-031), never in a tracked file, and are
  left out of default context exports;
* availability of a file says nothing about validation: a task with evidence
  is not thereby validated, and a missing file is reported, not repaired.
"""
from __future__ import annotations

import os
import posixpath
import re
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, unquote

from . import localstate
from .backups import safe_update
from .fsutil import PathSafetyError, check_no_symlink_components, file_lock, is_markdown, read_regular_bytes, read_text_exact, safe_join
from .gitinfo import git_info, tracked_files
from .indexing import is_private_document
from .patching import TASK_EVIDENCE, append_block, locate_section, naming, read_section, remove_section, replace_section
from .tasks import TaskRecord

SCHEMA_VERSION = 1
SECTION_ID = TASK_EVIDENCE
TYPES = ("validation", "implementation", "research", "session", "investigation", "general")
DEFAULT_TYPE = "general"
MAX_DESCRIPTION = 300
AVAILABILITY_NOTE = "Availability of a file does not mean validation succeeded; contents are not evaluated."

_LINE = re.compile(
    r"^- \[(?P<label>(?:\\.|[^\]\\])*)\]\((?P<target>[^)]*)\)(?: — (?P<type>[a-z]+)(?:: (?P<desc>.*))?)?\s*$"
)


class EvidenceError(ValueError):
    """Invalid request (missing file, outside the repository, bad type); exit code 2."""


class Refused(Exception):
    """A valid request the rules do not allow (duplicate in the other visibility, not linked)."""

    def __init__(self, message: str, result: Dict[str, Any]):
        super().__init__(message)
        self.result = result


# ------------------------------------------------------------------- paths

def normalize(root: Path, value: str, *, must_exist: bool) -> str:
    """Repository-relative posix path for ``value`` (``/`` or ``\\``, absolute
    inside the repository, ``./`` prefix). Rejects anything outside the
    repository, symlink traversal and Git internals."""
    raw = (value or "").strip().strip('"').strip("'")
    if not raw or "\x00" in raw:
        raise EvidenceError("Give the path of an existing repository file, e.g. wiki/raw/tests/results.log")
    candidate = Path(raw.replace("\\", "/")) if os.name != "nt" else Path(raw)
    if candidate.is_absolute():
        try:
            relative = candidate.resolve().relative_to(root.resolve()).as_posix()
        except (ValueError, OSError):
            raise EvidenceError(f"{value}: not inside the repository {root}") from None
    else:
        relative = posixpath.normpath(raw.replace("\\", "/"))
    if relative in {".", ""} or relative.startswith("../") or relative == ".." or relative.startswith("/"):
        raise EvidenceError(f"{value}: must be a path inside the repository")
    parts = PurePosixPath(relative).parts
    if parts[0].lower() in {".git", ".lliki-state"}:
        raise EvidenceError(f"{relative}: repository internals cannot be evidence")
    try:
        target = safe_join(root, relative, label="evidence path")
    except PathSafetyError as exc:
        raise EvidenceError(str(exc)) from None
    if must_exist and not os.path.lexists(target):
        raise EvidenceError(f"No such file: {relative} (evidence must be an existing repository file)")
    if must_exist and target.is_symlink():
        raise EvidenceError(f"{relative}: symbolic links cannot be evidence")
    return relative


def _same(a: str, b: str) -> bool:
    return os.path.normcase(a) == os.path.normcase(b)


def _available(root: Path, relative: str) -> Tuple[bool, bool]:
    """``(available, is_directory)`` without following symlinks out of the repository."""
    target = root.joinpath(*PurePosixPath(relative).parts)
    try:
        check_no_symlink_components(root, target)
    except (PathSafetyError, ValueError):
        return False, False
    return target.exists(), target.is_dir()


def read_text_for_context(root: Path, relative: str, limit: int) -> Optional[str]:
    """UTF-8 text of an available evidence file for ``--evidence-content``;
    ``None`` when it is missing, binary, undecodable or larger than ``limit``."""
    target = root.joinpath(*PurePosixPath(relative).parts)
    try:
        check_no_symlink_components(root, target)
        if not target.is_file() or target.stat().st_size > limit:
            return None
        data = read_regular_bytes(target)
        if b"\x00" in data:
            return None
        return data.decode("utf-8").lstrip("\ufeff").replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError, PathSafetyError, ValueError):
        return None


# ------------------------------------------------------------- shared store

def _task_rel_dir(root: Path, record: TaskRecord) -> str:
    return record.path.parent.relative_to(root).as_posix()


def _parse_shared(root: Path, record: TaskRecord, text: str) -> List[Dict[str, str]]:
    section = read_section(text, SECTION_ID)
    if not section:
        return []
    base = _task_rel_dir(root, record)
    refs: List[Dict[str, str]] = []
    for line in section.splitlines():
        match = _LINE.match(line.rstrip("\r"))
        if not match:
            continue
        target = unquote(match.group("target"))
        path = posixpath.normpath(posixpath.join(base, target))
        if path.startswith("../") or path.startswith("/") or path == "..":
            continue
        refs.append({
            "path": path,
            "type": match.group("type") or DEFAULT_TYPE,
            "description": match.group("desc") or "",
            "visibility": "shared",
        })
    return refs


def _render_section(root: Path, record: TaskRecord, refs: List[Dict[str, str]], level: int) -> str:
    base = _task_rel_dir(root, record)
    start, end = (f"<!-- lliki:managed:start id={SECTION_ID} -->", f"<!-- lliki:managed:end id={SECTION_ID} -->")
    lines = [start, "#" * level + " Evidence", ""]
    for ref in refs:
        target = quote(posixpath.relpath(ref["path"], base), safe="/")
        label = ref["path"].replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
        suffix = f" — {ref['type']}" + (f": {ref['description']}" if ref["description"] else "")
        lines.append(f"- [{label}]({target}){suffix}")
    lines.append(end)
    return "\n".join(lines)


def _write_shared(root: Path, record: TaskRecord, text: str, refs: List[Dict[str, str]]) -> str:
    if not refs:
        updated, _ = remove_section(text, SECTION_ID)
        return updated
    from .completion import section_level

    block = _render_section(root, record, refs, section_level(text))
    if locate_section(text, SECTION_ID) is None:
        return append_block(text, block)
    updated, _ = replace_section(text, block, SECTION_ID)
    return updated


# ------------------------------------------------------------ private store

def _private_refs(root: Path, record: TaskRecord) -> List[Dict[str, str]]:
    data = localstate.read(root, localstate.EVIDENCE, localstate.task_key(record.task_id))
    if not data or data.get("task_id") != record.task_id:
        return []
    refs = []
    stored = data.get("references", [])
    if not isinstance(stored, list):
        raise ValueError("Local state file has an unknown format: "
                         f"{localstate.shown(root, localstate.EVIDENCE, localstate.task_key(record.task_id))}")
    for item in stored:
        if isinstance(item, dict) and isinstance(item.get("path"), str):
            refs.append({
                "path": item["path"],
                "type": item.get("type") if item.get("type") in TYPES else DEFAULT_TYPE,
                "description": str(item.get("description") or ""),
                "visibility": "private",
            })
    return refs


def _write_private(root: Path, record: TaskRecord, refs: List[Dict[str, str]], *, locked: bool = False) -> None:
    key = localstate.task_key(record.task_id)
    if not refs:
        localstate.delete(root, localstate.EVIDENCE, key, locked=locked)
        return
    localstate.write(root, localstate.EVIDENCE, key, {
        "task_id": record.task_id,
        "references": [{"path": r["path"], "type": r["type"], "description": r["description"]} for r in refs],
    }, locked=locked)


# -------------------------------------------------------------------- queries

def _decorate(root: Path, ref: Dict[str, str]) -> Dict[str, Any]:
    available, is_dir = _available(root, ref["path"])
    return {
        "path": ref["path"],
        "type": ref["type"],
        "description": ref["description"],
        "visibility": ref["visibility"],
        "available": available,
        "is_directory": is_dir,
    }


def list_evidence(root: Path, record: TaskRecord, *, include_private: bool = True) -> Dict[str, Any]:
    """References of ``record`` in a stable order (path, then visibility).

    With ``include_private=False`` private references are only counted
    (``private_omitted``), never named.
    """
    text = read_text_exact(record.path)
    refs = _parse_shared(root, record, text)
    warnings: List[str] = []
    try:
        private = _private_refs(root, record)
    except ValueError as exc:
        private = []
        warnings.append(str(exc))
    omitted = 0
    if include_private:
        refs += private
    else:
        omitted = len(private)
    decorated = sorted((_decorate(root, ref) for ref in refs), key=lambda r: (r["path"], r["visibility"]))
    return {"references": decorated, "private_omitted": omitted, "warnings": warnings}


def summary(root: Path, record: TaskRecord) -> Dict[str, int]:
    data = list_evidence(root, record, include_private=True)["references"]
    return {
        "shared": sum(1 for r in data if r["visibility"] == "shared"),
        "private": sum(1 for r in data if r["visibility"] == "private"),
        "missing": sum(1 for r in data if not r["available"]),
    }


def shared_missing(root: Path, record: TaskRecord) -> List[str]:
    """Paths of shared references that no longer exist (doctor)."""
    try:
        refs = _parse_shared(root, record, read_text_exact(record.path))
    except (OSError, ValueError):
        return []
    return [r["path"] for r in refs if not _available(root, r["path"])[0]]


# ------------------------------------------------------------------ mutations

def _clean_description(value: Optional[str]) -> str:
    text = " ".join((value or "").split())
    if len(text) > MAX_DESCRIPTION:
        raise EvidenceError(f"--description is longer than {MAX_DESCRIPTION} characters")
    return text


def _base_result(record: TaskRecord, rel: str, command: str, **extra: Any) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "ok": True,
        "command": f"evidence {command}",
        "task": {"id": record.task_id, "path": rel},
        "changed": False,
        "dry_run": False,
        "warnings": [],
        "file_modified": False,
        "note": AVAILABILITY_NOTE,
    }
    data.update(extra)
    return data


def add(
    root: Path,
    record: TaskRecord,
    path: str,
    *,
    evidence_type: Optional[str] = None,
    description: Optional[str] = None,
    shared: bool = False,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Link an existing repository file to ``record``; idempotent per path."""
    kind = (evidence_type or DEFAULT_TYPE).strip().lower()
    if kind not in TYPES:
        raise EvidenceError(f"Unknown evidence type {evidence_type!r}; choose from: {', '.join(TYPES)}")
    text_description = _clean_description(description)
    relative = normalize(root, path, must_exist=True)
    rel = record.path.relative_to(root).as_posix()
    visibility = "shared" if shared else "private"
    if shared and record.private:
        raise EvidenceError(f"{record.task_id} is a private task: its evidence references stay private")
    if shared and relative.startswith("wiki/") and is_markdown(relative) and is_private_document(root / relative):
        raise EvidenceError("That document is private, so a shared reference would publish its name; "
                            "leave out --shared to keep the reference private")
    ref = {"path": relative, "type": kind, "description": text_description, "visibility": visibility}
    result = _base_result(record, rel, "add", reference=ref, dry_run=dry_run)

    with file_lock(record.path), naming(record.path.relative_to(root).as_posix()):
        text = read_text_exact(record.path)
        shared_refs = _parse_shared(root, record, text)
        with localstate.lock_for(root, localstate.EVIDENCE, localstate.task_key(record.task_id)):
            private_refs = _private_refs(root, record)
            existing = next((r for r in shared_refs + private_refs if _same(r["path"], relative)), None)
            if existing is not None:
                if existing["visibility"] != visibility:
                    raise Refused(
                        f"{relative} is already linked to {record.task_id} as {existing['visibility']} evidence; "
                        f"remove it first to change its visibility",
                        _base_result(record, rel, "add", ok=False, error="already-linked-other-visibility",
                                     reference=existing),
                    )
                result["reference"] = {**ref, "type": existing["type"], "description": existing["description"]}
                result["duplicate"] = True
                if (kind, text_description) != (existing["type"], existing["description"]) and (
                        evidence_type is not None or description is not None):
                    result["warnings"].append("already linked; the existing type and description were kept "
                                              "(remove and add again to change them)")
            else:
                result["duplicate"] = False
                if shared:
                    info = git_info(root)
                    if info is not None and not tracked_files(root, relative):
                        result["warnings"].append(
                            f"{relative} is not tracked by Git: collaborators will see the reference "
                            "but may not have the file")
                if not dry_run:
                    if shared:
                        safe_update(root, record.path, _write_shared(root, record, text, shared_refs + [ref]),
                                    operation="task-evidence")
                    else:
                        _write_private(root, record, private_refs + [ref], locked=True)
                result["changed"] = True
    result["reference"]["available"], result["reference"]["is_directory"] = _available(root, relative)
    return result


def remove(root: Path, record: TaskRecord, path: str, *, dry_run: bool = False) -> Dict[str, Any]:
    """Drop the reference to ``path``; the referenced file is never touched.
    The file need not exist any more, so a missing reference can be cleaned up."""
    relative = normalize(root, path, must_exist=False)
    rel = record.path.relative_to(root).as_posix()
    result = _base_result(record, rel, "remove", dry_run=dry_run, removed=False, visibility=None,
                          reference={"path": relative})
    with file_lock(record.path), naming(record.path.relative_to(root).as_posix()):
        text = read_text_exact(record.path)
        shared_refs = _parse_shared(root, record, text)
        with localstate.lock_for(root, localstate.EVIDENCE, localstate.task_key(record.task_id)):
            private_refs = _private_refs(root, record)
            in_shared = [r for r in shared_refs if _same(r["path"], relative)]
            in_private = [r for r in private_refs if _same(r["path"], relative)]
            if not in_shared and not in_private:
                raise Refused(f"{relative} is not linked to {record.task_id}",
                              _base_result(record, rel, "remove", ok=False, error="not-linked",
                                           reference={"path": relative}))
            result["removed"], result["changed"] = True, True
            result["visibility"] = "shared" if in_shared else "private"
            if not dry_run:
                if in_shared:
                    kept = [r for r in shared_refs if not _same(r["path"], relative)]
                    safe_update(root, record.path, _write_shared(root, record, text, kept), operation="task-evidence")
                if in_private:
                    _write_private(root, record, [r for r in private_refs if not _same(r["path"], relative)], locked=True)
    return result


def evidence_report(root: Path, record: TaskRecord) -> Dict[str, Any]:
    listing = list_evidence(root, record, include_private=True)
    refs = listing["references"]
    return {
        "schema_version": SCHEMA_VERSION,
        "ok": True,
        "command": "evidence list",
        "task": {"id": record.task_id, "path": record.path.relative_to(root).as_posix()},
        "references": refs,
        "counts": {
            "total": len(refs),
            "shared": sum(1 for r in refs if r["visibility"] == "shared"),
            "private": sum(1 for r in refs if r["visibility"] == "private"),
            "missing": sum(1 for r in refs if not r["available"]),
        },
        "note": AVAILABILITY_NOTE,
        "warnings": listing["warnings"],
    }


def format_reference(ref: Dict[str, Any]) -> str:
    state = "available" if ref["available"] else "MISSING"
    kind = "dir" if ref.get("is_directory") else ref["type"]
    description = f" - {ref['description']}" if ref["description"] else ""
    return f"{ref['path']}  [{ref['type']}, {ref['visibility']}, {state}]{description}" if kind == ref["type"] \
        else f"{ref['path']}  [{ref['type']}, {ref['visibility']}, directory, {state}]{description}"
