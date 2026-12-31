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

- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3 -m lliki templates validate`: passed at `267ae8bbd3bd` (2026-12-31)
- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3 -m unittest tests.test_knowledge_hygiene tests.test_search_superseded`: passed, 78 tests at `267ae8bbd3bd` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

`decision-supersession-unmarked` now finds statement claims in `core/docrefs.py`: only `supersedes` and `replaces` (not the infinitive or `-ing` form), and `replaces` only when the decision id is its direct object (`replaces DEC-001`, `replaces parts (...) of DEC-001`). It stays silent before a condition, possibility or negated subject, ignores fenced code, HTML comments, a verb inside inline code and negated wording, and reads a target across a sentence break, an `e.g.` abbreviation, the next line of the same paragraph or list item, an id in inline code or a Markdown link. An id directly before the verb is credited to that decision; otherwise the holding entry is credited, and an ambiguous subject stays silent. The marked test uses `core/search.py` `says_superseded`: a Status that `is_replaced_status` shows as replaced is never reported, and a partial mark stays accepted. `wiki/docs/COMMANDS.md` states what stays a heuristic.

Review fix: the 20 harmless sentences of `fix-144.md` that warned at `171ea4e` (15 of 20) and 20 further harmless sentences written for this task (9 of 20 warned at `171ea4e`) now warn 0; all are in the test table.

On `wiki/decisions.md` (75 headings, 74 live entries: one `DEC-001` heading is the commented template): before the change the old check reported 0 warnings and recognised 8 of 9 active replacement claims (it missed DEC-059 `replaces DEC-052`); after, 0 warnings and the same 8 (DEC-059 is silent because its direct object is the ownership rule, not the id). Reading the 9 entries that name another decision gives 11 target statuses, all superseded or partly superseded: no wrong marks and no unmarked target missed. The check still reports 0 warnings on this repository.

Validation after the rebase onto `feat/improve-token-handover-loop`: 72 test modules in separate processes on Python 3.14.10, 1449 tests, 4 skipped, no failure; 135 tests in the four affected modules on Python 3.9.25, no failure; template validation passes. `lliki check --strict` in a clean clone: index check passes and doctor has 0 errors but 1 warning, `known-issue-missing` for KI-005 named by the planned TASK-142, which is outside this task's allowed paths.

- Resolved KI-005: Some supersession sentences are missed or credited to the wrong decision (doctor recognises `replaces`, `e.g.`, unrelated `no`/`not` and a next-line target, and credits the subject; status rule shared with search)

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `f3de088995e3` to `267ae8bbd3bd`
- Files changed: 6, fingerprint `16a2d03ddab1`
  - `CHANGELOG.md` @ `1b4b1ec52b15`
  - `src/lliki/core/docrefs.py` @ `4fba1ed4d272`
  - `src/lliki/core/search.py` @ `f175b0499eee`
  - `tests/test_knowledge_hygiene.py` @ `3812391ffe7f`
  - `tests/test_search_superseded.py` @ `bf5737f11d78`
  - `wiki/docs/COMMANDS.md` @ `bfca4c6a062c`
- Checks: 2 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI: nothing is pushed.
<!-- lliki:managed:end id=task-completion -->
