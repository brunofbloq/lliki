---
id: "TASK-143"
type: task
title: "Refuse files that are not regular instead of waiting for them"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "1e886e1feb94"
completed: "2026-12-31"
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

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest tests.test_regular_files tests.test_worktree_handover tests.test_filesystem_reliability tests.test_everyday_commands tests.test_wp03_record_integrity`: passed, 169 tests at `fe4e0d8149b6` with uncommitted changes (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

- Resolved KI-004: A FIFO in place of the scratchpad or a task file blocks several commands (reads of the scratchpad and task files go through fsutil.open_regular)
- `fsutil.open_regular` checks the type, opens without waiting, and checks the opened file again. It raises `NotRegularFile` with the path relative to the repository, never the absolute one, and the repair. `read_regular_bytes`, `read_regular_text` and `read_text_exact` use it.
- Exit codes for a FIFO are those for a file without read permission, for the 27 commands compared. Before, 28 pairs of command and scenario (FIFO as scratchpad or as task file) hung; now none does. `update` hung in the README search (`readme.py`), and both agent hooks hung too.
- A command that goes on without the scratchpad says so on stderr, or in `warnings` of a context export.
- A task file is named in full only when Git tracks it with a text that is not private. Otherwise the message shows `TASK-002*.md`, or `*.md` for a name without an ID.
- Changed on purpose: `task list`, `task show`, `task start`, `index tasks` and others skipped a FIFO task file in silence and exited 0. They now exit 2 like for an unreadable file, so one test in `tests/test_worktree_handover.py` expects 2. A new task is refused before it is written.
- A folder as scratchpad still exits 1 for `task start` and `task resume`, which an older test requires, and 2 for `doctor`. It now gets the same message in both `doctor` and `context`.
- Outside the allowed paths, accepted by the orchestrator: `src/lliki/core/readme.py` and `src/lliki/core/change.py`, one read each. Without the first, `update` still hangs.
- TASK-142 names the tasks that fix the known issues instead of the issue numbers, so that `lliki check --strict` does not fail when one is resolved.
- `lliki issues new` could give the number of a resolved issue twice: `issues._highest_used` skipped a task file that is not regular or has no read permission. It now stops with exit code 2, also for the issue list of another worktree.
- Validation at `8c50c26`, in a clean clone: the full suite on Python 3.14 (73 modules, 1457 tests, 0 failed, 4 skipped), 26 affected modules on Python 3.9 (635 tests, 0 failed, 1 skipped), and `lliki templates validate`. The recorded check in this file covers only the test modules that it names.

Places that read the scratchpad or a task file, all through the shared function:

- Scratchpad: `context.scratchpad_route`, `context.scratchpad_problem`, `contextexport._scratchpad_resume`, `doctor.run_doctor`, `lifecycle._read_scratchpad`, `lifecycle.takeover_source`, `hooks._session_context`, `cli._template_diff`.
- Task files: `tasks.parse_frontmatter` (used by `load_tasks`, `taskids.scan`, `active_task_record`, `shown_path`), `doctor._frontmatter_data`, `doctor._check_issue_references`, `knowledge.discover` (search, context, check), `indexcheck.broken_links`, `indexing._read_text`, `indexing.is_private_document`, `issues._highest_used`, `issues.resolve`, `contextexport.build`, `lifecycle` (`transition`, `_front`, `other_worktrees_active`), `evidence`, `completion.record_evidence`, `verify._share`, `verify.status`, `changesummary.summarize`, `append._read_checked`, `revision.set_revision`, `tasks.migrate_task_backups`.
- Any wiki file, so also these: `doctor.run_doctor`, `readme.discover_established`, `change.changed_files`, `verify._blob`, `backups` (`sha256_of`, `create_backup`, `safe_update`), `migration._retire`, `bootstrap.apply_template_pack`, `notes`, `evidence.read_text_for_context`.
- `NoDirectReadTests` in `tests/test_regular_files.py` counts every direct read in `src/lliki` and fails for a new one.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `f3de088995e3` to `fe4e0d8149b6`, with uncommitted changes
- Files changed: 29, fingerprint `094d128a8529`
  - `CHANGELOG.md` @ `782002b7f6f9`
  - `src/lliki/cli.py` @ `f5bf62d9de5e`
  - `src/lliki/core/append.py` @ `30f05199ad5d`
  - `src/lliki/core/backups.py` @ `bc3967c0118b`
  - `src/lliki/core/bootstrap.py` @ `19b4558f8711`
  - `src/lliki/core/change.py` @ `1dec8f0afffa`
  - `src/lliki/core/context.py` @ `291879733695`
  - `src/lliki/core/contextexport.py` @ `aafdc1ed32dd`
  - `src/lliki/core/doctor.py` @ `ea09bf10f114`
  - `src/lliki/core/evidence.py` @ `db0a3eac25d4`
  - `src/lliki/core/fsutil.py` @ `9a9c85729511`
  - `src/lliki/core/indexcheck.py` @ `4e1317e4e942`
  - `src/lliki/core/indexing.py` @ `04166baafde9`
  - `src/lliki/core/issues.py` @ `076405d5c209`
  - `src/lliki/core/knowledge.py` @ `01cc1f297eff`
  - `src/lliki/core/lifecycle.py` @ `71c5b806893c`
  - `src/lliki/core/migration.py` @ `423da9b53a93`
  - `src/lliki/core/notes.py` @ `046ab02741a4`
  - `src/lliki/core/readme.py` @ `6bfa3519479a`
  - `src/lliki/core/taskids.py` @ `a75a4bec7be1`
  - `src/lliki/core/tasks.py` @ `cf75ed56e81a`
  - `src/lliki/core/update.py` @ `ffce4974ab49`
  - `src/lliki/core/verify.py` @ `e1b8a609b61b`
  - `src/lliki/hooks.py` @ `7316a80bc952`
  - `tests/test_everyday_commands.py` @ `a68773710313`
  - `tests/test_regular_files.py` @ `4e2703a00406`
  - `tests/test_worktree_handover.py` @ `1392569ec7cb`
  - `tests/test_wp03_record_integrity.py` @ `95a13c0fcf51`
  - `wiki/docs/TASK_CONTINUITY.md` @ `4e6655bea223`
- Checks: 1 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI; a real device file other than /dev/null; Python 3.9 only for the 26 affected test modules
<!-- lliki:managed:end id=task-completion -->
