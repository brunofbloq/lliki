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

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python -m unittest discover -s tests -p test_change_summary.py`: passed, 20 tests at `1fce5d7ee88d` (2026-12-27)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `69b3538386ca` to `f1064ae917d9`
- Files changed: 20, fingerprint `af191296baaf`
  - `CHANGELOG.md` @ `70a2de0e060d`
  - `CLAUDE.md` @ `70ba67b3ec4e`
  - `EXTENSIONS.md` @ `b9928126e709`
  - `src/lliki/cli.py` @ `da40c7da70f7`
  - `src/lliki/core/change.py` @ `0b02a869ff84`
  - `src/lliki/core/changesummary.py` @ `557ed97c1b3b`
  - `src/lliki/core/contrast.py` @ `828dd0f302e0`
  - `src/lliki/core/verify.py` @ `d46d8d4baee7`
  - `src/lliki/templates/CLAUDE.md` @ `70ba67b3ec4e`
  - `src/lliki/templates/integrations/generic/AGENTS.md` @ `77d26ee66844`
  - `src/lliki/templates/integrations/hermes/HERMES.md` @ `0a416742044c`
  - `src/lliki/templates/template-pack.json` @ `4cf0a5a6a59a`
  - `tests/test_change_summary.py` @ `d8d6889d9e15`
  - `tests/test_verify.py` @ `59b1c8e14d46`
  - `wiki/docs/CHANGE_SUMMARY.md` @ `2453ff8ff05e`
  - `wiki/docs/COMMANDS.md` @ `93988f470464`
  - `wiki/docs/TASK_CONTINUITY.md` @ `21a297bbcd52`
  - `wiki/docs/VERIFY.md` @ `065d4bc474fb`
  - `wiki/docs/docs-index.md` @ `1786f8737b6e`
  - `wiki/docs/examples/minimal-repo/AGENTS.md` @ `77d26ee66844`
- Checks: 1 valid (see Recorded checks)
- Not verified: whether reviewers outside the project find the page useful; the recorded check ran later, on the 1.3.0 code
<!-- lliki:managed:end id=task-completion -->
