"""What is code, a comment or a heading in Markdown text: one rule for every reader (DEC-087).

:class:`Fences` says line by line whether a line belongs to a fenced code block, by the rules of
CommonMark: a block begins with three or more backticks or tildes, indented by at most three spaces,
and the text after backticks has no backtick. Only the same character, at least as often, with
nothing after it ends the block. A block in a list item also ends with that item.

Block quotes are not followed: a line that begins with ``>`` is never a fence here, and no reader
takes one for a heading, a list item or a marker.

Every function takes linear time, also on malformed text.
"""
from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from typing import Dict, Iterable, Iterator, List, NamedTuple, Optional, Sequence, Tuple

_MARK = re.compile(r"`{3,}|~{3,}")
_ITEM = re.compile(r"([-*+]|\d{1,9}[.)])( *)")
# A heading, a quote or a comment; and a line that makes the paragraph above it a heading.
_NO_PROSE = re.compile(r"#{1,6}(?: |$)|>|<!--")
_UNDERLINE = re.compile(r"(?:-+|=+) *$")
_TICKS = re.compile(r"`+")
_TOKEN = re.compile(r"\\[\\`<]|`+|<!--")
_QUOTE = re.compile(r"[ \t]*(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)*>")
_LEAD = re.compile(r"[ \t]*(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)*")
# A line that is not the next line of the paragraph above it, and one that is a block of its own.
_BREAK = re.compile(r"[ \t\r]*(?:$|#{1,6}(?:[ \t\r]|$)|(?:[-*+]|\d{1,9}[.)])(?:[ \t\r]|$)|<!--|`{3}|~{3}|[|>]|"
                    r"(?:-{3,}|={3,}|\*{3,}|_{3,})[ \t\r]*$)")
_SINGLE = re.compile(r"[ \t\r]*(?:$|#{1,6}(?:[ \t\r]|$)|\|)")


# What can only be meant as a marker of a section, also when a part of it is wrong. Other comments of lliki have no such words.
MARKER_LIKE = re.compile(r"<!--[ \t]*lliki[ \t]*:[ \t]*(?:managed\b|generated\b|(?:task-(?:evidence|completion|checks)|lliki-readme|folder-index|"
                         r"wiki-rules|[a-z]+-agent-contract|lliki-contract|claude-lliki-skill)\b|(?:[\w-]*[ \t]*:)?[ \t]*(?:start|end)[ \t]+id\b)", re.IGNORECASE)
_SECTION = re.compile(r"<!-- lliki:(managed|generated):(start|end) id=(\S+) --> *\Z")


class Fences:
    """Give :meth:`step` every line in order; it is true for the lines of a fenced code block, with its
    first and last line. ``begins`` is true after the first line of one, ``open`` inside one. ``item`` is true
    after a line that begins an item of an outer list, ``deep`` after one whose text is indented by four spaces or
    more, and ``literal`` when that makes it code. ``base`` is the column where the text of the open item begins.

    One rule is not of CommonMark: the end marker of a section of lliki, after the same spaces as its start marker
    outside every list, ends the lists of the section. So a section that somebody moved in by two spaces is the same as
    at the margin, and what follows it does not belong to its last list item."""

    def __init__(self) -> None:
        self.begins = self.item = self.deep = self.literal = False
        self._mark = ""
        self._size = 0
        self._base = 0  # the column where the text of the list item with the block begins
        self._items: List[int] = [0]
        self._prose = False  # the last line belongs to a paragraph
        self._hollow = False  # the last line began an item without text
        self._sections: Dict[Tuple[str, str], int] = {}  # the column of each start marker outside every list

    @property
    def open(self) -> bool:
        return self._size > 0

    @property
    def base(self) -> int:
        return self._items[-1]

    def _enter(self, depth: int, found: Sequence[int]) -> None:
        """Close the items below ``depth`` and open those that begin on this line."""
        self._items[depth:] = list(found)
        self.item = depth == 1 and bool(found)

    def step(self, line: str) -> bool:
        self.begins = self.item = self.deep = self.literal = False
        line = line.rstrip("\r\n")
        if line.startswith("\ufeff"):  # the signature of a file is no text
            line = line[1:]
        if "\t" in line:
            line = line.expandtabs(4)
        text = line.lstrip(" ")
        items, hollow = self._items, self._hollow
        self._hollow = False
        if not text:
            self._prose = False
            if hollow:  # an item without text on its first line ends at an empty one
                items.pop()
            return self._size > 0
        at = len(line) - len(text)
        if self._size:
            if at >= self._base:
                if at - self._base < 4 and text[0] == self._mark:
                    rest = text.lstrip(self._mark)
                    if len(text) - len(rest) >= self._size and not rest.strip(" "):
                        self._size = 0
                return True
            self._size = 0  # the list item ended, and the block with it
        marker = _SECTION.match(text) if at < 4 and text.startswith("<!-- lliki:") else None
        if marker and marker.group(2) == "end" and self._sections.pop(marker.group(1, 3), None) == at:
            items[1:] = []
        elif marker and marker.group(2) == "start" and (len(items) == 1 or at < items[1]):
            self._sections[marker.group(1, 3)] = at  # type: ignore[index]
        depth = len(items)
        while depth > 1 and at < items[depth - 1]:
            depth -= 1
        base, prose, same = items[depth - 1], self._prose, depth == len(items)
        found: List[int] = []  # the items that begin on this line
        self._prose = False
        last = line.rstrip(" ")[-1]
        # A rule ("- - -") can begin here or later: from here on the line has only this character and spaces.
        rule = len(line.rstrip(last + " ")) if last in "-*_" else len(line)
        while at - base < 4:
            if line[at] in "`~":
                mark = _MARK.match(line, at)
                if mark and not (line[at] == "`" and "`" in line[mark.end():]):
                    self._enter(depth, found)
                    self._mark, self._size, self._base = line[at], mark.end() - at, base
                    self.begins = True
                    return True
                break
            if _NO_PROSE.match(line, at) or (at >= rule and line.count(last, at) > 2) or (prose and same and not found and _UNDERLINE.match(line, at)):
                self._enter(depth, found)
                return False
            item = _ITEM.match(line, at)
            if item is None or (not item.group(2) and item.end() < len(line)):
                break
            empty = item.end() == len(line)
            if prose and same and not found and (empty or item.group(1)[:-1] not in ("", "1")):
                break  # it cannot interrupt the paragraph
            if empty or len(item.group(2)) > 4:
                self._enter(depth, [*found, item.end(1) + 1])
                self._hollow = empty
                self.deep = self.literal = not empty
                return False
            at = base = item.end()
            found.append(base)
        else:  # indented code, or the next line of a paragraph
            self.deep = True
            if found or not prose:
                self._enter(depth, found)
                self.literal = True
                return False
        if found or not prose:  # else the line continues the paragraph, and with it every open item
            self._enter(depth, found)
        self._prose = True
        return False


def outside(lines: Iterable[str]) -> Iterator[Tuple[int, str]]:
    """``(index, line)`` of the lines that are not in a fenced code block."""
    fences = Fences()
    for index, line in enumerate(lines):
        if not fences.step(line):
            yield index, line


class Heading(NamedTuple):
    start: int  # of the line
    end: int  # of the line, without its line end
    level: int
    title: str


def headings(text: str, start: int = 0) -> Iterator[Heading]:
    """The ``#`` headings of ``text`` from the offset ``start`` on that begin in the first column,
    outside fenced code. Closing ``#`` are no part of the title, which can be empty."""
    fences = Fences()
    if start == 0 and text.startswith("\ufeff"):
        start = 1
    while start <= len(text):
        end = text.find("\n", start)
        end = len(text) if end < 0 else end
        line = text[start:end]
        if not fences.step(line) and line.startswith("#"):
            title = line.lstrip("#")
            level = len(line) - len(title)
            if level <= 6 and title[:1] in (" ", "\t"):
                title = title.strip()
                bare = title.rstrip("#")
                if bare != title and bare[-1:] in ("", " ", "\t"):
                    title = bare.rstrip()
                yield Heading(start, start + len(line.rstrip("\r")), level, title)
        start = end + 1


def level_two(text: str) -> List[Heading]:
    """The ``##`` headings of ``text``, which divide a scratchpad."""
    return [heading for heading in headings(text) if heading.level == 2 and heading.title]


class Scan(NamedTuple):
    """One reading of a text. Every list has an entry for each line, so a number means the same line in all
    of them. Who needs a part of the text takes lines from here and never reads the part again."""
    lines: List[str]  # as a reader sees them: without HTML comments, when these were asked to go
    code: List[bool]  # in a fenced code block
    literal: List[bool]  # code by its indentation
    begins: List[bool]  # the first line of one
    items: List[bool]  # begins an item of an outer list
    comments: List[Tuple[int, int, bool]]  # where each one begins, outside code and quotes: index of the line, column,
    # and whether it is a block of its own there: outside every list item, after at most three spaces. Also each marker
    # of a section inside a comment, and one without an end
    opened: Optional[int]  # the number, from 1, of the line whose block is never closed

    def outside(self, *, gap: bool = False) -> Iterator[str]:
        """The lines that are not fenced code. ``gap``: an empty line stands for each block."""
        for line, code, begins in zip(self.lines, self.code, self.begins):
            if not code:
                yield line
            elif gap and begins:
                yield ""

    def headings(self) -> Iterator[Tuple[int, int, str]]:
        """``(index of the line, level, title)``."""
        for index, line in enumerate(self.lines):
            if not self.code[index] and line.startswith("#"):
                for head in headings(line):
                    yield index, head.level, head.title


class Unread(NamedTuple):
    """Why a section was not found although it can be there."""
    reason: str
    line: int  # of the first line of the code block, from 1
    text: Optional[str]  # below the heading in the block, when it stands there in the first column


def unclosed(text: str) -> Optional[int]:
    """The number of the line that opens a code block which is never closed, or ``None``."""
    return scan(text, comments=True).opened


def never_closed(line: int) -> str:
    return f"the code block opened in line {line} is never closed"


def unread(found: Scan, title: str, ends: Sequence[str] = ()) -> Optional[Unread]:
    """Why the section ``title`` cannot be read: its heading stands in a code block or has another form, or a
    block that is never closed can hide it. ``None`` when it is found, or when nothing hides it. Of several headings in code
    the last one counts, because pasted text comes before it. ``ends``: the titles that end its text."""
    title, opened, place, other = title.lower(), 0, None, None
    for index, line in enumerate(found.lines):
        if found.begins[index]:
            opened = index + 1
        if line.startswith("#") and any(head.title.lower() == title for head in headings(line)):
            if not found.code[index]:
                return None
            place = (opened, index)
        elif title in line.lower() and not found.code[index] and _looks_like(found, index, title):
            other = index + 1
    if place is None and other:
        return Unread(f"its heading in line {other} is indented or underlined: lliki reads a heading that begins with # "
                      "in the first column", other, None)
    if place is None:
        return None if found.opened is None else Unread(never_closed(found.opened), found.opened, None)
    body = []
    for line in found.lines[place[1] + 1:]:
        if line.startswith("#") and any(head.title.lower() in ends for head in headings(line)):
            break
        body.append(line)
    reason = never_closed(place[0]) if place[0] == found.opened else f"its heading stands in the code block opened in line {place[0]}"
    return Unread(reason, place[0], "\n".join(body).strip())


def _looks_like(found: Scan, index: int, title: str) -> bool:
    """Whether a reader sees the heading ``title`` in a line that :func:`headings` does not take for one."""
    line = found.lines[index]
    if len(line) - len(line.lstrip(" ")) > 3 or line.strip().strip("#").strip().lower() != title:
        return False
    if line.lstrip().startswith("#"):
        return line.startswith(" ")
    below = found.lines[index + 1].strip() if index + 1 < len(found.lines) else ""
    return bool(below) and not (below.strip("-") and below.strip("="))


class _Spans:
    """The ends of the code spans that can begin in one paragraph, ``text[start:end]``."""

    def __init__(self, text: str, start: int, end: int) -> None:
        self._runs: Dict[int, List[int]] = {}
        for run in _TICKS.finditer(text, start, end):
            self._runs.setdefault(run.end() - run.start(), []).append(run.start())

    def end(self, start: int, size: int) -> int:
        """Where the span that begins with ``size`` backticks at ``start`` ends, or -1."""
        runs = self._runs.get(size, [])
        at = bisect_left(runs, start + size)
        return runs[at] + size if at < len(runs) else -1


def scan(text: str, *, comments: bool = False) -> Scan:
    """Read ``text`` once. Its HTML comments go, unless ``comments`` keeps them. In fenced code and in code spans
    ``<!--`` is text, and so is one without an end, also when its list item ends first. A comment after other text of its line ends in the same
    paragraph, or it is text too. What follows a comment on its line begins no code block. A marker of a section that does not end on its own
    line is text as well: it is damaged, and what stands below it must not go with it. A signature (BOM) is left out."""
    if text.startswith("\ufeff"):
        text = text[1:]
    lines = text.split("\n")
    if comments or "<!--" not in text:
        fences, opened, code, literal, begins, items = Fences(), 0, [], [], [], []
        for number, line in enumerate(lines, 1):
            code.append(fences.step(line))
            literal.append(fences.literal)
            begins.append(fences.begins)
            items.append(fences.item)
            opened = number if fences.begins else opened
        return Scan(lines, code, literal, begins, items, [], opened if fences.open else None)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line) + 1)
    starts[-1] = len(text)
    parts: List[str] = []
    fences, opened = Fences(), 0
    code, literal, begins, items = ([False] * len(lines) for _ in range(4))
    places: List[Tuple[int, int, bool]] = []
    closing = 0  # the first "-->" from the last place that was asked; the places only grow

    def after_comment(start: int) -> int:
        nonlocal closing
        for short in (">", "->"):  # "<!-->" is a whole comment: what follows it is visible
            if text.startswith(short, start):
                return start + len(short)
        if 0 <= closing < start:
            closing = text.find("-->", start)
        return closing + 3 if closing >= 0 else -1

    leaves: Dict[int, int] = {}  # column: the first line after the last place asked that is left of it

    def same_item(first: int, end: int, base: int) -> bool:
        """Whether the comment from the line ``first`` to the offset ``end`` stays in its list item."""
        line = leaves.get(base, 0)
        if line <= first:
            line = first + 1
        while line < len(lines) and starts[line] < end:
            text = lines[line].expandtabs(4)
            if text.strip() and len(text) - len(text.lstrip(" ")) < base:
                break
            line += 1
        leaves[base] = line
        return line >= len(lines) or starts[line] >= end

    def swallows(start: int, end: int) -> bool:
        """Whether the comment ``text[start:end]`` is a marker that does not end on its line."""
        return bool(MARKER_LIKE.match(text, start)) and text.find("\n", start, end) >= 0

    def drop(start: int, end: int) -> None:
        for found in MARKER_LIKE.finditer(text, start + 4, end):
            line = bisect_right(starts, found.start(), 0, len(lines)) - 1
            places.append((line, found.start() - starts[line], False))
        parts.append("\n" * text.count("\n", start, end))  # each line keeps its number

    number = at = 0
    while number < len(lines):
        fresh = at == starts[number]
        inside = fresh and fences.step(lines[number])
        items[number] = items[number] or fresh and fences.item
        if inside:
            code[number], begins[number] = True, fences.begins
            opened = number + 1 if fences.begins else opened
            number += 1
            parts.append(text[at:starts[number]])
            at = starts[number]
            continue
        lead = _LEAD.match(text, at).end()  # type: ignore[union-attr]  # it matches nothing too
        if fresh and fences.literal:
            literal[number] = True
            number += 1
            parts.append(text[at:starts[number]])
            at = starts[number]
            continue
        if text.startswith("<!--", lead) and not (fresh and fences.deep):
            end = after_comment(lead + 4)
            if end >= 0 and not swallows(lead, end) and same_item(number, end, fences.base):
                places.append((number, lead - starts[number], fresh and fences.base == 0))
                parts.append(text[at:lead])
                drop(lead, end)
                at = end
                number = bisect_right(starts, at, 0, len(lines)) - 1
                if at == len(text):
                    break
                continue
        last = number + 1
        if not _SINGLE.match(lines[number]):
            while last < len(lines) and not _BREAK.match(lines[last]):
                fences.step(lines[last])
                items[last], literal[last] = fences.item, fences.literal
                last += 1
        stop = starts[last]
        spans = None
        look = at
        while True:
            token = _TOKEN.search(text, look, stop)
            if token is None:
                break
            look = token.end()
            if token.group(0)[0] == "`":
                spans = spans or _Spans(text, at, stop)
                end = spans.end(token.start(), look - token.start())
                look = end if end >= 0 else look
            elif token.group(0) == "<!--":
                end = after_comment(look)
                whole = 0 <= end <= stop and not swallows(token.start(), end)
                line = bisect_right(starts, token.start(), 0, len(lines)) - 1
                if (whole or MARKER_LIKE.match(text, token.start())) and not _QUOTE.match(lines[line]):
                    places.append((line, token.start() - starts[line], False))
                if whole:
                    parts.append(text[at:token.start()])
                    drop(token.start(), end)
                    at = look = end
        parts.append(text[at:stop])
        number, at = last, stop
    return Scan("".join(parts).split("\n"), code, literal, begins, items, places, opened if fences.open else None)
