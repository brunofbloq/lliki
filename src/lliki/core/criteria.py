"""The acceptance criteria of a task file, and how a recorded check names one (TASK-141, DEC-085).

A link from a check to a criterion is a statement of the author. lliki stores it and notices when
the text of the criterion changes; it cannot judge whether the check shows the criterion.

A criterion is known by the hash of its exact text in the file, from its bullet to the next one. Only three
things do not count: the kind of line end, whether its box is ticked, and empty lines after it. Everything
else does, also a comment, a space or a new line break: then the link is gone and the check runs once more
with ``--for``. lliki does not guess which changes a reader sees, because a lost link costs one check and a
wrong one is a false statement (DEC-087). Two criteria with the same text cannot be told apart once one of
them moves, so neither of them has a link.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from typing import Dict, List, NamedTuple, Optional, Sequence, Set, Tuple

from . import frontmatter
from .masking import cut
from .patching import TASK_SECTIONS, regions
from .fences import Scan, Unread, never_closed, scan, unread as unread_section

SECTION = "acceptance criteria"
_BULLET = re.compile(r"[ \t]*(?:[-*+]|\d{1,9}[.)])(?:[ \t]+(.*))?$")
_BOX = re.compile(r"^\[([ xX])\][ \t]+")
_TICK = re.compile(r"^([ \t]*(?:[-*+]|\d{1,9}[.)])[ \t]+\[)[xX](?=\][ \t])")
_SHOWN = 120  # characters of a text that is no list
# Part of each key: a key that was made by another rule is never equal to one of these, so its link is lost.
_RULE = "lliki criterion 4\n"
# ``issues resolve`` and ``task append`` write these at level 2 without a marker. Below a criteria heading of
# level 1 they stand inside its section, and nobody can tell their lists from a group of the author.
_WRITTEN = {"result", "validation"}


class Criterion(NamedTuple):
    number: int  # from 1, ticked ones included, in the order of the file
    text: str  # on one line, without the box
    open: bool
    key: str


def _body(text: str) -> str:
    """``text`` with empty lines for its front matter, so that each line keeps its number."""
    block = frontmatter.locate(text)
    head = text[:block.end].count("\n") if block else 0
    return "\n" * head + (text[block.end:] if block else text).replace("\r\n", "\n")


class _Body(NamedTuple):
    """A task file without the sections that lliki writes between markers."""
    exact: List[str]
    found: Scan  # the lines of these sections are empty here
    own: Set[int]  # their lines
    damaged: List[int]  # the lines with a marker that is not right


def _read(body: str) -> _Body:
    exact, found = body.split("\n"), scan(body)
    of_lliki = regions(body, found)
    right = {mark.line for mark in of_lliki.markers if mark.right}
    own = {index for span in of_lliki.spans if span.kind == "managed" and span.id in TASK_SECTIONS and {span.first, span.last} <= right
           for index in range(span.first, span.last + 1)}
    if own:
        empty = [[value if index not in own else blank for index, value in enumerate(values)] for values, blank in
                 ((found.lines, ""), (found.code, False), (found.begins, False), (found.items, False))]
        found = found._replace(lines=empty[0], code=empty[1], begins=empty[2], items=empty[3])
    return _Body(exact, found, own, sorted({line for line, _ in of_lliki.damage}))


def _places(found: Scan) -> Dict[str, Tuple[int, int]]:
    """``(first line, end)`` of the body of each section, subsections included, by lower-case title. Of two
    headings with the same name the first one with text counts."""
    heads = list(found.headings())
    ends: Dict[int, int] = {}
    waiting: List[Tuple[int, int]] = []
    for number, (index, level, _) in enumerate(heads):
        while waiting and waiting[-1][1] >= level:
            ends[waiting.pop()[0]] = index
        waiting.append((number, level))
    filled = [0]  # how many lines with text stand above each line
    for line in found.lines:
        filled.append(filled[-1] + bool(line.strip()))
    places: Dict[str, Tuple[int, int]] = {}
    for number, (index, _, title) in enumerate(heads):
        place = (index + 1, ends.get(number, len(found.lines)))
        known = places.get(title.lower())
        if known is None or filled[known[0]] == filled[known[1]]:
            places[title.lower()] = place
    return places


def sections(text: str) -> Dict[str, str]:
    """Body by lower-case heading, outside fenced code, without comments and what lliki writes between markers. Empty lines around it are cut,
    the indentation of its first line is not."""
    found = _read(_body(text)).found
    bodies = {}
    for title, (start, end) in _places(found).items():
        while start < end and not found.lines[start].strip():
            start += 1
        bodies[title] = "\n".join(found.lines[start:end]).rstrip()
    return bodies


def unread(text: str, title: str, ends: Sequence[str] = ()) -> Optional[Unread]:
    """:func:`fences.unread` for a section that :func:`sections` did not find."""
    return unread_section(_read(_body(text)).found, title, ends)


def hidden(text: str) -> Optional[str]:
    """Which code block hides a part of the task file ``text``: one that is never closed, or one around
    the heading of its goal or criteria."""
    if "```" not in text and "~~~" not in text:
        return None
    found = scan(_body(text))
    if found.opened:
        return never_closed(found.opened)
    return next((f"{title}: {item.reason}" for title in ("goal", SECTION) for item in [unread_section(found, title)] if item), None)


def _key(lines: Sequence[str]) -> str:
    end = len(lines)
    while end > 1 and not lines[end - 1].strip():
        end -= 1
    exact = "\n".join([_TICK.sub(r"\1 ", lines[0]), *lines[1:end]])
    return hashlib.sha256((_RULE + exact).encode("utf-8", "surrogatepass")).hexdigest()


class _Found(NamedTuple):
    items: List[Criterion]
    loose: Optional[int]  # the first line with other text, when it stands above the first item
    uncounted: List[Tuple[int, str]]  # line and title of the headings whose list may be one of lliki


def _items(body: _Body, start: int, end: int, level: int = 0) -> _Found:
    """The items of the outer lists in the lines from ``start`` to ``end``. Nested items, code and comments belong
    to the item above; only the next item and a heading end it. ``level``: of the heading above the lines."""
    exact, found, own, _ = body
    places: List[List[int]] = []
    loose: Optional[int] = None
    uncounted: List[Tuple[int, str]] = []
    written: Optional[Tuple[int, str]] = None
    heads = {index: (depth, title) for index, depth, title in found.headings()}
    for index in range(start, end):
        if index in heads:
            depth, title = heads[index]
            if depth <= 2:
                written = (index, title) if level == 1 and title.lower() in _WRITTEN else None
        if places and len(places[-1]) == 1 and (found.items[index] or index in heads):
            places[-1].append(index)
        if written:
            if found.items[index] and written not in uncounted[-1:]:
                uncounted.append(written)
        elif found.items[index]:
            places.append([index])
        elif loose is None and not (places or index in heads or found.begins[index]) and found.lines[index].strip():
            loose = index
    items = []
    for number, place in enumerate(places, 1):
        first, last = place[0], place[1] if len(place) > 1 else end
        bullet_line = _BULLET.match(found.lines[first])
        text = (bullet_line.group(1) if bullet_line else found.lines[first]) or ""
        box = _BOX.match(text)
        shown = " ".join(" ".join([text[box.end():] if box else text, *found.lines[first + 1:last]]).split())
        items.append(Criterion(number, shown, box is None or box.group(1) == " ",
                               _key([exact[index] for index in range(first, last) if index not in own])))
    return _Found(items, loose, uncounted)


def parse(body: str) -> List[Criterion]:
    """The criteria of a list that stands alone."""
    return _items(_read(body), 0, body.count("\n") + 1).items


def find(text: str) -> Tuple[List[Criterion], Optional[str]]:
    """The acceptance criteria of a task file, and why these are not all of them, or ``None``. "None" and
    "cannot be read" are two answers, and no caller gives the first for the second (DEC-087)."""
    body = _read(_body(text))
    place = _places(body.found).get(SECTION)
    if place is None:
        missing = unread_section(body.found, SECTION)
        return [], f"the acceptance criteria cannot be read: {missing.reason}" if missing else None
    start, end = place
    head = body.found.lines[start - 1]
    items, loose, uncounted = _items(body, start, end, len(head) - len(head.lstrip("#")))
    opened, why = body.found.opened, []
    if opened is not None and start < opened <= end:
        why.append(f"more acceptance criteria can be hidden: {never_closed(opened)}")
    elif not items and loose is not None:
        shown = "" if frontmatter.is_private(text) else ": " + _short(body.found.lines[loose])
        why.append(f"the acceptance criteria cannot be read as a list, line {loose + 1}{shown}")
    why += [f"the acceptance criteria do not count the list under {title} in line {index + 1}, because lliki writes its records "
            "under such a heading" for index, title in uncounted]
    why += [f"the acceptance criteria can have text of lliki in them: the marker in line {index + 1} is damaged"
            for index in body.damaged if start <= index < end]
    return items, "; ".join(why) or None


def _short(line: str) -> str:
    line = " ".join("".join(char if char.isprintable() else " " for char in line).split())
    return line if len(line) <= _SHOWN else cut(line, _SHOWN).rstrip() + " [cut]"


def read(text: str) -> List[Criterion]:
    """The acceptance criteria of a task file; an empty list when it has none."""
    return find(text)[0]


def problem(text: str) -> Optional[str]:
    """Why :func:`read` does not give all criteria, or ``None``."""
    return find(text)[1]


def choose(items: Sequence[Criterion], numbers: Sequence[int], ident: str) -> List[str]:
    """The keys of the criteria with these ``numbers``; ValueError for one that cannot have a link."""
    if not items:
        raise ValueError(f"{ident} has no list of acceptance criteria, so --for has nothing to name")
    keys = []
    for number in dict.fromkeys(numbers):
        if not 1 <= number <= len(items):
            raise ValueError(f"{ident} has no criterion {number}: --for takes a number from 1 to {len(items)}, "
                             "counted from the top of its acceptance criteria, ticked ones included")
        item = items[number - 1]
        same = [str(other.number) for other in items if other.key == item.key]
        if not item.text or len(same) > 1:
            raise ValueError(f"criterion {number} of {ident} has no text" if not item.text else
                             f"the criteria {', '.join(same)} of {ident} have the same text, so a link could not tell them "
                             "apart: change the text of one first")
        keys.append(item.key)
    return keys


def resolve(items: Sequence[Criterion], keys: Optional[Sequence[str]]) -> Tuple[List[int], int]:
    """``(numbers now, links that are gone)`` for the stored ``keys`` of one check."""
    if not keys:
        return [], 0
    times = Counter(item.key for item in items)
    place = {item.key: item.number for item in items if times[item.key] == 1}
    numbers = sorted(place[key] for key in keys if key in place)
    return numbers, len(keys) - len(numbers)
