"""Local agent session import (``lliki sessions import``).

Copies an existing session file or directory, byte for byte, into
``wiki/raw/sessions/<agent>/`` (``manual/`` without an agent). Nothing is
parsed, normalized, summarized or indexed, the source is never modified, and
the copy is private by default (local Git exclude, never a tracked ignore
file). See ``wiki/docs/SESSION_IMPORT.md`` for the verified per-agent storage
locations and why ``--last`` is only available where the repository match is
verified.
"""
from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .fsutil import PathSafetyError, check_no_symlink_components, copy_file_exclusive, is_link_like
from .gitinfo import exclude_locally, git_info, tracked_files

AGENTS = ("claude", "codex", "opencode", "pi", "hermes")
MANUAL = "manual"
SESSIONS_RELATIVE = "wiki/raw/sessions"
CHUNK = 1024 * 1024

# Agents whose ``--last`` is refused, with the verified reason (SESSION_IMPORT.md).
LAST_UNSUPPORTED = {
    "codex": (
        "Codex stores sessions under ~/.codex/sessions/<year>/<month>/<day>/ without a "
        "repository marker in the path, so the current repository cannot be matched reliably"
    ),
    "opencode": "OpenCode keeps sessions in a shared SQLite database (opencode.db); individual copy is unsupported",
    "pi": "the Pi repository match (folder name derived from the working directory) is not verified yet",
    "hermes": "Hermes keeps sessions in a shared SQLite database (state.db); individual copy is unsupported",
}

_SQLITE_MAGIC = b"SQLite format 3\x00"
_DB_SUFFIXES = (".db", ".sqlite", ".sqlite3", ".db3", "-wal", "-shm", "-journal")
_CLAUDE_SESSION = re.compile(r"^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}\.jsonl$")
_CLAUDE_MAX_ENCODED = 200  # longer folder names are hashed/truncated by Claude Code: no reliable match


class SessionError(ValueError):
    """A session import request cannot be honoured (message is user-facing)."""


@dataclass
class Entry:
    source: Path
    relative: str  # posix path below the destination folder


@dataclass
class FileOutcome:
    path: str  # destination, relative to the root, posix
    source: str
    status: str  # copied | identical | conflict | would-copy
    detail: str = ""


@dataclass
class ImportReport:
    agent: str
    destination: str
    dry_run: bool
    files: List[FileOutcome] = field(default_factory=list)
    skipped: List[Dict[str, str]] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    exclude: str = "unavailable"  # enabled | would-enable | unavailable

    def count(self, status: str) -> int:
        return sum(1 for item in self.files if item.status == status)

    @property
    def conflicts(self) -> int:
        return self.count("conflict")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent": self.agent,
            "destination": self.destination,
            "dry_run": self.dry_run,
            "exclude": self.exclude,
            "summary": {s: self.count(s) for s in ("copied", "would-copy", "identical", "conflict")},
            "files": [vars(item) for item in self.files],
            "skipped": self.skipped,
            "warnings": self.warnings,
        }


# ------------------------------------------------------------------ locations

def claude_projects_dir(override: Optional[str] = None, environ: Optional[Mapping[str, str]] = None) -> Path:
    if override:
        return Path(override).expanduser()
    env = os.environ if environ is None else environ
    base = env.get("CLAUDE_CONFIG_DIR")
    return (Path(base).expanduser() if base else Path.home() / ".claude") / "projects"


def encode_claude_project(path: str) -> Optional[str]:
    """Claude Code's project folder name: every character outside ``[A-Za-z0-9]``
    becomes ``-`` (verified by structure inspection; see SESSION_IMPORT.md).
    ``None`` when the name would exceed the length Claude Code hashes."""
    encoded = re.sub(r"[^A-Za-z0-9]", "-", path)
    return None if len(encoded) > _CLAUDE_MAX_ENCODED else encoded


def _same_name(a: str, b: str) -> bool:
    return a.casefold() == b.casefold() if os.name == "nt" else a == b


def _claude_project_folders(projects: Path, root: Path) -> List[Path]:
    wanted = {name for name in (encode_claude_project(str(root)), encode_claude_project(str(root.resolve()))) if name}
    if not wanted or not projects.is_dir():
        return []
    found = []
    for child in sorted(projects.iterdir()):
        if child.is_dir() and not is_link_like(child) and any(_same_name(child.name, name) for name in wanted):
            found.append(child)
    return found


def _is_database(path: Path) -> bool:
    if path.name.lower().endswith(_DB_SUFFIXES):
        return True
    try:
        with open(path, "rb") as handle:
            return handle.read(len(_SQLITE_MAGIC)) == _SQLITE_MAGIC
    except OSError:
        return False


def _walk_files(top: Path) -> Tuple[List[Entry], List[Dict[str, str]]]:
    """Regular files below ``top`` (never through symlinks/junctions), with the
    entries that were skipped and why. ``Entry.relative`` is relative to ``top``."""
    entries: List[Entry] = []
    skipped: List[Dict[str, str]] = []
    for current, dirs, files in os.walk(str(top), followlinks=False):
        current_path = Path(current)
        for name in list(dirs):
            if is_link_like(current_path / name):
                dirs.remove(name)
                skipped.append({"path": (current_path / name).relative_to(top).as_posix(), "reason": "symlink or junction directory"})
        dirs.sort()
        for name in sorted(files):
            path = current_path / name
            relative = path.relative_to(top).as_posix()
            if is_link_like(path):
                skipped.append({"path": relative, "reason": "symlink"})
            elif not path.is_file():
                skipped.append({"path": relative, "reason": "not a regular file"})
            elif _is_database(path):
                skipped.append({"path": relative, "reason": "shared database: individual copy unsupported"})
            else:
                entries.append(Entry(path, relative))
    return entries, skipped


def _newest(paths: List[Path]) -> Optional[Path]:
    best: Optional[Tuple[float, str, Path]] = None
    for path in paths:
        try:
            key = (path.stat().st_mtime, path.name, path)
        except OSError:
            continue
        if best is None or key[:2] > best[:2]:
            best = key
    return best[2] if best else None


def resolve_last(
    agent: str,
    root: Path,
    overrides: Mapping[str, str],
    environ: Optional[Mapping[str, str]] = None,
) -> Tuple[List[Entry], List[Dict[str, str]], str]:
    """Entries of the most recent session for ``root`` plus a description.

    Refuses (``SessionError``) when the agent has no verified repository match
    and no configured override: the caller must then pass ``--source``."""
    override = overrides.get(agent)
    if agent == "claude":
        projects = claude_projects_dir(override, environ)
        folders = _claude_project_folders(projects, root)
        if not folders:
            raise SessionError(
                f"No Claude Code project folder for {root} under {projects} "
                f"(expected {encode_claude_project(str(root)) or 'a name no longer than 200 characters'}). "
                "Use --source <session.jsonl>."
            )
        candidates = [
            item
            for folder in folders
            for item in folder.iterdir()
            if _CLAUDE_SESSION.match(item.name) and item.is_file() and not is_link_like(item)
        ]
        newest = _newest(candidates)
        if newest is None:
            raise SessionError(f"No Claude Code session found in {folders[0]}. Use --source <session.jsonl>.")
        entries = [Entry(newest, newest.name)]
        skipped: List[Dict[str, str]] = []
        sibling = newest.with_suffix("")
        if sibling.is_dir() and not is_link_like(sibling):
            extra, skipped = _walk_files(sibling)
            entries.extend(Entry(item.source, f"{sibling.name}/{item.relative}") for item in extra)
        return entries, skipped, f"Claude Code session {newest.stem} ({newest})"
    if agent not in AGENTS:
        raise SessionError(f"Unknown agent {agent!r}; use one of: {', '.join(AGENTS)}")
    if not override:
        raise SessionError(
            f"--last is not available for {agent}: {LAST_UNSUPPORTED[agent]}. "
            f"{agent} is source-only (only Claude Code supports --last). "
            f"Use --source <path>, or set sessions.source_overrides.{agent} in the lliki config to a "
            "directory that holds sessions of this repository."
        )
    base = Path(override).expanduser()
    if not base.is_dir() or is_link_like(base):
        raise SessionError(f"Configured source override for {agent} is not a directory: {base}")
    files, skipped = _walk_files(base)
    newest = _newest([item.source for item in files])
    if newest is None:
        raise SessionError(f"No session files found in the configured source override for {agent}: {base}")
    return [Entry(newest, newest.name)], skipped, f"newest file in configured override {base}"


def resolve_source(source: str) -> Tuple[List[Entry], List[Dict[str, str]], str]:
    """Entries for an explicit ``--source`` file or directory."""
    path = Path(source).expanduser()
    if not os.path.lexists(path):
        raise SessionError(f"Source does not exist: {path}")
    if is_link_like(path):
        raise SessionError(f"Refusing to import through a symlink: {path}")
    path = path.resolve()
    if path.is_file():
        if _is_database(path):
            raise SessionError(
                f"{path.name} is a shared session database; individual copy is unsupported. "
                "Export the session to a file and import that."
            )
        return [Entry(path, path.name)], [], f"file {path}"
    if path.is_dir():
        if not path.name:
            raise SessionError(f"Refusing to import a filesystem root: {path}")
        entries, skipped = _walk_files(path)
        return [Entry(item.source, f"{path.name}/{item.relative}") for item in entries], skipped, f"directory {path}"
    raise SessionError(f"Source is neither a file nor a directory: {path}")


# --------------------------------------------------------------------- engine

def _same_content(a: Path, b: Path) -> bool:
    try:
        if a.stat().st_size != b.stat().st_size:
            return False
        with open(a, "rb") as left, open(b, "rb") as right:
            while True:
                chunk = left.read(CHUNK)
                if chunk != right.read(len(chunk)):
                    return False
                if not chunk:
                    return True
    except OSError:
        return False


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def import_sessions(
    root: Path,
    agent: Optional[str],
    entries: List[Entry],
    skipped: List[Dict[str, str]],
    *,
    dry_run: bool = False,
) -> ImportReport:
    """Copy ``entries`` below ``wiki/raw/sessions/<agent or manual>``."""
    if not (root / "wiki").is_dir():
        raise SessionError(f"No wiki/ folder under {root}; run 'lliki init' first (or pass --root).")
    folder = agent or MANUAL
    base_relative = f"{SESSIONS_RELATIVE}/{folder}"
    base = root / base_relative
    sessions_dir = root / SESSIONS_RELATIVE
    report = ImportReport(folder, base_relative + "/", dry_run, skipped=list(skipped))
    if not entries:
        raise SessionError("Nothing to import: the source contains no regular files.")

    resolved_sessions = sessions_dir.resolve()
    for entry in entries:
        try:
            entry.source.resolve().relative_to(resolved_sessions)
        except ValueError:
            continue
        raise SessionError(f"Source is already inside {SESSIONS_RELATIVE}: {entry.source}")

    plan: List[Tuple[Entry, Path]] = []
    for entry in entries:
        destination = base.joinpath(*entry.relative.split("/"))
        try:
            check_no_symlink_components(root, destination)
        except PathSafetyError as exc:
            raise SessionError(str(exc)) from exc
        plan.append((entry, destination))

    tracked = set(tracked_files(root, SESSIONS_RELATIVE))
    classified: List[Tuple[Entry, Path, str, str]] = []
    for entry, destination in plan:
        relative = destination.relative_to(root).as_posix()
        if relative in tracked:
            report.warnings.append(f"{relative} is tracked by Git; it is not untracked automatically (git rm --cached to stop sharing)")
        if not os.path.lexists(destination):
            classified.append((entry, destination, "would-copy" if dry_run else "copied", ""))
        elif destination.is_symlink() or not destination.is_file():
            classified.append((entry, destination, "conflict", "destination exists and is not a regular file"))
        elif _same_content(entry.source, destination):
            classified.append((entry, destination, "identical", ""))
        else:
            classified.append((entry, destination, "conflict", "destination differs from the source; not overwritten"))

    needs_write = any(status == "copied" for _, _, status, _ in classified)
    if dry_run:
        report.exclude = "would-enable" if git_info(root) is not None else "unavailable"
    elif needs_write or sessions_dir.exists():
        pattern = exclude_locally(root, sessions_dir)  # before any file is written
        report.exclude = "enabled" if pattern else "unavailable"
        if not pattern:
            report.warnings.append(
                "Not inside a Git repository: no ignore entry was written; keep wiki/raw/sessions out of version control yourself."
            )

    for entry, destination, status, detail in classified:
        relative = destination.relative_to(root).as_posix()
        if status == "copied":
            digest = copy_file_exclusive(entry.source, destination)
            if _sha256(destination) != digest:
                os.unlink(destination)
                raise SessionError(f"Copy verification failed for {relative}; the partial copy was removed.")
        report.files.append(FileOutcome(relative, str(entry.source), status, detail))
    if report.count("copied"):
        report.warnings.append("Session files can contain secrets (tool output, pasted text, tokens): review before sharing or committing.")
    return report
