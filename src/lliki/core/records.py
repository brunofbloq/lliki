"""Decision and lesson records: ``wiki/decisions.md`` and ``wiki/lessons_learned.md``.

Both files are append-only logs of level-2 entries (``## DEC-012: Title`` and
``## LL-004: Title``) followed by a bullet list of bold labels. This module reads
them (``list``, ``search``, ``show``) and appends new entries with an
automatically allocated id (``new``).

Rules shared by every reader and writer here:

* An entry heading is ``^## DEC-<digits>`` / ``^## LL-<digits>`` outside fenced
  code and outside HTML comments, so the commented template entry at the end of
  a freshly created file is never an entry.
* The next id is ``max(existing numbers) + 1`` (three digits minimum): robust to
  gaps and to entries that are out of order; ids are never reused.
* Allocation and write happen in one read-modify-write under the file lock, so
  concurrent writers get distinct ids. Existing entries are never rewritten:
  every pre-existing byte (including its newline style) is kept and only the
  new entry is appended. Writing never refreshes an index (these files are not
  indexed pages).
* Content is never invented: a field that was not supplied is written as
  ``TBD``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date as _date
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from .. import JSON_SCHEMA_VERSION
from . import docrefs
from . import search as knowledge_search
from .fsutil import atomic_write, file_lock, read_text_exact, safe_join
from .knowledge import KnowledgeDocument, KnowledgeError, Revision, UNSPECIFIED
from .patching import append_block
from .tasks import TaskLookupError, find_task, shared_link

TBD = "TBD"
SHARE_FIELD = "Share learning"
DEFAULT_SEARCH_LIMIT = knowledge_search.DEFAULT_LIMIT
ID_WIDTH = 3

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_LEVEL2 = re.compile(r"^##(?!#)[ \t]+\S")
_FIELD = re.compile(r"^[-*][ \t]+\*\*([^*]+?)\*\*:?[ \t]*(.*)$")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class RecordKind:
    name: str  # "decision"
    plural: str  # "decisions"
    prefix: str  # "DEC"
    path: str  # "wiki/decisions.md"
    labels: Tuple[str, ...]  # field labels in file order (Date first)
    flags: Tuple[Tuple[str, str], ...]  # (field label, CLI flag name) for the one-flag-per-field options

    @property
    def has_status(self) -> bool:
        return "Status" in self.labels

    def heading_pattern(self) -> "re.Pattern[str]":
        return re.compile(rf"^##[ \t]+{self.prefix}-(\d+)\b[ \t]*[:\-\u2013\u2014]?[ \t]*(.*?)[ \t]*$")

    def format_id(self, number: int) -> str:
        return f"{self.prefix}-{number:0{ID_WIDTH}d}"

    def canonical(self, label: str) -> Optional[str]:
        """The field a written label stands for; a trailing parenthetical such as
        ``Decision (user decision)`` still means ``Decision``."""
        base = re.sub(r"\s*\([^)]*\)\s*$", "", label.strip().rstrip(":").strip()).casefold()
        return next((known for known in self.labels if known.casefold() == base), None)


DECISION = RecordKind(
    "decision", "decisions", "DEC", "wiki/decisions.md",
    ("Date", "Status", "Context", "Options considered", "Decision", "Consequences", "Evidence", "Related tasks"),
    (("Status", "status"), ("Context", "context"), ("Options considered", "options"), ("Decision", "decision"),
     ("Consequences", "consequences"), ("Evidence", "evidence")),
)
LESSON = RecordKind(
    "lesson", "lessons", "LL", "wiki/lessons_learned.md",
    ("Date", "Observed behavior", "Root cause", "Resolution", "Prevention", "Evidence", "Related tasks"),
    (("Observed behavior", "observed"), ("Root cause", "root_cause"), ("Resolution", "resolution"),
     ("Prevention", "prevention"), ("Evidence", "evidence")),
)
KINDS: Dict[str, RecordKind] = {DECISION.name: DECISION, LESSON.name: LESSON}
KIND_ALIASES = {"decision": "decision", "decisions": "decision", "lesson": "lesson", "lessons": "lesson"}
# Optional lesson type (TASK-099). Untyped lessons are valid; the type is an extra
# field written after the standard fields, so existing entries are unchanged.
LESSON_TYPE_LABEL = "Type"
LESSON_TYPES = ("pitfall", "failed approach", "confirmed behaviour")
_LESSON_TYPE_ALIASES = {"confirmed behavior": "confirmed behaviour"}
DEFAULT_STATUS = "Accepted"
# Each rejected option carries its reason: "Option — why not: reason" (DEC-054).
OPTION_REASON_FORMAT = "'Option — why not: reason'"


class RecordError(ValueError):
    """Invalid input for a record command (exit code 2)."""


# ------------------------------------------------------------------- scanning

@dataclass
class Scan:
    raw: List[str]  # lines without the trailing "\r"
    visible: List[str]  # comments blanked out; fenced code kept
    structural: List[bool]  # True where a heading may start (outside fenced code and comments)
    ends_in_comment: bool
    ends_in_fence: bool


def scan(text: str) -> Scan:
    """Line classification that ignores HTML comments and fenced code."""
    raw = [line.rstrip("\r") for line in text.lstrip("\ufeff").split("\n")]
    visible: List[str] = []
    structural: List[bool] = []
    in_comment = False
    fence: Optional[Tuple[str, int]] = None
    for line in raw:
        if fence is not None:
            match = _FENCE.match(line)
            if match and match.group(1)[0] == fence[0] and len(match.group(1)) >= fence[1] and not line.strip().strip(fence[0]):
                fence = None
            visible.append(line)
            structural.append(False)
            continue
        pieces: List[str] = []
        rest = line
        while rest:
            if in_comment:
                end = rest.find("-->")
                if end < 0:
                    rest = ""
                    break
                in_comment = False
                rest = rest[end + 3:]
                continue
            start = rest.find("<!--")
            if start < 0:
                pieces.append(rest)
                rest = ""
                break
            pieces.append(rest[:start])
            in_comment = True
            rest = rest[start + 4:]
        text_here = "".join(pieces)
        match = _FENCE.match(text_here)
        if match:
            fence = (match.group(1)[0], len(match.group(1)))
        visible.append(text_here)
        structural.append(not match)
    return Scan(raw, visible, structural, in_comment, fence is not None)


# -------------------------------------------------------------------- entries

@dataclass
class Entry:
    kind: RecordKind
    number: int
    title: str
    start: int  # 0-based index of the heading line
    end: int  # exclusive; trailing blank/commented lines are not part of the entry
    fields: List[Tuple[str, str]]  # (label as written, text)

    @property
    def id(self) -> str:
        return self.kind.format_id(self.number)

    def field(self, label: str) -> str:
        wanted = label.casefold()
        for name, text in self.fields:
            if name.split("(")[0].strip().casefold() == wanted:
                return text
        return ""

    @property
    def date(self) -> str:
        match = _ISO_DATE.search(self.field("Date").split("\n")[0])
        return match.group(0) if match else ""

    @property
    def status(self) -> str:
        return self.field("Status").split("\n")[0].strip()

    @property
    def lesson_type(self) -> str:
        """The known lesson type (one of LESSON_TYPES), or ``""`` when untyped or unknown."""
        try:
            return normalize_lesson_type(self.field(LESSON_TYPE_LABEL).split("\n")[0])
        except RecordError:
            return ""


def normalize_lesson_type(value: str) -> str:
    """``pitfall``, ``failed approach`` or ``confirmed behaviour``; hyphens,
    underscores and US spelling are accepted, case is ignored."""
    folded = re.sub(r"[\s_-]+", " ", value.strip().casefold())
    folded = _LESSON_TYPE_ALIASES.get(folded, folded)
    if folded not in LESSON_TYPES:
        raise RecordError(f"--type must be one of: {', '.join(LESSON_TYPES)} (got {value.strip()!r})")
    return folded


def _parse_fields(lines: Sequence[str]) -> List[Tuple[str, str]]:
    fields: List[Tuple[str, List[str]]] = []
    for line in lines:
        match = _FIELD.match(line)
        if match:
            fields.append((match.group(1).strip().rstrip(":").strip(), [match.group(2).strip()]))
        elif fields:
            fields[-1][1].append(line.strip())
    return [(label, "\n".join(parts).strip()) for label, parts in fields]


def parse_entries(kind: RecordKind, scanned: Scan) -> List[Entry]:
    heading = kind.heading_pattern()
    boundaries = [i for i, line in enumerate(scanned.visible) if scanned.structural[i] and _LEVEL2.match(line)]
    entries: List[Entry] = []
    for index, start in enumerate(boundaries):
        match = heading.match(scanned.visible[start])
        if not match:
            continue
        stop = boundaries[index + 1] if index + 1 < len(boundaries) else len(scanned.visible)
        end = stop
        while end > start + 1 and not scanned.visible[end - 1].strip():
            end -= 1
        entries.append(Entry(kind, int(match.group(1)), match.group(2).strip(), start, end,
                             _parse_fields(scanned.visible[start + 1:end])))
    return sorted(entries, key=lambda entry: (entry.number, entry.start))


def next_number(entries: Sequence[Entry]) -> int:
    return max((entry.number for entry in entries), default=0) + 1


@dataclass
class Loaded:
    kind: RecordKind
    path: Path
    text: str
    scanned: Scan
    entries: List[Entry]


def _kind(name: str) -> RecordKind:
    try:
        return KINDS[KIND_ALIASES[name]]
    except KeyError:
        raise RecordError(f"Unknown record kind: {name!r}; use decision or lesson") from None


def load(root: Path, kind: RecordKind) -> Loaded:
    path = safe_join(root, kind.path, label=f"{kind.name} file")
    if not path.is_file():
        raise FileNotFoundError(f"Missing {kind.path} (run lliki init/update first)")
    text = read_text_exact(path)
    scanned = scan(text)
    return Loaded(kind, path, text, scanned, parse_entries(kind, scanned))


# ----------------------------------------------------------------- list/show

def _status_matches(entry: Entry, wanted: Sequence[str]) -> bool:
    folded = knowledge_search.fold(entry.status)
    return any(folded.startswith(knowledge_search.fold(value.strip())) for value in wanted if value.strip())


def _summary(entry: Entry) -> Dict[str, object]:
    data: Dict[str, object] = {"id": entry.id, "number": entry.number, "title": entry.title, "date": entry.date or None}
    if entry.kind.has_status:
        data["status"] = entry.status or None
    if entry.kind is LESSON and entry.lesson_type:
        data["type"] = entry.lesson_type  # only typed lessons carry the key, so untyped JSON is unchanged
    data["line"] = entry.start + 1
    return data


def list_records(
    root: Path, kind: RecordKind, *, status: Sequence[str] = (), limit: int = 0, lesson_type: Optional[str] = None
) -> Dict[str, object]:
    """Every entry, ascending by numeric id. Read-only. ``status`` (decisions
    only) keeps entries whose Status starts with one of the given words, case
    and accent insensitive; ``lesson_type`` (lessons only) keeps one type;
    ``limit`` 0 means all."""
    if status and not kind.has_status:
        raise RecordError("--status applies to decisions only")
    if lesson_type is not None and kind is not LESSON:
        raise RecordError("--type applies to lessons only")
    wanted_type = normalize_lesson_type(lesson_type) if lesson_type is not None else None
    if limit < 0:
        raise RecordError("--limit must be 0 (all) or positive")
    loaded = load(root, kind)
    entries = [e for e in loaded.entries if not status or _status_matches(e, status)]
    if wanted_type is not None:
        entries = [e for e in entries if e.lesson_type == wanted_type]
    shown = entries if limit == 0 else entries[:limit]
    return {
        "schema_version": JSON_SCHEMA_VERSION,
        "kind": kind.name,
        "location": kind.path,
        "filter": (
            {"status": [s.strip() for s in status if s.strip()]} if kind.has_status
            else ({"type": wanted_type} if kind is LESSON else {})
        ),
        "count": len(entries),
        "returned": len(shown),
        "truncated": len(shown) < len(entries),
        "entries": [_summary(e) for e in shown],
        "warnings": [],
    }


def _find_entry(loaded: Loaded, ref: str) -> Entry:
    kind = loaded.kind
    match = re.fullmatch(r"(?:(DEC|LL|KI)[-_ ]?)?(\d+)", (ref or "").strip(), re.IGNORECASE)
    if not match:
        raise RecordError(f"Give a {kind.name} id such as {kind.format_id(12)}, got {ref!r}")
    if match.group(1) and match.group(1).upper() != kind.prefix:
        raise RecordError(f"{ref!r} is not a {kind.name} id (expected {kind.prefix}-nnn)")
    number = int(match.group(2))
    found = [e for e in loaded.entries if e.number == number]
    if not found:
        raise RecordError(f"No such {kind.name}: {kind.format_id(number)}")
    if len(found) > 1:
        lines = ", ".join(f"line {e.start + 1}" for e in found)
        raise RecordError(f"{kind.format_id(number)} is ambiguous in {kind.path} ({lines}); fix the duplicate heading")
    return found[0]


def show_record(root: Path, kind: RecordKind, ref: str) -> Dict[str, object]:
    loaded = load(root, kind)
    entry = _find_entry(loaded, ref)
    data = _summary(entry)
    data.update(
        schema_version=JSON_SCHEMA_VERSION,
        kind=kind.name,
        path=kind.path,
        fields={label: text for label, text in entry.fields},
        text="\n".join(loaded.scanned.raw[entry.start:entry.end]),
    )
    return data


# --------------------------------------------------------------------- search

def search_records(root: Path, kind: RecordKind, query: str, *, limit: int = DEFAULT_SEARCH_LIMIT) -> Dict[str, object]:
    """Deterministic lexical search limited to the entries of one record file,
    with the scoring and normalization of ``lliki search`` (``core/search.py``).
    Read-only."""
    tokens = knowledge_search.tokenize(query)
    if not tokens:
        raise KnowledgeError("Give at least one search term (letters or digits)")
    if limit < 0:
        raise KnowledgeError("--limit must be 0 (unlimited) or positive")
    phrase = " ".join(tokens)
    loaded = load(root, kind)
    hits: List[Dict[str, object]] = []
    for entry in loaded.entries:
        doc = KnowledgeDocument(
            path=loaded.path,
            rel="",  # the shared file path would match every entry
            scope="decisions" if kind is DECISION else "lessons",
            text="",
            front={"id": entry.id, "status": entry.status},
            title=entry.title,
            tags=[],
            private=False,
            revision=Revision(UNSPECIFIED),
            body_offset=entry.start + 1,
            lines=loaded.scanned.visible[:entry.end],
        )
        scored = knowledge_search.score_document(doc, tokens, phrase)
        if scored is None:
            continue
        score, matched, snippet = scored
        item = _summary(entry)
        item.update(score=score, matched=matched, snippet=snippet)
        if knowledge_search.is_replaced_status(entry.status):
            # KI-007: say so in text and name the ids the Status records after
            # "by" ("" if it names none); _summary carries the status itself.
            item["superseded_by"] = knowledge_search.named_replacement(entry.status, entry.id)
        hits.append(item)
    hits.sort(key=lambda hit: (-int(hit["score"]), int(hit["number"]), int(hit["line"])))
    shown = hits if limit == 0 else hits[:limit]
    return {
        "schema_version": JSON_SCHEMA_VERSION,
        "kind": kind.name,
        "query": query,
        "location": kind.path,
        "total": len(hits),
        "returned": len(shown),
        "truncated": len(shown) < len(hits),
        "results": shown,
        "warnings": [],
    }


# --------------------------------------------------------------------- render

def _one_line(value: str, label: str) -> str:
    text = (value or "").strip()
    if not text or "\n" in text or "\r" in text:
        raise RecordError(f"{label} must be a single non-empty line")
    return text


def _check_text(label: str, text: str) -> None:
    """Refuse content that would change how the rest of the file is read."""
    if "<!--" in text or "-->" in text:
        raise RecordError(f"{label} must not contain HTML comment markers ('<!--' or '-->')")
    probe = scan(text)
    if probe.ends_in_fence:
        raise RecordError(f"{label} contains an unclosed code fence")


def _task_links(root: Path, refs: Sequence[str]) -> str:
    """``[[tasks/<file>]]`` for a task that exists (only the id of a private one), the given text otherwise."""
    parts: List[str] = []
    for ref in refs:
        ref = (ref or "").strip()
        if not ref:
            continue
        if ref.startswith("[["):
            named = re.fullmatch(r"\[\[(?:tasks/)?([^\]|#]+)[^\]]*\]\]", ref)
            try:
                record = find_task(root, named.group(1)) if named else None
            except TaskLookupError:
                record = None
            parts.append(shared_link(record) if record is not None and record.private else ref)
            continue
        try:
            parts.append(shared_link(find_task(root, ref)))
        except TaskLookupError as exc:
            if "ambiguous" in str(exc):
                raise RecordError(str(exc)) from None
            parts.append(ref)
    return ", ".join(parts)


def parse_body(kind: RecordKind, text: str) -> Tuple[Dict[str, str], List[Tuple[str, str]], Dict[str, str]]:
    """Field bullets (``- **Label:** text``, continuation lines allowed) from a
    supplied Markdown body. Returns ``(known fields, unknown fields in order,
    label as written for each known field)``; nothing is dropped. Anything else
    before the first bullet is refused."""
    known: Dict[str, str] = {}
    extras: List[Tuple[str, str]] = []
    written: Dict[str, str] = {}
    current: Optional[Tuple[str, List[str]]] = None  # (label as written, lines)
    finished: List[Tuple[str, List[str]]] = []
    for line in text.split("\n"):
        match = _FIELD.match(line)
        if match:
            if current:
                finished.append(current)
            current = (match.group(1).strip().rstrip(":").strip(), [match.group(2).strip()])
            continue
        if current is None:
            if line.strip():
                raise RecordError(
                    "The supplied body must contain only field bullets such as '- **Context:** ...' "
                    "(give the title with --title; use `lliki doc append` to add a complete entry)"
                )
            continue
        current[1].append(line[2:] if line.startswith("  ") else line)
    if current:
        finished.append(current)
    seen = set()
    for label, lines in finished:
        value = "\n".join(lines).strip()
        canonical = kind.canonical(label)
        key = (canonical or label).casefold()
        if key in seen:
            raise RecordError(f"The supplied body repeats the field {label!r}")
        seen.add(key)
        if canonical:
            known[canonical] = value
            if label != canonical:
                written[canonical] = label
        else:
            extras.append((label, value))
    return known, extras, written


def render_entry(
    kind: RecordKind,
    number: int,
    title: str,
    values: Mapping[str, str],
    extras: Sequence[Tuple[str, str]] = (),
    written: Optional[Mapping[str, str]] = None,
) -> Tuple[str, List[str]]:
    """The entry text (``\\n`` newlines, trailing newline) and the labels left as TBD."""
    lines = [f"## {kind.format_id(number)}: {title}", ""]
    tbd: List[str] = []

    def bullet(label: str, value: str) -> None:
        parts = value.split("\n")
        lines.append(f"- **{label}:** {parts[0]}")
        for extra in parts[1:]:
            lines.append(f"  {extra}" if extra.strip() else "")

    for label in kind.labels:
        value = (values.get(label) or "").strip()
        if not value:
            value = TBD
            tbd.append(label)
        bullet((written or {}).get(label, label), value)
    for label, value in extras:
        bullet(label, value.strip() or TBD)
    return "\n".join(lines) + "\n", tbd


# ---------------------------------------------------------------------- write

def _today() -> _date:
    return _date.today()


def _check_target(loaded: Loaded) -> None:
    if loaded.scanned.ends_in_comment:
        raise RecordError(f"{loaded.kind.path} ends inside an HTML comment; refusing to append (nothing was changed)")
    if loaded.scanned.ends_in_fence:
        raise RecordError(f"{loaded.kind.path} ends inside an unclosed code fence; refusing to append (nothing was changed)")


def _commit(root: Path, kind: RecordKind, build, *, dry_run: bool, used: int = 0) -> Dict[str, object]:
    """Read, allocate, build and write in one critical section. ``build`` gets
    ``(loaded, number)`` and returns ``(entry text, id, title, tbd labels)``. ``used`` is the highest number
    known from elsewhere, for a file whose entries can be deleted."""
    path = safe_join(root, kind.path, label=f"{kind.name} file")

    def run() -> Dict[str, object]:
        loaded = load(root, kind)
        _check_target(loaded)
        number = max(next_number(loaded.entries), used + 1)
        entry_text, ident, title, tbd = build(loaded, number)
        new_text = append_block(loaded.text, entry_text.rstrip("\n"))
        if not dry_run:
            atomic_write(path, new_text)
        return {
            "schema_version": JSON_SCHEMA_VERSION,
            "ok": True,
            "kind": kind.name,
            "id": ident,
            "number": int(ident.rsplit("-", 1)[1]),
            "title": title,
            "path": kind.path,
            "dry_run": dry_run,
            "tbd": tbd,
            "entry": entry_text,
            "warnings": [],
        }

    if dry_run:
        return run()
    with file_lock(path):
        result = run()
    if kind == LESSON:
        project_lessons(root, result)
    return result


def project_lessons(root: Path, result: dict) -> None:
    """The local write has committed. Sharing is a recoverable side effect."""
    from .learning import sync

    try:
        sync(root)
    except (OSError, ValueError, RuntimeError) as exc:
        result["warnings"] = [f"Lesson saved locally. Shared learning failed: {exc}. Retry with lliki learning sync."]


def create_record(
    root: Path,
    kind: RecordKind,
    *,
    title: str,
    values: Optional[Mapping[str, str]] = None,
    body: Optional[str] = None,
    tasks: Sequence[str] = (),
    date: Optional[str] = None,
    dry_run: bool = False,
    share_learning: bool = False,
    lesson_type: Optional[str] = None,
    today: Optional[_date] = None,
    used: int = 0,
) -> Dict[str, object]:
    """Append a new entry with the next id. ``values`` are the per-field flag
    values (field label -> text), ``body`` an optional Markdown body of field
    bullets; explicit ``values``/``tasks``/``date`` win over the body, the body
    over the defaults (today, ``Accepted``). Missing fields are written as TBD."""
    title = _one_line(title, "--title")
    _check_text("--title", title)
    merged: Dict[str, str] = {}
    extras: List[Tuple[str, str]] = []
    written: Dict[str, str] = {}
    if body is not None and body.strip():
        merged, extras, written = parse_body(kind, body)
    if kind == LESSON and any(name.casefold() == SHARE_FIELD.casefold() for name, _ in extras):
        raise RecordError("Use --share-learning to mark a lesson for sharing")
    if share_learning:
        if kind != LESSON:
            raise RecordError("Only lessons can be shared")
        extras.append((SHARE_FIELD, "true"))
    if lesson_type is not None and kind is not LESSON:
        raise RecordError("--type applies to lessons only")
    if kind is LESSON:
        supplied = lesson_type if lesson_type is not None else next(
            (value for name, value in extras if name.casefold() == LESSON_TYPE_LABEL.casefold()), None)
        extras = [(name, value) for name, value in extras if name.casefold() != LESSON_TYPE_LABEL.casefold()]
        if supplied is not None:
            extras.insert(0, (LESSON_TYPE_LABEL, normalize_lesson_type(supplied)))
    for label, value in (values or {}).items():
        if value is not None and str(value).strip():
            merged[label] = str(value).strip()
            written.pop(label, None)  # a flag replaced the body's text, so the plain label is used
    if tasks:
        links = _task_links(root, tasks)
        if links:
            merged["Related tasks"] = links
            written.pop("Related tasks", None)
    if date:
        merged["Date"] = date
        written.pop("Date", None)
    if not merged.get("Date", "").strip():
        merged["Date"] = (today or _today()).isoformat()
    merged["Date"] = _validated_date(merged["Date"])
    if kind.has_status and not merged.get("Status", "").strip():
        merged["Status"] = DEFAULT_STATUS
    if "Status" in merged:
        merged["Status"] = _one_line(merged["Status"], "Status")
    for label, value in list(merged.items()) + extras:
        _check_text(label, value)

    def build(loaded: Loaded, number: int):
        text, tbd = render_entry(kind, number, title, merged, extras, written)
        return text, kind.format_id(number), title, tbd

    return _commit(root, kind, build, dry_run=dry_run, used=used)


def check_options(options: Sequence[str]) -> None:
    """Refuse a rejected option that gives no reason (``decisions new --options``)."""
    options = [option for option in options if option and option.strip()]
    joined = [option.strip() for option in options if docrefs.OPTION_SEPARATOR in option]
    if joined:
        raise RecordError(
            f"A rejected option cannot contain {docrefs.OPTION_SEPARATOR!r} (options are joined with it); "
            f"use a comma or a full stop in the reason. Refused: {'; '.join(joined)}"
        )
    missing = [option.strip() for option in options if not docrefs.has_reason(option)]
    if missing:
        raise RecordError(
            f"Each rejected option needs its reason, written {OPTION_REASON_FORMAT}; nothing was written. "
            f"Missing in: {'; '.join(missing)}"
        )


def _validated_date(value: str) -> str:
    value = value.strip()
    if _ISO_DATE.fullmatch(value):
        try:
            return _date.fromisoformat(value).isoformat()
        except ValueError:
            pass
    raise RecordError(f"Invalid date {value!r}; use YYYY-MM-DD")


def append_entry_text(root: Path, kind: RecordKind, content: str, *, dry_run: bool = False) -> Dict[str, object]:
    """The backward-compatible ``lliki append decision|lesson``: ``content`` is a
    complete entry beginning with ``## ``. A heading without an id of this kind
    receives the next id (``## Title`` becomes ``## DEC-045: Title``); a heading
    whose id already exists in the file is refused; otherwise the entry is
    accepted as written. The body is kept verbatim."""
    content = content.strip()
    if not content.startswith("## "):
        raise RecordError("Entry must begin with a level-2 Markdown heading ('## ')")
    lines = content.split("\n")
    heading = kind.heading_pattern()
    supplied = parse_entries(kind, scan(content))

    def build(loaded: Loaded, number: int):
        taken = {entry.number for entry in loaded.entries}
        clashes = sorted({e.number for e in supplied if e.number in taken})
        if clashes:
            ids = ", ".join(kind.format_id(n) for n in clashes)
            raise RecordError(
                f"{ids} already exists in {kind.path} (ids are never reused); omit the id from the heading "
                f"to receive {kind.format_id(number)} automatically"
            )
        numbers = [e.number for e in supplied]
        if len(numbers) != len(set(numbers)):
            raise RecordError("The supplied entry repeats the same id in more than one heading")
        first = heading.match(lines[0].rstrip())
        if first:
            ident, title = kind.format_id(int(first.group(1))), first.group(2).strip()
            text = content
        else:
            title = lines[0][3:].strip()
            if not title:
                raise RecordError("The entry heading has no title")
            ident = kind.format_id(number)
            text = "\n".join([f"## {ident}: {title}"] + lines[1:])
        return text.rstrip("\n") + "\n", ident, title, []

    return _commit(root, kind, build, dry_run=dry_run)
