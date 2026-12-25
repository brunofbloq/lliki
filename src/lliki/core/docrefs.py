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
    "wiki/tasks/scratchpad.md", "wiki/tasks/.backup", ".claude/skills", ".github/copilot-instructions.md",
)
# Usual top-level folders of a project: a path under one of them is checked even when
# the folder itself is gone (a removed ``src/`` is the stale case worth reporting).
_COMMON_ROOTS = frozenset({
    "src", "lib", "include", "bin", "tests", "test", "scripts", "docs", "doc", "wiki", "examples",
    "packaging", "assets", "config", "configs", ".github", "cmd", "pkg", "internal", "app",
})
_CHECKBOX = re.compile(r"^\s*[-*][ \t]+\[ \]")
_DECISION_HEADING = re.compile(r"^##[ \t]+(DEC-\d+)\b", re.MULTILINE)
_SUPERSEDES = re.compile(r"\bsupersedes\b([^.\n]*)", re.IGNORECASE)
_DEC_ID = re.compile(r"\bDEC-\d+\b")
_STATUS_LINE = re.compile(r"^-[ \t]+\*\*Status:\*\*[ \t]*(.*)$", re.MULTILINE)


def _outside_fences(text: str) -> Iterator[str]:
    """Lines outside fenced code blocks (``` or ~~~), fences themselves excluded."""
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
            continue
        yield line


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


def unmarked_supersessions(text: str) -> List[Tuple[str, str, str]]:
    """``(superseding, superseded, status_text)`` for every decision that says it
    ``supersedes DEC-n`` while DEC-n's Status line does not say "superseded".

    A status such as ``Accepted; partly superseded by DEC-049`` counts as marked."""
    text = "\n".join(_outside_fences(text))  # fenced examples neither open blocks nor supply clauses
    headings = list(_DECISION_HEADING.finditer(text))
    blocks = {}
    for index, match in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        blocks[match.group(1)] = text[match.start():end]
    problems: List[Tuple[str, str, str]] = []
    for new_id, block in blocks.items():
        for clause in _SUPERSEDES.finditer(block):
            for target in _DEC_ID.findall(clause.group(1)):
                if target == new_id or target not in blocks:
                    continue
                status = _STATUS_LINE.search(blocks[target])
                status_text = status.group(1).strip() if status else ""
                if "superseded" not in status_text.lower():
                    problems.append((new_id, target, status_text))
    return sorted(set(problems))
