---
id: "TASK-130"
type: task
title: "Only notes and raw material can be private"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "c053edb011d8"
completed: "2026-12-31"
---

# Goal

Only notes and `wiki/raw/` can be private. Tasks, maintained documents and exploratory documents are shared.
User decision of 2026-12-31. It replaces the part of DEC-014 that lets every kind be private.

# Context

`lliki task start` on a private task writes its ID and title into the shared `wiki/tasks/tasks-index.md`, in 1.3.0 too.

# Acceptance Criteria

- [ ] `--private`, a configuration with `private: true`, and text or a template with `private: true` are refused for
  a task, a doc and an exploratory document before anything is written. The message says what to use instead.
- [ ] Notes, `wiki/raw/`, sessions, the scratchpad, private evidence and `--include-private` do not change.
- [ ] An existing private task keeps its protection. lliki writes its title, file name or slug in no shared file.
- [ ] `lliki doctor` says how to resolve such a file, and `check --strict` still passes.
- [ ] The documentation states the rule in one place. DEC-074 supersedes DEC-014 in part.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3 -m unittest tests.test_private_scope tests.test_wp01_creation tests.test_wp03_task_creation tests.test_index_consistency tests.test_capture tests.test_change_summary tests.test_bare_lists tests.test_group_documents tests.test_creation_ux tests.test_wp07_contract tests.test_issues tests.test_everyday_commands`: passed, 217 tests at `ce7268a37a75` (2026-12-31)
- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3.9 -m unittest tests.test_private_scope tests.test_wp01_creation tests.test_wp03_task_creation tests.test_index_consistency tests.test_capture tests.test_change_summary tests.test_bare_lists tests.test_group_documents tests.test_creation_ux tests.test_wp07_contract tests.test_issues tests.test_everyday_commands`: passed, 217 tests at `ce7268a37a75` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

Only notes and `wiki/raw/` can be private (DEC-074). Creating a private task, doc or exploratory document exits 2 and
writes nothing, for the option, the configuration, the text and the template.

Shared files that named a private task, all fixed: the Current Task line of `tasks-index.md`; `known-issues.md`
(`issues new --found-in`); `decisions.md` and `lessons_learned.md` (`--task`); and the `status_reason` of the task that
`--standby-current` suspends, when the private task has no `id`. They now get no entry or only the ID.

`lliki doctor` reports existing private files as `private-not-a-note`. It is an info line, so `check --strict` passes.

Existing tests changed because they created private files that are now refused: `test_bare_lists`, `test_capture`,
`test_change_summary`, `test_group_documents`, `test_index_consistency` and `test_wp03_task_creation` now mark the file
as an older version did, with unchanged assertions. `test_wp01_creation` and `test_creation_ux` expected the old
behavior. `test_wp07_contract` expects contract 1.1.

Known limit, not changed: a value with a comment (`private: true  # note`) in an existing file is not read as private
by the tasks index and the context export; search does protect it. New files with such a value are refused.

## Validation

- Full suite, split by module, Python 3.14: 1365 tests, 68 modules, no failure.
- Seven of the eight tests in `tests/test_private_scope.py` fail on c053edb; the eighth checks that notes did not change.
- The affected modules on Python 3.9: see Recorded checks.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `c053edb011d8` to `ce7268a37a75`
- Files changed: 27, fingerprint `45e3c7f0f0e1`
  - `CHANGELOG.md` @ `41f4cd084b76`
  - `EXTENSIONS.md` @ `28ed8fa494c5`
  - `src/lliki/__init__.py` @ `a8289c6aa5b3`
  - `src/lliki/cli.py` @ `fae5f5adde48`
  - `src/lliki/core/config.py` @ `f0062c043598`
  - `src/lliki/core/creation.py` @ `3e196167d05c`
  - `src/lliki/core/doctemplates.py` @ `b430c40c6e83`
  - `src/lliki/core/doctor.py` @ `598e8370fe94`
  - `src/lliki/core/indexing.py` @ `08b7dc726bdc`
  - `src/lliki/core/issues.py` @ `767a4523bcab`
  - `src/lliki/core/lifecycle.py` @ `5065223b03e1`
  - `src/lliki/core/records.py` @ `32046effbf1a`
  - `src/lliki/core/tasks.py` @ `81bce44f78f4`
  - `tests/test_bare_lists.py` @ `995b99b06461`
  - `tests/test_capture.py` @ `cc26cc2ff70e`
  - `tests/test_change_summary.py` @ `fba24c01327d`
  - `tests/test_creation_ux.py` @ `81d84b71ea02`
  - `tests/test_group_documents.py` @ `cd4dc8859af1`
  - `tests/test_index_consistency.py` @ `138785fa8f10`
  - `tests/test_private_scope.py` @ `9dadf014afc3`
  - `tests/test_wp01_creation.py` @ `e3028c8b0a5b`
  - `tests/test_wp03_task_creation.py` @ `fee76d109ce4`
  - `tests/test_wp07_contract.py` @ `80dc61fb0d8c`
  - `tests/wp03_support.py` @ `a1108bf3a42d`
  - `wiki/docs/COMMANDS.md` @ `6f358b3e5ffb`
  - `wiki/docs/INTEGRATIONS.md` @ `b59a3fb910be`
  - `wiki/docs/TASK_CONTINUITY.md` @ `6d36941f817d`
- Checks: 2 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI, because nothing was pushed; the full suite on Python 3.9
<!-- lliki:managed:end id=task-completion -->
