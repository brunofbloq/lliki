---
id: "TASK-144"
type: task
title: "Recognise supersession sentences and credit the right decision"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "1e886e1feb94"
completed: "2026-12-31"
---

# Goal

`lliki doctor` notices more of the sentences that replace a decision, and names the right two decisions (KI-005).

# Context

`docrefs.unmarked_supersessions` finds "supersedes DEC-nnn" in an entry and warns when the Status of the target does not say so. Tried at `8c7993e` inside DEC-002, with DEC-001 accepted:

- Missed: "Replaces DEC-001."; "Supersedes parts (e.g. the limit) of DEC-001."; a target on the next line; "With no migration, this supersedes DEC-001."; "It does not touch files and supersedes DEC-001."
- Wrong: "DEC-003 supersedes DEC-001." is credited to DEC-002, the entry that holds the sentence.
- Right: "Supersedes DEC-001." warns, and "Supersedes nothing from DEC-001." is silent.

On `wiki/decisions.md` of this repository, with 75 entries, the check reports nothing today.
`search.is_replaced_status` reads only the Status line and treats "partly superseded" as in force (DEC-057). `doctor` accepts any Status with the word "superseded".

# Scope

- `core/docrefs.py` and its use in `core/doctor.py`. The rule for "marked" stays consistent with the "replaced" mark in `core/search.py`.
- A table of wordings as tests.

Out of scope: changing old decisions to fit the check, and a language model.

# Acceptance Criteria

- The five missed sentences give a warning that names DEC-002 and DEC-001. The wrong one names DEC-003 and DEC-001.
- The table holds sentences that must stay silent, among them "supersedes nothing from DEC-001", "does not replace DEC-001", "never supersedes DEC-001", "DEC-001 stays; it is not superseded", code, comments, and "replaces" with an object that is not a decision.
- A target on the next line is found only inside the same paragraph or list item.
- A Status that `search` shows as replaced is never reported as unmarked, and a partial replacement stays accepted.
- Doubling a long hostile text at most about doubles the time.
- The result reports wrong marks and misses on `wiki/decisions.md` before and after, checked by reading the entries that name another decision.
- The documentation says what stays a heuristic.
- KI-005 is removed with `lliki issues resolve`.

# Validation

`tests/test_knowledge_hygiene.py`, `tests/test_search_superseded.py`, new tests, and `lliki check --strict` in a clean clone.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/core/docrefs.py`, `src/lliki/core/doctor.py`, `src/lliki/core/search.py`, `tests/`, `wiki/docs/`, `CHANGELOG.md`

# Dependencies

- None. Fixes KI-005.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3 -m lliki templates validate`: passed at `d0d4b0b9db02` (2026-12-31)
- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3 -m unittest tests.test_knowledge_hygiene tests.test_search_superseded`: passed, 82 tests at `d0d4b0b9db02` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

`decision-supersession-unmarked` is an allowlist over the text in `core/docrefs.py`: a claim needs an allowed subject in a main clause (`it`, `this`/`the` plus at most two words, one decision id, or no subject when the clause begins with the verb, with optional plain adverbs), with no negation or limiting word belonging to the verb; a rejected, proposed or old subject is silent. Only the statement forms count; `replaces` needs the decision id as its direct object (`replaces DEC-001`, `replaces parts (...) of DEC-001`). Conditions, questions, option labels, subordinate clauses, the `Options considered` field, fenced code, HTML comments, a verb in inline code, negated wording and an ambiguous subject are silent; `nowhere` directly after the target stays silent. Partial replacements such as `Partly supersedes DEC-001` and `replaces DEC-001 only in part` warn. A target is read across a sentence break, an `e.g.` abbreviation, the next line of the same paragraph or list item, inline code or a Markdown link; an id before the verb is credited to that decision, otherwise to the holding entry. `says_superseded` reads the same plain Status as `is_replaced_status` and accepts everything the search mark accepts, including `Superseded_by` and partial marks. `wiki/docs/COMMANDS.md` says this is a wording hint, which sentences it is for, and that a miss or wrong mark is possible.

Second review correction: restored partial replacements (removed `partly`/`only`/`in part`/possessive silencing, kept only `nowhere`), accepted `this`/`the` plus one or two words, made rejected/proposed/old subjects silent, stopped reading `Options considered`, removed the quotation rule, and kept the unsolved wrong mark (`according to an old note`) and miss (`After the review`) documented. The table has 75 harmless sentences (plus 9 other silent) and 33 claim sentences. `core/docrefs.py` lines: 587 before that round, 584 after.

Last review correction: a negation before a comma or colon now stays silent ("Nothing here, however, supersedes DEC-001.", "No option, not even this one, supersedes DEC-001.", "Neither rule, old or new, supersedes DEC-001."), while "Use a 5 MB limit, supersedes DEC-001." warns; a clause longer than `_LOOKBACK` before the verb is silent (72 KB of `replaces ` takes about 0.03 s). "The script replaces DEC-001 with a link to the entry." now warns and is no longer in the silent table, an accepted consequence of accepting `the` plus a word. Each fix has a test; `core/docrefs.py` grows 584 to 594 lines.

On `wiki/decisions.md` (75 headings, 74 live entries): with every Status set to Accepted, 1.4.0 and this version both find 8 entries (10 pairs): DEC-007 → DEC-005, DEC-037 → DEC-017, DEC-044 → DEC-009 and DEC-042, DEC-048 → DEC-047, DEC-049 → DEC-035, DEC-069 → DEC-008 and DEC-042, DEC-070 → DEC-046, DEC-074 → DEC-014; none new or lost, and a test copies those sentences. With the real statuses, 0 warnings; reading the 9 entries that name another decision gives 11 target statuses, all superseded or partly superseded: no wrong marks and no unmarked target missed.

Validation after the rebase onto `feat/improve-token-handover-loop` (`c091370`): 74 test modules in separate processes on Python 3.14.10, 1492 tests, 4 skipped, no failure; 139 tests in the four affected modules on Python 3.9.25, no failure; template validation passes. `lliki check --strict` in a clean clone: 0 errors and 0 warnings.

- Resolved KI-005: Some supersession sentences are missed or credited to the wrong decision (doctor recognises `replaces`, `e.g.`, unrelated `no`/`not` and a next-line target, and credits the subject; status rule shared with search)

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `c091370d6749` to `d0d4b0b9db02`
- Files changed: 6, fingerprint `52496a6a4132`
  - `CHANGELOG.md` @ `716b6878fe3f`
  - `src/lliki/core/docrefs.py` @ `7ef05dd9f4af`
  - `src/lliki/core/search.py` @ `5bd0be6d8aed`
  - `tests/test_knowledge_hygiene.py` @ `5b1844e02ddb`
  - `tests/test_search_superseded.py` @ `1cd003c0c252`
  - `wiki/docs/COMMANDS.md` @ `b64e4f3291ff`
- Checks: 2 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI: nothing is pushed.
<!-- lliki:managed:end id=task-completion -->
