"""Deterministic folder-index generation.

Every directory under ``wiki/`` owns a named index ``<folder>-index.md``.
Refreshing only rewrites the managed generated region, so manually maintained
content outside the region survives. No LLM is involved.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Iterable, List, Optional

from .backups import safe_update
from .fences import headings, outside, unclosed
from .frontmatter import is_private, legacy_block
from .fsutil import atomic_write, file_lock, markdown_files, open_regular, read_regular_text
from .patching import check_files, extract_section, regions, replace_section
from .paths import index_name_for
from .tasks import active_task_record, load_tasks

GENERATED_ID = "folder-index"
# "Standby" is listed only when a task is suspended, so existing indexes stay unchanged.
TASK_GROUPS = ("Active", "Standby", "Blocked", "Planned", "Closed")
# Closed tasks remain discoverable by ID, without cluttering the current-work route.
TERMINAL_STATUSES = {"completed", "done", "cancelled", "canceled"}



def wiki_base(root: Path) -> Path:
    return root / "wiki"


def index_path(folder: Path, wiki: Path) -> Path:
    return folder / ("wiki-index.md" if folder == wiki else index_name_for(folder))


def is_index_file(path: Path) -> bool:
    return path.name.endswith("-index.md")


RAW_FOLDER = "raw"  # wiki/raw/ holds private imported evidence (LLIKI-071); never indexed
# Copyable documentation examples can embed a complete nested wiki under
# ``wiki/docs/examples``. They are fixtures, not knowledge of this repository:
# never indexed, linted, searched or listed as a child folder. The rule is
# bound to this exact wiki location; a nested ``notes/examples`` stays a
# normal wiki folder, like nested ``notes/templates`` and ``notes/raw``.
EXAMPLES_RELATIVE_PATH = ("docs", "examples")


def is_raw_path(wiki: Path, path: Path) -> bool:
    """True for ``wiki/raw`` and anything below it (never indexed or linted)."""
    try:
        return path.relative_to(wiki).parts[:1] == (RAW_FOLDER,)
    except ValueError:
        return False


def is_examples_path(wiki: Path, path: Path) -> bool:
    """True for ``wiki/docs/examples`` and anything below it."""
    try:
        return path.relative_to(wiki).parts[:2] == EXAMPLES_RELATIVE_PATH
    except ValueError:
        return False


def iter_wiki_dirs(wiki: Path) -> List[Path]:
    """``wiki`` followed by every folder below it that owns an index, sorted.

    The walk is pruned, so excluded trees cost a single directory listing and
    are never entered or listed: hidden folders (including ``.backup``), the
    top-level ``templates`` tree (document templates, not wiki pages), the
    top-level ``raw`` tree, the ``docs/examples`` fixture tree, and symlinked
    folders.
    """
    if not wiki.is_dir():
        return []
    sub: List[Path] = []
    for current, dirs, _files in os.walk(wiki, followlinks=False):
        here = Path(current)
        at_root = here == wiki
        # Prune before descending; os.walk(followlinks=False) also never
        # enters a symlinked folder, so it is not listed either.
        dirs[:] = sorted(
            name
            for name in dirs
            if not name.startswith(".")
            and not (at_root and name in {"templates", RAW_FOLDER})
            and not is_examples_path(wiki, here / name)
        )
        if not at_root:
            sub.append(here)
    return [wiki] + sorted(sub)


def _read_text(path: Path) -> str:
    try:
        return read_regular_text(path)
    except (UnicodeDecodeError, OSError):
        return ""


def frontmatter_value(text: str, key: str) -> Optional[str]:
    block = legacy_block(text)
    if block is None:
        return None
    for line in block.splitlines():
        name, sep, value = line.partition(":")
        if sep and name.strip() == key:
            return value.strip().strip('"').strip("'")
    return None


def _safe_label(text: Optional[str]) -> Optional[str]:
    """Keep aliases from breaking the wikilink syntax."""
    if not text:
        return None
    cleaned = re.sub(r"[\[\]|#]", " ", text).strip()
    return cleaned or None


def document_label(path: Path) -> Optional[str]:
    return _label_from_text(_read_text(path))


def _label_from_text(text: str) -> Optional[str]:
    title = frontmatter_value(text, "title")
    if title:
        return _safe_label(title)
    return _safe_label(next((heading.title for heading in headings(text) if heading.level == 1 and heading.title), None))


label_from_text = _label_from_text  # public: the label a document gets in its folder index


_PRIVACY_BYTES = 2 * 1024 * 1024  # a larger file is judged by its start, so it is never loaded whole


def is_private_document(path: Path) -> bool:
    """:func:`frontmatter.is_private` of a file, also of one that is not valid UTF-8.
    A file that exists and cannot be read counts as private."""
    try:
        with open_regular(path) as handle:
            data = handle.read(_PRIVACY_BYTES + 1)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    encoding = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
    return is_private(data.decode(encoding, errors="replace"), complete=len(data) <= _PRIVACY_BYTES)


def revision_suffix(path: Path) -> str:
    return _revision_suffix_text(_read_text(path))


def _revision_suffix_text(text: str) -> str:
    """`` - stale`` / `` - revision needed`` for documents explicitly flagged
    through ``revision_status`` front matter (LLIKI-072); empty otherwise."""
    status = (frontmatter_value(text, "revision_status") or "").strip().lower().replace("_", "-")
    return {"stale": " — stale", "revision-needed": " — revision needed"}.get(status, "")


def link_line(target: str, label: Optional[str] = None) -> str:
    if label and label != Path(target).name:
        return f"- [[{target}|{label}]]"
    return f"- [[{target}]]"


def _group_of(status: str) -> str:
    if status in {"active", "in-progress", "in_progress"}:
        return "Active"
    if status == "standby":
        return "Standby"
    if status == "blocked":
        return "Blocked"
    if status in TERMINAL_STATUSES:
        return "Closed"
    return "Planned"


def _manual_links(existing_text: str) -> set[str]:
    """Wikilink targets present outside the generated region and outside
    fenced code blocks."""
    lines = existing_text.split("\n")
    for region in regions(existing_text).spans:
        if (region.kind, region.id) == ("generated", GENERATED_ID):
            lines[region.first:region.last + 1] = [""] * (region.last + 1 - region.first)
    stripped = "\n".join(line for _, line in outside(lines))
    stripped = re.sub(r"`[^`\n]*`", "", stripped)
    return {m.group(1).split("#", 1)[0] for m in re.finditer(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]+)?\]\]", stripped)}


def render_region(root: Path, folder: Path, existing_text: str = "") -> str:
    """Child folder indexes first, then documents. The tasks folder groups task
    documents by status and lists execution state separately. Documents already
    linked manually outside the generated region are not duplicated inside it."""
    wiki = wiki_base(root)
    own = index_path(folder, wiki)
    relative = folder.relative_to(wiki).as_posix()
    prefix = "" if relative == "." else relative + "/"

    lines: List[str] = [f"<!-- lliki:generated:start id={GENERATED_ID} -->", ""]
    children = sorted(
        path
        for path in folder.iterdir()
        if path.is_dir()
        and ".backup" not in path.parts
        and not path.name.startswith(".")
        and not (folder == wiki and path.name in {"templates", RAW_FOLDER})
        and not is_examples_path(wiki, path)
    )
    for child in children:
        lines.append(link_line(f"{prefix}{child.name}/{Path(index_name_for(child)).stem}"))
    if children:
        lines.append("")

    if folder == wiki / "tasks":
        tasks = load_tasks(root)
        for group in TASK_GROUPS:
            if group == "Standby" and not any(_group_of(t.status) == group and not t.private for t in tasks):
                continue
            lines.append(f"## {group}")
            lines.append("")
            grouped = [t for t in tasks if _group_of(t.status) == group and not t.private]
            if grouped:
                for task in grouped:
                    link = (f"[[tasks/{task.path.stem}|{task.task_id}]]" if group == "Closed" else task.link)
                    suffix = f" — priority: {task.priority}" if group != "Closed" and task.priority not in {"", "normal"} else ""
                    lines.append(f"- {link}{suffix}{revision_suffix(task.path)}")
            else:
                lines.append("- None.")
            lines.append("")
        lines.append("## Current Task")
        lines.append("")
        task = active_task_record(root)
        # The index is shared, so a private task is not named here either (DEC-074).
        lines.append(f"- **Task:** {task.link}" if task and not task.private else "- None.")
        # No link to the gitignored scratchpad (DEC-038): its presence differs per
        # clone, so linking it would make the tracked index non-deterministic and
        # break links in clean clones. Routing still reads the local scratchpad.
        lines.append("")
    else:
        documents = sorted(
            path for path in markdown_files(folder) if path != own and ".bak." not in path.name
        )
        already = _manual_links(existing_text)
        has_public = False
        for path in documents:
            text = _read_text(path)
            if is_private(text) or not text and is_private_document(path):
                continue  # private documents never appear in tracked indexes
            has_public = True
            target_rel = f"{prefix}{path.stem}"
            if target_rel in already or path.stem in already:
                continue  # manually linked already; index stays references-only, no duplicates
            lines.append(link_line(target_rel, _label_from_text(text)) + _revision_suffix_text(text))
        if has_public:
            # Private documents must not shape the region at all: creating one
            # refreshes no index (it is never indexed), so the region could not
            # otherwise match a full `lliki index`. Documents linked by hand keep
            # counting, so indexes generated before this rule stay byte-identical.
            lines.append("")

    lines.append(f"<!-- lliki:generated:end id={GENERATED_ID} -->")
    return "\n".join(lines) + "\n"


def region_is_current(root: Path, folder: Path) -> bool:
    target = index_path(folder, wiki_base(root))
    if not target.exists():
        return False
    text = _read_text(target)
    try:
        region = extract_section(text, GENERATED_ID, kind="generated")
    except ValueError:
        return False  # ambiguous markers: never "current"; refreshing refuses to write
    return region is not None and region.replace("\r\n", "\n") == render_region(root, folder, text).strip()


def refresh_folder(root: Path, folder: Path, *, dry_run: bool = False) -> Optional[str]:
    """Ensure and refresh one folder index. Returns 'created'/'refreshed'/None. Damaged generated
    markers raise ValueError that names the index file which has to be repaired first (TASK-149)."""
    wiki = wiki_base(root)
    target = index_path(folder, wiki)
    try:
        return _refresh_folder(root, folder, target, dry_run=dry_run)
    except ValueError as exc:
        relative = target.relative_to(root).as_posix()
        raise ValueError(f"{relative}: {exc}") from None


def _refresh_folder(root: Path, folder: Path, target: Path, *, dry_run: bool) -> Optional[str]:
    wiki = wiki_base(root)
    region = render_region(root, folder, _read_text(target))
    if not target.exists():
        if not dry_run:
            name = "Wiki" if folder == wiki else folder.name.replace("-", " ").title()
            try:
                atomic_write(target, f"# {name} Index\n\n{region}", exclusive=True)
            except FileExistsError:
                pass  # created concurrently; the next refresh reconciles it
        return "created"
    existing = _read_text(target)
    if extract_section(existing, GENERATED_ID, kind="generated") is None:
        opened = unclosed(existing)
        if opened:  # the region would be code, and the next refresh would add one more
            raise ValueError(f"the code block opened in line {opened} is never closed; close it first")
        updated = f"{existing.rstrip()}\n\n{region}"
        changed = updated != existing
        if changed and not dry_run:
            # First-time build of the generated region: nothing was replaced,
            # so no backup is warranted.
            with file_lock(target):
                current = _read_text(target)
                if extract_section(current, GENERATED_ID, kind="generated") is None:
                    atomic_write(target, f"{current.rstrip()}\n\n{region}")
        return "refreshed" if changed else None
    updated, changed = replace_section(existing, region, GENERATED_ID, kind="generated")
    if changed:
        if not dry_run:
            backup_dir = target.parent / ".backup" if target.parent.name == "tasks" else None
            with file_lock(target):
                current = _read_text(target)
                latest, _ = replace_section(current, region, GENERATED_ID, kind="generated")
                safe_update(root, target, latest, backup_dir=backup_dir, operation="index-refresh")
        return "refreshed"
    return None

def refresh_indexes(root: Path, folders: Optional[Iterable[str]] = None, *, dry_run: bool = False) -> dict:
    """Refresh named indexes for every wiki folder, or the named folders
    (including their subfolders)."""
    wiki = wiki_base(root)
    if not wiki.is_dir():
        return {"created": [], "refreshed": [], "unchanged": [], "warnings": ["wiki directory not found"]}
    warnings: List[str] = []
    all_dirs = iter_wiki_dirs(wiki)
    if folders:
        selected: List[Path] = []
        for name in folders:
            candidate = wiki if name in {".", "wiki", "wiki-index"} else wiki / name
            if not candidate.is_dir():
                warnings.append(f"Unknown wiki folder: {name}")
                continue
            selected.extend(d for d in all_dirs if d == candidate or candidate in d.parents)
        all_dirs = sorted(set(selected))

    buckets: dict = {"created": [], "refreshed": [], "unchanged": []}
    check_files(root, [index_path(directory, wiki) for directory in all_dirs])
    for directory in all_dirs:
        action = refresh_folder(root, directory, dry_run=dry_run) or "unchanged"
        buckets[action].append(index_path(directory, wiki).relative_to(root).as_posix())
    return {**buckets, "warnings": warnings}
