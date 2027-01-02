from __future__ import annotations

import re
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, NamedTuple, Optional, Tuple

# Safe filesystem primitives live in fsutil/backups; re-exported here so existing
# imports (`from .patching import atomic_write, backup_file`) keep working.
from .backups import backup_file  # noqa: F401
from .fences import MARKER_LIKE, Scan, scan, unclosed
from .fsutil import atomic_write, refuse_damaged  # noqa: F401


# The sections that lliki writes into a task file. Their modules take the names from here.
TASK_EVIDENCE, TASK_COMPLETION, TASK_CHECKS = TASK_SECTIONS = ("task-evidence", "task-completion", "task-checks")

_EXACT = re.compile(r"<!-- lliki:(managed|generated):(start|end) id=(\S+) -->")
_WORDS = re.compile(r"(?P<kind>generated)\b|\b(?P<edge>start|end)\b|\bid[ \t]*=[ \t]*(?P<id>[\w-]+?)(?=-*(?:>|[ \t\r]|$))", re.IGNORECASE)
_ID = re.compile(r"[A-Za-z0-9_-]{1,60}\Z")
REPAIR = ("put each marker alone on its line at the left margin, each start before its own end, each section once and none "
          "inside another")


class DamagedMarkers(ValueError):
    """The markers of a file do not say for certain where its sections are. Nothing may be written there."""


def marker_pair(section_id: str, kind: str = "managed") -> tuple[str, str]:
    return (
        f"<!-- lliki:{kind}:start id={section_id} -->",
        f"<!-- lliki:{kind}:end id={section_id} -->",
    )


def detect_newline(text: str) -> str:
    """The dominant newline convention of ``text`` (LF unless CRLF prevails)."""
    crlf = text.count("\r\n")
    return "\r\n" if crlf > text.count("\n") - crlf else "\n"


def with_newline(block: str, newline: str) -> str:
    block = block.replace("\r\n", "\n")
    return block.replace("\n", "\r\n") if newline == "\r\n" else block


class Marker(NamedTuple):
    line: int  # its index
    column: int
    kind: str
    edge: str  # "start" or "end"; "" when nobody can tell
    id: str
    right: bool  # alone on its line, after at most three spaces, outside every list item (as :class:`Fences` sees it)


class Region(NamedTuple):
    kind: str
    id: str
    first: int  # index of the line with the start marker
    last: int  # of the one with the end marker


class Regions(NamedTuple):
    markers: List[Marker]
    spans: List[Region]  # each start with its own end
    damage: List[Tuple[int, str]]  # index of the line, what is wrong there


def regions(text: str, found: Optional[Scan] = None) -> Regions:
    """The sections that lliki keeps in ``text``, and everything that makes their place uncertain. Every reader and
    writer of a section asks here. A marker in a code block, a code span or a quote is an example, so it is text. Any
    other one that does not stand alone at the margin, up to three spaces, is damage, and so is a start without an
    end, an end without a start, a section that is there twice, and one inside or across another. An end after the
    same spaces as its start closes it also below a list of the section (:class:`Fences`).
    ``found``: the scan of ``text``, from a caller that has it."""
    if "<!--" not in text or "lliki" not in text.lower():
        return Regions([], [], [])
    lines, marks = _lines(text), []
    for line, column, block in (found or scan(text)).comments:
        match = MARKER_LIKE.match(lines[line], column)
        if match:
            exact = _EXACT.match(lines[line], column)
            if exact:
                kind, edge, ident = exact.groups()
            else:  # a part of it is wrong: what can be read says which section is meant
                after = lines[line].find("<!--", column + 4)  # it is read up to here only, so the time stays linear
                part = lines[line][column:after if after >= 0 else None].partition("-->")[0]
                words = {name: word.group(name) for word in _WORDS.finditer(part)
                         for name in ("kind", "edge", "id") if word.group(name)}
                kind, edge, ident = words.get("kind", "managed").lower(), words.get("edge", "").lower(), words.get("id", "")
            marks.append(Marker(line, column, kind, edge, ident, bool(block and exact and lines[line].strip() == exact.group(0))))
    spans: List[Region] = []
    damage: List[Tuple[int, str]] = []
    begun: Dict[int, Marker] = {}  # by number, in the order of the file
    same: Dict[Tuple[str, str], List[int]] = {}  # the numbers of those with one name
    for number, mark in enumerate(marks):
        name = mark.id if _ID.match(mark.id) else "an unknown section"
        if not mark.right:
            damage.append((mark.line, f"the {mark.edge or 'marker'} of {name} is indented, in a list item, changed or not alone on its line"))
        if mark.edge == "start":
            if (mark.kind, mark.id) in same:
                damage.append((mark.line, f"{name} begins a second time"))
            elif begun:
                damage.append((mark.line, f"{name} begins inside another section"))
            same.setdefault((mark.kind, mark.id), []).append(number)
            begun[number] = mark
        elif not mark.edge:
            continue
        elif not same.get((mark.kind, mark.id)):
            damage.append((mark.line, f"the end of {name} has no start"))
        else:
            spans.append(Region(mark.kind, mark.id, begun.pop(same[(mark.kind, mark.id)].pop()).line, mark.line))
    damage += [(mark.line, f"{mark.id if _ID.match(mark.id) else 'an unknown section'} has no end") for mark in begun.values()]
    return Regions(marks, spans, sorted(damage))


def problem(text: str, found: Optional[Regions] = None) -> Optional[str]:
    """What is wrong with the markers in ``text``, with the lines, or ``None``."""
    damage = (found or regions(text)).damage
    if not damage:
        return None
    more = f"; and {len(damage) - 3} more" if len(damage) > 3 else ""
    return "the lliki markers are damaged: " + "; ".join(f"line {line + 1}: {words}" for line, words in damage[:3]) + more


def check(text: str, name: Optional[str] = None) -> Regions:
    """The regions of a file that is about to be written. ``name``: of the file."""
    found = regions(text)
    wrong = problem(text, found)
    if wrong:
        raise DamagedMarkers(f"{f'{name}: ' if name else ''}{wrong}; nothing was changed. To repair the file, {REPAIR}")
    return found


@contextmanager
def naming(name: str) -> Iterator[None]:
    """Put the name of the file before a :class:`DamagedMarkers` that is raised inside."""
    try:
        yield
    except DamagedMarkers as exc:
        raise exc if str(exc).startswith(f"{name}: ") else DamagedMarkers(f"{name}: {exc}") from None


def check_files(root: Path, paths: Iterable[Path]) -> None:
    """For a command that changes several files: ask for all of them before the first write, so that
    "nothing was changed" is true. A file that is not there yet has no markers."""
    for path in dict.fromkeys(paths):
        refuse_damaged(path, root)


def _lines(text: str) -> List[str]:
    """As :func:`scan` counts them: without the signature (BOM) of the file."""
    return text[text.startswith("\ufeff"):].split("\n")


def _span(text: str, region: Region) -> Tuple[int, int]:
    lines = text.split("\n")
    start = sum(len(line) + 1 for line in lines[:region.first])
    end = start + sum(len(line) + 1 for line in lines[region.first:region.last])
    start += region.first == 0 and text.startswith("\ufeff")
    return start, end + len(lines[region.last].rstrip(" \t\r"))


def locate_section(text: str, section_id: str, kind: str = "managed") -> Optional[Tuple[int, int]]:
    """Span (start, end) of the single ``section_id`` block, or None when no
    marker is present. For writers: damaged markers anywhere in the file raise :class:`DamagedMarkers`, because
    a section in the wrong place can take another one with it."""
    return next((_span(text, item) for item in check(text).spans if (item.kind, item.id) == (kind, section_id)), None)


def read_section(text: str, section_id: str, kind: str = "managed") -> Optional[str]:
    """The ``section_id`` block for a reader, or ``None`` without one. It never raises: of a damaged file it gives what
    stands between each start and the next end, as far as there is one. :func:`problem` has the words for that."""
    own = [mark for mark in regions(text).markers if (mark.kind, mark.id) == (kind, section_id)]
    lines = _lines(text)
    parts = []
    for first, last, mark in _told(own, len(lines)):
        shift = re.compile(rf"[ \t]{{0,{mark.column}}}")
        parts.append("\n".join(line[shift.match(line).end():] for line in lines[first:last + 1]))  # type: ignore[union-attr]
    return "\n".join(parts) if parts else None


def _told(own: List[Marker], count: int) -> Iterator[Tuple[int, int, Marker]]:
    """From each start in ``own`` to the next marker of this section, or to the end of the ``count`` lines. Of several
    in one line only the last one has lines below it."""
    for number, mark in enumerate(own):
        if mark.edge == "start" and not (number + 2 < len(own) and own[number + 2].line == mark.line):
            yield mark.line, own[number + 1].line if number + 1 < len(own) else count - 1, mark


def lines_outside_code(text: str, section_id: str) -> Iterator[Tuple[str, bool]]:
    """Each line of a damaged file that is no code, and whether it seems to stand in the section ``section_id``."""
    found = scan(text)
    own = [mark for mark in regions(text, found).markers if mark.id == section_id]
    inside = {index for first, last, _ in _told(own, len(found.lines)) for index in range(first, last + 1)}
    for index, line in enumerate(found.lines):
        if not found.code[index] and not found.literal[index]:
            yield line, index in inside


def extract_section(text: str, section_id: str, kind: str = "managed") -> Optional[str]:
    span = locate_section(text, section_id, kind)
    return None if span is None else text[span[0] : span[1]]


def replace_section(existing: str, replacement: str, section_id: str, kind: str = "managed") -> Tuple[str, bool]:
    """Replace only the marked block, in the file's own newline convention.
    No section in ``existing`` -> ``(existing, False)``; damaged markers raise
    :class:`DamagedMarkers` and never overwrite anything. The markers come back to the margin."""
    new_section = extract_section(replacement, section_id, kind)
    if new_section is None:
        raise ValueError(f"Template does not contain {kind} section {section_id!r}")
    span = locate_section(existing, section_id, kind)
    if span is None:
        return existing, False
    section = with_newline(new_section, detect_newline(existing))
    updated = existing[: span[0]] + section + existing[span[1]:]
    return updated, updated != existing


def append_block(existing: str, block: str) -> str:
    """Append ``block`` leaving every pre-existing character untouched; only
    the separator needed for a blank line before it and a final newline are
    added. Damaged markers raise :class:`DamagedMarkers`."""
    check(existing)
    nl = detect_newline(existing)
    block = with_newline(block, nl)
    opened = unclosed(existing)
    if opened:
        raise ValueError("File ends inside an unclosed code fence (the code block opened in line "
                         f"{opened}); refusing to append a managed section there")
    if not existing:
        return f"{block}{nl}"
    if existing.endswith("\n\n") or existing.endswith("\n\r\n"):
        separator = ""
    elif existing.endswith("\n"):
        separator = nl
    else:
        separator = nl + nl
    return f"{existing}{separator}{block}{nl}"


def append_section(existing: str, template: str, section_id: str) -> str:
    section = extract_section(template, section_id)
    if section is None:
        raise ValueError(f"Template does not contain managed section {section_id!r}")
    if locate_section(existing, section_id) is not None:
        raise ValueError(f"File already contains managed section {section_id!r}")
    return append_block(existing, section)


def remove_section(text: str, section_id: str, kind: str = "managed") -> Tuple[str, bool]:
    """Remove only the marked block; content outside it is preserved. The blank
    lines around the removed block collapse to a single paragraph break."""
    span = locate_section(text, section_id, kind)
    if span is None:
        return text, False
    nl = detect_newline(text)
    before = text[: span[0]].rstrip("\r\n")
    after = text[span[1]:].lstrip("\r\n")
    if before and after:
        return f"{before}{nl}{nl}{after}", True
    return (f"{before}{nl}" if before else after), True
