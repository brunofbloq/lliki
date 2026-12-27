---
id: "TASK-105"
type: task
title: "Change summary for reviewers"
status: completed
priority: normal
created: "2026-12-27"
updated: "2026-12-27"
tags: []
completed: "2026-12-27"
---

# Goal

The reviewer of a change sees on one short page what was asked, which checks still hold, what is missing, which files are out of scope, and whether the new tests notice the change.

# Context

Recorded checks (TASK-104) say whether a result still holds, but a reviewer had to collect this from the task, the records and Git. DEC-060 and DEC-061 record the design.

# Acceptance Criteria

- `lliki task summary` runs no check and fits on one screen for a large change.
- Files outside an `Allowed Paths` section are listed; without the section nothing is reported.
- `lliki task verify contrast` reports each new `unittest` or `pytest` test as fails, passes or inconclusive on the old code, and never calls a passing test bad.
- The checkout, its index and its uncommitted work are unchanged, and the temporary worktree is removed.
- A command that reads the new code is never reported as a result for the old code.

# Implementation

- `src/lliki/core/change.py`: base, changed files, test files, allowed paths.
- `src/lliki/core/changesummary.py`: summary data and Markdown.
- `src/lliki/core/contrast.py`: temporary worktree and per-test results.
- `cli.py`, `verify.py`; agent contracts (template pack 0.11.0), `wiki/docs/CHANGE_SUMMARY.md`, `VERIFY.md`, `COMMANDS.md`, `EXTENSIONS.md`, CHANGELOG.

# Validation

- Full suite on Linux, Python 3.13: 57 modules, 1,125 tests pass.
- Python 3.9 on Linux: `test_change_summary` and `test_verify` pass.
- Real `pytest` 9.2 project with a parametrised test, a class and a missing function: 3 fail, 1 passes, 1 inconclusive, as expected.
- On this repository: 13 new tests of TASK-103, 9 fail and 4 pass on the old code; 7 of TASK-104, all fail.
- macOS and Windows run in the CI matrix.

# Result

Implemented as specified. Not tested yet: whether reviewers outside the project find the page useful, which the plan asks before the release.
