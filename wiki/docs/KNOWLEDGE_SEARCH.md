# Knowledge Search, Index Check and Revision Management

Contract for `lliki search`, `lliki index --check` (the older name of `lliki status`
for this check), `lliki doctor --stale` and `lliki doc` (LLIKI-072, roadmap features F11 and F14). Decisions:
[[decisions|DEC-024 to DEC-028]]. WP05/WP07 build on the exit codes and JSON
shapes below; both are versioned by `schema_version`.

## Search

```text
lliki search "authentication"
lliki search "memory" --scope tasks
lliki search --tag firmware
lliki search --status active --json
lliki search --revision-status stale
```

- Deterministic lexical search, stdlib only, no embeddings or AI, no index
  files: Markdown is read on every run. Read-only.
- Scopes: `docs`, `notes`, `tasks`, `exploratory`, `decisions`, `lessons`,
  `wiki` (other wiki pages), `index` (generated indexes, only when requested).
  Repeat `--scope` or use commas; default is every scope except `index`.
- Matching: `\w+` tokens, case- and accent-insensitive, all tokens must occur
  (substring match). Filters: `--tag` (all must match), `--status` (front
  matter `status`), `--revision-status` (any of the listed). A query is
  optional when a filter is given.
- Ranking: integer score per token and field: title 10, id 10, tags 6, path 5,
  headings 4, other metadata 3, body 1 per occurrence (max 5); phrase bonus
  10 (title) / 3 (body). Order: score descending, then path. `--limit`
  defaults to 20 (`0` = all).
- Never searched: `wiki/raw/`, `wiki/templates/`, backups, the scratchpad and
  private documents (`private: true`) unless `--include-private`. Warnings about
  unreadable files do not name private ones.
- Documents in every revision state are returned, labelled; stale and
  revision-needed results carry a warning.

Exit codes: `0` success (also with no matches), `2` invalid usage or error.

`--json` (schema_version 1):

```json
{
  "schema_version": 1, "query": "...",
  "filters": {"scope": [], "tag": [], "status": [], "revision_status": [], "include_private": false},
  "total": 0, "returned": 0, "truncated": false,
  "results": [{
    "path": "wiki/docs/x.md", "scope": "docs", "title": "", "type": "", "id": "",
    "status": "", "tags": [], "private": false, "score": 0, "matched": ["title"],
    "snippet": {"line": 1, "text": "", "heading": ""},
    "revision": {"status": "unspecified", "reason": "", "last_reviewed": "", "updated": ""},
    "warnings": []
  }],
  "warnings": []
}
```

`snippet` is `null` when only metadata matched. `revision.status` is one of
`current`, `stale`, `revision-needed`, `unspecified`.

In the decisions and lessons logs the snippet prefers a line inside an entry
that is still in force: a quote of a `Superseded by DEC-nnn` entry anchors on
the current entry when one matches with at least as many of the search words,
and the replaced entry is quoted and marked when it matches strictly more. A
replaced entry is one whose Status begins with `Superseded` (emphasis `**`,
`__`, `_` or backticks ignored) whose rest contains no whole-word `in part`,
`partly` or `partially` ("in particular" stays replaced). When only a replaced
entry matches, the snippet gains `entry`, `entry_status` and `superseded_by`:
after `by` the list is a run of ids joined only by a comma, `and`, `&` or `/`
— each id plain, a `[[wiki link]]` (path or alias allowed) or a `[text](target)`
— and the first other word or sign ends it (one optional colon after `by` is
allowed: `by: DEC-003` names DEC-003); a self-reference is dropped (`""`
when nothing survives). It also gains `superseded_target_replaced` when the
first named replacement is itself replaced; the result `warnings` explain it
and the text output prints a `SUPERSEDED:` line. `lliki decisions search`
marks replaced hits in text and JSON with the same ids; the chain marker is
`lliki search` only. Scores and ordering are unchanged.

Known limits, recorded rather than fixed: a task title without spaces (for
example Chinese) or a very short one produces too few terms for the context
matching-notes notice to fire; the notice is defined by `wiki/docs/COMMANDS.md`.

## Index check

```text
lliki index --check [FOLDER] [--json]
```

Strictly read-only: creates, modifies and locks nothing. Exit `0` = indexes
current and no broken knowledge link; `1` = a generated index is missing or
stale, or a `[[link]]` in a non-private wiki document resolves to nothing;
`2` = error. JSON (schema_version 1): `ok`, `created` (missing), `refreshed`
(stale), `unchanged`, `stale` (missing + stale), `broken_links`
(`[{"source", "target"}]`), `skipped` (non-UTF-8 files), `warnings`, and
`hints` (`[{"code", "path", "hint", "fix_command"?}]`): `missing-index` and
`stale-index` entries name `lliki status --fix` in `hint` and keep
`lliki index <folder>` in `fix_command`, while `broken-link` entries are manual hints.
`lliki status --json` nests the same report, and `lliki status --fix` refreshes the same
generated indexes first (it exits `1` or `2` while other problems remain). Hints are
additive; existing fields and exit codes are unchanged.

## Revision management

```text
lliki doc stale PATH [--reason TEXT]
lliki doc revision-needed PATH [--reason TEXT]
lliki doc reviewed PATH [--date YYYY-MM-DD]
lliki doctor --stale
```

- Manages existing Markdown documents under `wiki/` only (not indexes, raw
  sessions, templates or backups). `PATH` may use `/` or `\`, be absolute
  inside the repository, or be relative to `wiki/`.
- Front matter fields: `revision_status` (`current`, `stale`, `revision-needed`),
  `revision_reason`, `last_reviewed`; `updated` is never changed. A missing
  `revision_status` means **unspecified**: eligible, never treated as reviewed.
- Content and unrelated metadata are preserved byte-for-byte (comments, key
  order, CRLF, BOM); documents without front matter get a minimal block;
  unsupported front matter is refused untouched. Atomic write with recovery
  backup; repeating a command changes nothing. The containing folder index is
  refreshed and shows ` — stale` / ` — revision needed`.
- `--dry-run` reports only; `--json` (schema_version 1): `path`, `state`,
  `changed`, `dry_run`, `had_front_matter`, `previous` and `revision`
  (`status`, `reason`, `last_reviewed`, `updated`), `index`.
- Exit codes: `0` success (also when nothing changed), `2` error.
- `doctor --stale` adds warnings `document-stale`, `document-revision-needed`
  and `revision-status-invalid` plus a `stale` object (`count`, `documents`)
  to the doctor report; private documents are not listed. Default `doctor`
  output is unchanged.

Context-selection policy (`lliki.core.knowledge.selection_policy`): current
eligible; unspecified eligible without guarantee; revision-needed eligible
with warning; stale excluded from automatic selection and included with a
warning when explicitly requested.

## Performance

No cache or incremental index (DEC-025). Measured with `tests/bench_wp04.py`
(synthetic documents of about 3.7 KB, Windows, Python 3.13): 1000 documents
search about 0.3 s, `index --check` about 0.4 s.
