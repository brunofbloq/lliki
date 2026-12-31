---
id: "TASK-143"
type: task
title: "Refuse files that are not regular instead of waiting for them"
status: planned
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
---

# Goal

No command waits forever because the scratchpad or a task file is a FIFO, a device or another file that is not regular (KI-004).

# Context

Reproduced at `8c7993e`, each command under `timeout 5` with exit code 124:

- FIFO as scratchpad: `doctor`, `check`, `context` with and without `--task`, `task list`, `task show`, `task start`, `task standby`, `task resume`, `task complete`, `index --check`, `index tasks`, `update`, `capture record`.
- FIFO as task file: `doctor`, `check`, `index --check`, `index tasks`, `update`, `search`, and `context --task` and `task start` of another task.

So KI-004 names too few commands: starting a task is affected too. A task command that names the FIFO task itself exits 2.
A folder in place of the scratchpad does not block, but the answers differ: `doctor` stops with exit code 2, while `context` and `task list` ignore it.
`lifecycle.other_worktrees_active` already refuses such files from another worktree, and `tests/test_worktree_handover.py` has FIFO tests.

# Scope

- First a list, in the result of this task, of every place that reads the scratchpad or a task file. The reads are spread over many modules (`context`, `tasks`, `knowledge`, `doctor`, `indexing`, `lifecycle`, `capture`, `search` and others).
- One shared function that opens a wiki file without waiting and refuses what is not a regular file, used in all these places.
- One clear message with the path and what to do.

# Acceptance Criteria

- Every command of the lists above ends within a time limit in a test, for a FIFO as scratchpad and as task file.
- The message names the path and the step to repair it. A private task file is not named. The exit code is the one that the command has for an unreadable file.
- The file is checked after it was opened, or in a way that a change between check and open cannot block.
- Regular files, hidden files, files with a BOM or `\r\n`, and symbolic links behave as before.
- The tests are skipped only where the system has no FIFO.
- No other place reads the scratchpad or a task file directly; a test or a search command in the result shows it.
- KI-004 is removed with `lliki issues resolve`.

# Validation

New tests under a time limit, `tests/test_worktree_handover.py`, `tests/test_filesystem_reliability.py`, and the full suite, because the change touches many modules.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/core/fsutil.py`, `src/lliki/core/context.py`, `src/lliki/core/tasks.py`, `src/lliki/core/taskids.py`, `src/lliki/core/lifecycle.py`, `src/lliki/core/knowledge.py`, `src/lliki/core/indexing.py`, `src/lliki/core/indexcheck.py`, `src/lliki/core/doctor.py`, `src/lliki/core/contextexport.py`, `src/lliki/core/evidence.py`, `src/lliki/core/verify.py`, `src/lliki/core/changesummary.py`, `src/lliki/core/completion.py`, `src/lliki/core/append.py`, `src/lliki/core/notes.py`, `src/lliki/core/revision.py`, `src/lliki/core/issues.py`, `src/lliki/core/records.py`, `src/lliki/core/capture.py`, `src/lliki/core/search.py`, `src/lliki/core/update.py`, `src/lliki/core/bootstrap.py`, `src/lliki/core/migration.py`, `src/lliki/core/backups.py`, `src/lliki/hooks.py`, `src/lliki/cli.py`, `tests/`, `wiki/docs/`, `CHANGELOG.md`

# Dependencies

- None. Fixes KI-004.
