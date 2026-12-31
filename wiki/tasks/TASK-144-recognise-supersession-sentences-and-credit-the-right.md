---
id: "TASK-144"
type: task
title: "Recognise supersession sentences and credit the right decision"
status: planned
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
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
