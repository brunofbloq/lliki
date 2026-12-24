"""One local, complete Markdown snapshot of explicitly approved lessons."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Optional

from . import config, frontmatter, records
from .fsutil import (
    PathSafetyError,
    atomic_write,
    file_lock,
    is_link_like,
    lock_path_for,
    read_text_exact,
    resolve_alias_components,
    safe_join,
)

_FIELDS = {
    "Observed behavior": "observed_behavior",
    "Root cause": "root_cause",
    "Resolution": "resolution",
    "Prevention": "prevention",
}
_START = "<!-- lliki:shared-learning:start -->"
_END = "<!-- lliki:shared-learning:end -->"
# Conservative rejection of recognizable references, never a secret detector.
_UNSAFE = re.compile(
    # A nested bullet inside a value may embed another field (or look like one).
    r"(?m)^[ \t>]*(?:[-*+]|\d+[.)])(?:[ \t]|$)|"
    # Sensitive labels, including parenthetical/bracket qualifiers and emphasis.
    r"^[ \t>]*[*_]*(?:evidence|related[ \t_-]+tasks?|"
    r"private(?:[ \t_-]+(?:content|notes?))?|raw[ \t_-]+sessions?)"
    r"[ \t*_]*(?:\(|\[|:)|"
    r"\[\[|\]\(|[/\\]|<!--|--!?>|\x00|\b(?:file:|data:|mailto:|www\.|bearer\s+|"
    r"(?:[a-z0-9_-]*?(?:password|passwd|secret|token|credentials?|api[_-]?key)|authorization)\s*[:=]|"
    r"gh[pousr]_|github_pat_|AKIA[A-Z0-9]{16}|sk-[a-z0-9]{12,}|BEGIN .*PRIVATE KEY)",
    re.IGNORECASE,
)
_MARKER = re.compile(r"^[-*]\s+\*\*Share learning(?::\*\*|\*\*:)[ \t]+(true|false)[ \t]*$", re.I)
# A record identifier is only structural on a recognized heading; elsewhere it
# means a damaged or unsupported log. Heading/separator lines are similarly
# recognized only at their supported positions.
_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]|$)")
_SETEXT = re.compile(r"^ {0,3}(?:=+|-+)[ \t]*$")
_ORPHAN = re.compile(
    r"^(?:>[ \t]*)?(?:(?:#{1,6}|[-*+]|\d{1,9}[.)])[ \t]*)?[*_]{0,2}(?:LL|DEC)-[0-9]+\b",
    re.I,
)
# A list item or field line belongs to a recognized entry; elsewhere it is a
# dangling fragment of a damaged or unsupported log.
_FIELD_LABELS = "|".join(re.escape(label) for label in (*records.LESSON.labels, records.SHARE_FIELD))
_BULLET = re.compile(r"^[ \t>]*(?:[-*+]|\d+[.)])(?:[ \t]|$)")
_EMPH_FIELD = re.compile(
    rf"^[ \t>]*[*_]{{1,2}}[ \t]*(?:{_FIELD_LABELS})[ \t]*:?[ \t]*[*_]{{1,2}}",
    re.I,
)
_PLAIN_FIELD = re.compile(
    rf"^[ \t>]*(?:{_FIELD_LABELS})[*_]*(?:[ \t]*[(\[:]|[ \t]*$)",
    re.I,
)
_LINK_ERROR = (
    "Shared learning paths must not traverse a symlink or junction "
    "except an ordinary OS alias ancestor such as macOS /var, /tmp or /etc"
)


def select_lessons(text: str) -> list:
    """Return normalized records in numeric order, or reject the entire source."""
    front, body = frontmatter.split(text)
    if front:
        for line in front.lines:
            name, _, value = line.partition(":")
            private = name.strip().strip("\"'").casefold() == "private"
            if private and value.strip().strip("\"'").lower() not in ("false", "no", "0"):
                raise ValueError("Cannot share a private lesson log")
    elif text.lstrip("\ufeff").startswith("---"):
        raise ValueError("Invalid lesson front matter")
    scanned = records.scan(body)
    if scanned.ends_in_comment or scanned.ends_in_fence:
        raise ValueError("Incomplete lesson log")
    entries = records.parse_entries(records.LESSON, scanned)
    starts = {entry.start for entry in entries}
    in_entry = {i for entry in entries for i in range(entry.start, entry.end)}
    first_content = next(
        (i for i, line in enumerate(scanned.visible) if scanned.structural[i] and line.strip()), None
    )
    marked = {}
    for i, line in enumerate(scanned.visible):
        if not scanned.structural[i]:
            continue
        if line.lstrip().startswith(("<<<<<<<", "=======", ">>>>>>>")):
            raise ValueError("Unresolved lesson log conflict")
        if i not in starts:
            if re.match(r"^\s*##(?:[ \t]|$)|^\s*#+\s*LL-", line, re.I):
                raise ValueError("Malformed lesson heading")
            if _ORPHAN.match(line):
                raise ValueError("Orphaned lesson identifier outside a standard entry heading")
            if _SETEXT.match(line):
                raise ValueError("Unsupported lesson log heading or separator")
            heading = _HEADING.match(line)
            if heading and (heading.group(1) != "#" or i != first_content):
                raise ValueError("Unsupported lesson log heading")
        marker = _MARKER.fullmatch(scanned.raw[i])
        if marker and line == scanned.raw[i]:
            marked[i] = marker.group(1).lower()
        elif re.match(r"^\s*[-*]\s*\**share learning\b", line, re.I):
            raise ValueError("Malformed Share learning field")
        if i not in in_entry and not (marker and line == scanned.raw[i]):
            if _BULLET.match(line) or _EMPH_FIELD.match(line) or _PLAIN_FIELD.match(line):
                raise ValueError("Dangling lesson field or bullet outside a standard entry")
    if not entries:
        title = scanned.visible[first_content].strip().casefold() if first_content is not None else ""
        if title != "# lessons learned":
            raise ValueError("Unrecognized or truncated lesson log: expected '# Lessons Learned' or valid entries")

    result = []
    seen = set()
    for entry in entries:
        if entry.number == 0 or entry.id in seen or not entry.title:
            raise ValueError(f"Duplicate or incomplete lesson {entry.id}")
        seen.add(entry.id)
        flags = [marked.pop(i) for i in range(entry.start + 1, entry.end) if i in marked]
        if not flags:
            continue
        if len(flags) != 1:
            raise ValueError(f"Conflicting sharing fields in {entry.id}")
        if flags[0] == "false":
            continue
        lines = scanned.visible[entry.start + 1:entry.end]
        if not all(scanned.structural[entry.start + 1:entry.end]):
            raise ValueError(f"Generalize fenced examples before sharing {entry.id}")
        values, extras, written = records.parse_body(records.LESSON, "\n".join(lines))
        if any(label in _FIELDS and name.casefold() != label.casefold() for label, name in written.items()):
            raise ValueError(f"Use unqualified shared field labels in {entry.id}")
        extra_fields = {label.casefold(): value.casefold() for label, value in extras}
        if "private" in extra_fields:
            raise ValueError(f"Private lesson {entry.id}")
        if extra_fields.get(records.SHARE_FIELD.casefold()) != "true":
            raise ValueError(f"Invalid sharing field in {entry.id}")
        item = {"lesson_id": entry.id, "title": entry.title}
        for label, key in _FIELDS.items():
            value = values.get(label)
            if value and value != records.TBD:
                item[key] = value
        if any(_UNSAFE.search(value) for value in item.values()):
            raise ValueError(f"Unsafe reference or credential in {entry.id}")
        result.append(item)
    if marked:
        raise ValueError("Sharing field outside a lesson")
    return result


def render(project_id: str, items: list) -> str:
    lines = [_START, "schema_version: 1", f"project_id: {project_id}"]
    for item in items:
        lines.extend(["", f"## {item['lesson_id']}"])
        for key in ("title", *_FIELDS.values()):
            if key in item:
                lines.append(f"- {key}: {json.dumps(item[key], ensure_ascii=False)}")
    return "\n".join([*lines, "", _END, ""])


def _validate_existing(text: str, project_id: str) -> None:
    """Only replace a canonical v1 snapshot for this project, never a partial file."""
    items = []
    previous = 0
    for line in text.split("\n")[3:]:
        heading = re.fullmatch(r"## LL-([0-9]+)", line)
        if heading:
            number = int(heading.group(1))
            if number <= previous:
                raise ValueError("Conflicting shared lesson IDs")
            items.append({"lesson_id": records.LESSON.format_id(number)})
            previous = number
        elif items and line.startswith("- "):
            key, _, encoded = line[2:].partition(": ")
            value = json.loads(encoded)
            if not isinstance(value, str) or not value or key in items[-1]:
                raise ValueError("Invalid shared lesson field")
            items[-1][key] = value
    if any("title" not in item for item in items) or text != render(project_id, items):
        raise ValueError("Refusing to overwrite an unmanaged, malformed or unsupported shared snapshot")


def sync_report(root: Path) -> Optional[dict]:
    """Reconcile the shared snapshot and report ``{"path", "changed"}``; None when unconfigured."""
    target = config.learning_target(root)
    if target is None:
        return None
    # Only ordinary OS/anchor aliases (the path to home or the temporary
    # directory, or well-known OS alias roots such as macOS /var -> /private/var,
    # /tmp -> /private/tmp and /etc -> /private/etc) may be resolved. Refuse
    # every other link, including links at or below the configured directory,
    # inside the repository, or sibling aliases.
    if is_link_like(target.parent) or is_link_like(target) or is_link_like(lock_path_for(target)):
        raise ValueError(_LINK_ERROR)
    try:
        checked = resolve_alias_components(target, boundary=root)
    except PathSafetyError:
        raise ValueError(_LINK_ERROR) from None
    with file_lock(checked):
        source = safe_join(root, records.LESSON.path, label="lesson log")
        if not source.is_file():
            raise ValueError(f"Missing lesson log: {records.LESSON.path}")
        content = render(target.stem, select_lessons(read_text_exact(source)))
        exists = os.path.lexists(checked)
        if exists:
            if is_link_like(checked) or not checked.is_file():
                raise ValueError("Invalid shared learning target")
            old = read_text_exact(checked)
            if old == content:
                return {"path": target, "changed": False}
            _validate_existing(old, target.stem)
        atomic_write(checked, content, exclusive=not exists)
    return {"path": target, "changed": True}


def sync(root: Path) -> Optional[Path]:
    result = sync_report(root)
    return None if result is None else result["path"]
