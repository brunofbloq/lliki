---
id: "TASK-128"
type: task
title: "Mark replaced decisions in search and notice matching notes in context"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: ["search", "context"]
base_commit: "42df3af63b5f"
completed: "2026-12-31"
---

# Goal

Make two retrieval gaps visible (TASK-114 gaps 2 and 3, KI-007 and KI-008):

1. `lliki search` must not show the text of a replaced decision as if it were
   current. A hit in `wiki/decisions.md` whose quote lies in an entry whose
   Status is `Superseded by DEC-nnn` must say so and name the replacement, in
   text and in `--json` with added fields only, and prefer a matching entry that
   is in force when one exists. Partial supersession, a missing replacement and
   a damaged Status line must not produce a wrong label. `decisions search` too.
2. `lliki context` must say when notes match the task but were not considered,
   naming the command that finds them. A notice only: notes are not exported and
   ranking does not change.

# Context

Card B of the three additions to 1.4.0, on `feat/v1.4.0` at `42df3af`. Local
branch `v140/add-search-context`; no push, PR, tag or version change. Both gaps
came from the L06 retrieval benchmark (TASK-114), whose `expectedFailure` pins
are updated only where behaviour really became right (DEC-068). KI-007 and
KI-008 record the failures; the workarounds were manual (`decisions show`,
extra `lliki search`, `--include`).

# Acceptance Criteria

- A decisions hit quoting a `Superseded by DEC-nnn` entry names the replacement
  in text and JSON; a current matching entry is preferred as the snippet anchor.
- A partially superseded entry stays in force (DEC-057); a damaged Status is
  marked without inventing a replacement; a missing replacement is named as
  recorded.
- `lliki search` scores, ordering, result keys and exit codes are unchanged; the
  JSON only gains fields.
- `decisions search` marks replaced entries in text and JSON.
- `lliki context` names matching notes it left out in its existing `warnings`
  (Markdown, JSON and text alike), with the command that finds them; notes are
  never exported by the notice and no ranking or item changes.
- Without `--include-private` nothing reveals a private note: not the title, the
  path or a count that includes it.
- No notice without a real match, and a match is defined so common words do not
  trigger it every time; linked or included notes do not count.
- The cost with many notes is measured at 0, 100 and 1,000 notes, before and after.
- Each new test fails on `42df3af` and passes on the branch, with the isolation
  line; the meter-note benchmark pin stays an expectedFailure.
- Python 3.9 compatible, no new dependencies, no `.lliki/` folder or state files.

# Implementation

Search (`src/lliki/core/search.py`, commit `85dd937`):

- `_entry_spans()` scans the decisions/lessons body with the existing
  `core.records` scanner (late import: `records` imports this module) into
  1-based `(start_line, end_line, id, status)` spans. Other documents and the
  per-entry pseudo-documents of `core.records` (no `text`) get no spans, so their
  snippets are unchanged.
- `_snippet()` keeps the old fixed rule inside each tier and now prefers the
  highest tier that holds a hit: a line in an entry in force, then a line in a
  replaced entry, then a line outside any entry (the template prose of a log
  would otherwise beat the replaced entry the query is really about).
- When the chosen line sits in a replaced entry the snippet gains `entry`,
  `entry_status` and `superseded_by`; `is_replaced_status()` accepts only a
  Status that begins with `Superseded` (case- and accent-insensitive), so
  `Accepted; partly superseded by DEC-nnn` stays in force, and
  `named_replacement()` returns the id literally recorded in the Status or the
  empty string, never a guess. `search()` adds a `warnings` line naming the
  replacement and `format_text()` prints one `SUPERSEDED:` line under the quote
  (the structured warning is not printed twice).
- `core.records.search_records()` adds `superseded_by` to the summary of a
  replaced entry (its `status` was already exported) and `cli._print_record_search()`
  marks the hit; JSON keeps every existing key and `schema_version` 1.

Context (`src/lliki/core/contextexport.py`, commit `8fddef7`):

- `_rank()` now delegates to `_rank_match()`, which also returns the matched task
  terms in task order; scores and thresholds are identical.
- After the ranked docs, `build()` ranks every `wiki/notes` document not already
  an item or an omitted entry, and when any qualifies adds one warning naming the
  three best (the rest counted), the `lliki search "<terms>" --scope notes`
  command that finds them and the `--include` path that exports one. It runs over
  the already discovered (non-private unless `--include-private`) document set, so
  a private note cannot be named or counted, and adds no item or omitted entry.

Docs: CHANGELOG and `wiki/docs/COMMANDS.md` (search, records, context),
`wiki/docs/KNOWLEDGE_SEARCH.md` (snippet fields). DEC-072 records the notice
design (the counter is `DEC-071` here at the base card; card A owns that number,
so this entry carries the reserved `DEC-072`). TASK-114 gained a follow-up entry
with the re-recorded digest; its earlier records are untouched.

## Repair round (review `review-add-b-1.md`, on top of `0771ad1`)

Four must-fix points, all in the two files above:

1. Search: the in-force tier wins only while its best line matches at least as
   many search words as the replaced tier's; a replaced entry matching strictly
   more is quoted with its marker, so a one-word match in an unrelated
   in-force entry cannot hide the decision the query is about.
2. One Status rule everywhere (`search.is_replaced_status`,
   `search.named_replacements`, used by search, `decisions search` and
   `contextexport._is_replaced`): replaced means Status beginning with
   `Superseded` (emphasis `**` ignored) without `in part`/`partly`/`partially`;
   replacements are only the ids after the word `by`, all of them, an id equal
   to the entry's own dropped; a Status without `by` or whose ids are all
   self-references names no replacement. A replacement that is itself replaced
   adds `superseded_target_replaced` and is said in text.
3. Notice: notes match only on their title, tags and headings - never body,
   path or folder (every path contains `wiki/notes/`); task tags go through the
   common-word list plus the scope words (`notes`, `docs`, ...). On this
   repository the notice fired for 34 of 49 task files before this round and
   6 after (all six on one real architecture note; per-case judgement in
   Result).
4. The notice ends with the commands themselves, copied exactly as printed: a
   single search that finds every named note - or no search when the named
   notes share no matching words - and the export with their real `--include`
   paths; `--include-private` carries into both. A stale or revision-needed
   note is labelled in the list.

New tests in this round: the word-count hide case, the Status table, the chain
marker, several replacements in `decisions search`, body/path non-matches, the
scope-word tag, running the printed commands (with `--include-private` too),
the disjoint-terms case without a search command, the stale label, and the
`in part` rule through the context export.

# Validation

- `python3 -m unittest tests.test_search_superseded tests.test_context_notes_notice`:
  17 new tests pass on the branch; on a clean checkout of `42df3af` the same files give
  1 failure and 8 errors (`tests/test_search_superseded.py`, `tests/test_context_notes_notice.py`).
  After the repair round the two files hold 27 tests, all passing here; on the reviewed
  commit `0771ad1` 9 of the 27 fail (7 failures, 2 errors), so they bind the corrections.
- Full suite: `python3 -m unittest discover -s tests` (recorded check); module by module,
  69 modules at most 6 in parallel, zero failures; `python3.9 -m unittest` on the nine
  affected modules (`test_search_superseded`, `test_context_notes_notice`,
  `test_retrieval_benchmark`, `test_wp04_search_revision`, `test_records`,
  `test_wp05_context`, `test_context_entries`, `test_benchmark_guard`,
  `test_git_environment`): OK.
- `python3 tests/bench_retrieval.py --twice`: repeatable; the superseded-decision
  search case passes and the five other pins stay recorded failures; digest
  `bc24a1eb1807741dde5abf5762789a0b79ba8cb1be2cf59c2d64a32dea08dad3`.
- `lliki templates validate`: valid. `lliki check --strict`: in a clean clone
  (the worktree's ignored `.claude/` folder would make it fail here).
- Notice matching count on this repository: `lliki context --task X --format json`
  for all 49 task files fired the notice for 34 before the review corrections and
  for 6 after: LLIKI-005, 043, 044, 071, 092, 093, all on the real note
  `lliki_agent_memory_architecture.md` — LLIKI-043/092 match its "Index File
  (index.json)" heading on a task about index contracts (real), LLIKI-005/071
  match "Local"/"Agent workflows" on tasks about local handover and session
  import (real), LLIKI-044 matches "Implementation Notes" on the notes-feature
  task (borderline: the heading is generic but the topic is the notes system),
  LLIKI-093 matches the same generic heading plus "Agent" on a UX menu task
  (weak). No path or stopword firing remains.
- Cost of the notice, `lliki context --task TASK-001 --format json`, median of 7 runs
  each on identical fresh fixtures — base `42df3af` / reviewed `0771ad1` / corrected:
  0 notes 0.129 s / 0.138 s / 0.136 s; 100 notes 0.139 s / 0.148 s / 0.141 s;
  1,000 notes 0.243 s / 0.241 s / 0.244 s. The corrected matching costs within run
  noise of the base (at most a few percent); the title/tags/headings scan replaced
  the body scan.

# Result

Behaviour before and after, on `42df3af` versus commits `85dd937` and `8fddef7`:

- `lliki search "upload cache" --scope decisions` quoted DEC-001 (`Superseded by
  DEC-002`) with no note; it now anchors inside DEC-002 and scores, order, keys and
  exit codes are unchanged. A query whose only hits are in a replaced entry keeps the
  quote and adds the `SUPERSEDED` line, the warning naming the replacement and the
  added snippet keys; `Superseded` without an id is marked without a named
  replacement, and `Accepted; partly superseded by DEC-nnn` is still in force.
  After the review a one-word match in an in-force entry can no longer hide a
  replaced entry the query actually matches: it is quoted with its marker, and a
  replacement that is itself replaced says so (`superseded_target_replaced`).
- `lliki decisions search` printed the replaced entry without saying so in text; the
  heading now carries `[superseded by DEC-002]` and JSON adds `superseded_by`.
- `lliki context --task TASK-003 --json` returned no note with empty `omitted` and
  no warning; it now carries the notice naming the matching notes (a stale one
  labelled), and after the review it matches only on note titles, tags and headings
  - never body, path or folder - and ends with commands that work copied exactly as
  printed: a search that finds every named note or no search at all when one query
  cannot, and the export with the real `--include` paths, both carrying
  `--include-private` when used. A private note is neither named nor counted without
  `--include-private`.
- TASK-114: the superseded-decision search pin became a passing test; the other five
  pins, including the meter-note context pin, stay expected failures. Re-recorded
  after the review: digest `bc24a1eb1807741dde5abf5762789a0b79ba8cb1be2cf59c2d64a32dea08dad3`
  (two independent builds identical).
- Notice cost (median of 7 runs, base / reviewed / corrected): 0 notes
  0.129 s / 0.138 s / 0.136 s, 100 notes 0.139 s / 0.148 s / 0.141 s, 1,000 notes
  0.243 s / 0.241 s / 0.244 s; the corrected scan costs within run noise of the base.

Not verified: Windows, macOS and hosted CI - nothing is pushed (local-only card).
The review's own timing run (about 5 % at 1,000 notes on the reviewed code) was
measured on a different fixture build; the base/reviewed/corrected figures above
come from identical fixtures.

- Resolved KI-007: `lliki search` can show the text of a replaced decision without saying so (Search prefers an in-force entry and marks a quote from a Superseded entry with its replacement (85dd937, DEC-068 pin updated; repaired round `da46846`: word-count preference and one shared Status rule))
- Resolved KI-008: `lliki context` leaves out matching notes without saying so (Context now warns when notes match but were not considered, naming them and the search command (8fddef7, DEC-072; repaired round `da46846`: title/tags/headings matching only, printed commands that work as copied))

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `c053edb011d8` to `da46846d8621`
- Files changed: 12, fingerprint `21dff70f15b5`
  - `CHANGELOG.md` @ `d6c2c407fe60`
  - `src/lliki/cli.py` @ `787445b7c450`
  - `src/lliki/core/contextexport.py` @ `115bd47813a8`
  - `src/lliki/core/records.py` @ `1ed822e63e09`
  - `src/lliki/core/search.py` @ `1a2833e5131f`
  - `tests/bench_retrieval.py` @ `46958f307d3f`
  - `tests/test_context_entries.py` @ `51be122b242b`
  - `tests/test_context_notes_notice.py` @ `1d856aa40d74`
  - `tests/test_retrieval_benchmark.py` @ `391178affee8`
  - `tests/test_search_superseded.py` @ `a5ae1e6c8f2f`
  - `wiki/docs/COMMANDS.md` @ `c5a4ce22f38b`
  - `wiki/docs/KNOWLEDGE_SEARCH.md` @ `0bbc0cf5f20f`
- Checks: 5 valid, 3 outdated; 8 recorded privately, without `--shared`
- Not verified: Windows and macOS: nothing is pushed (local-only card). Hosted CI: not run. Notice timings on other machines and under parallel load: only the single-machine medians in Validation. Layer B (agent runs) of TASK-114 was not re-run.
<!-- lliki:managed:end id=task-completion -->
