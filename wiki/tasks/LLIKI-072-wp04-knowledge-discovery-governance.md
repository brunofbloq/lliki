---
id: LLIKI-072
type: task
title: WP04 - Knowledge discovery and governance (F11, F14)
status: completed
priority: high
created: 2026-12-19
updated: 2026-12-19
baseline_commit: e08244b30a2f2a9c1183946975d6ed95c326fd1f
tags: ["roadmap", "wp04", "v0.7", "search", "indexing", "revision"]
---
# LLIKI-072: WP04 - Knowledge discovery and governance

## Goal

Add deterministic lexical search across the wiki knowledge base, read-only
index validation (`index --check`), and explicit document validity
management (`doc stale|revision-needed|reviewed`), so humans and agents can
find knowledge and know whether to trust it. Target release: **v0.7**.

## Background

Source: approved roadmap specification (sections 1.5, 1.6, 1.8, 3 WP04, 4-6,
8, 9), supplied as a read-only attachment, not stored in the repository.
Baseline v0.4.1 (HEAD `e08244b`). F13 (WP02) shipped `doctor --strict|--json`
and `update --dry-run`; its `index --check` was explicitly deferred: "Index
health checks requiring F11 can be completed in WP04."

## Dependencies and Order

- Roadmap order: **5 of 7**. Prerequisite: WP03 (LLIKI-070: shared document
  engine, config, privacy policy, front-matter handling). Transitively WP01.
- Must follow LLIKI-070 and precede LLIKI-073; WP03/WP04/WP05 are
  **sequential** (overlap in `documents.py`, `indexing.py`, `tasks.py`,
  `doctor.py`, `cli.py`).
- LLIKI-071 (WP06) is independent; raw-session exclusion from indexing is
  implemented here.
- Target release: v0.7. Planning tag: `plan/v0.7` (local marker only).

## Scope

In scope:

- **F11**: `lliki search` (scope, tag, status, revision-status filters, JSON),
  deterministic weighted ranking, snippets, broken-link and stale-index
  detection, read-only `lliki index --check`.
- **F14**: `lliki doc stale|revision-needed|reviewed`, revision metadata,
  `search --revision-status`, `doctor --stale`, revision info in search results
  and exposed for the context engine (LLIKI-073).
- Shared document discovery and metadata handling.

Out of scope (spec section 9, F11/F14 exclusions):

- Semantic search, embeddings, vector database, mandatory AI/LLM services;
  automatic semantic validity assessment; inferring correctness from file
  modification dates.
- `lliki doc` creating documents (it manages **existing** documents only).
- Incremental indexing, unless benchmarks justify it (benchmark first).
- Context export itself (LLIKI-073) and the extension contract (LLIKI-074).
- Searching raw sessions in normal runs.

## Constraints

- Python 3.9; zero third-party runtime dependencies; stdlib-only lexical
  search; offline; no background service.
- No `.lliki/`, `state.json`, runtime logs or persistent search-index files
  unless a decision records otherwise (see Open Question 2).
- Existing commands unchanged (`notes search`, `index`, `tasks`, `doctor`,
  `context`).
- `index --check`, `doctor --stale`, `search` are read-only: no file writes.
- `doc` commands preserve all existing content and metadata and work on
  Markdown without front matter; use WP01 safe-write; refresh relevant
  indexes.
- Private documents never appear in tracked index generation, search output
  beyond explicit local use rules, or exported metadata (gitignore is not
  access control).
- Raw sessions excluded from normal indexing.

## Decisions Already Made (spec sections 1.5, 1.6, 1.8)

- Deterministic lexical search; scope = wiki Markdown documents, metadata and
  named indexes; title/metadata matches outrank body matches.
- Semantic search only via optional external tools.
- Revision fields: `revision_status` (`current`, `stale`, `revision-needed`),
  `revision_reason`, `last_reviewed`, `updated`. Dedicated field; do not
  overload task `status` or rely only on tags.
- Missing revision metadata = **unspecified**, never implicitly reviewed.
- Context-selection policy: current eligible; unspecified eligible without
  guarantee; revision-needed eligible with warning; stale excluded by default;
  explicitly requested stale included with warning.
- Deterministic metadata and explicit declarations only.

## Requirements

### F11 - Universal knowledge search and indexing

```text
lliki search "authentication"
lliki search "memory" --scope tasks
lliki search --tag firmware
lliki search --status active --json
lliki index --check
```

- Search documentation, notes, tasks, decisions, lessons, exploratory
  documents; filenames, titles, metadata and content.
- Filters: document type, tag, status; deterministic weighted ranking;
  snippets and paths; JSON output.
- Reuse common document discovery/metadata handling; detect stale indexes and
  broken knowledge links; read-only index validation (exit code usable in CI).
- Benchmarks before any incremental indexing; exclude private documents from
  tracked index generation and raw sessions from normal indexing; no mandatory
  embeddings or AI.

### F14 - Knowledge lifecycle and revision management

```text
lliki doc stale wiki/docs/architecture.md
lliki doc stale wiki/docs/architecture.md --reason "Architecture changed"
lliki doc revision-needed wiki/docs/api.md
lliki doc reviewed wiki/docs/architecture.md
lliki search --revision-status stale
lliki doctor --stale
```

- Mark stale / revision-needed; restore to current via `reviewed`; optional
  reason; explicit review date; preserve content and metadata; support
  documents without front matter; refresh indexes.
- Revision info in search results; doctor reports documents needing attention;
  expose validity metadata to the context engine; exclude stale knowledge from
  automatic authoritative selection; allow explicit retrieval of stale items.

## Primary Code Regions

- `src/lliki/cli.py`, `src/lliki/core/documents.py`, `indexing.py`,
  `search.py` (new), `notes.py`, `tasks.py`, `doctor.py`, `context.py`.
- Front-matter read/write helpers in `documents.py` (shared with LLIKI-070).
- Tests: `tests/`; benchmark script under `scripts/` only if needed.

## Acceptance Criteria

(from spec; keep stable during execution)

- Relevant documents can be found through predictable local searches, and
  indexes can be validated without altering repository content.
- Users can flag outdated knowledge with a single command, and subsequent
  searches and context exports correctly reflect its revision state.
- Missing validity metadata is not interpreted as approval.
- Private metadata is excluded from shared indexes; raw sessions excluded
  from normal indexing; everything works offline with no new runtime
  dependencies.

## Expected Validation Evidence

- Tests: ranking determinism (same input = same order), filters, snippets,
  JSON schema, broken link and stale-index detection, `index --check`
  leaves the tree byte-identical (hash snapshot) and exit codes, `doc`
  commands on documents with/without front matter and preserving unrelated
  metadata/content, idempotent repeated transitions, private-document
  exclusion, raw-session exclusion, `doctor --stale`.
- Benchmark measurements on a synthetic large wiki before claiming
  performance or adding incremental indexing; record sizes and timings.
- Regression suite, `compileall`, `lliki templates validate`, CI matrix
  (Windows/Linux/macOS; Python 3.9).
- Migration test: v0.4.1 repository with documents lacking revision metadata
  is treated as unspecified, not modified by search/check.

## Open Questions / Needs Decision

Do not resolve silently.

1. Ranking weights (title vs metadata vs filename vs body) and tokenization
   rules are Unknown; propose and confirm.
2. Whether any persisted cache is allowed, given the repository rule against
   runtime state (see LLIKI-070 Open Question 1); default assumption: no cache.
3. Exit-code convention for `index --check` (align with WP02 F13 exit codes;
   confirm what WP02 established).
4. `reviewed` semantics: does it also bump `updated`? Spec distinguishes
   `last_reviewed` and `updated`.
5. Handling of documents with front matter in unsupported YAML shapes
   (round-trip safety without a YAML library).
6. Whether private documents are searchable locally (excluded only from
   tracked indexes) or hidden unless requested.
7. Scope names for `--scope` (`docs`, `tasks`, `notes`, `exploratory`,
   `decisions`, `lessons`).

## Result

Implemented on branch `wp04/search-and-revision` (base `497f177`); not released,
no version bump.

- **F11:** `lliki search` (scopes, `--tag`, `--status`, `--revision-status`,
  `--json`, `--limit`, `--include-private`), deterministic weighted lexical
  ranking with snippets (`core/search.py`, `core/knowledge.py`); read-only
  `lliki index --check` with broken-link detection and JSON
  (`core/indexcheck.py`, `core/links.py`).
- **F14:** `lliki doc stale|revision-needed|reviewed` (`core/revision.py`,
  line-based round-trip-safe `core/frontmatter.py`), `doctor --stale`, revision
  info in search results and in folder indexes, `knowledge.selection_policy`
  for the context engine.
- Decisions DEC-024 to DEC-028 answer Open Questions 1-7 (see
  [[decisions]]); contract, exit codes and JSON shapes in
  [[docs/KNOWLEDGE_SEARCH]]. Incremental indexing and any cache: not
  implemented (benchmark, DEC-025).

**Gap closed by LLIKI-073:** the criterion "subsequent searches **and context
exports** reflect its revision state" is now met for context exports too.
`lliki context --task ID` (core/contextexport.py, [[tasks/LLIKI-073-wp05-continuity-and-traceability]],
DEC-029) applies `knowledge.selection_policy` to every selected document: stale
documents are excluded from automatic selection and listed under `omitted`
(reason `stale`), included with a warning when named with `--include` or
`--include-stale`; revision-needed documents are included with a warning;
current and unspecified documents are eligible. Proven by
`tests/test_wp05_context.py` (`test_revision_state_policy`,
`test_explicit_stale_request_included_with_warning`). All criteria are met.

## Validation

Run on Windows 11, Python 3.13.0rc2, `PYTHONPATH=<worktree>\src PYTHONUTF8=1`.

- Full suite `python -m unittest discover -s tests`: baseline 396 tests OK
  (1 skipped); after the work 439 tests OK (1 skipped), run twice (before and after the index read-once optimisation and docs).
- New `tests/test_wp04_search_revision.py` (43 tests): ranking determinism,
  filters, snippets, JSON keys, accent folding, limits, usage errors, raw /
  templates / backup / scratchpad / private exclusion, non-UTF-8 skip, search
  read-only (tree snapshot), `index --check` exit codes and byte-identical tree
  (stale, missing, broken link, private/raw links ignored), `doc` on files with
  and without front matter, CRLF and BOM, unsupported front matter refused,
  idempotence (no write, no new backup), `reviewed` semantics, path forms
  (`\`, absolute, wiki-relative), dry run, index suffixes, `doctor --stale`,
  v0.4.1-style documents stay unmodified and `unspecified`.
- `python -m compileall -q src` OK; `python -m lliki templates validate` OK;
  `python -m lliki doctor`: 0 errors, 0 warnings; `python -m lliki index
  --check` exit 0 on this repository.
- Syntax checked against the Python 3.9 grammar with `ast.parse(feature_version=(3, 9))`.
- Benchmark `python tests/bench_wp04.py` (synthetic documents of about 3.7 KB,
  median of 5 runs, machine under no other load): 100 docs: search 32 ms,
  `index --check` 75 ms; 300 docs: 90 / 193 ms; 1000 docs (3.7 MB): search
  ~270 ms, `index --check` ~385 ms (after a read-once optimisation of index
  generation), index refresh ~150 ms. Basis for DEC-025.

**Not run:** real Python 3.9, Linux and macOS (CI matrix); `ccc` semantic
tooling; Windows-specific behaviour verified only on the development machine.
- Context-export revision handling (closing the gap above):
  `python -m unittest tests.test_wp05_context` (revision-state policy, explicit
  stale request in four path forms, dedupe, private exclusion, budget); full
  suite after the change: 456 tests OK (1 skipped), Windows 11, Python 3.13.
