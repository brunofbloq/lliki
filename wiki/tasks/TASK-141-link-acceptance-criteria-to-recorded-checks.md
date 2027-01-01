---
id: "TASK-141"
type: task
title: "Link acceptance criteria to recorded checks"
status: active
priority: normal
created: "2026-12-31"
updated: "2027-01-01"
tags: []
base_commit: "917f341e3a4b"
---

# Goal

A reader sees which acceptance criteria have a check that the author linked to them, and which have none.

# Context

`lliki task verify run` records a command, its result and the files it read, but not what it is meant to show. The summary and the take-over view can say "3 valid checks" while a criterion was never tested. A link is a statement of the author; lliki cannot judge whether the check really shows the criterion.

# Scope

- `lliki task verify run --for N`, or a better form, stores the criterion that the check is meant to show. Several criteria for one check are possible.
- The stored link holds enough of the criterion to notice a changed text. A changed criterion loses the link.
- `task summary` and plain `lliki context` list the criteria without a linked check.

Out of scope: ticking criteria in the task file, and any judgement of the content.

# Acceptance Criteria

- `--for` with a number that does not exist exits 2 before the command runs.
- After a link, the summary shows the criterion with the state of the check, in the words "linked by the author". No output calls a criterion proven, met or verified because of a link.
- A link to a failed or outdated check shows that state and does not count as covered.
- When the text of a criterion changes, its link is gone and it is listed as without a check. When only the order changes, each link stays with its text.
- `verify rerun` keeps the links. Checks recorded by 1.4.0 stay readable and have none.
- A task without a list of criteria works as before: no error, and one line at most.
- `task verify contrast`, `--shared` and the tests of DEC-075 behave as before.

# Validation

`tests/test_verify.py`, `tests/test_change_summary.py`, `tests/test_hidden_failures.py`, `tests/test_wp07_contract.py`, new tests.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/core/verify.py`, `src/lliki/core/criteria.py`, `src/lliki/core/changesummary.py`, `src/lliki/core/context.py`, `src/lliki/core/takeover.py`, `src/lliki/cli.py`, `EXTENSIONS.md`, `tests/`, `wiki/docs/`, `CHANGELOG.md`

# Dependencies

- [[tasks/TASK-139-show-a-reviewer-only-the-work-of-the-task-and-what-no-check]] has the summary that shows the links.
