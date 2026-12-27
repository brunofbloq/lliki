"""Known issues: ``wiki/tasks/known-issues.md`` (DEC-052, DEC-057).

One list of open issues, as level-2 entries (``## KI-001: Title``) followed by a
bullet list of bold labels. The file is parsed with the scanner of
:mod:`lliki.core.records`, so headings inside fenced code or HTML comments (the
template entry) are never entries. Unlike decisions and lessons the list is not
append-only: a resolved entry is deleted. Reading never changes the file.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import List

from . import records

ISSUE = records.RecordKind(
    "issue", "issues", "KI", "wiki/tasks/known-issues.md",
    ("Found in", "Impact", "Reproduce", "Workaround"),
    (("Impact", "impact"), ("Reproduce", "reproduce"), ("Workaround", "workaround")),
)
_REFERENCE = re.compile(r"\bKI-(\d{1,4})\b")


def references(text: str) -> List[str]:
    """Issue ids named in ``text`` outside fenced code and HTML comments, in order, deduplicated."""
    scanned = records.scan(text)
    found: List[str] = []
    fence = None
    for line in scanned.visible:
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if fence is not None:
            if marker and marker.group(1)[0] == fence[0] and len(marker.group(1)) >= len(fence):
                fence = None
            continue
        if marker:
            fence = marker.group(1)
            continue
        for match in _REFERENCE.finditer(line):
            ident = ISSUE.format_id(int(match.group(1)))
            if ident not in found:
                found.append(ident)
    return found


def read_entries(root: Path) -> List["tuple[records.Entry, str]"]:
    """``(entry, text)`` for every listed issue; empty when the file is missing,
    is not a regular file, or is not readable UTF-8."""
    path = root / ISSUE.path
    if path.is_symlink() or not path.is_file():
        return []
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    scanned = records.scan(text)
    return [(entry, "\n".join(scanned.visible[entry.start:entry.end]).strip("\n"))
            for entry in records.parse_entries(ISSUE, scanned)]
