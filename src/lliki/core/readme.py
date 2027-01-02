"""Opt-in README pointer section.

lliki never touches a README unless asked: ``init --readme`` establishes the
managed ``lliki-readme`` section; afterwards ``readme update`` / ``readme
remove`` (and ``lliki update``) only maintain that established section. The
established README is found again by its marker, wherever it was created
(including an explicit nested ``--readme-path``), without any config file.
Everything outside the markers is preserved exactly. Ambiguity (several README
candidates, several established sections, duplicated / unbalanced / reversed
markers, symlinks, unsafe explicit paths) is refused instead of guessed; an
explicit ``readme_path`` (relative to the repository root) disambiguates.

The section (heading "Project Knowledge Base", roadmap F08) only links public
wiki entry points that exist: knowledge base (wiki index), knowledge index,
documentation, technical decisions, lessons learned and development tasks. Links
are relative to the README's own location. Scratchpad, notes and exploratory
pages are never linked.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import quote

from .backups import safe_update
from .fsutil import atomic_write, display_path, file_lock, is_link_like, read_regular_bytes, read_text_exact, safe_join
from .patching import append_block, detect_newline, locate_section, marker_pair, naming, remove_section, with_newline

SECTION_ID = "lliki-readme"
README_NAMES = {"readme.md", "readme.markdown"}
README_SUFFIXES = {".md", ".markdown"}
# (label, root-relative path): public entry points only, linked when they exist.
PUBLIC_ENTRY_POINTS = (
    ("Knowledge base", "wiki/wiki-index.md"),
    ("Knowledge index", "wiki/knowledge/knowledge-index.md"),  # F11 folder; linked only once it exists
    ("Documentation", "wiki/docs/docs-index.md"),
    ("Technical decisions", "wiki/decisions.md"),
    ("Lessons learned", "wiki/lessons_learned.md"),
    ("Development tasks", "wiki/tasks/tasks-index.md"),
)
SECTION_HEADING = "## Project Knowledge Base"
# Established-section discovery bounds (no config file: the marker is the record).
SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__", ".tox", ".mypy_cache", ".backup"}
DISCOVERY_MAX_DEPTH = 4
DISCOVERY_MAX_FILES = 5000
DISCOVERY_MAX_BYTES = 1024 * 1024


def _links(root: Path, readme_dir: Path) -> List[str]:
    lines: List[str] = []
    for label, relative in PUBLIC_ENTRY_POINTS:
        target = root / relative
        if target.is_file() and not is_link_like(target):
            href = quote(Path(os.path.relpath(target, readme_dir)).as_posix(), safe="/")
            lines.append(f"- [{label}]({href})")
    return lines


def _section(links: List[str]) -> str:
    """The managed block with LF newlines (callers normalise to the file's)."""
    start, end = marker_pair(SECTION_ID)
    lines = [start, SECTION_HEADING, "", "Working knowledge for this repository lives in a local wiki."]
    if links:
        lines += [""] + links
    lines.append(end)
    return "\n".join(lines)


def find_readme(root: Path, readme_path: Optional[str] = None) -> Optional[Path]:
    """The README to create/manage; None when absent.

    ``readme_path`` is an explicit, root-relative Markdown path (no absolute
    path, no ``..``, no symlinked component). Without it, exactly one
    ``README.md`` / ``README.markdown`` in ``root`` is used and several
    candidates are refused."""
    if readme_path:
        path = safe_join(root, readme_path, label="README path")
        if path.suffix.lower() not in README_SUFFIXES:
            raise ValueError(f"README path must be a Markdown file (.md/.markdown): {readme_path}")
        if path.exists() and (path.is_dir() or is_link_like(path)):
            raise ValueError(f"README path is not a regular file: {readme_path}")
        return path if path.exists() else None
    if not root.is_dir():
        return None
    candidates = sorted(p for p in root.iterdir() if p.name.lower() in README_NAMES and not p.is_dir())
    if len(candidates) > 1:
        names = ", ".join(p.name for p in candidates)
        raise ValueError(
            f"Ambiguous README candidates ({names}); refusing to choose one (pass --readme-path/--path to select)"
        )
    if candidates and is_link_like(candidates[0]):
        raise ValueError(f"Refusing to modify symlinked README: {candidates[0].name}")
    return candidates[0] if candidates else None


def discover_established(root: Path) -> List[Path]:
    """Markdown files that carry a lliki README section (valid or malformed),
    found by scanning the repository for the marker. Fenced/quoted examples do
    not count. Symlinks, VCS/dependency directories and oversized files are
    skipped; the scan is depth- and count-bounded."""
    found: List[Path] = []
    if not root.is_dir():
        return found
    needle = f"id={SECTION_ID} -->".encode("utf-8")
    seen = 0
    base_depth = len(root.parts)
    for current, dirs, files in os.walk(str(root)):
        here = Path(current)
        dirs[:] = sorted(
            d for d in dirs
            if d not in SKIP_DIRS and not is_link_like(here / d) and len(here.parts) - base_depth < DISCOVERY_MAX_DEPTH
        )
        for name in sorted(files):
            path = here / name
            if path.suffix.lower() not in README_SUFFIXES or is_link_like(path):
                continue
            seen += 1
            if seen > DISCOVERY_MAX_FILES:
                return found
            try:
                if path.stat().st_size > DISCOVERY_MAX_BYTES:
                    continue
                data = read_regular_bytes(path)
            except OSError:
                continue
            if needle not in data:
                continue
            text = data.decode("utf-8", errors="replace")
            try:
                if locate_section(text, SECTION_ID) is None:
                    continue  # only quoted / fenced mentions
            except ValueError:
                pass  # malformed markers: still the established README, refuse later
            found.append(path)
    return found


def _select(root: Path, readme_path: Optional[str], creates: bool) -> Optional[Path]:
    if readme_path:
        return find_readme(root, readme_path)
    established = discover_established(root)
    if len(established) > 1:
        names = ", ".join(display_path(root, p) for p in established)
        raise ValueError(
            f"Several README files carry a lliki section ({names}); refusing to choose "
            "(pass --readme-path/--path to select one)"
        )
    if established:
        if is_link_like(established[0]):
            raise ValueError(f"Refusing to modify symlinked README: {display_path(root, established[0])}")
        return established[0]
    return find_readme(root) if creates else None


def _with_section(existing: str, create: bool, links: List[str]) -> Tuple[str, str]:
    span = locate_section(existing, SECTION_ID)
    block = _section(links)
    if span is None:
        if not create:
            return existing, "not-established"
        return append_block(existing, block), "appended"  # pre-existing text untouched
    new = existing[: span[0]] + with_newline(block, detect_newline(existing)) + existing[span[1]:]
    return new, ("updated" if new != existing else "unchanged")


def _without_section(existing: str) -> Tuple[str, str]:
    new, removed = remove_section(existing, SECTION_ID)
    return new, ("removed" if removed else "absent")


def _any_readme(root: Path) -> bool:
    try:
        return find_readme(root) is not None
    except ValueError:
        return True


def _run(
    root: Path,
    readme_path: Optional[str],
    transform: Callable[[str, List[str]], Tuple[str, str]],
    operation: str,
    dry_run: bool,
    creates: bool,
    missing_action: Callable[[], str],
) -> Dict[str, object]:
    path = _select(root, readme_path, creates)
    if path is None:
        rel = readme_path or "README.md"
        if not creates:
            return {"path": rel, "action": missing_action(), "dry_run": dry_run, "backup": None}
        if not dry_run:
            target = safe_join(root, rel, label="README path")
            target.parent.mkdir(parents=True, exist_ok=True)
            links = _links(root, target.parent)
            try:
                atomic_write(target, f"# {root.name}\n\n{_section(links)}\n", exclusive=True)
            except FileExistsError:
                raise ValueError(f"{rel} appeared concurrently; rerun to update it safely")
        return {"path": rel, "action": "created", "dry_run": dry_run, "backup": None}

    rel = display_path(root, path)
    links = _links(root, path.parent)
    if dry_run:
        with naming(rel):
            _, action = transform(read_text_exact(path), links)
        return {"path": rel, "action": action, "dry_run": True, "backup": None}
    with file_lock(path), naming(rel):
        existing = read_text_exact(path)
        new, action = transform(existing, links)
        backup = None
        if new != existing:
            made = safe_update(root, path, new, operation=operation)
            backup = display_path(root, made) if made is not None else None
    return {"path": rel, "action": action, "dry_run": False, "backup": backup}


def update_readme(
    root: Path, *, dry_run: bool = False, create: bool = False, readme_path: Optional[str] = None
) -> Dict[str, object]:
    """Refresh the managed section of the established README (found by its
    marker, anywhere in the repository). ``create=True`` (``init --readme``)
    also creates the README / appends the section when none is established;
    otherwise nothing is written and the action is ``not-established`` (a README
    exists) or ``absent``.
    action: created | appended | updated | unchanged | not-established | absent."""
    return _run(
        root,
        readme_path,
        lambda text, links: _with_section(text, create, links),
        "readme-update",
        dry_run,
        create,
        lambda: "not-established" if _any_readme(root) else "absent",
    )


def remove_readme_section(
    root: Path, *, dry_run: bool = False, readme_path: Optional[str] = None
) -> Dict[str, object]:
    """Remove only the managed section of the established README.
    action: removed | absent."""
    return _run(
        root, readme_path, lambda text, links: _without_section(text), "readme-remove", dry_run, False, lambda: "absent"
    )
