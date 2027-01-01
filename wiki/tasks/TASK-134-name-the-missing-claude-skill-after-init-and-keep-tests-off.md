---
id: "TASK-134"
type: task
title: "Name the missing Claude skill after init and keep tests off standard input"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "4e48cd24683a"
completed: "2026-12-31"
---

# Goal

Close KI-003 and KI-009 before 1.4.0.

# Scope

`src/lliki/core/bootstrap.py`, its test, `tests/test_verify.py`, `CHANGELOG.md` and `wiki/docs/INTEGRATIONS.md`.

# Acceptance Criteria

- `lliki init --agent claude` names, once, the command that adds the Claude skill when the skill is missing. It installs nothing and its exit code stays 0; the same with `--dry-run` and `--json`.
- No hint when the skill is there, with `--integrate claude`, or for other agents.
- The test suite ends when standard input stays open and silent.

## Result

- Resolved KI-003: `lliki init --agent claude` does not install the Claude skill (init names `lliki integration install claude` when `--agent claude` leaves the skill out; it still installs nothing by itself)
- Resolved KI-009: One recorded-check test waits forever when standard input stays open (the test gives the hook an empty input; all 72 test modules end with an open, silent input)

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_agent_detection.py`: passed, 14 tests at `89f15bf7afa0` with uncommitted changes (2026-12-31)
- `python3 -m unittest discover -s tests -p test_verify.py`: passed, 38 tests at `89f15bf7afa0` with uncommitted changes (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Validation

Full suite on Python 3.14 with an open, silent standard input: 72 modules, 1435 tests, no failure, 4 skipped. The hook test ended in 0.8 s with such an input. The hint was tested as text, with `--json` and with `--dry-run`, and the command it names installs the skill.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `4e48cd24683a` to `89f15bf7afa0`, with uncommitted changes
- Files changed: 5, fingerprint `3342d5e35931`
  - `CHANGELOG.md` @ `c9b5830f914f`
  - `src/lliki/core/bootstrap.py` @ `a0e073076d86`
  - `tests/test_agent_detection.py` @ `28fb50f32840`
  - `tests/test_verify.py` @ `87d78ecc10e8`
  - `wiki/docs/INTEGRATIONS.md` @ `358bffaf801b`
- Checks: 2 valid (see Recorded checks)
- Not verified: Windows and macOS: hosted CI runs after the push.
<!-- lliki:managed:end id=task-completion -->
