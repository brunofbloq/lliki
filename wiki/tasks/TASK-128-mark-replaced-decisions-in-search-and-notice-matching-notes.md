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

Card B of the three additions to 1.4.0, on `feat/quickstart-agent-verification` at `42df3af`. Local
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
   common-word list plus the scope words (`notes`, `docs`, ...). The notice
   count on the merged tree is recorded in the second repair round below and
   in DEC-072 (48 of 68 before the review corrections, 7 after).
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

## Second repair round (review `review-add-b-2.md`, on top of `da46846`)

Three small points, each with the fix the reviewer tried:

1. `search._PARTIAL` is a word-boundary regex `\b(?:in part|partly|partially)\b`,
   so `Superseded by DEC-003, in particular the cache rule` stays replaced.
   `_Superseded_` with underscore emphasis also counts (asterisks are stripped,
   underscores are dropped when they delimit a word, `snake_case` untouched).
2. `named_replacements` ends the list at `(`, `;` or a comma that no id follows
   (`_LIST_END`), so `by DEC-003 (see LL-003)` names only DEC-003 and
   `by DEC-003, which also replaced DEC-001` names only DEC-003, while
   `by DEC-003, DEC-004 and DEC-005` names all three and a wiki-linked first
   id (two square brackets around it) keeps the list going;
3. The printed search carries `--limit 0` (after `--include-private`), because
   plain `lliki search` stops at 20 results; a test creates 40 matching notes,
   checks the notice counts 40, names 3, and that the printed command finds all
   three.

Counts corrected to the reviewer's method (all task files in the merged tree):
48 of 68 carried the notice with the pre-review rule, 7 with the corrected one
(LLIKI-005/043/044/071/092/093 + TASK-128, all on one real architecture note);
three of the seven are weak: LLIKI-043 on "index json", LLIKI-044 counting
"note"+"notes" as two words, TASK-128 on "mark" inside "Markdown". My own
earlier 34/49 and 6 figures counted the `main`-checked-out wiki (49 task files)
instead of the merged branch; both runs agree file for file on the shared set.
New tests: `_partly_words_are_whole_words`, `_emphasis_status_is_marked`, plus
the two list-end and limit assertions inside the notice tests; 4 of the 30 fail
on `da46846`, none on this round.

## Rebase onto the privacy merge (`97aa97f`)

`feat/quickstart-agent-verification` gained TASK-127 (already in the previous base) and TASK-130
(only notes and raw can be private, one shared flag reader
`frontmatter.is_private`, DEC-074). The rebase kept both sides of the overlap
(`records._task_links` privacy rework + my `superseded_by`; the shown-id
`ContextError` + my notice; both CHANGELOG/COMMANDS blocks), placed DEC-072
between DEC-071 and DEC-074 as the log orders by number, and needed no change
to the notice itself: `knowledge.load_document` now sets `doc.private` from the
shared reader, so a note marked `private: true  # note` or `Private: on` is
private like any other and the notice keeps it out of the default export. One
test (`test_undecided_private_forms_keep_the_notice_shut`) pins both forms: no
notice without `--include-private`, both files named with it. The retrieval
record is identical before and after the rebase (digest `73159a0a...`).

## Third review round (`fix-add-b-3.md`, on top of `2a03c7b`)

Point 2 of the second round only listed what ends the list; four wordings
still named the wrong ids. The rule is now positive: after `by` the list is a
run of ids - each plain, a `[[wiki link]]` (path or alias allowed) or a
`[text](target)` - joined only by a comma, `and`, `&` or `/`; the first other
word or sign ends it. `by DEC-003 which replaced DEC-001`, `by DEC-003. See
DEC-009` and `by DEC-003 - see DEC-009` name only DEC-003; `by [DEC-003](x),
[DEC-004](y)` names both. Every case already right still is. Emphasis:
`__Superseded__` and `` `Superseded` `` count like `**` and `_`; underscores
joining letters (snake_case) still stay. Tests:
`test_replacement_list_ends_at_a_break` rewritten with the four wordings plus
the joined and wiki-link/alias forms, and
`test_double_underscore_and_backtick_emphasis` added; the dedicated list test
for round two became its own case so a point-1 failure cannot hide point 2.
The record is unchanged (digest `73159a0a...`, five expected failures).

# Validation

- `python3 -m unittest tests.test_search_superseded tests.test_context_notes_notice`
  and `tests.test_context_entries`: 17 new tests passed at `0771ad1`, where 9 of them
  fail on a clean `42df3af`; after the first repair round 27 tests, 9 failing on
  `0771ad1`; after the second, 30 tests all passing here, 4 failing on `da46846`
  (`test_partly_words_are_whole_words`, `test_emphasis_status_is_marked`,
  `test_printed_commands_work_as_printed`, `test_printed_search_covers_more_than_its_default_page`),
  and 20 of 30 failing on `42df3af`; after the third round 31 tests pass here and
  on `da46846` the two new ones (`test_replacement_list_ends_at_a_break` with the
  four reviewer wordings, `test_double_underscore_and_backtick_emphasis`) fail on
  their own, together with the emphasis and partly-word tests of round two - each
  file pins the behaviour it tests.
- Full suite: `python3 -m unittest discover -s tests` (recorded check); module by module,
  69 modules at most 6 in parallel, zero failures; `python3.9 -m unittest` on the nine
  affected modules (`test_search_superseded`, `test_context_notes_notice`,
  `test_retrieval_benchmark`, `test_wp04_search_revision`, `test_records`,
  `test_wp05_context`, `test_context_entries`, `test_benchmark_guard`,
  `test_git_environment`): OK.
- `python3 tests/bench_retrieval.py --twice`: repeatable; the superseded-decision
  search case passes and the five other pins stay recorded failures; digest re-recorded
  after the second repair round (the notice text gains `--limit 0`); see TASK-114.
- `lliki templates validate`: valid. `lliki check --strict`: in a clean clone
  (the worktree's ignored `.claude/` folder would make it fail here).
- Notice matching count on the merged tree (`lliki context --task X --format json`
  for every task file, the reviewer's method): 48 of 68 fired with the pre-review
  rule, 7 after: LLIKI-005, 043, 044, 071, 092, 093 and TASK-128 - all on the real
  note `lliki_agent_memory_architecture.md`. Three are weak by the reviewer's
  reading: LLIKI-043 ("index json" - a real topic match on a context-contract
  task), LLIKI-044 ("note" + "notes" counted as two words), TASK-128 ("mark"
  inside "Markdown"). No path or stopword firing remains. My own earlier count
  (34/49 then 6) ran on the `main` checkout's wiki, which lacks the merged
  branch's task files; on the shared 49 files both runs agree.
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
  0.243 s / 0.241 s / 0.244 s; the corrected scan costs within run noise of the
  base. Re-measured once on the final code: 0.136 s / 0.161 s / 0.251 s, the
  spread of the repeated runs saying more than the differences do. The privacy
  flag is read through the one shared reader of DEC-074, so `private: true  # note`
  and `Private: on` keep a note out of the notice like `private: true` does.
- Second review round: `in particular` no longer keeps a replaced decision in
  force; `by DEC-003 (see LL-003)` names only DEC-003 while `by DEC-003,
  DEC-004 and DEC-005` names all three; the printed search carries `--limit 0`
  so 40 matching notes cannot hide the named ones. Counts in DEC-072 and here
  corrected to the reviewer's merged-tree method: 48 of 68 task files fired
  before the review rules, 7 after (three weak, named). New digest
  `73159a0add010f4bf73ce3a3326199b07659a3d736b06e4bab7f838d5b960b4c`, unchanged
  by the rebase onto the privacy merge; unchanged again by the third round, which
  only widens the id-list rule and the emphasis handling (fixture statuses are plain).

Not verified: Windows, macOS and hosted CI - nothing is pushed (local-only card).
The review's own timing run (about 5 % at 1,000 notes on the reviewed code) was
measured on a different fixture build; the base/reviewed/corrected figures above
come from identical fixtures.

- Resolved KI-007: `lliki search` can show the text of a replaced decision without saying so (Search prefers an in-force entry and marks a quote from a Superseded entry with its replacement (85dd937, DEC-068 pin updated; repaired round `da46846`: word-count preference and one shared Status rule))
- Resolved KI-008: `lliki context` leaves out matching notes without saying so (Context now warns when notes match but were not considered, naming them and the search command (8fddef7, DEC-072; repaired round `da46846`: title/tags/headings matching only, printed commands that work as copied))

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `97aa97f01f66` to `8726cb3aa383`
- Files changed: 12, fingerprint `a19660a23f1b`
  - `CHANGELOG.md` @ `c4614d605480`
  - `src/lliki/cli.py` @ `c6e3aeee872b`
  - `src/lliki/core/contextexport.py` @ `b63a356e531a`
  - `src/lliki/core/records.py` @ `709b255d9576`
  - `src/lliki/core/search.py` @ `7d72be97cf5e`
  - `tests/bench_retrieval.py` @ `46958f307d3f`
  - `tests/test_context_entries.py` @ `51be122b242b`
  - `tests/test_context_notes_notice.py` @ `05114471681b`
  - `tests/test_retrieval_benchmark.py` @ `391178affee8`
  - `tests/test_search_superseded.py` @ `cf001fd6877a`
  - `wiki/docs/COMMANDS.md` @ `2dffb6849c8e`
  - `wiki/docs/KNOWLEDGE_SEARCH.md` @ `ebe219107dce`
- Checks: 5 valid, 1 outdated; 6 recorded privately, without `--shared`
- Not verified: Windows and macOS: nothing is pushed (local-only card). Hosted CI: not run. Notice timings on other machines or under parallel load: only the single-machine medians. Layer B (agent runs) of TASK-114 was not re-run.
<!-- lliki:managed:end id=task-completion -->

## Correction after the hosted scan

The code scan of pull request 14 found that the pattern for a `[text](target)` in a replacement list needed exponential time on an unclosed target with many `\(`: 2.4 s for 24 of them. A Status line written that way could stall `search`, `decisions search` and `context`. The simpler pattern takes linear time and matched the same text on 488,281 generated inputs. `test_unclosed_link_target_is_read_in_linear_time` fails on the old code.
