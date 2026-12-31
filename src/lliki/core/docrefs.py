"""Mechanical reads of maintained Markdown: repository path references, unticked
checkboxes and decision supersession (TASK-099).

Shared by ``lliki doctor`` (warnings) and the lifecycle completion advisory.
Everything here is a heuristic over text: it never rewrites a file, and a
reference it cannot check with confidence is skipped rather than reported.
Behaviour mismatches between a document and the code are not detectable here.
"""
from __future__ import annotations

import re
from typing import Dict, Iterator, List, Optional, Tuple
from urllib.parse import unquote

from .search import says_superseded

_FENCE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")
_SPAN = re.compile(r"`([^`\n]+)`")
# A code span of any backtick length; an escaped backtick opens none.
_CODE_SPAN = re.compile(r"(?<![`\\])(`+)(?!`).+?(?<!`)\1(?!`)", re.DOTALL)
# Lines that end a paragraph before them, and with it an open code span.
_BLOCK_START = re.compile(r"^[ \t]*(?:$|[-*+][ \t]|\d+[.)][ \t]|#{1,6}[ \t]|\||<!--)")
_ONE_LINE_BLOCK = re.compile(r"^[ \t]*(?:$|#{1,6}[ \t]|<!--.*-->)", re.DOTALL)  # matched against single lines
# ``[text](target)``, ``[text](<target with spaces>)`` and ``[text](target "title")``.
# A plain destination stops at any parenthesis, space or angle bracket, so a line
# with no closing parenthesis stays linear to scan. A destination with parentheses
# is not read (missed, never wrongly reported).
_LINK = re.compile(
    r"\]\(\s*(?:<(?P<angle>[^<>\n]*)>|(?P<plain>[^()\s<>]+))(?:\s+[\"'][^\"']*[\"'])?\s*\)"
)
# A URI scheme such as ``https:``, ``mailto:`` or a Windows drive letter.
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
# A line that presents a path as an example or as history is not a claim about the
# current repository.
_EXAMPLE = re.compile(
    r"\b(?:e\.g\.|for example|such as|example|eg|legacy|retired|renamed|formerly|former|migrat\w*|"
    r"previously|superseded|removed|does not|do not|never|must not)\b",
    re.IGNORECASE,
)
_PLACEHOLDER = re.compile(r"[<>{}\[\]*?$|~]|\.\.\.|\bX{2,}\b|\bN{2,}\b|path/to|\bNNN\b")
_KNOWN_EXTENSIONS = (
    ".py", ".md", ".json", ".toml", ".yml", ".yaml", ".txt", ".cfg", ".ini", ".sh", ".ps1",
    ".css", ".js", ".html", ".svg", ".png", ".csv",
)
# Generated, local or intentionally absent: never reported as missing.
# Local, generated, optional or created only in user repositories by lliki integrations.
_NEVER_CHECKED = (
    ".git", ".lliki", ".lliki-state", "wiki/raw", "wiki/templates", "wiki/.obsidian",
    "wiki/tasks/scratchpad.md", "wiki/tasks/.backup", ".claude", ".github/copilot-instructions.md",
)
# Usual top-level folders of a project: a path under one of them is checked even when
# the folder itself is gone (a removed ``src/`` is the stale case worth reporting).
_COMMON_ROOTS = frozenset({
    "src", "lib", "include", "bin", "tests", "test", "scripts", "docs", "doc", "wiki", "examples",
    "packaging", "assets", "config", "configs", ".github", "cmd", "pkg", "internal", "app",
})
_CHECKBOX = re.compile(r"^\s*[-*][ \t]+\[ \]")
_DECISION_HEADING = re.compile(r"^##[ \t]+(DEC-\d+)\b", re.MULTILINE)
# Only the statement forms are claims. The infinitive, -ing form, past and
# imperative "replace"/"supersede" are ordinary prose.
_REPLACE_VERB = re.compile(r"\b(?:supersedes|replaces)\b", re.IGNORECASE)
# A claim is an allowlist: the subject of the verb must be "it", "this"/"the"
# plus at most two words, one decision id, or absent (the clause begins with the
# verb, optionally after a plain adverb), with a few plain adverbs between. A
# subject naming a rejected, proposed or old thing is silent.
_SUBJECT_HEAD = re.compile(
    r"\s*[`*_'\"]*(?:(?P<word>it|this(?:\s+[A-Za-z][A-Za-z0-9-]*){0,2}"
    r"|the(?:\s+[A-Za-z][A-Za-z0-9-]*){1,2})\b"
    r"|(?:\[)?(?P<id>DEC-\d+)(?:\])?(?:\([^)\n]*\))?)",
    re.IGNORECASE,
)
_REJECT_SUBJECT = re.compile(r"\b(?:rejected|proposed|old)\b", re.IGNORECASE)
# Words allowed between the subject and the verb: plain adverbs, plus the
# negating or limiting ones that rule 3 rejects.
_SUBJECT_TRAIL_WORDS = frozenset({
    "also", "therefore", "now", "then", "still", "just", "not", "never", "hardly",
    "rarely", "no", "longer", "only",
})
_VERB_NEGATION = re.compile(r"\b(?:not|never|hardly|rarely|no\s+longer|only)\b", re.IGNORECASE)
_COORD_NEGATION = re.compile(
    r"\b(?:not|never|hardly|rarely|no\s+longer|only|neither|nobody|nothing|none|no)\b"
    r"(?:\s+[^\s,;:.]+){0,1}\s*\Z",
    re.IGNORECASE,
)
# A main clause, not a condition, question, relative clause, quotation or option.
_SUBORDINATE = re.compile(
    r"\b(?:if|unless|until|when|whenever|once|after|before|should|as\s+soon\s+as|in\s+case|"
    r"whether|whoever|whatever|whichever|wherever|what|that|which|who|whom|whose|"
    r"because|since|while|though|although|as\s+if|so\s+that)\b",
    re.IGNORECASE,
)
_OPTION = re.compile(
    r"\b(?:rejected|open\s+question|open\s+option|proposed\s+option|alternative)\b"
    r"|\boption\s+[A-Za-z0-9]+\s*:",
    re.IGNORECASE,
)
_NEGATED_CLAUSE = re.compile(r"\s*(?:nothing|none|no|not|neither)\b", re.IGNORECASE)
_NEGATED_TARGET = re.compile(r"\b(?:not|no|never|neither|nor)\b[\s*_`'\"]*\Z", re.IGNORECASE)
_CLAUSE_NEGATION = re.compile(r"\b(?:not|no|never|nothing|none|neither|nor)\b", re.IGNORECASE)
# A target followed directly by "nowhere" is not a replacement (a small rule).
_LIMIT_AFTER = re.compile(r"nowhere\b", re.IGNORECASE)
_FIELD_PREFIX = re.compile(
    r"[ \t]*(?:[-*+][ \t]+)?(?:#{1,6}[ \t]+)?(?:\*\*[^*\n]+:\*\*[ \t]*)?")
_SEPARATOR = re.compile(r"[,;:]|\b(?:and|or|nor|but)\b", re.IGNORECASE)
# "replaces" is a claim only with the decision id as its direct object: either
# "replaces DEC-001" (a run of ids) or "replaces parts (...) of DEC-001".
_PARTS_WORD = re.compile(r"(?:only\s+)?(?:the\s+)?parts?\b", re.IGNORECASE)
_PARTS_OF_ID = re.compile(r"\bof\s+[`*_'\"]*(?:\[)?(DEC-\d+)\b", re.IGNORECASE)
_DEC_ID = re.compile(r"\bDEC-\d+\b")
_ID_AT = re.compile(r"DEC-\d+\b")
_JOIN_AT = re.compile(r",|\band\b|&|/", re.IGNORECASE)
# A dot in one of these does not end the sentence that names the target.
_ABBREVIATIONS = ("e.g.", "i.e.", "etc.", "vs.", "cf.", "al.", "fig.", "no.", "resp.", "approx.")
_LOOKBACK = 200
_MARKS = str.maketrans(dict.fromkeys("*_`'\" \t\r\n", " "))
_STATUS_LINE = re.compile(r"^-[ \t]+\*\*Status:\*\*[ \t]*(.*)$", re.MULTILINE)


def _outside_fences(text: str, *, gap: bool = False) -> Iterator[str]:
    """Lines outside fenced code blocks (``` or ~~~), fences themselves excluded; with
    ``gap`` an empty line stands for each block."""
    fence: Optional[Tuple[str, int]] = None
    for line in text.splitlines():
        match = _FENCE.match(line)
        if fence is not None:
            if match and match.group(1)[0] == fence[0] and len(match.group(1)) >= fence[1] \
                    and line.strip().strip(fence[0]) == "":
                fence = None
            continue
        if match:
            fence = (match.group(1)[0], len(match.group(1)))
            if gap:
                yield ""
            continue
        yield line


def _outside_code(text: str) -> Iterator[str]:
    """Lines outside fenced code, without their inline code. A code span can go over
    several lines of one paragraph, never past its end."""
    block: List[str] = []

    def flush() -> Iterator[str]:
        joined = "\n".join(block)
        block.clear()
        yield from _CODE_SPAN.sub(lambda span: " " + "\n" * span.group(0).count("\n"), joined).split("\n")

    for line in _outside_fences(text, gap=True):
        if block and _BLOCK_START.match(line):
            yield from flush()
        block.append(line)
        if _ONE_LINE_BLOCK.match(line):
            yield from flush()
    if block:
        yield from flush()


def _candidate(raw: str) -> Optional[str]:
    """A repository-relative path or ``None`` when the text is not one we check."""
    value = raw.strip().split("#", 1)[0]
    if not value or any(ch.isspace() for ch in value) or "://" in value:
        return None
    if value.startswith(("/", "~", "#", "..", "-", "mailto:")) or _PLACEHOLDER.search(value):
        return None
    if "/" not in value and not value.endswith(_KNOWN_EXTENSIONS):
        return None
    return value.rstrip("/") if value.endswith("/") and value.rstrip("/") else value


def _link_target(match: "re.Match[str]") -> str:
    """The destination of a :data:`_LINK` match, without its angle brackets."""
    angle = match.group("angle")
    return angle if angle is not None else match.group("plain")


def _strip_comments(text: str) -> str:
    """Remove HTML comments in linear time, keeping their line breaks. An unclosed
    comment stays as written, like :data:`_HTML_COMMENT`."""
    if "<!--" not in text:
        return text
    parts: List[str] = []
    position = 0
    while True:
        start = text.find("<!--", position)
        if start == -1:
            parts.append(text[position:])
            break
        end = text.find("-->", start + 4)
        if end == -1:
            parts.append(text[position:])
            break
        parts.append(text[position:start])
        parts.append("\n" * text.count("\n", start, end + 3))
        position = end + 3
    return "".join(parts)


def _relative_candidate(raw: str) -> Optional[str]:
    """A relative Markdown link destination, or ``None`` when we do not check it.

    The anchor and the query are removed and ``%20`` is decoded. Web, mail and other
    URI-scheme targets, absolute paths, placeholders and a bare word with no folder
    and no dot (which may be a placeholder such as ``target``) are skipped."""
    value = raw.strip().split("#", 1)[0].split("?", 1)[0]
    if not value or value.startswith(("/", "\\", "~", "#")):
        return None
    if "://" in value or _SCHEME.match(value) or _PLACEHOLDER.search(value):
        return None
    decoded = unquote(value)
    if not decoded or any(ch in decoded for ch in "\x00\r\n\t\\"):
        return None
    if "/" not in decoded and "." not in decoded:
        return None
    return decoded


def relative_links(text: str) -> List[str]:
    """Relative Markdown link targets of a document, in first-seen order, ready to
    resolve from the document's own folder. Only ordinary inline links and images
    (``[text](target)``, ``![alt](target)``) count.

    Fenced code, inline code spans, HTML comments, lines indented by four spaces or a
    tab, lines that present an example or history, placeholders, web and mail links
    and pure anchors are skipped. Each returned target has its anchor and query
    removed and ``%20`` decoded; the caller decides whether it stays inside the
    repository. Reference-style links and a destination with parentheses are not
    read."""
    if "](" not in text:
        return []
    found: List[str] = []
    for line in _outside_code(_strip_comments(text)):
        if line.startswith(("    ", "\t")):  # indented code, also a fence in a list step
            continue
        if _EXAMPLE.search(line):
            continue
        for match in _LINK.finditer(line):
            target = _relative_candidate(_link_target(match))
            if target is not None and target not in found:
                found.append(target)
    return found


def path_references(text: str, top_level: "set[str]") -> List[Tuple[str, bool]]:
    """Paths a maintained document names, in first-seen order, as ``(path, is_link)``.
    Inline code spans are repository-relative; Markdown link targets are relative to
    the document's own folder (``is_link`` is True), so callers resolve them there.

    Only inline code spans and Markdown link targets count. Fenced code, lines
    that say "example" or "e.g.", placeholders (``<x>``, ``{x}``, globs, ``...``,
    ``XXX``, ``path/to``), URLs, absolute and ``..`` paths are skipped. A value
    is checked only when its first segment exists at the repository root or is a
    usual project folder, so words such as ``and/or`` are not taken for paths."""
    seen: List[Tuple[str, bool]] = []
    for line in _outside_fences(text):
        if _EXAMPLE.search(line):
            continue
        links = [_link_target(match) for match in _LINK.finditer(line)]
        for raw, is_link in [(item, False) for item in _SPAN.findall(line)] + [(item, True) for item in links]:
            value = _candidate(raw)
            if value is None or any(value == known for known, _ in seen):
                continue
            first = value.split("/", 1)[0]
            if first not in top_level and first not in _COMMON_ROOTS:
                continue
            seen.append((value, is_link))
    return seen


def is_never_checked(path: str) -> bool:
    return any(path == item or path.startswith(item + "/") for item in _NEVER_CHECKED)


def unticked_checkboxes(text: str) -> int:
    """Count of ``- [ ]`` items outside fenced code."""
    return sum(1 for line in _outside_fences(text) if _CHECKBOX.match(line))


WHY_NOT = re.compile(r"\bwhy not:[ \t]*\S", re.IGNORECASE)
OPTION_SEPARATOR = "; "
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_OPTIONS_FIELD = re.compile(
    r"^-[ \t]+\*\*Options considered:\*\*[ \t]*(.*?)(?=^-[ \t]+\*\*|^[ \t]*$|\Z)", re.MULTILINE | re.DOTALL
)


_BACKED_BY = re.compile(
    r"<!--\s*backed-by:\s*(?P<files>[^;>]+?)\s*;\s*reviewed:\s*(?P<ref>[0-9A-Za-z][0-9A-Za-z._/-]*)\s*-->"
)


def backing_markers(text: str) -> List[Tuple[List[str], str]]:
    """``(files, reviewed_ref)`` for each ``<!-- backed-by: a, b; reviewed: REF -->``
    marker outside fenced and inline code. A marker records that a person checked the statement
    beside it against those files at commit REF; it is not a verification."""
    found: List[Tuple[List[str], str]] = []
    for line in _outside_code(text):
        for match in _BACKED_BY.finditer(line):
            files = [name.strip() for name in match.group("files").split(",") if name.strip()]
            if files:
                found.append((files, match.group("ref")))
    return found


def has_reason(option: str) -> bool:
    """True when a rejected option carries its reason as ``... why not: <reason>``."""
    return WHY_NOT.search(option) is not None


def options_without_reasons(text: str) -> List[Tuple[str, str]]:
    """``(decision, option)`` for options that lack a "why not" reason in decisions
    written in the reasoned format (at least one option in the field has one).
    Entries that never used the format are not reported, so old entries stay quiet."""
    problems: List[Tuple[str, str]] = []
    for new_id, block in _decision_blocks(text).items():
        field = _OPTIONS_FIELD.search(block)
        if field is None:
            continue
        value = " ".join(field.group(1).split())
        if not value or value.upper() == "TBD":
            continue
        items = [item.strip(" .") for item in value.split(OPTION_SEPARATOR) if item.strip(" .")]
        if not any(has_reason(item) for item in items):
            continue
        problems.extend((new_id, item) for item in items if not has_reason(item))
    return problems


def _decision_blocks(text: str) -> "Dict[str, str]":
    """Decision id -> its text. HTML comments (template examples) and fenced code are
    removed first, so neither opens a block or supplies a clause."""
    text = "\n".join(_outside_fences(_HTML_COMMENT.sub("", text)))
    headings = list(_DECISION_HEADING.finditer(text))
    blocks = {}
    for index, match in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        blocks[match.group(1)] = text[match.start():end]
    return blocks


def _mask_inline_code(text: str) -> str:
    """A same-length copy of ``text`` with inline code spans replaced by spaces
    (newlines kept). A verb inside code is not a claim; a DEC id inside code can
    still be a target."""
    chars = list(text)
    offset = 0
    block_start: Optional[int] = None
    last_end = 0
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        if block_start is not None and _BLOCK_START.match(body):
            _blank_code_spans(text, chars, block_start, last_end)
            block_start = None
        if block_start is None:
            block_start = offset
        last_end = offset + len(line)
        if _ONE_LINE_BLOCK.match(body):
            _blank_code_spans(text, chars, block_start, last_end)
            block_start = None
        offset += len(line)
    if block_start is not None:
        _blank_code_spans(text, chars, block_start, len(text))
    return "".join(chars)


def _blank_code_spans(text: str, chars: List[str], start: int, end: int) -> None:
    for match in _CODE_SPAN.finditer(text, start, end):
        for index in range(match.start(), match.end()):
            if text[index] != "\n":
                chars[index] = " "


def _segments(block: str) -> Iterator[Tuple[int, int]]:
    """Character spans of the paragraphs and list items of one decision block.
    A newline inside a paragraph or list item stays in the same span; a blank
    line, heading, new list item or table row starts another."""
    start: Optional[int] = None
    offset = 0
    for line in block.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        if not body.strip():
            if start is not None:
                yield start, offset
                start = None
        elif _BLOCK_START.match(body):
            if start is not None:
                yield start, offset
                start = None
            start = offset
        elif start is None:
            start = offset
        offset += len(line)
    if start is not None:
        yield start, len(block)


def _ends_sentence(block: str, index: int, end: int) -> bool:
    """True when the dot at ``index`` ends a sentence, not an abbreviation or a
    number. The lookback is fixed, so the scan stays linear."""
    nxt = block[index + 1] if index + 1 < end else ""
    if nxt and not (nxt.isspace() or nxt in "\"'”’)]}"):
        return False
    tail = block[max(0, index - 12):index + 1].casefold()
    return not any(tail.endswith(abbreviation) for abbreviation in _ABBREVIATIONS)


def _units(block: str, start: int, end: int) -> Iterator[Tuple[int, int]]:
    """Sentence and clause spans of one paragraph or list item: ``;`` always
    ends a clause, ``.`` ``!`` ``?`` end a sentence (except an abbreviation's
    dot, so "parts (e.g. the limit) of DEC-001" stays together)."""
    unit_start = start
    index = start
    while index < end:
        char = block[index]
        if char == ";" or (char in "!?" or char == "." and _ends_sentence(block, index, end)):
            yield unit_start, index + 1
            unit_start = index + 1
        index += 1
    if unit_start < end:
        yield unit_start, end


def _status_texts(blocks: "Dict[str, str]") -> "Dict[str, str]":
    """Status line of every block, read once each."""
    texts: Dict[str, str] = {}
    for decision_id, block in blocks.items():
        status = _STATUS_LINE.search(block)
        texts[decision_id] = status.group(1).strip() if status else ""
    return texts


def _mask_options(text: str) -> str:
    """Blank the ``Options considered`` field: it is not read at all."""
    chars = list(text)
    for match in _OPTIONS_FIELD.finditer(text):
        for index in range(match.start(), match.end()):
            if text[index] != "\n":
                chars[index] = " "
    return "".join(chars)


def _content_start(block: str, start: int, end: int) -> int:
    """Skip a leading bullet, heading marker or ``**Field:**`` label."""
    match = _FIELD_PREFIX.match(block, start, end)
    return match.end() if match is not None else start


def _trail_ok(text: str, require_token: bool = False) -> bool:
    tokens = text.translate(_MARKS).split()
    if require_token and not tokens:
        return False
    return all(t.casefold() in _SUBJECT_TRAIL_WORDS
               or (t.isalpha() and t.casefold().endswith("ly")) for t in tokens)


def _subject_at(block: str, start: int, end: int) -> "Optional[Tuple[Optional[str], int, bool]]":
    """``(subject_id, subject_start, negated)`` for an allowed subject phrase
    ending at ``end``, or ``None``."""
    head = _SUBJECT_HEAD.match(block, start, end)
    if head is None:
        return None
    if head.group("word") is not None and _REJECT_SUBJECT.search(head.group("word")):
        return None
    if not _trail_ok(block[head.end():end]):
        return None
    return (head.group("id"), head.start(), _VERB_NEGATION.search(block, start, end) is not None)


def _adverb_subject(block: str, start: int, end: int) -> "Optional[Tuple[Optional[str], int, bool]]":
    """A clause without a subject may begin with plain adverbs: "Partly supersedes"."""
    if _VERB_NEGATION.search(block, start, end) is not None:
        return None
    return (None, start, False) if _trail_ok(block[start:end], require_token=True) else None


def _skip_lead(block: str, position: int, end: int) -> int:
    while position < end and block[position] in " \t\r\n":
        position += 1
    for word in ("and", "or", "nor", "but"):
        if block[position:position + len(word)].casefold() == word:
            after = position + len(word)
            if after >= end or not (block[after].isalnum() or block[after] == "_"):
                position = after
                while position < end and block[position] in " \t":
                    position += 1
                break
    return position


def _main_subject(block: str, content_start: int, verb_start: int) -> "Optional[Tuple[Optional[str], int]]":
    """The main clause's subject for a coordinated verb without its own."""
    last = content_start
    for separator in _SEPARATOR.finditer(block, content_start, verb_start):
        head = _SUBJECT_HEAD.match(block, _skip_lead(block, last, separator.start()), separator.start())
        if head is not None and not (head.group("word") and _REJECT_SUBJECT.search(head.group("word"))):
            return (head.group("id"), head.start())
        last = separator.end()
    head = _SUBJECT_HEAD.match(block, _skip_lead(block, last, verb_start), verb_start)
    if head is None or (head.group("word") and _REJECT_SUBJECT.search(head.group("word"))):
        return None
    return (head.group("id"), head.start())


def _coordinated_negation(block: str, content_start: int, separator_start: int) -> bool:
    """A negation just before an ``and``/``or``/comma that governs both verbs,
    as in "never changes or supersedes DEC-001"."""
    start = max(content_start, separator_start - _LOOKBACK)
    return _COORD_NEGATION.search(block, start, separator_start) is not None


def _skip_replace_format(block: str, position: int, end: int) -> int:
    while position < end and block[position] in " \t\r\n`*_'\"":
        position += 1
    return position


def _parse_replace_id(block: str, position: int, end: int) -> "Optional[Tuple[str, int, int]]":
    position = _skip_replace_format(block, position, end)
    if position < end and block[position] == "[":
        position = _skip_replace_format(block, position + 1, end)
    found = _ID_AT.match(block, position, end)
    if found is None:
        return None
    ident = found.group(0)
    ident_end = found.end()
    position = _skip_replace_format(block, ident_end, end)
    if position < end and block[position] == "]":
        position += 1
        if position < end and block[position] == "(":
            line_end = block.find("\n", position + 1, end)
            stop = end if line_end == -1 else line_end
            close = block.find(")", position + 1, stop)
            position = stop if close == -1 else close + 1
    return ident, ident_end, position


def _replaces_targets(block: str, start: int, end: int) -> List[Tuple[str, int]]:
    """Target ids of ``replaces`` only when a decision id is its direct object:
    ``replaces DEC-001``, a joined run, or ``replaces parts (...) of DEC-001``.
    Scanning is linear: no regex quantifier can backtrack over long space."""
    position = _skip_replace_format(block, start, end)
    if position < end and block[position] == ":":
        position = _skip_replace_format(block, position + 1, end)
    parts = _PARTS_WORD.match(block, position, end)
    if parts is not None:
        found = _PARTS_OF_ID.search(block, parts.end(), end)
        return [(found.group(1), found.end(1))] if found is not None else []
    targets: List[Tuple[str, int]] = []
    while True:
        item = _parse_replace_id(block, position, end)
        if item is None:
            break
        ident, ident_end, position = item
        targets.append((ident, ident_end))
        while position < end and block[position] in " \t\r\n":
            position += 1
        join = _JOIN_AT.match(block, position, end)
        if join is None:
            break
        position = join.end()
    return targets


def _limited_target(block: str, ident_end: int, end: int) -> bool:
    """True only when the target is followed directly by ``nowhere``."""
    position = ident_end
    while position < end and block[position] in "*_`\" \t":
        position += 1
    return _LIMIT_AFTER.match(block, position, end) is not None


def unmarked_supersessions(text: str) -> List[Tuple[str, str, str]]:
    """``(superseding, superseded, status_text)`` for every decision that says it
    ``supersedes`` or ``replaces`` DEC-n while DEC-n's Status line does not say
    "superseded". A sentence whose subject is another decision names that one
    (``DEC-003 supersedes DEC-001`` inside DEC-002 is credited to DEC-003).

    A status such as ``Accepted; partly superseded by DEC-049`` counts as marked,
    and a status :func:`lliki.core.search.is_replaced_status` accepts is never
    reported. The check is an allowlist over text: only an allowed subject in a
    main clause, with no negation or limiting word belonging to the verb, counts;
    the ``Options considered`` field is not read, and fenced code, HTML comments,
    a verb in inline code, conditions, questions, option labels and a
    ``replaces`` without a direct decision object are silent, as is a target
    outside the same paragraph or list item."""
    blocks = _decision_blocks(text)
    statuses = _status_texts(blocks)
    problems: List[Tuple[str, str, str]] = []
    for new_id, raw_block in blocks.items():
        block = _mask_options(_mask_inline_code(raw_block))
        for segment_start, segment_end in _segments(block):
            for unit_start, unit_end in _units(block, segment_start, segment_end):
                verbs = list(_REPLACE_VERB.finditer(block, unit_start, unit_end))
                if not verbs:
                    continue
                content_start = _content_start(block, unit_start, unit_end)
                subordinate = [m.start() for m in _SUBORDINATE.finditer(block, content_start, unit_end)]
                options = [m.start() for m in _OPTION.finditer(block, content_start, unit_end)]
                separators = list(_SEPARATOR.finditer(block, content_start, unit_end))
                sub_seen = option_seen = 0
                sep_index = 0
                last_separator = None
                main_subject: Optional[Tuple[Optional[str], int]] = None
                main_subject_done = False
                subjects: List[Optional[Tuple[Optional[str], int, bool, Optional[int]]]] = []
                guarded: List[bool] = []
                for verb in verbs:
                    if verb.start() - content_start > _LOOKBACK:
                        subjects.append(None)
                        guarded.append(False)
                        continue
                    while sub_seen < len(subordinate) and subordinate[sub_seen] < verb.start():
                        sub_seen += 1
                    while option_seen < len(options) and options[option_seen] < verb.start():
                        option_seen += 1
                    guarded.append(sub_seen > 0 or option_seen > 0)
                    while sep_index < len(separators) and separators[sep_index].end() <= verb.start():
                        last_separator = separators[sep_index]
                        sep_index += 1
                    tail_start = last_separator.end() if last_separator is not None else content_start
                    tail = block[tail_start:verb.start()]
                    if tail.strip(" \t\r\n*_`'") == "":
                        if last_separator is None:
                            subject: Optional[Tuple[Optional[str], int, bool]] = (None, tail_start, False)
                            own_start = None
                        elif last_separator.group(0) in ",:":
                            negated = _CLAUSE_NEGATION.search(
                                block, content_start, last_separator.start()) is not None
                            subject = (None, tail_start, negated)
                            own_start = None
                        else:
                            if not main_subject_done:
                                main_subject = _main_subject(block, content_start, verb.start())
                                main_subject_done = True
                            subject = None if main_subject is None else (
                                main_subject[0], main_subject[1],
                                _coordinated_negation(block, content_start, last_separator.start()))
                            own_start = None
                    else:
                        subject = _subject_at(block, tail_start, verb.start())
                        if subject is None:
                            subject = _adverb_subject(block, tail_start, verb.start())
                        own_start = subject[1] if subject is not None else None
                    if subject is not None:
                        subjects.append((subject[0], subject[1], subject[2], own_start))
                    else:
                        subjects.append(None)
                for index, verb in enumerate(verbs):
                    limit = verbs[index + 1].start() if index + 1 < len(verbs) else unit_end
                    if index + 1 < len(verbs):
                        following = subjects[index + 1]
                        if following is not None and following[3] is not None and verb.end() <= following[3] < limit:
                            limit = following[3]
                    current_subject = subjects[index]
                    if (current_subject is None or current_subject[2] or guarded[index]
                            or _NEGATED_CLAUSE.match(block, verb.end(), unit_end)):
                        continue
                    subject_id = current_subject[0]
                    if subject_id is not None and subject_id not in blocks:
                        continue
                    superseding = subject_id if subject_id is not None else new_id
                    if verb.group(0).casefold() == "replaces":
                        targets = _replaces_targets(raw_block, verb.end(), limit)
                    else:
                        targets = []
                        for match in _DEC_ID.finditer(raw_block, verb.end(), limit):
                            if _NEGATED_TARGET.search(raw_block, max(verb.end(), match.start() - 24), match.start()):
                                continue
                            targets.append((match.group(0), match.end()))
                    for target_id, target_end in targets:
                        if target_id == superseding or target_id not in blocks:
                            continue
                        if _limited_target(raw_block, target_end, limit):
                            continue
                        status_text = statuses[target_id]
                        if not says_superseded(status_text):
                            problems.append((superseding, target_id, status_text))
    return sorted(set(problems))
