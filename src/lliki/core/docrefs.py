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

from .search import says_superseded

_FENCE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")
_SPAN = re.compile(r"`([^`\n]+)`")
# A code span of any backtick length; an escaped backtick opens none.
_CODE_SPAN = re.compile(r"(?<![`\\])(`+)(?!`).+?(?<!`)\1(?!`)", re.DOTALL)
# Lines that end a paragraph before them, and with it an open code span.
_BLOCK_START = re.compile(r"^[ \t]*(?:$|[-*+][ \t]|\d+[.)][ \t]|#{1,6}[ \t]|\||<!--)")
_ONE_LINE_BLOCK = re.compile(r"^[ \t]*(?:$|#{1,6}[ \t]|<!--.*-->)", re.DOTALL)  # matched against single lines
_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+[\"'][^\"']*[\"'])?\s*\)")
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
# imperative "replace"/"supersede" are ordinary prose: "Rather than supersede
# DEC-001...", "We considered replacing DEC-001", "Atomic replace of the file".
_REPLACE_VERB = re.compile(r"\b(?:supersedes|replaces)\b", re.IGNORECASE)
# A condition, possibility or negated subject before the verb makes the sentence
# a hypothesis, not a claim. The lookback stops at a clause break or an
# "and"/"but"/"or", so "With no migration, this supersedes DEC-001" and "It does
# not touch files and supersedes DEC-001" stay positive claims.
_GUARD_BEFORE = re.compile(
    r"\b(?:if|unless|when|whenever|whether|may|could|might|should|would|can|will|"
    r"no|none|nobody|nothing|neither|nor|never|not|cannot|can't|don't|doesn't|"
    r"didn't|isn't|aren't|wasn't|weren't|won't|wouldn't|shouldn't)\b",
    re.IGNORECASE,
)
_CLAUSE_CUT = re.compile(r"[,;:.]|\b(?:and|but|or|so|yet)\b", re.IGNORECASE)
_NEGATED_CLAUSE = re.compile(r"\s*(?:nothing|none|no|not|neither)\b", re.IGNORECASE)
# A decision id directly before the verb is the subject that does the replacing:
# "DEC-003 supersedes DEC-001" inside DEC-002 is credited to DEC-003.
_SUBJECT_BEFORE = re.compile(
    r"\b(DEC-\d+)\b[\s*_`'\"]*(?:(?:also|narrowly|partly|fully|still|then|explicitly|only|hereby)\s+)?\Z",
    re.IGNORECASE,
)
# "replaces" is a claim only with the decision id as its direct object: either
# "replaces DEC-001" (a run of ids) or "replaces parts (...) of DEC-001". An id
# after another object ("replaces the cache described in DEC-001") is silent.
_REPLACES_LEAD = re.compile(r"\s*:?\s*")
_REPLACES_ID = re.compile(
    r"\s*[`*_'\"]*(?:\[)?(DEC-\d+)(?:\])?(?:\([^)\n]*\))?[`*_'\"]*", re.IGNORECASE)
_REPLACES_JOIN = re.compile(r"\s*(?:,|&|/|\band\b)\s*", re.IGNORECASE)
_REPLACES_PARTS = re.compile(r"\s*:?\s*[`*_'\"]*(?:only\s+)?(?:the\s+)?parts?\b", re.IGNORECASE)
_PARTS_OF_ID = re.compile(r"\bof\s*[`*_'\"]*(?:\[)?(DEC-\d+)\b", re.IGNORECASE)
# A dot in one of these does not end the sentence that names the target.
_ABBREVIATIONS = ("e.g.", "i.e.", "etc.", "vs.", "cf.", "al.", "fig.", "no.", "resp.", "approx.")
_LOOKBACK = 160
_DEC_ID = re.compile(r"\bDEC-\d+\b")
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
        for raw, is_link in [(item, False) for item in _SPAN.findall(line)] + [(item, True) for item in _LINK.findall(line)]:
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


def _claim_blocks(text: str) -> "Dict[str, str]":
    """Decision blocks with HTML comments and fenced code removed. Inline code
    stays, because a target may be written as ``DEC-001``; ``_mask_inline_code``
    hides a verb written inside code."""
    return _decision_blocks(text)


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


def _guarded_before(block: str, start: int, verb_start: int) -> bool:
    """True when the clause before the verb is a condition, possibility or
    negated subject. A short bounded lookback keeps the scan linear."""
    window_start = max(start, verb_start - _LOOKBACK)
    window = block[window_start:verb_start]
    cut = 0
    for match in _CLAUSE_CUT.finditer(window):
        cut = match.end()
    return _GUARD_BEFORE.search(window[cut:]) is not None


def _replaces_targets(block: str, start: int, end: int) -> List[str]:
    """Target ids of ``replaces`` only when a decision id is its direct object:
    ``replaces DEC-001``, a joined run, or ``replaces parts (...) of DEC-001``."""
    parts = _REPLACES_PARTS.match(block, start, end)
    if parts is not None:
        found = _PARTS_OF_ID.search(block, parts.end(), end)
        return [found.group(1)] if found is not None else []
    position = start
    lead = _REPLACES_LEAD.match(block, position, end)
    if lead is not None:
        position = lead.end()
    targets: List[str] = []
    while True:
        item = _REPLACES_ID.match(block, position, end)
        if item is None:
            break
        targets.append(item.group(1))
        position = item.end()
        join = _REPLACES_JOIN.match(block, position, end)
        if join is None:
            break
        position = join.end()
    return targets


def unmarked_supersessions(text: str) -> List[Tuple[str, str, str]]:
    """``(superseding, superseded, status_text)`` for every decision that says it
    ``supersedes`` or ``replaces`` DEC-n while DEC-n's Status line does not say
    "superseded". A sentence whose subject is another decision names that one
    (``DEC-003 supersedes DEC-001`` inside DEC-002 is credited to DEC-003).

    A status such as ``Accepted; partly superseded by DEC-049`` counts as marked,
    and a status :func:`lliki.core.search.is_replaced_status` accepts is never
    reported. Fenced code, HTML comments and inline code that holds a verb are not
    read, as are negated mentions, conditions, possibilities, a ``replaces`` with
    another direct object, and a target outside the same paragraph or list item."""
    blocks = _claim_blocks(text)
    statuses = _status_texts(blocks)
    problems: List[Tuple[str, str, str]] = []
    for new_id, raw_block in blocks.items():
        block = _mask_inline_code(raw_block)
        for segment_start, segment_end in _segments(block):
            for unit_start, unit_end in _units(block, segment_start, segment_end):
                verbs = list(_REPLACE_VERB.finditer(block, unit_start, unit_end))
                if not verbs:
                    continue
                subjects: List[Optional[Tuple[str, int]]] = []
                for verb in verbs:
                    matched = _SUBJECT_BEFORE.search(
                        raw_block, max(unit_start, verb.start() - _LOOKBACK), verb.start())
                    subjects.append((matched.group(1), matched.start()) if matched else None)
                for index, verb in enumerate(verbs):
                    if _guarded_before(block, unit_start, verb.start()):
                        continue
                    if _NEGATED_CLAUSE.match(block, verb.end(), unit_end):
                        continue
                    direct = subjects[index]
                    if direct is None and _DEC_ID.search(
                            raw_block, max(unit_start, verb.start() - _LOOKBACK), verb.start()):
                        continue  # another decision id before the verb: silent, never a wrong credit
                    limit = verbs[index + 1].start() if index + 1 < len(verbs) else unit_end
                    following = subjects[index + 1] if index + 1 < len(verbs) else None
                    if following is not None and verb.end() <= following[1] < limit:
                        limit = following[1]  # another claim's subject is not this object
                    superseding = direct[0] if direct is not None else new_id
                    if verb.group(0).casefold() == "replaces":
                        targets = _replaces_targets(raw_block, verb.end(), limit)
                    else:
                        targets = [match.group(0) for match in _DEC_ID.finditer(raw_block, verb.end(), limit)]
                    for target_id in targets:
                        if target_id == superseding or target_id not in blocks:
                            continue
                        status_text = statuses[target_id]
                        if not says_superseded(status_text):
                            problems.append((superseding, target_id, status_text))
    return sorted(set(problems))
