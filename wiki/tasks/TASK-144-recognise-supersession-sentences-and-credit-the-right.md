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

- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3 -m lliki templates validate`: passed at `c4aa86ca6cc7` (2026-12-31)
- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3 -m unittest tests.test_knowledge_hygiene tests.test_search_superseded`: passed, 79 tests at `c4aa86ca6cc7` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

`decision-supersession-unmarked` is an allowlist over the text in `core/docrefs.py`: a claim needs an allowed subject in a main clause (`this`, `it`, `this decision`, `this entry`, `this record`, one decision id, or no subject when the clause begins with the verb), with no negation or limiting word belonging to the verb. Only the statement forms count; `replaces` needs the decision id as its direct object (`replaces DEC-001`, `replaces parts (...) of DEC-001`). Conditions, questions, quotations, options, subordinate clauses, fenced code, HTML comments, a verb in inline code, negated wording and an ambiguous subject are silent. A target is read across a sentence break, an `e.g.` abbreviation, the next line of the same paragraph or list item, inline code or a Markdown link; an id before the verb is credited to that decision, otherwise to the holding entry. `says_superseded` reads the same plain Status as `is_replaced_status` and accepts everything the search mark accepts, including `Superseded_by` and partial marks. `wiki/docs/COMMANDS.md` states what stays a heuristic.

Third correction: words directly after a target that limit it or name a part (`only in part`, `partly`, `only on Windows`, `nowhere`, possessive `'s`/`’s`) stay quiet, as do an option label (`Alternative:`, `Option C:`) and an inverted condition (`Should this decision ever pass, ...`); `completely`, `, which was too strict`, `because ...` and `for all new files` still warn. Two cases from `fix-144-3.md` are left unsolved on purpose: a wrong mark from "according to an old note, which is wrong" and a miss after "After the review"; `COMMANDS.md` says the check is a hint from the wording, made for statements such as these, and that a missed or wrong mark is possible. The table has 76 harmless sentences (plus 9 other silent) and 21 claim sentences.

Second correction: all four review must-fixes are covered — negation at `and`/`or`/comma, conditions and rejected/open options, one Status rule with search, and linear time (spaces, tabs and brackets; 16k takes about 0.005 s).

On `wiki/decisions.md` (75 headings, 74 live entries: one `DEC-001` heading is the commented template): before the change the old check reported 0 warnings and recognised 8 of 9 active replacement claims (it missed DEC-059 `replaces DEC-052`); after, 0 warnings and the same 8 (DEC-059 is silent because its direct object is the ownership rule, not the id). Reading the 9 entries that name another decision gives 11 target statuses, all superseded or partly superseded: no wrong marks and no unmarked target missed. The check still reports 0 warnings on this repository.

Validation after the rebase onto `feat/improve-token-handover-loop` (`f395d0e`): 73 test modules in separate processes on Python 3.14.10, 1469 tests, 4 skipped, no failure; 136 tests in the four affected modules on Python 3.9.25, no failure; template validation passes. `lliki check --strict` in a clean clone: 0 errors and 0 warnings.

- Resolved KI-005: Some supersession sentences are missed or credited to the wrong decision (doctor recognises `replaces`, `e.g.`, unrelated `no`/`not` and a next-line target, and credits the subject; status rule shared with search)

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `f395d0eab55f` to `c4aa86ca6cc7`
- Files changed: 6, fingerprint `d5ae39f31ad9`
  - `CHANGELOG.md` @ `bf7903dbd827`
  - `src/lliki/core/docrefs.py` @ `c457bab9d717`
  - `src/lliki/core/search.py` @ `5bd0be6d8aed`
  - `tests/test_knowledge_hygiene.py` @ `9fe4b8fc9d33`
  - `tests/test_search_superseded.py` @ `1cd003c0c252`
  - `wiki/docs/COMMANDS.md` @ `74d6f8d4eb47`
- Checks: 2 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI: nothing is pushed.
<!-- lliki:managed:end id=task-completion -->
