"""Mechanical reads of maintained Markdown: repository path references, unticked
checkboxes and decision supersession (TASK-099).

Shared by ``lliki doctor`` (warnings) and the lifecycle completion advisory.
Everything here is a heuristic over text: it never rewrites a file, and a
reference it cannot check with confidence is skipped rather than reported.
Behaviour mismatches between a document and the code are not detectable here.
"""
from __future__ import annotations

import re
from typing import Iterator, List, Optional, Tuple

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
# The clause after "supersedes" ends at a sentence or clause break (. ; or a line end),
# so "supersedes nothing from DEC-001; DEC-001 stays" does not name DEC-001.
_SUPERSEDES = re.compile(r"\bsupersedes\b([^.;\n]*)", re.IGNORECASE)
_CLAUSE_BREAK = re.compile(r"[.;\n]")
_NEGATION = re.compile(r"\b(?:not|no|never|nothing|none|neither|nor)\b", re.IGNORECASE)
_NEGATED_CLAUSE = re.compile(r"^\s*(?:nothing|none|no|not|neither)\b", re.IGNORECASE)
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


def _decision_blocks(text: str) -> "dict[str, str]":
    """Decision id -> its text. HTML comments (template examples) and fenced code are
    removed first, so neither opens a block or supplies a clause."""
    text = "\n".join(_outside_fences(_HTML_COMMENT.sub("", text)))
    headings = list(_DECISION_HEADING.finditer(text))
    blocks = {}
    for index, match in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        blocks[match.group(1)] = text[match.start():end]
    return blocks


def _claims_supersession(block: str, clause: "re.Match[str]") -> bool:
    """False for a negated mention: "supersedes nothing from DEC-n", or a "supersedes"
    inside a sentence that already says not/no/never ("we do not write `supersedes`")."""
    if _NEGATED_CLAUSE.match(clause.group(1)):
        return False
    sentence_start = 0
    for brk in _CLAUSE_BREAK.finditer(block, 0, clause.start()):
        sentence_start = brk.end()
    return _NEGATION.search(block, sentence_start, clause.start()) is None


def unmarked_supersessions(text: str) -> List[Tuple[str, str, str]]:
    """``(superseding, superseded, status_text)`` for every decision that says it
    ``supersedes DEC-n`` while DEC-n's Status line does not say "superseded".

    A status such as ``Accepted; partly superseded by DEC-049`` counts as marked."""
    blocks = _decision_blocks(text)
    problems: List[Tuple[str, str, str]] = []
    for new_id, block in blocks.items():
        for clause in _SUPERSEDES.finditer(block):
            if not _claims_supersession(block, clause):
                continue
            for target in _DEC_ID.findall(clause.group(1)):
                if target == new_id or target not in blocks:
                    continue
                status = _STATUS_LINE.search(blocks[target])
                status_text = status.group(1).strip() if status else ""
                if "superseded" not in status_text.lower():
                    problems.append((new_id, target, status_text))
    return sorted(set(problems))
