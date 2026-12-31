"""Round-trip-safe, line-based front-matter reading and editing (no YAML library).

Only what lliki needs: read top-level scalar/list values, and set or remove
top-level keys while preserving every other byte (unrelated keys, comments,
ordering, line endings, BOM, body). Shapes that cannot be edited safely
(unrecognised front-matter lines, duplicate keys) raise ``FrontMatterError``
and the caller must not write anything.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Union

Value = Union[str, List[str]]

_OPEN = re.compile(r"\A(\ufeff?)---[ \t]*\r?\n")
_CLOSE = re.compile(r"^---[ \t]*(?:\r?\n|\Z)", re.MULTILINE)
_KEY_LINE = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.\-]*)[ \t]*:(?:[ \t]+(.*))?$")
_BOM = "\ufeff"
# The legacy scalar readers (tasks, indexing, doctor) match front matter with
# this loose pattern and keep naive line parsing. Keep the pattern verbatim so
# the compatibility layer changes BOM recognition only, never parse semantics.
_LEGACY_BLOCK = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)


class FrontMatterError(ValueError):
    """Front matter exists but cannot be edited without risking data loss."""


@dataclass(frozen=True)
class FrontMatter:
    """Location of a front-matter block inside a document text."""

    prefix: str  # BOM, if any
    opening: str  # opening delimiter line including its line break
    block: str  # lines between the delimiters, without the final line break
    sep: str  # line break between the block and the closing delimiter ("" for an empty block)
    closing: str  # closing delimiter line including its line break, if any
    end: int  # offset of the first character after the closing delimiter line
    newline: str

    @property
    def lines(self) -> List[str]:
        return self.block.split(self.newline) if self.block else []


def locate(text: str) -> Optional[FrontMatter]:
    opening = _OPEN.match(text)
    if not opening:
        return None
    start = opening.end()
    closing = _CLOSE.search(text, start)
    if not closing:
        return None
    opening_line = text[len(opening.group(1)):start]
    newline = "\r\n" if opening_line.endswith("\r\n") else "\n"
    raw = text[start:closing.start()]
    sep = ""
    if raw.endswith("\r\n"):
        raw, sep = raw[:-2], "\r\n"
    elif raw.endswith("\n"):
        raw, sep = raw[:-1], "\n"
    return FrontMatter(
        prefix=opening.group(1),
        opening=opening_line,
        block=raw,
        sep=sep,
        closing=text[closing.start():closing.end()],
        end=closing.end(),
        newline=newline,
    )


def split(text: str) -> tuple:
    """``(FrontMatter or None, body)``; the body is everything after the block."""
    front = locate(text)
    if front is None:
        return None, text
    return front, text[front.end:]


def legacy_block(text: str) -> Optional[str]:
    """Front-matter block as the legacy line-based readers see it, or ``None``.

    Compatibility adapter for ``tasks.parse_frontmatter``,
    ``indexing.frontmatter_value`` and ``doctor._frontmatter_data``. It only
    adds UTF-8 BOM recognition: one leading BOM is ignored, so a BOM-prefixed
    document parses exactly like its BOM-free twin (CRLF was already accepted
    by the legacy pattern). Every other legacy behaviour is preserved by the
    callers: empty/unclosed blocks, duplicate-key precedence, inline comments,
    block scalars, quotes and invalid UTF-8 are handled as before.
    """
    if text.startswith(_BOM):
        text = text[len(_BOM):]
    match = _LEGACY_BLOCK.match(text)
    return match.group(1) if match else None


_LINE = re.compile(r"\r\n|\r|\n")
_START = re.compile(r"---[ \t]*(?=[\r\n]|\Z)")
_END = re.compile(r"[\r\n](?:---|\.\.\.)[ \t]*(?=[\r\n]|\Z)")
_BLANK = re.compile(r"(?:\r\n|\r|\n)[ \t]*(?=[\r\n]|\Z)")
_CLEARLY_FALSE = re.compile(r"""(["']?)(false|no|off|0)\1(\s+#.*)?""", re.IGNORECASE)


def is_private(text: str, *, complete: bool = True) -> bool:
    """Whether a document's front matter marks it private. The only reader of that flag (DEC-074).

    In doubt it is private: every ``private`` key, in any case, quoted or indented, whose value is
    not clearly false counts, also when it is empty or repeated. BOMs and blank lines before the
    front matter and any line ending are accepted. Without a closing delimiter the lines up to
    the first blank line count. With ``complete=False`` the text is only the start of a document,
    which is private when its front matter does not end there."""
    text = text.lstrip("\ufeff \t\r\n")
    if not complete and len(text) <= len("---"):
        return True
    if not _START.match(text):
        return False
    end = _END.search(text)
    if not end and not complete:
        return True
    end = end or _BLANK.search(text)
    block = text[3:end.start()] if end else text[3:]
    if "private" not in block.lower():
        return False
    for line in _LINE.split(block):
        key, separator, value = line.partition(":")
        if separator and key.strip().strip("\"'").lower() == "private" and not _CLEARLY_FALSE.fullmatch(value.strip()):
            return True
    return False


def _unquote(raw: str) -> str:
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        inner = raw[1:-1]
        if raw[0] == '"':
            try:
                return json.loads(raw)
            except ValueError:
                return inner
        return inner.replace("''", "'")
    # a trailing YAML comment on an unquoted scalar
    return re.sub(r"\s+#.*$", "", raw)


def _flow_list(raw: str) -> List[str]:
    inner = raw.strip()[1:-1]
    items = []
    for part in re.findall(r'"(?:[^"\\]|\\.)*"|\'(?:[^\']|\'\')*\'|[^,]+', inner):
        value = _unquote(part)
        if value:
            items.append(value)
    return items


def parse(text: str) -> Dict[str, Value]:
    """Top-level keys with scalar or list values (nested mappings are kept as
    raw strings). Never raises: unreadable lines are skipped for reading."""
    front = locate(text)
    if front is None:
        return {}
    data: Dict[str, Value] = {}
    current: Optional[str] = None
    for line in front.lines:
        match = _KEY_LINE.match(line.rstrip("\r"))
        if match:
            key, raw = match.group(1), (match.group(2) or "").strip()
            current = key
            if raw.startswith("[") and raw.endswith("]"):
                data[key] = _flow_list(raw)
            elif raw in {"|", ">", "|-", ">-", "|+", ">+"}:
                data[key] = ""
            else:
                data[key] = _unquote(raw)
            continue
        stripped = line.strip()
        if current and stripped.startswith("- ") and (data.get(current) == "" or isinstance(data.get(current), list)):
            existing = data[current]
            items = existing if isinstance(existing, list) else []
            items.append(_unquote(stripped[2:]))
            data[current] = items
    return data


def scalar(data: Dict[str, Value], key: str) -> str:
    value = data.get(key, "")
    if isinstance(value, list):
        return ", ".join(value)
    return value


def tag_list(data: Dict[str, Value]) -> List[str]:
    value = data.get("tags", [])
    if isinstance(value, str):
        value = [part.strip() for part in value.split(",")]
    return [tag for tag in value if tag]


def quote(value: str) -> str:
    """A YAML double-quoted scalar (JSON string syntax is valid YAML)."""
    return json.dumps(value, ensure_ascii=False)


def _validate_block(lines: List[str]) -> None:
    """Refuse shapes this line-based editor cannot round-trip safely."""
    seen = set()
    for number, line in enumerate(lines, 1):
        text = line.rstrip("\r")
        if not text.strip() or text.lstrip().startswith("#"):
            continue
        if text[0] in " \t" or text.startswith("- ") or text == "-":
            continue  # continuation of the previous key (block scalar, list, nested map)
        match = _KEY_LINE.match(text)
        if not match:
            raise FrontMatterError(f"unsupported front matter on line {number}: {text[:60]!r}")
        key = match.group(1)
        if key in seen:
            raise FrontMatterError(f"duplicate front matter key: {key}")
        seen.add(key)


def _key_spans(lines: List[str]) -> Dict[str, tuple]:
    """``key -> (first line index, one past its last continuation line)``."""
    spans: Dict[str, tuple] = {}
    key: Optional[str] = None
    start = 0
    for index, line in enumerate(lines + [None]):  # sentinel closes the last key
        text = None if line is None else line.rstrip("\r")
        is_key = text is not None and bool(text) and text[0] not in " \t-#" and _KEY_LINE.match(text)
        if text is None or is_key:
            if key is not None:
                end = index
                while end > start + 1 and not lines[end - 1].strip():
                    end -= 1  # trailing blank lines belong to no key
                spans[key] = (start, end)
            if text is not None:
                key, start = _KEY_LINE.match(text).group(1), index
    return spans


def update(text: str, changes: Dict[str, Optional[str]]) -> str:
    """Set (``value`` = already formatted scalar text) or remove (``None``) top-level keys.

    Unrelated lines, comments, key order, line endings and the body are kept
    byte-for-byte. Missing keys are appended at the end of the block. A
    document without front matter gets a new block; its content is untouched.
    """
    front = locate(text)
    if front is None:
        newline = "\r\n" if "\r\n" in text[:4096] else "\n"
        lines = [f"{key}: {value}" for key, value in changes.items() if value is not None]
        if not lines:
            return text
        bom = "\ufeff" if text.startswith("\ufeff") else ""
        body = text[len(bom):]
        block = newline.join(["---", *lines, "---"]) + newline
        separator = "" if body.startswith(("\n", "\r\n")) or not body else newline
        return f"{bom}{block}{separator}{body}"

    lines = front.lines
    _validate_block(lines)
    for key, value in changes.items():
        spans = _key_spans(lines)
        if key in spans:
            start, end = spans[key]
            replacement = [] if value is None else [f"{key}: {value}"]
            lines = lines[:start] + replacement + lines[end:]
        elif value is not None:
            lines.append(f"{key}: {value}")
    block = front.newline.join(lines)
    sep = front.sep or (front.newline if lines else "")
    if not lines:
        sep = ""
    return f"{front.prefix}{front.opening}{block}{sep}{front.closing}{text[front.end:]}"
