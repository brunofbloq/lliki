---
id: "TASK-127"
type: task
title: "Use the repository of the project root, not inherited Git variables"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "42df3af63b5f"
completed: "2026-12-31"
---

# Goal

Every lliki command uses the Git repository that contains the project root, and writes to no other one.

# Context

Fixes KI-006. A Git hook sets `GIT_DIR`, and lliki passed it on to every `git` it started, also with `--root` at another repository.

# Scope

The places in `src/` that start Git: `gitinfo`, `doctor`, `cleanup` and `verify`. Commands that the user gives to lliki keep their environment, except in the temporary checkout of `task verify contrast`.

# Acceptance Criteria

- With `GIT_DIR`, `GIT_COMMON_DIR` or both at repository A, `init`, `update`, task creation and a read command on B use B, and A stays byte-identical.
- lliki keeps working in a hook of the same repository, also in a linked worktree and with `GIT_INDEX_FILE`.
- A bare repository with `GIT_WORK_TREE` keeps working. A root without Git writes nothing to the repository in `GIT_DIR`.
- No further Git process in normal use.

# Implementation

- `gitinfo.run_git` is the only place that starts Git. The rules and their reasons are in DEC-071.
- Also found: `git worktree add` with an inherited absolute `GIT_INDEX_FILE` overwrites that index, so `task verify contrast` in a pre-commit hook made an empty commit. The index now goes only to commands that read it.
- Found in review: the check that `contrast` runs in its temporary checkout got the hook's index too, so a check with `git add` put the old code in the commit. It now runs without the repository variables. No other user command runs outside the user's own folder.

# Validation

- Before, at `42df3af`: 10 of the 16 tests in `tests/test_git_environment.py` fail. The other six guard behaviour that must stay.
- After: they pass, and A is byte-identical after `init`, `update`, task creation, a recorded check, standby and `doctor`.
- Full suite in a clean clone, Python 3.14: 67 modules, 1344 tests, all pass. Python 3.9: 13 affected modules pass.
- Time of `doctor`, `task list` and `task show`, median of 25 runs each: 149, 132 and 141 ms before; 156, 132 and 135 ms after.

# Result

- Resolved KI-006: `lliki init` follows inherited Git repository variables instead of --root (every command uses the repository that contains the project root (DEC-071))

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest tests.test_git_environment tests.test_gitinfo_overhead`: passed, 19 tests at `308b30bca3e4` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `42df3af63b5f` to `308b30bca3e4`
- Files changed: 8, fingerprint `2c282b0faa40`
  - `CHANGELOG.md` @ `3c67414d1df8`
  - `src/lliki/core/cleanup.py` @ `8f53dbc854d6`
  - `src/lliki/core/contrast.py` @ `7faaad72c2fe`
  - `src/lliki/core/doctor.py` @ `8e167be3bacf`
  - `src/lliki/core/gitinfo.py` @ `1116a374b61d`
  - `src/lliki/core/verify.py` @ `eeb052f4a75c`
  - `tests/test_git_environment.py` @ `f61eca4b5885`
  - `wiki/docs/COMMANDS.md` @ `f9e509e19434`
- Checks: 1 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI: nothing is pushed. A repository that Git refuses because of its owner.
<!-- lliki:managed:end id=task-completion -->
