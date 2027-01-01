---
id: "TASK-141"
type: task
title: "Link acceptance criteria to recorded checks"
status: completed
priority: normal
created: "2026-12-31"
updated: "2027-01-01"
tags: []
base_commit: "917f341e3a4b"
completed: "2027-01-01"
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

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_criteria_links.py`: passed, 28 tests at `f6f7e486a202` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_change_summary.py`: passed, 20 tests at `f6f7e486a202` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_hidden_failures.py`: passed, 22 tests at `f6f7e486a202` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_verify.py`: passed, 38 tests at `f6f7e486a202` (2027-01-01)
<!-- lliki:managed:end id=task-checks -->

## Result

`lliki task verify run --for N` links a check to an acceptance criterion by the hash of its text, in the private record (DEC-085). `verify status`, `task summary` and plain `lliki context` show the state of the linked checks, always as "linked by the author", and the criteria without one. A changed, removed or doubled criterion loses its link, and a line says so.

- Full suite on Python 3.14, split by module, after the rebase onto 4a60c89: 84 modules, 1850 tests, no failure, 4 skipped. Ten affected modules on 3.9: 339 tests, no failure.
- Without a link, plain `lliki context` is identical to 917f341 in the six benchmark repositories (large-handover 1305 characters before and after). `task summary` of the reviewed task grows by one line, 84 characters.
- Also corrected: plain context counted list items in code blocks, and in a `Result` that lliki wrote below the criteria, as criteria (TASK-134 showed 5 for 3).

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `4a60c89b86d1` to `ae0cfe211ad5`
- Files changed: 13, fingerprint `d2a43f8c90e3`
  - `CHANGELOG.md` @ `86ed53713114`
  - `EXTENSIONS.md` @ `96c008601a3a`
  - `src/lliki/cli.py` @ `daa80e03cd89`
  - `src/lliki/core/changesummary.py` @ `3c50809b5dd0`
  - `src/lliki/core/criteria.py` @ `297b58086411`
  - `src/lliki/core/takeover.py` @ `f0583a81d2bd`
  - `src/lliki/core/verify.py` @ `8ee7ddb3a613`
  - `tests/test_criteria_links.py` @ `97dea9158fac`
  - `tests/test_takeover_view.py` @ `9b5d7fd0c21a`
  - `wiki/docs/CHANGE_SUMMARY.md` @ `3fe51b46a86b`
  - `wiki/docs/COMMANDS.md` @ `3d84a2d90c57`
  - `wiki/docs/TASK_CONTINUITY.md` @ `68c1ccf8b3f2`
  - `wiki/docs/VERIFY.md` @ `8ec29d022103`
- Checks: 4 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI; no agent session used --for; the full suite ran on Python 3.14, ten affected modules on 3.9.
<!-- lliki:managed:end id=task-completion -->
