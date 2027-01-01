"""The acceptance criteria of a task file, and how a recorded check names one (TASK-141, DEC-085).

A link from a check to a criterion is a statement of the author. lliki stores it and notices when
the text of the criterion changes; it cannot judge whether the check shows the criterion.

A criterion is known by the hash of its whole text, without the box and with every run of white
space as one space. So a link stays when criteria are moved, ticked or wrapped in another way, and
is gone when one character changes. Two criteria with the same text cannot be told apart once one of
them moves, so neither of them has a link.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from . import frontmatter

SECTION = "acceptance criteria"
_BULLET = re.compile(r"^ {0,1}(?:[-*+]|\d{1,9}[.)])[ \t]+(.*)$")
_BOX = re.compile(r"^\[([ xX])\][ \t]+")
_HEADING = re.compile(r"^#{1,6}[ \t]+(.*)$")
# Sections that lliki writes at the end of a task file. Below a criteria section of a higher level,
# as in a task without a Goal, they are inside it, and their lines are no criteria.
_RECORDS = {"result", "validation", "recorded checks", "completion evidence", "evidence"}
_FENCE = re.compile(r"^( *)(`{3,}|~{3,})(.*)$")


class Criterion(NamedTuple):
    number: int  # from 1, ticked ones included, in the order of the file
    text: str  # on one line, without the box
    open: bool

    @property
    def key(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8", "surrogatepass")).hexdigest()


def _without_comments(text: str) -> str:
    kept, position = [], 0
    while True:
        start = text.find("<!--", position)
        end = text.find("-->", start + 4) if start >= 0 else -1
        if end < 0:
            return "".join(kept) + text[position:]
        kept.append(text[position:start])
        position = end + 3


def sections(text: str) -> Dict[str, str]:
    """Body by lower-case heading, subsections included, outside fenced code. Of two headings
    with the same name the first one with text counts."""
    block = frontmatter.locate(text)
    lines = _without_comments((text[block.end:] if block else text).replace("\r\n", "\n")).split("\n")
    heads: List[Tuple[int, int, str]] = []
    fence = ""
    for number, line in enumerate(lines):
        start = line.lstrip(" ")
        mark = start[:3]
        if mark in ("```", "~~~"):
            fence = "" if fence == mark else fence or mark
        elif not fence and line.startswith("#"):
            title = line.lstrip("#")
            if title[:1] in (" ", "\t"):
                heads.append((number, len(line) - len(title), title.strip().lower()))
    found: Dict[str, str] = {}
    ends: Dict[int, int] = {}
    waiting: List[Tuple[int, int]] = []
    for number, level, _ in heads:
        while waiting and waiting[-1][1] >= level:
            ends[waiting.pop()[0]] = number
        waiting.append((number, level))
    for number, _, title in heads:
        if not found.get(title):
            found[title] = "\n".join(lines[number + 1:ends.get(number, len(lines))]).strip()
    return found


def parse(body: str) -> List[Criterion]:
    """The top-level list items of ``body``. Nested items and fenced code belong to the item above;
    a heading ends it."""
    items: List[List[str]] = []
    ended = skipped = False
    fence = ""
    inside = False  # the fence is part of a list item, which the next top-level item ends
    for line in body.split("\n"):
        heading = None if fence else _HEADING.match(line)
        if heading:
            ended, skipped = True, heading.group(1).strip().lower() in _RECORDS
        bullet = _BULLET.match(line) if not skipped and (not fence or inside) else None
        if bullet:
            items.append([bullet.group(1)])
            fence, ended = "", False
        elif items and not ended and line.strip():
            items[-1].append(line)
        mark = _FENCE.match(bullet.group(1) if bullet else line)
        if mark is None:
            continue
        if not fence:
            fence, inside = mark.group(2), bool(bullet) or len(mark.group(1)) > 1
        elif mark.group(2).startswith(fence) and not mark.group(3).strip():
            fence = ""
    found = []
    for number, parts in enumerate(items, 1):
        text = " ".join(parts)
        box = _BOX.match(text)
        found.append(Criterion(number, " ".join((text[box.end():] if box else text).split()), box is None or box.group(1) == " "))
    return found


def read(text: str) -> List[Criterion]:
    """The acceptance criteria of a task file; an empty list when it has none."""
    return parse(sections(text).get(SECTION, ""))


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
        same = [str(other.number) for other in items if other.text == item.text]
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
