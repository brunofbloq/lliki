"""Portable, deterministic context export (LLIKI-073 / F10).

``lliki context --task ID`` assembles the knowledge an agent needs to work on a
task and prints it as Markdown or JSON. Nothing here is agent specific, uses
the network, or infers meaning: the selection is a fixed algorithm over the
repository files, so the same repository snapshot gives the same output.

Selection order (each item has a priority; earlier items survive a small token
budget, later ones are reported as omitted):

1. the task document itself;
2. documents named with ``--include`` (explicit request: a ``stale`` document is
   included, with a warning), and an explicitly selected raw session file
   (``--session FILE``) included verbatim as a single ``session`` item labeled
   by basename only. ``-b POINTER`` starts at the line containing the literal
   pointer, or at a 1-based line number when no line contains it. The explicit
   ``--session`` is consent for that file and does not by itself include
   private wiki content;
3. documents the task links to (``[[wikilinks]]``, Markdown links, backticked
   repository paths) and decision, known-issue and lesson ids it mentions
   (``DEC-012``, ``KI-001``, ``LL-003``): automatic selection, so ``stale``
   documents are excluded. Entries come before whole documents: current
   decisions, known issues, lessons, replaced decisions, then documents. A
   link to ``wiki/decisions.md`` or ``wiki/lessons_learned.md`` selects only
   the entries named by id, never the whole log (``--include`` still does);
4. evidence references (shared always; private only with ``--include-private``);
5. repository instructions (``AGENTS.md``, ``CLAUDE.md``);
6. ranked decisions and lessons, then ranked docs: lexical match of the task
   title and tags (fixed weights, see :func:`_rank`), top few per kind.

A fully replaced decision (see :func:`lliki.core.search.is_replaced_status`:
a Status that begins with ``Superseded`` with no whole-word ``in part``,
``partly`` or ``partially`` after it) is never ranked. When the task names it,
one line with its Status is exported
instead of the entry (``compact`` in JSON), so replaced text is not presented
as current (DEC-057).

Ranked selection walks the ``docs`` scope, never ``wiki/notes``. When notes
match the task terms and were not considered, one ``warnings`` notice names the
visible ones and the commands that reach them: a notice only — no note is
exported and no ranking changes (KI-008). A note matches only on its title,
tags and headings, never its body, path or folder, and task tags go through the
common-word list. Every command in the notice works when copied as printed:
one search with ``--limit 0`` finds every named note, or no search is printed
and the export command names the files; with ``--include-private`` both
commands carry the
flag. Without ``--include-private`` a private note is never revealed by the
notice, not by title, path or a count that includes it.

Revision state follows :func:`lliki.core.knowledge.selection_policy`.
Private documents (``private: true``) and ``wiki/raw`` are never included by
default and are reported only as a count, never by name.

Resume metadata (additive JSON keys, absent when not relevant): with
``--include-private`` the export adds ``resume`` (``source`` ``scratchpad`` or
``handover``, and ``summary``/``next_action`` where the source defines a
non-empty section). Scratchpad and local handover text count as local content
and stay out of the default output. With ``--session`` it adds ``session``
(``basename``, ``start_line``, ``pointer``, ``whole_file``), and the Markdown
privacy note says the explicitly selected session file is included verbatim
while private wiki content still needs ``--include-private``; every existing
JSON key is unchanged.

Short export (TASK-140, DEC-079). Three kinds of text are left out for the agent
to read only when it follows the printed command, and everything is named:

* ``AGENTS.md`` and ``CLAUDE.md`` are named, not copied; ``--include-instructions``
  includes their text;
* a decision entry is its id, status, date (when the entry has one), title and
  decision sentence, with the ``lliki decisions show`` command for the full text
  (the TASK-136 short decision form, plus the date in the export);
  ``--include-decision-text`` includes the whole entry. A replaced decision keeps
  its one-line "no longer in force" mark;
* a finished history-only section of the task is skipped and named in one line;
  the rule is defined in ``wiki/docs/TASK_CONTINUITY.md`` and ``--include-history``
  keeps them. A skipped part ends at a task section heading, a part with an open
  checkbox stays, and goal, criteria, blocker, validation and result are never skipped.

The JSON export keeps every key that it had before; ``options`` gains the three flags, an
instructions item gains ``text_included``, a task item with skipped sections gains
``skipped_sections``, and a short decision item gains ``short``,
``decision_status``, ``decision_date``, ``decision_sentence`` and
``full_text_command``.

Token budget: an *estimate*, ``ceil(characters / 4)`` over Unicode characters.
It is stable and dependency free; it makes no claim of matching any model's
tokenizer. ``--max-tokens 0`` disables the budget. When a session is selected
its content is mandatory, optional ranked items are dropped first, and
mandatory context that exceeds the budget refuses the export instead of
truncating it.
"""
from __future__ import annotations

import math
import os
import posixpath
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from . import completion, criteria, frontmatter, issues, patching, records
from .context import SCRATCHPAD_SECTIONS
from .fences import Unread, level_two, outside, scan, unread
from .fsutil import PathSafetyError, read_regular_bytes, read_regular_text, resolve_alias_components
from .indexing import is_private_document
from .knowledge import SCOPES, KnowledgeDocument, discover, selection_policy
from .links import ENDINGS, WIKI_LINK, resolve_wiki_link, visible_text
from .masking import cut
from .patching import TASK_EVIDENCE
from .paths import missing_wiki_warnings, scratchpad_path
from .search import fold, is_replaced_status, tokenize
from .tasks import TaskRecord, canonical_status, find_task, same_task, shown_id

SCHEMA_VERSION = 1
DEFAULT_MAX_TOKENS = 6000
CONTEXT_MAX_TOKENS_ENV = "LLIKI_CONTEXT_MAX_TOKENS"
TOKEN_APPROXIMATION = "ceil(characters / 4); estimate only, not a tokenizer"
MIN_TRUNCATE_TOKENS = 150  # below this remaining budget an item is omitted instead of cut
RANKED_DECISIONS = 4
RANKED_DOCS = 4
MAX_REFERENCES = 40
MAX_LINE = 160
MAX_DECISION_SENTENCE = 200
MAX_EVIDENCE_CONTENT_BYTES = 64 * 1024
# Bounded read guard for one raw session file (multi-MB sessions are normal).
MAX_SESSION_BYTES = 64 * 1024 * 1024
MAX_AMBIGUOUS_LINES = 50

PRIORITY = {
    "task": 0,
    "explicit": 1,
    "linked": 2,
    "evidence": 3,
    "instructions": 4,
    "entry": 5,
    "ranked": 6,
}

# Order inside one priority: entries before documents, replaced decisions last among entries.
_KIND_ORDER = {"decision": 0, "issue": 1, "lesson": 2}
_REPLACED_ORDER = 3
_DOCUMENT_ORDER = 4
_ENTRY_KINDS = frozenset(_KIND_ORDER)
_RECORD_SCOPES = frozenset({"decisions", "lessons"})

_NON_NEGATIVE_INT = re.compile(r"^[0-9]+$")
_MDLINK = re.compile(
    r'\]\(\s*(?:<([^<>\n]+)>|((?:[^()\s<>]|\([^()\s]*\))+))'
    r"""(?:\s+(?:"[^"\n]*"|'[^'\n]*'|\([^()\n]*\)))?\s*\)"""
)
_BACKTICK = re.compile(r"`([^`\n]+)`")
_ENTRY_ID = re.compile(r"\b(DEC|LL)-(\d{1,4})\b")
_STOPWORDS = {
    "with", "from", "that", "this", "into", "over", "task", "work", "wp01", "wp02", "wp03", "wp04", "wp05",
    "wp06", "wp07", "and", "the", "for", "not", "are", "all", "development", "implementation", "feature",
    "support", "command", "commands", "lliki", "wiki", "update", "project", "knowledge",
}
# Words that name a knowledge scope: as task tags they would match every note
# in the folder they name, so the notes notice ignores them too (KI-008).
_SCOPE_WORDS = frozenset(SCOPES) | {"note", "notes", "doc", "docs", "task", "tasks"}
_RESUME_NONE = {"", "none", "none.", "- none", "- none."}
_DECISION_ID = re.compile(r"\bDEC-(\d{1,4})\b")
_HEADING_START = re.compile(r"^(#{1,6})[ \t]+")
_TRAILING_HASHES = re.compile(r"[ \t]+#+[ \t]*$")
_NON_WORD = re.compile(r"[^0-9a-z]+")
_FIELD_BULLET = re.compile(r"^[-*][ \t]+\*\*")
# A heading is history-only when it names something finished (TASK-140, documented in
# wiki/docs/TASK_CONTINUITY.md). The rule is conservative: in doubt the section stays.
# "next" and "another" are not ordinals here, so "Next correction" is exported.
_HISTORY_ORDINALS = frozenset({
    "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth",
    "final", "last",
})
_HISTORY_STARTS = ("repair round", "review round", "review follow up", "correction after",
                   "recheck after", "rebase onto", "rebased onto", "history", "earlier")
# Headings of the task template and the usual task sections. A skipped history part ends
# at any of them, whatever its level, and such a section is never skipped.
_TASK_SECTION_HEADINGS = frozenset({
    "goal", "context", "scope", "out of scope", "acceptance criteria", "criteria", "implementation",
    "validation", "result", "constraints", "allowed paths", "dependencies", "blocker",
    "recorded checks", "completion evidence", "evidence",
})
_OPEN_CHECKBOX = re.compile(r"^[ \t]*(?:[-*+]|[0-9]{1,9}[.)])[ \t]+\[ \]")
MAX_NESTED_NAMES = 3


def _section_heading(words: Sequence[str]) -> bool:
    """True when ``words`` starts with a task section heading as whole words.

    So ``Result (second run)`` and ``Blocker: missing key`` count, while
    ``Results of others`` and ``Blockers removed in 2024`` do not."""
    for safe in _TASK_SECTION_HEADINGS:
        wanted = safe.split(" ")
        if len(words) >= len(wanted) and list(words[:len(wanted)]) == wanted:
            return True
    return False


class ContextError(ValueError):
    """Invalid request (unknown task, private task without opt-in, bad budget)."""


def _private_task(record: TaskRecord) -> ContextError:
    return ContextError(f"{shown_id(record)} is a private task; pass --include-private to export it (local use only)")


def estimate_tokens(text: str) -> int:
    return int(math.ceil(len(text) / 4.0))


def resolve_max_tokens(explicit: Optional[int] = None, environ: Optional[Mapping[str, str]] = None) -> int:
    """Effective budget: ``--max-tokens`` > ``LLIKI_CONTEXT_MAX_TOKENS`` > config > built-in 6000."""
    if explicit is not None:
        return explicit
    env = os.environ if environ is None else environ
    raw = env.get(CONTEXT_MAX_TOKENS_ENV)
    if raw is not None and raw.strip():
        text = raw.strip()
        if not _NON_NEGATIVE_INT.match(text):
            raise ContextError(
                f"{CONTEXT_MAX_TOKENS_ENV} must be a non-negative integer (0 = unlimited); got {raw!r}"
            )
        return int(text)
    from . import config as cfg  # local import keeps the token helpers independent

    try:
        return cfg.load_config()["context"]["max_tokens"]
    except cfg.ConfigError as exc:
        raise ContextError(str(exc)) from exc


@dataclass
class Item:
    kind: str  # task | document | decision | issue | lesson | instructions | evidence | session
    path: str
    title: str
    selection: List[str]  # why it is here (several reasons possible)
    priority: int
    content: str = ""
    id: str = ""
    revision: Dict[str, str] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    score: int = 0
    truncated: bool = False
    tokens: int = 0
    full_tokens: int = 0
    extra: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "kind": self.kind,
            "path": self.path,
            "title": self.title,
            "id": self.id,
            "selection": list(self.selection),
            "score": self.score,
            "revision": dict(self.revision),
            "warnings": list(self.warnings),
            "truncated": self.truncated,
            "tokens": self.tokens,
            "content": self.content,
        }
        data.update(self.extra)
        return data


# ----------------------------------------------------------------- helpers

def _body(doc: KnowledgeDocument) -> str:
    """Document text after the front matter, with ``\\n`` line ends so a CRLF
    and an LF checkout of the same content export identically."""
    block = frontmatter.locate(doc.text)
    return (doc.text[block.end:] if block else doc.text).replace("\r\n", "\n")


def _strip_fences(text: str) -> str:
    return "\n".join(line for _, line in outside(text.split("\n")))


def _revision_dict(doc: KnowledgeDocument) -> Dict[str, str]:
    return doc.revision.as_dict()


# ----------------------------------------------------------- short form (shared)

def one_line(text: str, limit: int = MAX_LINE) -> str:
    """``text`` on one line, without control characters, marked ``[cut]`` when it is cut.

    Shared by the take-over view and the export, so the TASK-136 short decision form
    reads the same in both."""
    text = " ".join("".join(char if char.isprintable() else " " for char in text).split())
    return text if len(text) <= limit else cut(text, limit).rstrip() + " [cut]"


def short_decisions(root: Path, text: str) -> List[Dict[str, Any]]:
    """``{id, title, status}`` of every decision that ``text`` names, by number. An id without an
    entry stays in the list, with ``None`` for title and status (TASK-136)."""
    from . import changesummary  # local import keeps the module import light

    wanted = {int(number) for number in _DECISION_ID.findall(text)}
    try:
        known = {item["id"]: item for item in changesummary._decisions(root, text)}
    except (OSError, ValueError):
        known = {}
    ids = [f"DEC-{number:03d}" for number in sorted(wanted)]
    return [known.get(ident) or {"id": ident, "title": None, "status": None} for ident in ids]


def decision_line(item: Mapping[str, Any]) -> str:
    """The short decision form of TASK-136: id, status, date when known, and title on one line.

    The take-over view gives no ``date``, so its line is unchanged; the export adds it
    (TASK-140) because two conflicting decisions are told apart by their dates."""
    if item.get("title") is None:
        return f"{item['id']}: not found in wiki/decisions.md"
    date = one_line(str(item.get("date") or ""), 40)
    middle = f"[{one_line(item.get('status') or 'no status', 60)}]" + (f" {date}" if date else "")
    return f"{item['id']} {middle} {one_line(item['title'], 100)}"


def decision_sentence(field: str, limit: int = MAX_DECISION_SENTENCE) -> str:
    """One decision's ``Decision`` field on a single line, cut at ``limit`` and marked ``[cut]``."""
    return one_line(field, limit)


def _heading_name(title: str) -> str:
    """Lower-case words of a heading: no punctuation, one space between them."""
    return " ".join(_NON_WORD.sub(" ", title.casefold()).split())


def _history_heading(title: str) -> bool:
    """True when ``title`` names a finished history section (documented in TASK_CONTINUITY.md)."""
    name = _heading_name(title)
    if not name:
        return False
    words = name.split(" ")
    if _section_heading(words):
        return False
    if words[0] in _HISTORY_ORDINALS or words[0].isdigit():
        words = words[1:]
    if len(words) > 1 and words[0] == "review" and words[1].isdigit():
        return True
    text = " ".join(words)
    return any(text == start or text.startswith(start + " ") for start in _HISTORY_STARTS)


def _skip_history(text: str, command: str) -> Tuple[str, List[str]]:
    """Remove history-only sections from a task body and name them in one line at the top.

    A skipped part ends at the next heading of the same or a lower level, or at any task
    section heading whatever its level, compared by the start of the heading; a part with
    an open checkbox stays. Headings nested in a skipped part are named on the same line.
    Returns ``(text, [])`` unchanged when the task has no such section. ``command`` is the
    copyable command that prints the skipped sections again."""
    scanned = records.scan(text)
    lines = scanned.raw
    headings: List[Tuple[int, int, str, str]] = []
    for number, line in enumerate(scanned.visible):
        if not scanned.structural[number]:
            continue
        match = _HEADING_START.match(line)
        if match:
            title = _TRAILING_HASHES.sub("", line[match.end():].strip())
            headings.append((number, len(match.group(1)), title, _heading_name(title)))
    skipped: List[Tuple[int, int, str, str]] = []
    covered = -1
    for index, (number, level, title, _) in enumerate(headings):
        if number < covered or not _history_heading(title):
            continue
        end = len(lines)
        for later, later_level, _, later_name in headings[index + 1:]:
            if later_level <= level or _section_heading(later_name.split(" ")):
                end = later
                break
        if any(_OPEN_CHECKBOX.match(line) for line in lines[number + 1:end]):
            continue
        name = one_line(title, 100)
        nested = [one_line(h_title, 60) for h_number, _, h_title, _ in headings
                  if number < h_number < end]
        label = name
        if nested:
            shown = nested[:MAX_NESTED_NAMES]
            more = f" and {len(nested) - MAX_NESTED_NAMES} more" if len(nested) > MAX_NESTED_NAMES else ""
            label = f"{name} (inside: {', '.join(shown)}{more})"
        skipped.append((number, end, name, label))
        covered = end
    if not skipped:
        return text, []
    dropped: Set[int] = set()
    for start, end, _, _ in skipped:
        dropped.update(range(start, end))
    kept = [line for number, line in enumerate(lines) if number not in dropped]
    names = [name for _, _, name, _ in skipped]
    labels = [label for _, _, _, label in skipped]
    what = "skipped history section" if len(names) == 1 else f"skipped {len(names)} history sections"
    marker = f"[{what}: {'; '.join(labels)}. Full text: {command}]"
    return marker + "\n\n" + "\n".join(kept), names


def _document_item(doc: KnowledgeDocument, reasons: List[str], priority: int, *, kind: str = "document") -> Item:
    return Item(
        kind=kind,
        path=doc.rel,
        title=doc.title,
        selection=reasons,
        priority=priority,
        content=_body(doc).strip("\n"),
        id=doc.doc_id,
        revision=_revision_dict(doc),
    )


def _entries(doc: KnowledgeDocument) -> List[Tuple[str, str, str, str, str, str]]:
    """``(id, heading, text, status, date, decision_field)`` for each ``## DEC-xxx`` /
    ``## LL-xxx`` entry. Headings in fenced code or HTML comments (the template
    entry of a new log) are not entries. ``decision_field`` is the ``Decision``
    field, or the first line of the entry that is not a field bullet."""
    kind = records.DECISION if doc.scope == "decisions" else records.LESSON
    scanned = records.scan(_body(doc))
    found: List[Tuple[str, str, str, str, str, str]] = []
    for entry in records.parse_entries(kind, scanned):
        field = entry.field("Decision").strip()
        if not field:
            field = next((line.strip() for line in scanned.visible[entry.start + 1:entry.end]
                          if line.strip() and not _FIELD_BULLET.match(line.strip())), "")
        text = "\n".join(scanned.visible[entry.start:entry.end]).strip("\n")
        found.append((entry.id, entry.title, text, entry.status, entry.date, field))
    return found


def _is_replaced(status: str) -> bool:
    """True for a fully replaced decision. One rule with search (KI-007):
    ``Accepted; partly superseded by ...``, ``Superseded in part by ...`` and
    the ``partly``/``partially`` wording all stay in force; ``**Superseded**``
    with emphasis counts. See :func:`lliki.core.search.is_replaced_status`."""
    return is_replaced_status(status)


def _sort_key(item: "Item") -> Tuple[int, int, str, str]:
    order = _REPLACED_ORDER if item.extra.get("compact") else _KIND_ORDER.get(item.kind, _DOCUMENT_ORDER)
    return (item.priority, order, item.path, item.id)


def _task_terms(record: TaskRecord, tags: Sequence[str]) -> Tuple[List[str], List[str]]:
    title_terms: List[str] = []
    for token in tokenize(record.title):
        if len(token) >= 4 and token not in _STOPWORDS and not token.isdigit() and token not in title_terms:
            title_terms.append(token)
    tag_terms: List[str] = []
    for tag in tags:
        for token in tokenize(tag):
            if len(token) >= 3 and token not in tag_terms:
                tag_terms.append(token)
    return title_terms, tag_terms


def _rank(title: str, tags: Sequence[str], rel: str, headings: str, body: str,
          title_terms: List[str], tag_terms: List[str]) -> int:
    """Lexical score of a candidate against the task terms (fixed weights).

    Each distinct term scores once per field where it occurs (title 10, tags 6,
    path 5, headings 4) plus one per body occurrence up to 5. A candidate needs
    at least two distinct matching terms, or one matching task tag, to qualify.
    """
    fields = {"title": fold(title), "tags": fold(" ".join(tags)), "path": fold(rel), "headings": fold(headings)}
    weights = {"title": 10, "tags": 6, "path": 5, "headings": 4}
    folded_body = fold(body)
    matched: Set[str] = set()
    tag_hit = False
    score = 0
    for term in title_terms + [t for t in tag_terms if t not in title_terms]:
        hit = False
        for name, value in fields.items():
            if term in value:
                score += weights[name]
                hit = True
        count = folded_body.count(term)
        if count:
            score += min(count, 5)
            hit = True
        if hit:
            matched.add(term)
            if term in tag_terms:
                tag_hit = True
    if len(matched) >= 2 or tag_hit:
        return score
    return 0


def _note_match_terms(doc: KnowledgeDocument, title_terms: List[str], tag_terms: List[str]) -> List[str]:
    """Task terms found in a note's title, tags or headings — never its body,
    path or folder (KI-008): ``wiki/notes/`` is in every path, so matching on
    the path made every task with such a word match every note. Two distinct
    terms qualify, or one matching task tag; task tags are already filtered
    with the ranking's common-word list by the caller."""
    headings = " ".join(
        m.group(1) for m in re.finditer(r"^#{1,6}\s+(.+?)\s*#*\s*$", _strip_fences(_body(doc)), re.MULTILINE)
    )
    fields = (fold(doc.title), fold(" ".join(doc.tags)), fold(headings))
    matched: List[str] = []
    for term in title_terms + [t for t in tag_terms if t not in title_terms]:
        if term not in matched and any(term in value for value in fields):
            matched.append(term)
    if len(matched) >= 2 or any(term in tag_terms for term in matched):
        return matched
    return []


def _resolve_links(root: Path, record: TaskRecord, text: str, known: Dict[str, KnowledgeDocument],
                   hidden: Set[str], warnings: List[str]) -> Tuple[List[str], List[str], int]:
    """Candidate repository paths named by the task text: ``(wiki documents,
    other repository files)``; both repository-relative, posix, deduplicated,
    in order of first appearance."""
    visible = _strip_fences(text)
    raw: List[Tuple[str, str]] = []
    prose = visible_text(visible)
    for match in WIKI_LINK.finditer(prose):
        raw.append(("wikilink", match.group(1).strip()))
    # Selection starts at ]( so nested labels, badges and line breaks work.
    # Require an unambiguous label in prose only when reporting a miss.
    notice_targets = set()
    for label in re.finditer(r"(?<!\w)\[[^\[\]\n]*(?=\]\()", prose):
        destination = _MDLINK.match(prose, label.end())
        if destination:
            notice_targets.add(destination.group())
    for match in _MDLINK.finditer(visible):
        target = match.group(1) or match.group(2)
        kind = "md" if match.group() in notice_targets else "md-silent"
        raw.append((kind, unquote(re.split(r"[?#]", target, 1)[0])))
    for match in _BACKTICK.finditer(visible):
        value = match.group(1).strip()
        if "/" in value and " " not in value and not value.startswith(("-", "http")):
            raw.append(("code", value))
    stems = {Path(rel).stem.lower(): rel for rel in known}
    hidden_paths = {os.path.normcase(rel): rel for rel in hidden}
    hidden_aliases = {}
    for rel in sorted(hidden):
        for alias in (rel, rel.removeprefix("wiki/"), Path(rel).name):
            hidden_aliases[alias.casefold()] = rel
            hidden_aliases[posixpath.splitext(alias)[0].casefold()] = rel
    docs: List[str] = []
    others: List[str] = []
    private: Set[str] = set()
    task_dir = record.path.parent
    resolved_root = root.resolve()
    for kind, value in raw:
        value = re.sub(r":\d+$", "", value.replace("\\", "/"))
        if not value or value.startswith(("//", "~", "#", "-")) or ":" in value or any(
                ord(c) < 32 for c in value):
            continue
        rooted = value.startswith("/")
        value = value.lstrip("/")
        if not value or value.endswith("/"):
            continue
        candidates = []
        if kind == "wikilink":
            prefix = "" if value.startswith("wiki/") else "wiki/"
            candidates += [*(f"{prefix}{value}{ending}" for ending in ENDINGS), f"{prefix}{value}"]
            if value.lower() in stems:
                candidates.append(stems[value.lower()])
        elif kind.startswith("md") and not rooted:
            candidates.append(f"{task_dir.relative_to(root).as_posix()}/{value}")
            if ".." not in value.split("/"):
                candidates.append(value)
        else:
            candidates.append(value)
        candidates = [posixpath.normpath(path) for path in candidates]
        if any(path == ".." or path.startswith("../") for path in candidates):
            continue
        if kind.startswith("md"):
            candidates += [path + ".md" for path in candidates if not Path(path).suffix]
        for candidate in candidates:
            # Classify the destination, never a folder alias that could mask
            # a private document. Do not retry an escaping link as a file.
            try:
                candidate = (resolved_root / candidate).resolve().relative_to(resolved_root).as_posix()
            except (OSError, RuntimeError, ValueError):
                break
            private_path = hidden_paths.get(os.path.normcase(candidate))
            if private_path or candidate.startswith("wiki/raw/"):
                private.add(private_path or candidate)
                break
            if candidate in known:
                if candidate not in docs:
                    docs.append(candidate)
                break
            target = root / candidate
            if "wiki/raw/" in candidate or candidate.startswith(".git/"):
                break
            try:
                is_file = target.is_file() and not target.is_symlink()
            except OSError:
                is_file = False
            if is_file and ".." not in candidate.split("/"):
                if candidate not in others and candidate not in docs:
                    others.append(candidate)
                break
        else:
            aliases = [*candidates, value]
            private_match = next((hidden_aliases[a.casefold()] for a in aliases
                                  if a.casefold() in hidden_aliases), None)
            if private_match:
                private.add(private_match)
                continue
            # Warn only for explicit links, never guesses from inline code.
            if kind in {"code", "md-silent"} or re.fullmatch(r"[A-Za-z]+-\d+", value):
                continue
            if kind == "md" and not Path(value).suffix:
                continue
            if kind == "wikilink" and resolve_wiki_link(root, record.path, value):
                continue
            if any((root / candidate).exists() for candidate in candidates):
                continue
            if kind == "md" and ".." in value.split("/"):
                value = candidates[0]
            warning = f"missing linked file: {value}"
            if warning not in warnings:
                warnings.append(warning)
    return docs, others, len(private)


# ---------------------------------------------------------------- resume

def _resume_section(text: str, heading: str) -> Optional[str]:
    """Body of the first ``## heading`` section, or ``None`` when absent or a placeholder."""
    matches = level_two(text)
    for index, match in enumerate(matches):
        if match.title.lower() != heading.lower():
            continue
        end = matches[index + 1].start if index + 1 < len(matches) else len(text)
        body = text[match.end:end].strip()
        return None if body.lower() in _RESUME_NONE else body
    return None


def _hidden_notes(text: str) -> Dict[str, Unread]:
    """The notes that a code block can hide, by title."""
    read = scan(text, comments=True)
    found = {title: unread(read, title, SCRATCHPAD_SECTIONS) for title in ("Next Action", "Blocker")}
    return {title: hidden for title, hidden in found.items() if hidden}


def _add_resume_sections(data: Dict[str, Any], text: str, warnings: List[str]) -> None:
    hidden = _hidden_notes(text)
    for reason in dict.fromkeys(item.reason for item in hidden.values()):
        names = " and ".join(title.lower() for title, item in hidden.items() if item.reason == reason)
        warnings.append(f"the {names} in the local notes cannot be read for certain: {reason}")
    summary = _resume_section(text, "Current State")
    if summary is not None:
        data["summary"] = summary
    next_action = _resume_section(text, "Next Action")
    if "Next Action" in hidden and (hidden["Next Action"].text or "").lower() not in _RESUME_NONE:
        next_action = hidden["Next Action"].text
    if next_action is not None:
        data["next_action"] = next_action


def _scratchpad_resume(root: Path, active_task: str, scratchpad_rel: Optional[str], warnings: List[str]) -> Optional[Dict[str, Any]]:
    """Summary and next action of the active scratchpad (local content)."""
    try:
        text = read_regular_text(scratchpad_path(root)).replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError):
        return None
    data: Dict[str, Any] = {"source": "scratchpad"}
    if scratchpad_rel:
        data["path"] = scratchpad_rel
    data["active_task"] = active_task
    _add_resume_sections(data, text, warnings)
    return data


def _handover_resume(root: Path, record: TaskRecord, warnings: List[str]) -> Optional[Dict[str, Any]]:
    """Summary and next action of the task's saved local handover snapshot, if any."""
    from . import localstate

    snapshot = localstate.read(root, localstate.HANDOVER, localstate.task_key(record.task_id))
    if not isinstance(snapshot, dict) or snapshot.get("task_id") != record.task_id:
        return None
    if snapshot.get("kind") not in (None, "task") or not isinstance(snapshot.get("scratchpad"), str):
        return None
    data: Dict[str, Any] = {"source": "handover"}
    saved_status = snapshot.get("saved_status")
    if isinstance(saved_status, str) and saved_status:
        data["saved_status"] = canonical_status(saved_status)
    reason = snapshot.get("reason")
    if isinstance(reason, str) and reason:
        data["reason"] = reason
    _add_resume_sections(data, snapshot["scratchpad"].replace("\r\n", "\n"), warnings)
    return data


# ----------------------------------------------------------------- build

@dataclass
class ContextOptions:
    task: Optional[str] = None
    max_tokens: int = DEFAULT_MAX_TOKENS
    include: Sequence[str] = ()
    include_stale: bool = False
    include_private: bool = False
    evidence_content: bool = False
    include_instructions: bool = False
    include_decision_text: bool = False
    include_history: bool = False
    session: Optional[str] = None
    session_start: Optional[str] = None


def _export_command(record: Optional[TaskRecord], options: ContextOptions, flag: str) -> str:
    """A copyable command that prints in full the text this export left out (TASK-140)."""
    parts = ["lliki", "context"]
    if record is not None:
        parts += ["--task", record.task_id]
    parts.append(flag)
    if options.include_private or (record is not None and record.private):
        parts.append("--include-private")
    parts.append("--max-tokens 0")
    return " ".join(parts)


def _short_decision(ident: str, heading: str, status: str, date: str, sentence: str) -> str:
    """The short export of one decision: the TASK-136 line with date, sentence and command."""
    lines = [decision_line({"id": ident, "title": heading, "status": status, "date": date})]
    if sentence:
        lines.append(f"Decision: {sentence}")
    lines.append(f"Full text: lliki decisions show {ident}")
    return "\n".join(lines)


def _session_lines(text: str) -> List[str]:
    """Lines of ``text`` including their trailing ``\\n`` (when present)."""
    lines: List[str] = []
    start = 0
    while start < len(text):
        newline = text.find("\n", start)
        if newline == -1:
            lines.append(text[start:])
            break
        lines.append(text[start:newline + 1])
        start = newline + 1
    return lines


def _select_session_from(text: str, pointer: str, label: str) -> Tuple[str, int]:
    """Slice from the ``-b`` pointer line to EOF, verbatim.

    Precedence: first a literal (case-sensitive) text/ID/UUID search over
    lines; a single match selects that line, several matches are an ambiguity
    error listing the 1-based candidate lines. Only when no line contains the
    pointer is a valid 1-based line number within the file used as fallback.
    """
    if not pointer:
        raise ContextError(f"{label}: -b requires a non-empty prompt id, text or line number")
    lines = _session_lines(text)
    matches = [number for number, line in enumerate(lines, 1) if pointer in line]
    if len(matches) > 1:
        shown = ", ".join(str(number) for number in matches[:MAX_AMBIGUOUS_LINES])
        if len(matches) > MAX_AMBIGUOUS_LINES:
            shown += f", ... ({len(matches)} matching lines total)"
        raise ContextError(
            f"{label}: pointer {pointer!r} is ambiguous; it matches lines {shown}. "
            "Use a distinctive prompt id/text or a valid 1-based line number."
        )
    if len(matches) == 1:
        start = matches[0]
    else:
        stripped = pointer.strip()
        if stripped.isdigit() and 1 <= int(stripped) <= len(lines):
            start = int(stripped)
        else:
            raise ContextError(
                f"{label}: pointer {pointer!r} matched no line and is not a valid 1-based line number "
                f"(the session has {len(lines)} line(s))"
            )
    return "".join(lines[start - 1:]), start


def _session(value: str, pointer: Optional[str], root: Optional[Path] = None) -> Item:
    """Read one explicitly selected local raw session file verbatim."""
    source = Path(value)
    label = f"--session {source.name}" if source.name else "--session"
    portable = value.replace("\\", "/")
    if (portable.startswith("//") or ".." in portable.split("/")
            or any(ord(c) < 32 for c in value) or ":" in value[len(source.drive):]):
        raise ContextError(f"{label}: unsafe path, use a direct local file path")
    try:
        # Resolve only ordinary OS/anchor alias ancestors (macOS /tmp ->
        # /private/tmp, /var -> /private/var, /etc -> /private/etc, or links on
        # the path to HOME or TMPDIR), refusing every other symlink/junction
        # component and anything inside the repository. The selected file itself
        # must be a regular non-link file. A regular file inside the repository
        # (for example an imported raw session) is allowed.
        resolved = resolve_alias_components(source, boundary=root)
    except PathSafetyError:
        raise ContextError(f"{label}: symlinks and junctions are not allowed") from None
    except (OSError, RuntimeError):
        raise ContextError(f"{label}: cannot read file") from None
    try:
        if not resolved.is_file():
            raise ContextError(f"{label}: expected an existing regular file")
        with resolved.open("rb") as stream:
            raw = stream.read(MAX_SESSION_BYTES + 1)
    except ContextError:
        raise
    except (OSError, RuntimeError):
        raise ContextError(f"{label}: cannot read file") from None
    if len(raw) > MAX_SESSION_BYTES:
        raise ContextError(f"{label}: file exceeds the {MAX_SESSION_BYTES}-byte session read limit")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ContextError(f"{label}: expected UTF-8 text") from None
    if not text.strip() or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", text):
        raise ContextError(f"{label}: expected non-empty UTF-8 text without binary controls")
    start_line = 1
    if pointer is not None:
        text, start_line = _select_session_from(text, pointer, label)
    return Item(kind="session", path=source.name, title=source.name,
                selection=["session"], priority=PRIORITY["explicit"], content=text,
                extra={"visibility": "private", "start_line": start_line})


def _normalise_include(root: Path, value: str) -> str:
    raw = value.strip().strip('"').replace("\\", "/")
    path = Path(raw)
    if path.is_absolute():
        try:
            raw = path.resolve().relative_to(root.resolve()).as_posix()
        except (ValueError, OSError):
            raise ContextError(f"--include {value}: not inside the repository") from None
    return raw[2:] if raw.startswith("./") else raw


def build(root: Path, options: ContextOptions) -> Dict[str, Any]:
    """Return the context mapping (schema_version 1); see ``lliki.core.contextexport``."""
    from .context import context_routes, not_regular_scratchpad  # local import: context imports tasks

    if options.max_tokens < 0:
        raise ContextError("--max-tokens must be 0 (unlimited) or positive")
    if options.session_start is not None and options.session is None:
        raise ContextError("-b requires --session")
    session_item: Optional[Item] = None
    if options.session is not None:
        session_item = _session(options.session, options.session_start, root)
    routes = context_routes(root)
    warnings: List[str] = missing_wiki_warnings(root)
    omitted: List[Dict[str, Any]] = []
    private_omitted = 0

    record: Optional[TaskRecord] = None
    selected_by = "none"
    if options.task:
        try:
            record = find_task(root, options.task)
        except ValueError as exc:
            raise ContextError(str(exc)) from None
        selected_by = "explicit"
    elif routes["active_task"]:
        try:
            record = find_task(root, Path(routes["active_task"]).stem)
        except ValueError:
            record = None
        selected_by = "scratchpad" if record else "none"
    if record is not None and record.private and not options.include_private:
        raise _private_task(record)
    if record is None:
        warnings.append("no task selected and no active task in the scratchpad: repository-level context only")
    problem = not_regular_scratchpad(root)
    if problem:
        warnings.append(problem)

    # Resume metadata is local content (scratchpad, saved handover): local use only.
    resume_info: Optional[Dict[str, Any]] = None
    if record is not None and options.include_private:
        task_rel = record.path.relative_to(root).as_posix()
        if routes["active_task"] == task_rel:
            resume_info = _scratchpad_resume(root, task_rel, routes["scratchpad"], warnings)
        else:
            try:
                resume_info = _handover_resume(root, record, warnings)
            except ValueError:
                warnings.append("the last handover save cannot be read, so its summary and next action are missing here")

    # One discovery pass serves both roles: private documents are loaded with
    # the rest, then either kept selectable (--include-private) or restricted
    # to the hidden count, where they are counted but never named.
    discovered, discovery_warnings = discover(root, include_private=True, name_private=options.include_private)
    warnings.extend(discovery_warnings)
    hidden: Set[str] = set()
    if options.include_private:
        documents = discovered
    else:
        documents = [doc for doc in discovered if not doc.private]
        hidden = {doc.rel for doc in discovered if doc.private}
        if is_private_document(root / issues.ISSUE.path):  # task state, so not among the discovered
            hidden.add(issues.ISSUE.path)
    all_docs = {doc.rel: doc for doc in documents}

    items: Dict[str, Item] = {}
    order_seen: List[str] = []

    def add(item: Item) -> None:
        key = item.path if item.kind not in _ENTRY_KINDS else f"{item.path}#{item.id}"
        existing = items.get(key)
        if existing is not None:
            for reason in item.selection:
                if reason not in existing.selection:
                    existing.selection.append(reason)
            if item.priority < existing.priority:
                existing.priority = item.priority
            return
        items[key] = item
        order_seen.append(key)

    def consider(doc: KnowledgeDocument, reasons: List[str], priority: int, explicit: bool, kind: str = "document") -> bool:
        policy = selection_policy(doc.revision.status, explicit=explicit)
        if not policy["eligible"]:
            omitted.append({
                "path": doc.rel, "kind": kind, "title": doc.title, "reason": "stale",
                "detail": "stale document excluded from automatic selection; request it with --include or --include-stale",
            })
            return False
        item = _document_item(doc, reasons, priority, kind=kind)
        if policy["warning"]:
            item.warnings.append(str(policy["warning"]))
        if doc.revision.invalid:
            item.warnings.append(f"unrecognised revision_status {doc.revision.invalid!r}; treated as unspecified")
        add(item)
        return True

    explicit_all = options.include_stale
    task_doc: Optional[KnowledgeDocument] = None
    task_front: Dict[str, Any] = {}
    if record is not None:
        task_rel = record.path.relative_to(root).as_posix()
        task_doc = all_docs.get(task_rel)
        if task_doc is None:
            # A private task requested explicitly is loaded even when discovery skipped it.
            from .knowledge import load_document

            task_doc = load_document(root, record.path, "tasks", read_regular_bytes(record.path).decode("utf-8"))
        try:
            record = same_task(record, task_doc.text)
        except ValueError as exc:
            raise ContextError(str(exc)) from None
        if record.private and not options.include_private:  # marked since the task was looked up
            raise _private_task(record)
        reason = criteria.hidden(task_doc.text)
        if reason:
            warnings.append(f"a part of the task file can be hidden: {reason}")
        wrong = patching.problem(task_doc.text)
        if wrong:
            warnings.append(f"in the task file {wrong}; {patching.REPAIR}")
        task_front = task_doc.front
        item = _document_item(task_doc, ["task"], PRIORITY["task"], kind="task")
        item.content = completion.shorten(root, item.content)
        item.id = record.task_id
        policy = selection_policy(task_doc.revision.status, explicit=True)
        if policy["warning"]:
            item.warnings.append(str(policy["warning"]))
        item.extra["status"] = canonical_status(record.status)
        if not options.include_history:
            item.content, skipped = _skip_history(
                item.content, _export_command(record, options, "--include-history"))
            if skipped:
                item.extra["skipped_sections"] = skipped
        add(item)

    # explicit --include
    include_echo: List[str] = []
    for value in options.include:
        rel = _normalise_include(root, value)
        rel = next((c for c in (rel, f"wiki/{rel}") if c in all_docs or c in hidden), rel)
        if rel in hidden:
            private_omitted += 1
            continue
        include_echo.append(rel)
        doc = all_docs.get(rel)
        if doc is None:
            omitted.append({"path": rel, "kind": "document", "reason": "not-found",
                            "detail": "not a knowledge document (missing, outside wiki/, raw, template or backup)"})
            continue
        consider(doc, ["explicit"], PRIORITY["explicit"], True)

    # task links
    reference_files: List[str] = []
    entry_refs: List[str] = []
    issue_refs: List[str] = []
    if record is not None and task_doc is not None:
        # The managed Evidence section is reported as evidence references, not as links.
        # The files a finished task changed are evidence too, not things to read next.
        link_text = completion.without(completion.without(task_doc.text, TASK_EVIDENCE))
        linked, others, hidden_links = _resolve_links(root, record, link_text, all_docs, hidden, warnings)
        private_omitted += hidden_links
        for rel in linked:
            if rel == task_doc.rel:
                continue
            if all_docs[rel].scope in _RECORD_SCOPES:
                if rel not in items:
                    omitted.append({
                        "path": rel, "kind": "document", "title": all_docs[rel].title, "reason": "record-log",
                        "detail": "a link to the whole log selects only entries the task names by id; "
                                  "use --include for the whole file",
                    })
                continue
            consider(all_docs[rel], ["linked"], PRIORITY["linked"], explicit_all)
        visible = _strip_fences(link_text)
        reference_files = others[:MAX_REFERENCES]
        for match in _ENTRY_ID.finditer(visible):
            ident = f"{match.group(1)}-{match.group(2).zfill(3)}"
            if ident not in entry_refs:
                entry_refs.append(ident)
        issue_refs = issues.unresolved(link_text)

    # known issues the task names (KI-001): those entries only
    if issue_refs and issues.ISSUE.path in hidden:
        private_omitted += len(issue_refs)
    elif issue_refs:
        listed = issues.read_entries(root)
        if not issues.readable(root):
            warnings.append(issues.UNREADABLE)
            issue_refs = []
        for ident in issue_refs:
            matches = [(entry, text) for entry, text in listed if entry.id == ident]
            if not matches:
                warnings.append(f"{ident} is not listed in {issues.ISSUE.path} (resolved, or a wrong number)")
                continue
            entry, text = matches[0]
            item = Item(kind="issue", path=issues.ISSUE.path, title=f"{ident}: {entry.title}".strip(": "),
                        selection=["linked"], priority=PRIORITY["linked"], content=text, id=ident)
            if len(matches) > 1:
                item.warnings.append(f"{ident} is used by {len(matches)} entries; only the first is shown")
            add(item)

    # decisions and lessons: explicit id mentions first, then ranked entries
    title_terms: List[str] = []
    tag_terms: List[str] = []
    if record is not None and task_doc is not None:
        title_terms, tag_terms = _task_terms(record, task_doc.tags)
    entry_docs = [doc for doc in documents if doc.scope in {"decisions", "lessons"}]
    ranked_entries: List[Tuple[int, str, str, KnowledgeDocument, str, str, str, str, str, str]] = []
    for doc in entry_docs:
        kind = "decision" if doc.scope == "decisions" else "lesson"
        for ident, heading, text, status, date, decision_field in _entries(doc):
            replaced = kind == "decision" and _is_replaced(status)
            if ident in entry_refs:
                policy = selection_policy(doc.revision.status, explicit=explicit_all)
                if not policy["eligible"]:
                    omitted.append({"path": doc.rel, "kind": kind, "id": ident,
                                    "title": f"{ident}: {heading}".strip(": "), "reason": "stale",
                                    "detail": "stale document excluded from automatic selection"})
                    continue
                item = Item(kind=kind, path=doc.rel, title=f"{ident}: {heading}".strip(": "), selection=["linked"],
                            priority=PRIORITY["linked"], content=text, id=ident, revision=_revision_dict(doc))
                if replaced:
                    item.content = (f"{ident} is no longer in force. Status: {status}. "
                                    f"Full text: lliki decisions show {ident}")
                    item.extra["compact"] = True
                    item.extra["full_text_command"] = f"lliki decisions show {ident}"
                elif kind == "decision" and not options.include_decision_text:
                    sentence = decision_sentence(decision_field)
                    item.content = _short_decision(ident, heading, status, date, sentence)
                    item.extra.update({"short": True, "decision_status": status, "decision_date": date,
                                       "decision_sentence": sentence,
                                       "full_text_command": f"lliki decisions show {ident}"})
                if policy["warning"]:
                    item.warnings.append(str(policy["warning"]))
                add(item)
                continue
            if replaced or not (title_terms or tag_terms):
                continue
            score = _rank(f"{ident} {heading}", doc.tags, doc.rel, heading, text, title_terms, tag_terms)
            if score:
                ranked_entries.append((score, doc.rel, ident, doc, kind, heading, text, status, date,
                                       decision_field))
    ranked_entries.sort(key=lambda e: (-e[0], e[1], e[2]))
    taken = 0
    for score, rel, ident, doc, kind, heading, text, status, date, decision_field in ranked_entries:
        if f"{rel}#{ident}" in items:
            continue
        if taken >= RANKED_DECISIONS:
            break
        policy = selection_policy(doc.revision.status, explicit=explicit_all)
        if not policy["eligible"]:
            omitted.append({"path": rel, "kind": kind, "id": ident,
                            "title": f"{ident}: {heading}".strip(": "), "reason": "stale",
                            "detail": "stale document excluded from automatic selection"})
            continue
        item = Item(kind=kind, path=rel, title=f"{ident}: {heading}".strip(": "), selection=["ranked"],
                    priority=PRIORITY["ranked"], content=text, id=ident, score=score, revision=_revision_dict(doc))
        if kind == "decision" and not options.include_decision_text:
            sentence = decision_sentence(decision_field)
            item.content = _short_decision(ident, heading, status, date, sentence)
            item.extra.update({"short": True, "decision_status": status, "decision_date": date,
                               "decision_sentence": sentence,
                               "full_text_command": f"lliki decisions show {ident}"})
        if policy["warning"]:
            item.warnings.append(str(policy["warning"]))
        add(item)
        taken += 1

    # ranked docs
    if title_terms or tag_terms:
        candidates: List[Tuple[int, str, KnowledgeDocument]] = []
        for doc in documents:
            if doc.scope != "docs" or doc.rel in items:
                continue
            body = _body(doc)
            headings = " ".join(
                m.group(1) for m in re.finditer(r"^#{1,6}\s+(.+?)\s*#*\s*$", _strip_fences(body), re.MULTILINE)
            )
            score = _rank(doc.title, doc.tags, doc.rel, headings, body, title_terms, tag_terms)
            if score:
                candidates.append((score, doc.rel, doc))
        candidates.sort(key=lambda c: (-c[0], c[1]))
        taken = 0
        for score, rel, doc in candidates:
            if taken >= RANKED_DOCS:
                break
            if consider(doc, ["ranked"], PRIORITY["ranked"], explicit_all):
                items[rel].score = score
                taken += 1

    # Notes take no part in the ranked selection (it walks the docs scope). When
    # a note matches the task terms and the selection never considered it, say
    # so and name the commands that reach it: a notice only — no note is
    # exported and no ranking changes (KI-008). A note matches only on its own
    # title, tags and headings — never the body, path or folder, and task tags
    # go through the same common-word list — so no everyday wording triggers a
    # notice for every note. Private notes are not among `documents` without
    # --include-private, so the notice cannot reveal their title, path or a
    # count that includes them; notes already linked or included were
    # considered and do not count.
    notice_tag_terms = [t for t in tag_terms if t not in _STOPWORDS and t not in _SCOPE_WORDS]
    if record is not None and (title_terms or notice_tag_terms):
        reported = set(items) | {str(entry.get("path") or "") for entry in omitted}
        note_matches: List[Tuple[int, KnowledgeDocument, List[str]]] = []
        for doc in documents:
            if doc.scope != "notes" or doc.rel in reported:
                continue
            terms = _note_match_terms(doc, title_terms, notice_tag_terms)
            if terms:
                note_matches.append((len(terms), doc, terms))
        if note_matches:
            note_matches.sort(key=lambda m: (-m[0], m[1].rel))
            named = note_matches[:3]
            labels = []
            for _, doc, _ in named:
                state = doc.revision.status
                label = doc.rel + (f" ({state})" if state in {"stale", "revision-needed"} else "")
                labels.append(label)
            more = f" and {len(note_matches) - 3} more" if len(note_matches) > 3 else ""
            flag = " --include-private" if options.include_private else ""
            parts = [
                f"{len(note_matches)} note(s) in wiki/notes match the task but were not considered: "
                + ", ".join(labels) + more + "."
            ]
            common = set(named[0][2])
            for _, _, terms in named[1:]:
                common &= set(terms)
            shared = [t for t in named[0][2] if t in common][:3]
            if shared:  # one printed search must find every named note, or it is not printed
                parts.append(
                    f'Find them with: lliki search "{" ".join(shared)}" --scope notes{flag} --limit 0;'
                )
            includes = " ".join(f'--include "{doc.rel}"' for _, doc, _ in named)
            verb = "export" if len(parts) > 1 else "Export"
            # The notice ends with the command so a copy of the line is exact.
            parts.append(f"{verb} them with: lliki context --task {record.task_id} {includes}{flag}")
            warnings.append(" ".join(parts))

    # repository instructions (TASK-140: named, not copied, unless --include-instructions)
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = root / name
        if path.is_file() and not path.is_symlink():
            try:
                text = path.read_bytes().decode("utf-8").lstrip("\ufeff").strip("\n")
            except (UnicodeDecodeError, OSError):
                warnings.append(f"skipped {name}: not readable UTF-8")
                continue
            if options.include_instructions:
                add(Item(kind="instructions", path=name, title=name, selection=["instructions"],
                         priority=PRIORITY["instructions"], content=text, extra={"text_included": True}))
            else:
                command = _export_command(record, options, "--include-instructions")
                add(Item(kind="instructions", path=name, title=name, selection=["instructions"],
                         priority=PRIORITY["instructions"],
                         content=f"{name}: the instruction text is not copied into this export. "
                                 f"Read the file, or include it with: {command}",
                         extra={"text_included": False, "full_text_command": command}))

    # recorded checks: counts always, the commands only with --include-private (DEC-058)
    checks: Optional[Dict[str, Any]] = None
    if record is not None:
        from . import verify

        summary = verify.summary_line(root, record)
        if summary:
            checks = {"summary": summary}
            if options.include_private:
                try:
                    checks["checks"] = [verify.shareable(check) for check in verify.status(root, record)["checks"]]
                except (OSError, ValueError):
                    warnings.append(verify.UNREADABLE_CHECKS)  # fixed words: no path, no error text

    # evidence (WP05 step 3): shared always, private on request
    references: List[Dict[str, Any]] = []
    if record is not None:
        from . import evidence

        listing = evidence.list_evidence(root, record, include_private=options.include_private)
        for ref in listing["references"]:
            references.append(ref)
        if options.evidence_content:
            for ref in references:
                if not ref["available"] or ref["is_directory"]:
                    continue
                text = evidence.read_text_for_context(root, ref["path"], MAX_EVIDENCE_CONTENT_BYTES)
                if text is None:
                    omitted.append({"path": ref["path"], "kind": "evidence", "reason": "not-text",
                                    "detail": "evidence content skipped: not UTF-8 text or larger than "
                                              f"{MAX_EVIDENCE_CONTENT_BYTES // 1024} KiB"})
                    continue
                add(Item(kind="evidence", path=ref["path"], title=ref["path"], selection=["evidence-content"],
                         priority=PRIORITY["evidence"], content=text,
                         extra={"evidence_type": ref["type"], "visibility": ref["visibility"]}))
        private_omitted += int(listing.get("private_omitted", 0))
        warnings.extend(listing.get("warnings", []))

    # ----------------------------------------------------------- budget
    ordered = sorted(items.values(), key=_sort_key)
    # Keep the selected session separate from the path-deduplicated wiki items.
    if session_item is not None:
        ordered = sorted(ordered + [session_item], key=_sort_key)
    for item in ordered:
        item.full_tokens = estimate_tokens(item.content) + estimate_tokens(item.title) + 20
        item.tokens = item.full_tokens
    budget = options.max_tokens
    included: List[Item] = []
    reserve = 400 if budget else 0  # headers, warnings and the omitted report
    if session_item is not None and budget:
        required = reserve + sum(i.full_tokens for i in ordered if i.priority != PRIORITY["ranked"])
        if required > budget:
            raise ContextError(
                f"Mandatory context needs about {required} estimated tokens including overhead "
                f"(budget {budget}). Reduce the selection or increase --max-tokens."
            )
    remaining = budget - reserve if budget else None
    for item in ordered:
        if remaining is None or item.full_tokens <= remaining:
            included.append(item)
            if remaining is not None:
                remaining -= item.full_tokens
            continue
        if session_item is None and item.kind in {"task", "document", "instructions", "evidence", "decision", "lesson", "issue"} \
                and remaining is not None and remaining >= MIN_TRUNCATE_TOKENS:
            keep_chars = max(0, (remaining - 30) * 4)
            cut = item.content[:keep_chars].rstrip()
            newline = cut.rfind("\n")
            if newline > keep_chars // 2:
                cut = cut[:newline]
            item.content = cut + "\n\n[... truncated by the token budget ...]"
            item.truncated = True
            item.tokens = estimate_tokens(item.content) + estimate_tokens(item.title) + 20
            included.append(item)
            remaining -= item.tokens
            continue
        omitted.append({"path": item.path, "kind": item.kind, "id": item.id, "title": item.title,
                        "reason": "token-budget",
                        "detail": f"needs about {item.full_tokens} tokens; {max(remaining or 0, 0)} left"})
    selected = {(i.path, i.id) for i in ordered}
    omitted[:] = [o for o in omitted if not (o["reason"] == "stale" and (o["path"], o.get("id", "")) in selected)]

    used = sum(i.tokens for i in included)
    truncated_any = any(i.truncated for i in included)
    omitted.sort(key=lambda o: (o["reason"], o["path"], o.get("id", "")))
    if private_omitted:
        omitted.append({"path": None, "kind": "private", "reason": "private", "count": private_omitted,
                        "detail": "private content excluded by default; names are not listed"})

    task_info = None
    if record is not None:
        task_info = {
            "id": record.task_id,
            "title": record.title,
            "status": canonical_status(record.status),
            "path": record.path.relative_to(root).as_posix(),
            "selected_by": selected_by,
        }
    session_info: Optional[Dict[str, Any]] = None
    if session_item is not None:
        start_line = int(session_item.extra.get("start_line", 1))
        session_info = {
            "basename": session_item.path,
            "start_line": start_line,
            "pointer": options.session_start,
            "whole_file": start_line == 1,
        }
    data: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "task": task_info,
    }
    if resume_info is not None:
        data["resume"] = resume_info
    data["options"] = {
        "max_tokens": options.max_tokens,
        "include": include_echo,
        "include_stale": options.include_stale,
        "include_private": options.include_private,
        "evidence_content": options.evidence_content,
        "include_instructions": options.include_instructions,
        "include_decision_text": options.include_decision_text,
        "include_history": options.include_history,
    }
    if session_info is not None:
        data["session"] = session_info
    data["budget"] = {
        "max_tokens": options.max_tokens,
        "estimated_tokens": used,
        "approximation": TOKEN_APPROXIMATION,
        "truncated": truncated_any,
    }
    if resume_info:
        data["budget"]["resume_tokens_outside_budget"] = estimate_tokens(_resume_text(resume_info))
    data["items"] = [i.as_dict() for i in included]
    data["references"] = {"files": reference_files, "evidence": references}
    if checks is not None:
        data["checks"] = checks
    data["omitted"] = omitted
    data["warnings"] = warnings
    return data


# ---------------------------------------------------------------- render

def _resume_text(resume: Dict[str, Any]) -> str:
    labels = {"summary": "Current State", "next_action": "Next Action"}
    return "\n".join(f"{labels.get(key, key.replace('_', ' ').capitalize())}: {value}"
                     for key, value in resume.items())


def _fence_for(text: str) -> str:
    longest = max((len(m.group(0)) for m in re.finditer(r"~+", text)), default=0)
    return "~" * max(4, longest + 1)


def render_markdown(data: Dict[str, Any]) -> str:
    lines: List[str] = ["# Lliki context export", ""]
    task = data["task"]
    if task:
        lines.append(f"- Task: **{task['id']}** - {task['title']} (status: {task['status']}; `{task['path']}`)")
    else:
        lines.append("- Task: none selected")
    checks = data.get("checks")
    if checks:
        from .verify import UNREADABLE_CHECKS, UNREADABLE_SUMMARY, format_check

        # The fixed text for a record that cannot be read already names the command, and what it is.
        lines.append(f"- {UNREADABLE_CHECKS}" if checks["summary"] == UNREADABLE_SUMMARY
                     else f"- {checks['summary']} (`lliki task verify status {task['id']}`)")
        if checks.get("checks"):
            lines.extend(f"  - {format_check(check)}" for check in checks["checks"])
    budget = data["budget"]
    limit = "unlimited" if not budget["max_tokens"] else str(budget["max_tokens"])
    lines.append(f"- Budget: about {budget['estimated_tokens']} of {limit} estimated tokens ({budget['approximation']})")
    lines.append(f"- Items: {len(data['items'])}; omitted: {sum(o.get('count', 1) for o in data['omitted'])}"
                 f"; truncated: {'yes' if budget['truncated'] else 'no'}")
    has_session = bool(data.get("session")) or any(
        item.get("kind") == "session" for item in data["items"]
    )
    if has_session:
        lines.append(
            "- Private wiki content is excluded unless `--include-private` was given; "
            "the explicitly selected session file is included verbatim; "
            "stale documents unless requested."
        )
    else:
        lines.append("- Private content is excluded unless `--include-private` was given; stale documents unless requested.")
    for warning in data["warnings"]:
        lines.append(f"- WARNING: {warning}")
    lines.append("")
    resume = data.get("resume")
    if resume:
        content = _resume_text(resume)
        fence = _fence_for(content)
        size = budget["resume_tokens_outside_budget"]
        lines.extend(["## Resume (private)", "", f"About {size} estimated tokens outside the item budget.",
                      "", f"{fence}markdown", content, fence, ""])
    for item in data["items"]:
        lines.append(f"## [{item['kind']}] {item['title']}")
        lines.append("")
        lines.append(f"- Source: `{item['path']}`")
        lines.append(f"- Selected because: {', '.join(item['selection'])}")
        revision = item["revision"]
        if revision and revision.get("status") not in {None, "", "unspecified", "current"}:
            reason = f": {revision['reason']}" if revision.get("reason") else ""
            lines.append(f"- Revision: {revision['status']}{reason}")
        for warning in item["warnings"]:
            lines.append(f"- WARNING: {warning}")
        if item["truncated"]:
            lines.append("- TRUNCATED to fit the token budget")
        lines.append("")
        fence = _fence_for(item["content"])
        lines.append(f"{fence}markdown")
        lines.append(item["content"])
        lines.append(fence)
        lines.append("")
    refs = data["references"]
    if refs["evidence"]:
        lines.append("## Evidence references")
        lines.append("")
        lines.append("Availability of a file does not mean validation succeeded; contents are not evaluated.")
        lines.append("")
        for ref in refs["evidence"]:
            state = "available" if ref["available"] else "MISSING"
            description = f" - {ref['description']}" if ref["description"] else ""
            lines.append(f"- `{ref['path']}` ({ref['type']}, {ref['visibility']}, {state}){description}")
        lines.append("")
    if refs["files"]:
        lines.append("## Referenced repository files")
        lines.append("")
        for path in refs["files"]:
            lines.append(f"- `{path}`")
        lines.append("")
    if data["omitted"]:
        lines.append("## Omitted")
        lines.append("")
        for entry in data["omitted"]:
            if entry["reason"] == "private":
                lines.append(f"- {entry['count']} private item(s): {entry['detail']}")
            else:
                name = entry["path"] + (f" ({entry['id']})" if entry.get("id") else "")
                title = entry.get("title") or ""
                label = f" {title}" if title and title != entry["path"] else ""
                lines.append(f"- `{name}`{label}: {entry['reason']} - {entry['detail']}")
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"
