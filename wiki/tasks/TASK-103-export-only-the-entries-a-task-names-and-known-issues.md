---
id: "TASK-103"
type: task
title: "Export only the entries a task names, and known issues"
status: completed
priority: normal
created: "2026-12-27"
updated: "2026-12-27"
tags: []
completed: "2026-12-27"
---

# Goal

A task's context export holds the decisions, lessons and known issues the task names, instead of whole logs or replaced text.

# Context

On `lliki` 1.2.0, a task that linked `wiki/decisions.md` exported the whole log first and lost the decisions it named (TASK-099 and LLIKI-074 at the default budget). A replaced decision was exported in full, omitted entries had no title, and a known issue was only listed as a file. DEC-057 records the design.

# Acceptance Criteria

- A link to a record log exports only entries named by id; `--include` still exports the whole file.
- Current decisions come before linked documents; a fully replaced decision is one line with its Status and is never ranked.
- Omitted entries carry their title.
- A task that names a `KI-nnn` id exports that entry only; an unlisted id is a warning.
- Doctor reports duplicate issue ids, and unlisted ids named by unfinished, non-private tasks.
- The managed rules tell agents when to log a known issue.

# Implementation

- `src/lliki/core/contextexport.py`: selection, ordering and rendering; entries are read with `records.scan`.
- `src/lliki/core/issues.py`: read-only access to the known-issues list.
- `src/lliki/core/doctor.py`: `_check_issue_references`, and the issue list in the duplicate-id check.
- Rules and known-issues template (all copies), template pack 0.9.0, `TASK_CONTINUITY.md`, `EXTENSIONS.md`, CHANGELOG, DEC-057.

# Validation

- `tests/test_context_entries.py`: 13 tests.
- Full suite on Linux, Python 3.13: 1,069 tests pass.
- `lliki doctor --strict` on this repository: 0 errors, 0 warnings.
- Export at the default budget, complete decisions and lessons before and after: TASK-098 2 to 3, TASK-099 0 to 2, LLIKI-074 0 to 5; five other sampled tasks unchanged.

# Result

Implemented as specified. Tasks that relied on a link to export a whole log now need `--include`. Two parallel branches can still pick the same issue id; doctor reports it after the merge.
