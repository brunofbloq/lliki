"""Deterministic lexical search over wiki knowledge documents (LLIKI-072 / F11).

No embeddings, no AI, no index files: every run reads the Markdown files and
ranks them with fixed integer weights, so the same repository and the same
query always give the same order. Read-only. In the decisions and lessons logs
a snippet anchors on an entry still in force; a quote that can only come from a
replaced entry (``Status: Superseded by DEC-nnn``) is marked, never presented
silently (KI-007).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from . import frontmatter
from .knowledge import (
    KnowledgeDocument,
    KnowledgeError,
    discover,
    normalize_revision_statuses,
    normalize_scopes,
    selection_policy,
)
from .paths import missing_wiki_warnings

SCHEMA_VERSION = 1
DEFAULT_LIMIT = 20
SNIPPET_WIDTH = 160

# Fixed ranking weights. A query term scores once per field where it occurs
# (title, id, tags, path, headings, metadata) and once per body occurrence
# up to BODY_CAP occurrences; a multi-word query also earns a phrase bonus.
WEIGHTS: Dict[str, int] = {
    "title": 10,
    "id": 10,
    "tags": 6,
    "path": 5,
    "headings": 4,
    "metadata": 3,
    "body": 1,
}
BODY_CAP = 5
PHRASE_BONUS = {"title": 10, "body": 3}
_METADATA_KEYS = ("type", "status", "priority", "revision_status", "revision_reason")

_TOKEN = re.compile(r"\w+", re.UNICODE)
_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")
_RECORD_SCOPES = frozenset({"decisions", "lessons"})
_STATUS_ID = re.compile(r"\b(DEC|LL)-(\d{1,4})\b", re.IGNORECASE)
# Prefix of the structured quote warning (KI-007); format_text renders it as a
# dedicated SUPERSEDED line instead of repeating it.
QUOTE_WARNING = "quoted line is from"


def fold(text: str) -> str:
    """Case- and accent-insensitive form used for all matching."""
    if text.isascii():
        return text.casefold()  # fast path: nothing to decompose
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()


def tokenize(query: str) -> List[str]:
    seen: List[str] = []
    for token in _TOKEN.findall(fold(query)):
        if token not in seen:
            seen.append(token)
    return seen


@dataclass
class SearchOptions:
    query: str = ""
    scopes: Optional[Sequence[str]] = None
    tags: Sequence[str] = ()
    statuses: Sequence[str] = ()
    revision_statuses: Sequence[str] = ()
    include_private: bool = False
    limit: int = DEFAULT_LIMIT  # 0 = unlimited


def is_replaced_status(status: str) -> bool:
    """True for an entry Status that is fully replaced (``Superseded by DEC-002``).
    ``Accepted; partly superseded by DEC-002`` is still in force, the same rule
    the context export uses (DEC-057)."""
    return status.strip().casefold().startswith("superseded")


def named_replacement(status: str) -> str:
    """The replacement id a ``Superseded ...`` Status names (``DEC-002``), or ``""``
    when the line is damaged or names none; nothing is invented."""
    match = _STATUS_ID.search(status)
    return f"{match.group(1).upper()}-{int(match.group(2)):03d}" if match else ""


def _entry_spans(doc: KnowledgeDocument) -> List[Tuple[int, int, str, str]]:
    """``(start_line, end_line, id, status)`` (1-based, inclusive) for the entries
    of a decisions/lessons log, so a snippet can tell which entry its line sits
    in. Every other document (and the per-entry pseudo-documents ``core.records``
    builds, which carry no ``text``) gets an empty list."""
    if doc.scope not in _RECORD_SCOPES or not doc.text.strip():
        return []
    from . import records  # late import: records imports this module at load time

    kind = records.DECISION if doc.scope == "decisions" else records.LESSON
    try:
        entries = records.parse_entries(kind, records.scan(doc.text))
    except Exception:  # a damaged log must never turn a readable search into an error
        return []
    return [(entry.start + 1, entry.end, entry.id, entry.status) for entry in entries]


def _span_at(number: int, spans: Sequence[Tuple[int, int, str, str]]) -> Optional[Tuple[str, str]]:
    for start, end, ident, status in spans:
        if start <= number <= end:
            return ident, status
    return None


def _is_fence(line: str) -> bool:
    return line.lstrip().startswith(("```", "~~~"))


def _body_lines(doc: KnowledgeDocument) -> List[Tuple[int, str]]:
    """``(1-based file line, text)`` for lines after the front matter."""
    return [(index + 1, line.rstrip("\r")) for index, line in enumerate(doc.lines) if index >= doc.body_offset]


def _headings(lines: List[Tuple[int, str]]) -> List[Tuple[int, str]]:
    found, fenced = [], False
    for number, line in lines:
        if _is_fence(line):
            fenced = not fenced
            continue
        match = None if fenced else _HEADING.match(line)
        if match:
            found.append((number, match.group(1).strip()))
    return found


def _snippet(
    lines: List[Tuple[int, str]],
    headings: List[Tuple[int, str]],
    tokens: List[str],
    spans: Sequence[Tuple[int, int, str, str]] = (),
) -> Optional[Dict[str, object]]:
    # (distinct tokens, line, text); first best line wins. A hit in an entry
    # still in force beats a hit on a replaced entry, which in turn beats a hit
    # outside any entry (KI-007): the replaced line is only used when no
    # in-force entry line matches, and then it is marked. A line outside any
    # entry (the template preamble) anchors worse than a replaced entry.
    entry_best: Optional[Tuple[int, int, str]] = None
    plain_best: Optional[Tuple[int, int, str]] = None
    replaced_best: Optional[Tuple[int, int, str]] = None
    for number, line in lines:
        if not line.strip():
            continue
        folded = fold(line)
        hits = sum(1 for token in tokens if token in folded)
        if not hits:
            continue
        span = _span_at(number, spans) if spans else None
        if span is None:
            slot, name = plain_best, "plain"
            in_entry = False
        else:
            in_entry = True
            if is_replaced_status(span[1]):
                slot, name = replaced_best, "replaced"
            else:
                slot, name = entry_best, "entry"
        if slot is None or hits > slot[0]:
            if name == "entry":
                entry_best = (hits, number, line)
            elif name == "replaced":
                replaced_best = (hits, number, line)
            else:
                plain_best = (hits, number, line)
    best = entry_best or replaced_best or plain_best
    if best is None:
        return None
    _, number, line = best
    text = " ".join(line.split())
    folded = fold(text)
    position = 0
    if len(folded) == len(text):  # folding can change length (ligatures): then keep the head
        position = min((folded.find(token) for token in tokens if token in folded), default=0)
    if len(text) > SNIPPET_WIDTH:
        start = max(0, min(position - SNIPPET_WIDTH // 3, len(text) - SNIPPET_WIDTH))
        end = start + SNIPPET_WIDTH
        text = ("..." if start else "") + text[start:end].strip() + ("..." if end < len(text) else "")
    heading = ""
    for heading_line, heading_text in headings:
        if heading_line <= number:
            heading = heading_text
    snippet: Dict[str, object] = {"line": number, "text": text, "heading": heading}
    span = _span_at(number, spans) if spans else None
    if span is not None and is_replaced_status(span[1]):
        # Added keys only (KI-007): the quote comes from a replaced entry.
        snippet["entry"] = span[0]
        snippet["entry_status"] = span[1]
        snippet["superseded_by"] = named_replacement(span[1])
    return snippet


def _score(doc: KnowledgeDocument, tokens: List[str], phrase: str) -> Optional[Tuple[int, List[str], Optional[Dict[str, object]]]]:
    lines = _body_lines(doc)
    headings = _headings(lines)
    metadata = " ".join(frontmatter.scalar(doc.front, key) for key in _METADATA_KEYS)
    fields = {
        "title": fold(doc.title),
        "id": fold(doc.doc_id),
        "tags": fold(" ".join(doc.tags)),
        "path": fold(doc.rel),
        "headings": fold(" ".join(text for _, text in headings)),
        "metadata": fold(metadata),
    }
    body = fold("\n".join(line for _, line in lines))
    score, matched = 0, set()
    for token in tokens:
        found = False
        for name, value in fields.items():
            if token in value:
                score += WEIGHTS[name]
                matched.add(name)
                found = True
        count = body.count(token)
        if count:
            score += WEIGHTS["body"] * min(count, BODY_CAP)
            matched.add("body")
            found = True
        if not found:
            return None  # every term must occur somewhere in the document
    if len(tokens) > 1:
        if phrase in fields["title"]:
            score += PHRASE_BONUS["title"]
        if phrase in body:
            score += PHRASE_BONUS["body"]
    order = ["title", "id", "tags", "path", "headings", "metadata", "body"]
    snippet = _snippet(lines, headings, tokens, _entry_spans(doc)) if "body" in matched else None
    return score, [name for name in order if name in matched], snippet


score_document = _score  # the scoring is reused as is by ``core.records`` (decision/lesson search)


def _result(doc: KnowledgeDocument, score: int, matched: List[str], snippet: Optional[Dict[str, object]]) -> Dict[str, object]:
    policy = selection_policy(doc.revision.status, explicit=True)
    warnings = [policy["warning"]] if policy["warning"] else []
    if doc.revision.invalid:
        warnings.append(f"unrecognised revision_status {doc.revision.invalid!r}; treated as unspecified")
    if snippet is not None and snippet.get("entry_status"):
        # KI-007: the quote comes from a replaced entry; say so and name the
        # replacement the Status records (if any).
        ident = str(snippet["entry"])
        by = str(snippet["superseded_by"])
        detail = f"replaced by {by}" if by else "no replacement is named in its Status"
        warnings.append(
            f"{QUOTE_WARNING} {ident}, whose Status is {str(snippet['entry_status'])!r}: {ident} is no longer in force ({detail})"
        )
    return {
        "path": doc.rel,
        "scope": doc.scope,
        "title": doc.title,
        "type": doc.doc_type,
        "id": doc.doc_id,
        "status": doc.status,
        "tags": list(doc.tags),
        "private": doc.private,
        "score": score,
        "matched": matched,
        "snippet": snippet,
        "revision": doc.revision.as_dict(),
        "warnings": warnings,
    }


def search(root: Path, options: SearchOptions) -> Dict[str, object]:
    """Run a search and return the stable result mapping (schema_version 1)."""
    tokens = tokenize(options.query)
    if options.query.strip() and not tokens:
        raise KnowledgeError("The query has no searchable terms (letters or digits)")
    scopes = normalize_scopes(options.scopes)
    revisions = normalize_revision_statuses(options.revision_statuses)
    tags = sorted({fold(tag.strip()) for value in options.tags for tag in str(value).split(",") if tag.strip()})
    statuses = sorted({fold(status.strip()) for value in options.statuses for status in str(value).split(",") if status.strip()})
    if not tokens and not (tags or statuses or revisions):
        raise KnowledgeError("Give a query, or at least one of --tag, --status, --revision-status")
    if options.limit < 0:
        raise KnowledgeError("--limit must be 0 (unlimited) or positive")
    phrase = " ".join(tokens)
    documents, warnings = discover(root, scopes, include_private=options.include_private)
    warnings = missing_wiki_warnings(root) + warnings

    hits: List[Dict[str, object]] = []
    for doc in documents:
        if tags and not set(tags) <= {fold(tag) for tag in doc.tags}:
            continue
        if statuses and fold(doc.status) not in statuses:
            continue
        if revisions and doc.revision.status not in revisions:
            continue
        if tokens:
            scored = _score(doc, tokens, phrase)
            if scored is None:
                continue
            hits.append(_result(doc, *scored))
        else:
            hits.append(_result(doc, 0, [], None))
    hits.sort(key=lambda hit: (-int(hit["score"]), str(hit["path"])))
    total = len(hits)
    returned = hits if options.limit == 0 else hits[: options.limit]
    return {
        "schema_version": SCHEMA_VERSION,
        "query": options.query,
        "filters": {
            "scope": list(scopes),
            "tag": tags,
            "status": statuses,
            "revision_status": list(revisions),
            "include_private": options.include_private,
        },
        "total": total,
        "returned": len(returned),
        "truncated": len(returned) < total,
        "results": returned,
        "warnings": warnings,
    }


def format_text(result: Dict[str, object]) -> str:
    lines: List[str] = []
    for hit in result["results"]:
        revision = hit["revision"]
        flag = ""
        if revision["status"] in {"stale", "revision-needed"}:
            flag = f"  [{revision['status'].upper()}]"
        private = "  [private]" if hit["private"] else ""
        score = f"  score {hit['score']}" if result["query"].strip() else ""
        lines.append(f"{hit['path']}  [{hit['scope']}]{score}{flag}{private}")
        if hit["title"]:
            lines.append(f"  {hit['title']}")
        snippet = hit["snippet"]
        if snippet:
            where = f"L{snippet['line']}"
            if snippet["heading"]:
                where += f" under '{snippet['heading']}'"
            lines.append(f"  {where}: {snippet['text']}")
            if snippet.get("entry_status"):
                # KI-007: this quote comes from a replaced decision. The
                # warnings loop below skips the structured note so the text
                # says it once.
                by = str(snippet["superseded_by"])
                detail = f"replaced by {by}" if by else "no replacement named in the Status"
                lines.append(
                    f"  SUPERSEDED: {snippet['entry']} is no longer in force ({detail}); "
                    "the quote above is from the replaced entry"
                )
        if revision["status"] in {"stale", "revision-needed"}:
            detail = revision["reason"] or "no reason recorded"
            reviewed = f"; last reviewed {revision['last_reviewed']}" if revision["last_reviewed"] else ""
            lines.append(f"  revision: {revision['status']} - {detail}{reviewed}")
        elif revision["status"] == "current" and revision["last_reviewed"]:
            lines.append(f"  revision: current (reviewed {revision['last_reviewed']})")
        for warning in hit["warnings"]:
            if warning.startswith(QUOTE_WARNING):
                continue  # already shown as the SUPERSEDED line after the quote
            if revision["status"] not in {"stale", "revision-needed"} or "unrecognised" in warning:
                lines.append(f"  WARNING: {warning}")
    if not result["results"]:
        lines.append("No matches.")
    else:
        suffix = f" (showing {result['returned']}; use --limit 0 for all)" if result["truncated"] else ""
        lines.append(f"{result['total']} result(s){suffix}")
    return "\n".join(lines)
