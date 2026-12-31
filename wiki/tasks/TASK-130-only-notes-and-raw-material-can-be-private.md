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

- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3 -m unittest tests.test_private_routes tests.test_private_scope tests.test_frontmatter_compat tests.test_wp01_creation tests.test_completion_evidence tests.test_group_documents`: passed, 51 tests at `0afa117f917b` (2026-12-31)
- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3 -m unittest tests.test_worktree_handover tests.test_wp03_note_creation tests.test_wp05_lifecycle tests.test_wp05_evidence tests.test_change_summary tests.test_index_consistency`: passed, 198 tests at `0afa117f917b` (2026-12-31)
- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3.9 -m unittest tests.test_private_routes tests.test_private_scope tests.test_frontmatter_compat tests.test_wp01_creation tests.test_completion_evidence tests.test_group_documents`: passed, 51 tests at `0afa117f917b` (2026-12-31)
- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3.9 -m unittest tests.test_worktree_handover tests.test_wp03_note_creation tests.test_wp05_lifecycle tests.test_wp05_evidence tests.test_change_summary tests.test_index_consistency`: passed, 198 tests at `0afa117f917b` (2026-12-31)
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

Follow-up after the review:

- One reader, `frontmatter.is_private`, decides everywhere. Newly private: a value with a comment, `on`, an empty or
  unclear value, a quoted, indented or capitalized key, a repeated key, blank lines before the front matter, CR line
  endings, a missing closing line, and a BOM in inline text. In a file that is not UTF-8 the key is now read as well;
  without a private key such a file stays shared.
- Text with private front matter is appended only to a private file that Git ignores. Outside Git the flag decides.
- `task resume --from-worktree` refuses a private task with a readable message, and its list of uncommitted files,
  also in `--json`, ends with a count of private wiki files instead of their names.
- `context --json`, messages, warnings, summaries and doctor do not name private files. Doctor advises
  `lliki note -n --private --file FILE`.
- `tests/test_private_routes.py` runs these commands with old private files and searches everything that Git would
  track after each command, and the default output except as named below: `init`, plain `lliki`, `index`, `check` (`--fix`), `doctor`, `context`, `search`,
  `update`, `readme update`, the lists of notes, decisions, lessons and issues, `task` (`new`, `start`, `standby`,
  `block`, `resume`, `complete`, `reopen`, `cancel`, `append`, `summary`, `verify run|status|rerun`,
  `evidence add|capture|remove`), `capture`, `capture record|list`, `issues new|resolve`, `decisions new`,
  `lessons new`, `learning sync`, `append`, `doc` and `explore` (`new`, `append`), `doc` revision states, `note -n`,
  `sessions import`, `templates new` and `cleanup --dry-run`.
  Files only, not output: `context --include` of a private file, `issues resolve --task`, `append`, `doc append`,
  `explore append`, `task append`, the `doc` revision states and `cleanup`. When the private task has no ID, also
  `capture list`, and `task verify run` and `task evidence add` of that task.
  `resume --from-worktree` has its own tests. Not covered: `task verify contrast` and Git hooks.
- `test_frontmatter_compat` expects private for two values that were read as shared: one with a comment and an empty one.

Known limit: `--json` results of a task command name the task that the command changes, also a private one.

## Validation

- Full suite, split by module, Python 3.14: 1375 tests, 69 modules, no failure.
- Seven of the eight tests in `tests/test_private_scope.py` fail on c053edb; the eighth checks that notes did not change.
  Six of the seven tests in `tests/test_private_routes.py` fail on 4ce81d9; the seventh tests the new reader function.
  The three tests added after the second review fail on c0cb6e8.
- With 1,000 task files, median of nine runs, before and after: `tasks list` 249 and 257 ms, `index` 235 and 237 ms.
- The affected modules on Python 3.9: see Recorded checks.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `c053edb011d8` to `0afa117f917b`
- Files changed: 43, fingerprint `55d48ce7a736`
  - `CHANGELOG.md` @ `3f0b4fef8351`
  - `EXTENSIONS.md` @ `7a2538e50c42`
  - `src/lliki/__init__.py` @ `a8289c6aa5b3`
  - `src/lliki/cli.py` @ `9feb2e40917b`
  - `src/lliki/core/append.py` @ `1978f7c8da9c`
  - `src/lliki/core/change.py` @ `e3d0e8d8fff9`
  - `src/lliki/core/changesummary.py` @ `a4f278aeca9b`
  - `src/lliki/core/completion.py` @ `2b81384ae6c2`
  - `src/lliki/core/config.py` @ `f0062c043598`
  - `src/lliki/core/contextexport.py` @ `51d11029e1e0`
  - `src/lliki/core/creation.py` @ `e7c8b8d7a399`
  - `src/lliki/core/docappend.py` @ `c23cbe124fe2`
  - `src/lliki/core/doctemplates.py` @ `b430c40c6e83`
  - `src/lliki/core/doctor.py` @ `ce046a17b4f6`
  - `src/lliki/core/evidence.py` @ `1449036a775b`
  - `src/lliki/core/frontmatter.py` @ `17cbceb197c7`
  - `src/lliki/core/indexcheck.py` @ `8c8cfbbb86eb`
  - `src/lliki/core/indexing.py` @ `b9153842fd30`
  - `src/lliki/core/issues.py` @ `767a4523bcab`
  - `src/lliki/core/knowledge.py` @ `9dfb98560570`
  - `src/lliki/core/learning.py` @ `6655e5d8e202`
  - `src/lliki/core/lifecycle.py` @ `acc2360e0895`
  - `src/lliki/core/notes.py` @ `acbb0a5bfa76`
  - `src/lliki/core/overview.py` @ `59bc78abcd48`
  - `src/lliki/core/records.py` @ `37b8f466013f`
  - `src/lliki/core/tasks.py` @ `a688ad82a810`
  - `tests/test_bare_lists.py` @ `995b99b06461`
  - `tests/test_capture.py` @ `cc26cc2ff70e`
  - `tests/test_change_summary.py` @ `fba24c01327d`
  - `tests/test_creation_ux.py` @ `81d84b71ea02`
  - and 13 more (`git diff --stat c053edb011d8 0afa117f917b`)
- Checks: 4 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI, because nothing was pushed; the full suite on Python 3.9; verify contrast and Git hooks in the route test
<!-- lliki:managed:end id=task-completion -->
