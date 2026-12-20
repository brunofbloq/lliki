from __future__ import annotations

import re
from typing import List, Optional, Tuple

# Safe filesystem primitives live in fsutil/backups; re-exported here so existing
# imports (`from .patching import atomic_write, backup_file`) keep working.
from .backups import backup_file  # noqa: F401
from .fsutil import atomic_write  # noqa: F401

_FENCE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")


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


def _scan(text: str, marker: str) -> Tuple[List[int], bool]:
    """Offsets of ``marker`` standing alone on a line outside fenced code
    blocks, and whether the text ends inside an unclosed fence. A marker that
    is quoted in prose, in inline code or inside a code fence is not a marker."""
    positions: List[int] = []
    fence: Optional[Tuple[str, int]] = None
    offset = 0
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        match = _FENCE.match(body)
        if fence is None:
            if match:
                fence = (match.group(1)[0], len(match.group(1)))
            elif body.strip() == marker:
                positions.append(offset + body.index(marker))
        elif (
            match
            and match.group(1)[0] == fence[0]
            and len(match.group(1)) >= fence[1]
            and body.strip().strip(fence[0]) == ""
        ):
            fence = None
        offset += len(line)
    return positions, fence is not None


def locate_section(text: str, section_id: str, kind: str = "managed") -> Optional[Tuple[int, int]]:
    """Span (start, end) of the single ``section_id`` block, or None when no
    marker is present. Duplicated, unbalanced or reversed markers are ambiguous
    and refused rather than guessed; nothing may be written in that case."""
    start, end = marker_pair(section_id, kind)
    starts, _ = _scan(text, start)
    ends, _ = _scan(text, end)
    if not starts and not ends:
        return None
    if len(starts) != 1 or len(ends) != 1:
        raise ValueError(
            f"Ambiguous {kind} markers for {section_id!r} ({len(starts)} start, {len(ends)} end); "
            "fix or remove the duplicated/unbalanced markers manually, nothing was changed"
        )
    if ends[0] < starts[0]:
        raise ValueError(
            f"Malformed {kind} markers for {section_id!r} (end before start); "
            "fix the markers manually, nothing was changed"
        )
    return starts[0], ends[0] + len(end)


def extract_section(text: str, section_id: str, kind: str = "managed") -> Optional[str]:
    span = locate_section(text, section_id, kind)
    return None if span is None else text[span[0] : span[1]]


def replace_section(existing: str, replacement: str, section_id: str, kind: str = "managed") -> Tuple[str, bool]:
    """Replace only the marked block, in the file's own newline convention.
    No section in ``existing`` -> ``(existing, False)``; malformed/duplicated
    markers raise ValueError and never overwrite anything."""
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
    added."""
    nl = detect_newline(existing)
    block = with_newline(block, nl)
    if _scan(existing, "")[1]:
        raise ValueError("File ends inside an unclosed code fence; refusing to append a managed section there")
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
