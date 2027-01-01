"""``lliki append``: add text to the end of an existing wiki document.

* :func:`append_text` is the generic operation (``lliki append <target> [TEXT]``).
* :func:`resolve_document_target` is the target rule of ``lliki doc append`` (TASK-149), the
  documented form: it accepts every target of ``append`` and resolves a short name by the doc
  rule; ``append`` keeps its own rule.
* :func:`append_entry` is the backward-compatible ``lliki append decision|lesson``
  entry point; it goes through the record logic of ``core/records.py`` (automatic
  ids), see :func:`lliki.core.records.append_entry_text`.

Safety: only existing ``*.md`` files below ``wiki/`` are appended to; symlinks and
junctions, generated indexes (``*-index.md``), ``wiki/raw`` evidence, hidden and
backup files, binary or non-UTF-8 files and files that end inside a
``lliki:managed`` / ``lliki:generated`` region are refused, and nothing is ever
created. Existing content is preserved byte for byte.
"""
from __future__ import annotations

import os
from datetime import date as _date
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .. import JSON_SCHEMA_VERSION
from . import docappend, records
from .fsutil import atomic_write, file_lock, is_link_like, is_markdown, markdown_files, read_regular_bytes, safe_join, safe_relative
from .indexing import index_path, is_examples_path, is_private_document, label_from_text, refresh_folder, wiki_base
from .patching import check_files
from .taskids import is_task_id
from .tasks import TaskRecord, _is_task_candidate, load_tasks, parse_frontmatter

TARGETS = {
    "decision": records.DECISION.path,
    "lesson": records.LESSON.path,
}
RECORD_PATHS = {kind.path: kind for kind in records.KINDS.values()}
SHORT_NAME_FOLDERS = ("notes", "exploratory", "docs")  # short names also match inside these
SUBSTRING_FOLDERS = ("notes", "exploratory")  # ... and, as `notes show` does, by part of the name


class TargetError(ValueError):
    """The target does not name exactly one appendable document."""


def _today() -> _date:
    return _date.today()


# ----------------------------------------------------------------- resolution

def _is_candidate(path: Path) -> bool:
    name = path.name
    return (
        is_markdown(name)
        and not name.startswith(".")
        and not name.endswith("-index.md")
        and ".bak." not in name.lower()
        and not path.is_symlink()
        and path.is_file()
    )


def _rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _walk_markdown(wiki: Path, folder: Path) -> List[Path]:
    found: List[Path] = []
    if not folder.is_dir() or folder.is_symlink():
        return found
    for current, dirs, files in os.walk(folder):
        dirs[:] = sorted(
            d for d in dirs
            if not d.startswith(".")
            and not (Path(current) / d).is_symlink()
            and not is_examples_path(wiki, Path(current) / d)
        )
        found.extend(Path(current) / name for name in sorted(files) if _is_candidate(Path(current) / name))
    return found


def _ambiguous(root: Path, name: str, matches: List[Path]) -> TargetError:
    """The refusal of `lliki append` (unchanged output); `doc append` hides private notes."""
    return TargetError(f"Ambiguous target {name!r}; candidates: " + ", ".join(_rel(root, p) for p in matches))


def _is_private_note(root: Path, path: Path) -> bool:
    parts = path.relative_to(root).parts
    return len(parts) > 2 and parts[1] == "notes" and is_private_document(path)


def _ambiguous_document(root: Path, name: str, matches: List[Path]) -> TargetError:
    """The refusal of `lliki doc append` (DEC-081): a private note is counted, never named; its
    path is how a user writes there on purpose."""
    shown: List[str] = []
    private = 0
    for path in matches:
        if _is_private_note(root, path):
            private += 1
        else:
            shown.append(_rel(root, path))
    text = ", ".join(shown)
    if private:
        if private == 1:
            tail = "1 private note (give its path to write there)"
        else:
            tail = f"{private} private notes (give their paths to write there)"
        text = f"{text} and {tail}" if text else tail
    return TargetError(f"Ambiguous target {name!r}; candidates: {text}")


def _no_match(root: Path, name: str) -> Exception:
    if (root / name).is_file():  # e.g. README.md next to the wiki: say why it is not an option
        return TargetError(f"Refusing to append outside wiki/: {name!r}")
    return FileNotFoundError(
        f"No wiki document matches {name!r}; use a note, task or exploratory name, a task id, or a path below wiki/"
    )


def _readable_tasks(root: Path) -> Tuple[List[TaskRecord], List[Path]]:
    """Every task record that can be read, and the task files that cannot be read. The doc rule
    of TASK-149 does not stop on an unreadable task file: an unrelated one must not block a clear
    target, and an ID-like name names the file it could not check."""
    folder = root / "wiki" / "tasks"
    if not folder.is_dir() or folder.is_symlink():
        return [], []
    found: List[TaskRecord] = []
    broken: List[Path] = []
    for path in markdown_files(folder):
        if not _is_task_candidate(path) or path.is_dir() or not path.exists():
            continue
        try:
            record = parse_frontmatter(path)
        except (OSError, ValueError):  # not UTF-8, unreadable, a FIFO or a device
            broken.append(path)
            continue
        if record:
            found.append(record)
    return found, broken


def _exact_names(root: Path, wanted: str, tasks: Sequence[TaskRecord],
                 broken: Sequence[Path] = ()) -> List[Path]:
    """Every candidate whose name is exactly ``wanted``: a task id or file name, a document in
    wiki/notes, wiki/exploratory or wiki/docs and a file at the top of wiki/. A task file that
    cannot be read still counts by its file name (its id is in its front matter)."""
    wiki = root / "wiki"
    exact: List[Path] = []
    for record in tasks:  # a task id (TASK-001, LLIKI-070) or its file name
        if record.task_id.casefold() == wanted or record.path.stem.casefold() == wanted:
            exact.append(record.path)
    exact.extend(p for p in broken if p.stem.casefold() == wanted)
    for folder in SHORT_NAME_FOLDERS:
        exact.extend(p for p in _walk_markdown(wiki, wiki / folder) if p.stem.casefold() == wanted)
    exact.extend(p for p in markdown_files(wiki) if _is_candidate(p) and p.stem.casefold() == wanted)
    return sorted(set(exact))


def _partial_names(root: Path, wanted: str) -> List[Path]:
    """Candidates whose name only contains ``wanted``, in wiki/notes, wiki/exploratory and wiki/docs."""
    wiki = root / "wiki"
    return sorted({p for folder in SHORT_NAME_FOLDERS for p in _walk_markdown(wiki, wiki / folder)
                   if wanted in p.stem.casefold()})


def _doc_links(root: Path, wanted: str) -> List[Path]:
    """Symlinked Markdown names in wiki/docs that match ``wanted`` (the whole name or part of it).
    Only one whose whole name matches blocks a target; a partial one is the reason to refuse only
    when nothing else matches (`doc append` names the link, as it refused a symlinked document)."""
    docs = root / "wiki" / "docs"
    found: List[Path] = []
    if not docs.is_dir() or docs.is_symlink():
        return found
    for current, dirs, files in os.walk(docs):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not (Path(current) / d).is_symlink())
        for name in sorted(files):
            path = Path(current) / name
            if not path.is_symlink() or not is_markdown(name):
                continue
            if name.startswith(".") or name.endswith("-index.md") or ".bak." in name.lower():
                continue
            if wanted in path.stem.casefold():
                found.append(path)
    return sorted(found)


def _short_name(root: Path, name: str) -> Path:
    stem = name[:-3] if name.lower().endswith(".md") else name
    wanted = stem.casefold()
    matches = _exact_names(root, wanted, load_tasks(root))
    if not matches and wanted and not is_task_id(stem):  # unique note or exploratory substring
        wiki = root / "wiki"
        matches = sorted({p for folder in SUBSTRING_FOLDERS
                          for p in _walk_markdown(wiki, wiki / folder) if wanted in p.stem.casefold()})
    if len(matches) > 1:
        raise _ambiguous(root, name, matches)
    if not matches:
        raise _no_match(root, name)
    return matches[0]


def resolve_document_target(root: Path, target: str) -> Path:
    """The target of ``lliki doc append``: a path resolved like `append`, or a short name resolved
    by the doc rule (TASK-149). An exact name in ``wiki/docs`` wins over matches elsewhere that
    are only part of a name; two exact matches are refused with the candidates, and so is an
    exact match elsewhere when ``wiki/docs`` has only a partial match; without an exact match one
    partial match resolves and several are refused with the candidates. An ID-like name only
    matches inside ``wiki/docs`` by part of a name. The words `decision` and `lesson` (and their
    aliases) count as exact names of the record logs, and any document whose name matches such a
    word is refused with the log. A symlinked document in ``wiki/docs`` is refused and named; a
    task file that cannot be read blocks only an ID-like name, which then names it."""
    ref = (target or "").strip()
    if not ref or "\x00" in ref or "/" in ref or "\\" in ref:
        return resolve_target(root, ref)  # the path rule and its refusals
    stem = ref[:-3] if ref.lower().endswith(".md") else ref
    wanted = stem.casefold()
    docs = root / "wiki" / "docs"
    links = _doc_links(root, wanted)
    blocking = [p for p in links if p.stem.casefold() == wanted]  # a link whose whole name matches
    if blocking:
        raise TargetError("Refusing to use symlinked document: " + ", ".join(_rel(root, p) for p in blocking))
    tasks, broken = _readable_tasks(root)
    exact = _exact_names(root, wanted, tasks, broken)
    # An ID-like name: an unreadable task file matters only when its name is the id or starts with id-
    related = [p for p in broken if p.stem.casefold() == wanted or p.stem.casefold().startswith(wanted + "-")] \
        if is_task_id(stem) else []
    if related and not any(record.task_id.casefold() == wanted for record in tasks):
        # no readable task has this id, and the id in an unreadable task file is unknown: name the file
        raise TargetError(
            f"Cannot tell whether a task has the id {stem!r}: {len(related)} task file(s) cannot be read "
            f"({', '.join(_rel(root, p) for p in related)}); give the path of the file you mean"
        )
    partial = _partial_names(root, wanted) if wanted else []
    if is_task_id(stem):  # an ID-like name keeps the partial matches below wiki/docs (TASK-149)
        partial = [p for p in partial if docs in p.parents]
    kind = records.KIND_ALIASES.get(wanted)
    if kind:
        log = root / records.KINDS[kind].path
        others = sorted({p for p in exact + partial if p != log})
        if others:  # a word of the record logs: any document that matches it is refused, with the log
            raise _ambiguous_document(root, ref, [log, *others])
        return log
    if len(exact) > 1:
        raise _ambiguous_document(root, ref, exact)
    if len(exact) == 1:
        if docs in exact[0].parents:  # an exact name in wiki/docs wins over partial matches elsewhere
            return exact[0]
        partial_docs = [p for p in partial if docs in p.parents]
        if partial_docs:  # wiki/docs has only a partial match while the exact one lies elsewhere
            raise _ambiguous_document(root, ref, sorted(set(exact + partial_docs)))
        return exact[0]
    if not partial:
        if links:  # only a symlinked document matches, in part: it is the reason, named
            raise TargetError("Refusing to use symlinked document: " + ", ".join(_rel(root, p) for p in links))
        raise _no_match(root, ref)
    if len(partial) > 1:  # in the same folder or in different ones: never guessed
        raise _ambiguous_document(root, ref, partial)
    return partial[0]


def resolve_target(root: Path, target: str) -> Path:
    """A repository-relative path below ``wiki/``, or a short name (note name,
    task id such as ``TASK-001``/``LLIKI-070``, exploratory name, a document in
    ``wiki/docs``). An ambiguous short name lists its candidates."""
    ref = (target or "").strip()
    if not ref or "\x00" in ref:
        raise TargetError("Give a target: a path below wiki/ or a note, task or exploratory name")
    if "/" in ref or "\\" in ref:
        rel = safe_relative(ref, label="target")  # absolute paths and '..' are refused here
        if rel.parts[0] != "wiki":
            raise TargetError(f"Refusing to append outside wiki/: {ref!r}")
        return safe_join(root, ref, label="target")
    return _short_name(root, ref)


def check_appendable(root: Path, path: Path) -> str:
    """Raise unless ``path`` is an existing, regular, UTF-8 Markdown document
    below ``wiki/`` that is safe to extend. Returns its repository-relative path."""
    rel = _rel(root, path)
    parts = rel.split("/")
    if parts[0] != "wiki" or len(parts) < 2:
        raise TargetError(f"Refusing to append outside wiki/: {rel}")
    name = parts[-1]
    if any(p.startswith(".") for p in parts[1:]):
        raise TargetError(f"Refusing to append to a hidden or backup location: {rel}")
    if parts[1] == "raw":
        raise TargetError(f"Refusing to modify imported evidence under wiki/raw/: {rel}")
    if not name.lower().endswith(".md"):
        raise TargetError(f"Refusing to append to a non-Markdown file: {rel}")
    if name.endswith("-index.md"):
        raise TargetError(f"Refusing to append to a generated index: {rel}")
    if ".bak." in name.lower():
        raise TargetError(f"Refusing to append to a backup file: {rel}")
    current = root
    for part in parts:
        current = current / part
        if is_link_like(current):
            raise TargetError(f"Refusing to append through a symlink or junction: {rel}")
    if os.path.normcase(str(path.resolve())) != os.path.normcase(str(root.resolve().joinpath(*parts))):
        raise TargetError(f"Refusing to append: a component of {rel} is a link or junction, or differs in case from the file on disk")
    if not os.path.lexists(path):
        raise FileNotFoundError(f"{rel} does not exist; append never creates files")
    if not path.is_file():
        raise TargetError(f"Refusing to append to something that is not a regular file: {rel}")
    return rel


def _read_checked(path: Path, rel: str) -> str:
    """The file's text; refusals name its repository path, never its absolute path."""
    try:
        data = read_regular_bytes(path)
    except OSError as exc:
        raise TargetError(f"{rel} cannot be read ({exc.strerror or 'unreadable'}); refusing to modify it") from None
    if b"\x00" in data:
        raise TargetError(f"{rel} looks binary (NUL bytes); refusing to modify it")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise TargetError(f"{rel} is not valid UTF-8 text; refusing to modify it") from None


# --------------------------------------------------------------------- append

def compose_block(content: str, heading: Optional[str], level: int = 2) -> str:
    text = content.strip("\n").rstrip()
    if not text.strip():
        raise ValueError("Nothing to append: the text is empty")
    if heading is None:
        return text
    return f"{docappend.heading_line(heading, level)}\n\n{text}"


def append_text(
    root: Path,
    target: str,
    content: str,
    *,
    heading: Optional[str] = None,
    level: int = 2,
    dry_run: bool = False,
    today: Optional[_date] = None,
) -> Dict[str, Any]:
    """Append ``content`` (optionally under a ``--heading``) to ``target``.

    Existing bytes are kept; exactly one blank line separates old and new text.
    ``updated`` in the front matter is refreshed only when the key exists. The
    folder index is refreshed only if the document's index label changed (for
    example the appended text supplied its first H1). Decision and lesson files
    take entries through the record logic (automatic ids)."""
    path = resolve_target(root, target)
    rel = check_appendable(root, path)
    docappend.refuse_private(content, _read_checked(path, rel), rel, path)
    block = compose_block(content, heading, level)
    kind = RECORD_PATHS.get(rel)
    if kind is not None and block.startswith("## "):
        result = records.append_entry_text(root, kind, block, dry_run=dry_run)
        return {
            "schema_version": JSON_SCHEMA_VERSION, "ok": True, "path": rel, "dry_run": dry_run, "changed": not dry_run,
            "heading": heading, "level": level, "front_matter_updated": False, "index_refreshed": False,
            "appended": result["entry"], "record": result["id"],
            **({"warnings": result["warnings"]} if result["warnings"] else {}),
        }
    result: Dict[str, Any] = {
        "schema_version": JSON_SCHEMA_VERSION, "ok": True, "path": rel, "dry_run": dry_run, "changed": False,
        "heading": heading, "level": level if heading else None, "front_matter_updated": False,
        "index_refreshed": False, "appended": block,
    }

    def run() -> None:
        existing = _read_checked(path, rel)
        docappend.check_regions(existing, rel)
        new_text = docappend.append_to_text(existing, block, today or _today())
        result["front_matter_updated"] = new_text != docappend.append_block(existing, block)
        if dry_run:
            return
        labelled = label_from_text(existing) != label_from_text(new_text)
        check_files(root, [path, index_path(path.parent, wiki_base(root))] if labelled else [path])
        atomic_write(path, new_text)
        result["changed"] = True
        if labelled:
            refresh_folder(root, path.parent)
            result["index_refreshed"] = True

    if dry_run:
        run()
    else:
        with file_lock(path):
            run()
        if kind == records.LESSON:
            records.project_lessons(root, result)
    return result


def append_entry(root: Path, kind: str, content: str) -> str:
    """Backward-compatible ``lliki append decision|lesson``: the entry goes
    through the record logic (a heading without an id gets the next one; an
    existing id is refused). Returns the file that was written."""
    try:
        record_kind = records.KINDS[records.KIND_ALIASES[kind]]
    except KeyError:
        raise ValueError(f"Unsupported append kind: {kind}") from None
    records.append_entry_text(root, record_kind, content)
    return record_kind.path
