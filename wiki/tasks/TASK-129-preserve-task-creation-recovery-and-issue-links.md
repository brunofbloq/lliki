---
id: "TASK-129"
type: task
title: "Preserve task creation recovery and issue links"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "6af45232dcea"
completed: "2026-12-31"
---

# Goal

Handle failed starts safely after TASK-126.

# Acceptance Criteria

Check the index before allocating an ID, preserve issue links on late failures and give actionable refusal messages.

# Validation

Five regression tests failed on 6af4523 and pass with the fixes. Python 3.14 ran 1340 tests across 66 modules with four skips. Python 3.9 ran 71 tests across five affected modules with two skips. No failures.

# Result

Creation previews the tasks index, links the issue before refresh and start, and gives recovery instructions for late failures. Refusals point to the existing active task or the template to correct.

<!-- lliki:managed:start id=task-checks -->

# Recorded checks

- `python3 -m lliki templates validate`: passed at `5b6c3145554f` (2026-12-31)
- `python3 -m compileall -q src tests`: passed at `5b6c3145554f` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_wp03_task_creation.py`: passed, 30 tests at `5b6c3145554f` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `6af45232dcea` to `5b6c3145554f`
- Files changed: 5, fingerprint `bdadd862c833`
  - `README.md` @ `3094fcc2d012`
  - `src/lliki/cli.py` @ `6eb352ed788a`
  - `src/lliki/core/creation.py` @ `1dfa541e82ab`
  - `tests/test_wp03_task_creation.py` @ `1caf3668ea11`
  - `wiki/docs/COMMANDS.md` @ `336174c4d9ef`
- Checks: 3 valid (see Recorded checks)
- Not verified: PowerShell, Windows, macOS and hosted CI.
<!-- lliki:managed:end id=task-completion -->
