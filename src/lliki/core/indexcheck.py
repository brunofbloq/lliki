"""Read-only index validation (``lliki index --check``, LLIKI-072 / F11).

Never creates, modifies or locks a file. Reports missing or stale generated
indexes and broken knowledge links; the caller maps the result to an exit code.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, List, Optional

from . import frontmatter
from .fsutil import NotRegularFile, read_regular_bytes
from .indexing import is_private_document, refresh_indexes
from .knowledge import iter_markdown
from .links import WIKI_LINK, resolve_wiki_link, visible_text

SCHEMA_VERSION = 1

BROKEN_LINK_HINT = "Fix or remove the broken wiki link, or restore the target document."
# The form the hint texts name for a refresh: `lliki status --fix` does the same, while
# `fix_command` keeps its `lliki index [folder]` value (DEC-081).
REFRESH_HINT = "lliki status --fix"


def index_folder_command(relative_index_path: str) -> str:
    """Suggested ``lliki index <folder>`` command for a generated index path (``fix_command``)."""
    parent = Path(relative_index_path).parent.as_posix()
    if parent.startswith("wiki/"):
        return f"lliki index {parent[len('wiki/'):]}"
    return "lliki index"


def missing_index_hint(path: str) -> Dict[str, object]:
    command = index_folder_command(path)
    return {
        "code": "missing-index",
        "path": path,
        "hint": f"Run `{REFRESH_HINT}` to create the missing folder index.",
        "fix_command": command,
    }


def stale_index_hint(path: str) -> Dict[str, object]:
    command = index_folder_command(path)
    return {
        "code": "stale-index",
        "path": path,
        "hint": f"Run `{REFRESH_HINT}` to refresh the stale folder index.",
        "fix_command": command,
    }


def broken_link_hint(source: str) -> Dict[str, object]:
    return {"code": "broken-link", "path": source, "hint": BROKEN_LINK_HINT}


def build_hints(created: List[str], refreshed: List[str], broken: List[Dict[str, str]]) -> List[Dict[str, object]]:
    """Stable actionable hints for missing or stale indexes and broken links."""
    return (
        [missing_index_hint(path) for path in created]
        + [stale_index_hint(path) for path in refreshed]
        + [broken_link_hint(item["source"]) for item in broken]
    )


def _selected(wiki: Path, path: Path, folders: Optional[List[str]]) -> bool:
    if not folders:
        return True
    for name in folders:
        if name in {".", "wiki", "wiki-index"}:
            return True
        if (wiki / name) == path.parent or (wiki / name) in path.parents:
            return True
    return False


def broken_links(root: Path, folders: Optional[List[str]] = None) -> tuple:
    """``(broken, skipped)``: unresolved wiki links in non-private documents."""
    wiki = root / "wiki"
    broken: List[Dict[str, str]] = []
    skipped: List[str] = []
    for path, _scope in iter_markdown(root):
        if not _selected(wiki, path, folders):
            continue
        relative = path.relative_to(root).as_posix()
        try:
            text = read_regular_bytes(path).decode("utf-8")
        except NotRegularFile as exc:
            skipped.append(exc.shown.relative_to(root).as_posix())
            continue
        except (UnicodeDecodeError, OSError):
            if not is_private_document(path):
                skipped.append(relative)
            continue
        if frontmatter.is_private(text):
            continue  # private documents are local only; their links are not part of shared knowledge
        seen = set()
        for match in WIKI_LINK.finditer(visible_text(text)):
            target = match.group(1)
            if target in seen:
                continue
            seen.add(target)
            if not resolve_wiki_link(root, path, target):
                broken.append({"source": relative, "target": target.strip()})
    return broken, skipped


def check_indexes(root: Path, folders: Optional[Iterable[str]] = None) -> Dict[str, object]:
    """Stable result mapping (schema_version 1); ``ok`` false means exit code 1."""
    selected = list(folders) if folders else None
    result = refresh_indexes(root, selected, dry_run=True)  # dry run: renders and compares, writes nothing
    stale = result["created"] + result["refreshed"]
    broken, skipped = broken_links(root, selected)
    return {
        "schema_version": SCHEMA_VERSION,
        "ok": not stale and not result["warnings"] and not broken,
        "created": result["created"],
        "refreshed": result["refreshed"],
        "unchanged": result["unchanged"],
        "stale": stale,
        "broken_links": broken,
        "skipped": skipped,
        "warnings": result["warnings"],
        "hints": build_hints(result["created"], result["refreshed"], broken),
    }
