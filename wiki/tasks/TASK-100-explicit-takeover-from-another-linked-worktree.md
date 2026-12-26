---
id: "TASK-100"
type: task
title: "Explicit takeover from another linked worktree"
status: completed
priority: normal
created: "2026-12-26"
updated: "2026-12-26"
tags: []
completed: "2026-12-26"
---

# Goal

Let a person explicitly take over the unsaved scratchpad of another linked worktree of the same repository, without copying anything automatically or anything beyond the scratchpad.

# Context

DEC-051 names unsaved work in another worktree but never copies it, and the only supported handover needs the other worktree's owner to run `standby`. DEC-055 records the design.

# Acceptance Criteria

- `lliki task resume TASK --from-worktree PATH` copies the source scratchpad, labelled as unsaved and possibly outdated, and lists the source's uncommitted files by name without copying them.
- It refuses, with nothing changed: a PATH that is not a linked worktree of this repository, this worktree, a symlinked or non-regular source scratchpad, a source that does not name the task as active, and a worktree that already holds the task.
- The source is never changed; this worktree's own saved handover is kept; unsaved local content is preserved first.
- The flag is a usage error on every other command; nothing happens without it.

# Implementation

- `src/lliki/core/gitinfo.py`: `uncommitted_paths` (names only, `--no-optional-locks`), `linked_worktrees(include_main=...)`.
- `src/lliki/core/lifecycle.py`: `takeover_source`, `takeover_banner`, the `from_worktree` argument of `transition`, the `taken-over` scratchpad action, and the `takeover` result object.
- `src/lliki/cli.py`: `--from-worktree` on `task resume`; text output lines.
- Tests: `TakeoverTests` in `tests/test_worktree_handover.py`.
- Docs: `wiki/docs/COMMANDS.md`, `wiki/docs/TASK_CONTINUITY.md`, `EXTENSIONS.md` 5.1, CHANGELOG, DEC-055.

# Validation

- `TakeoverTests` (8 tests) and the existing handover tests pass on Python 3 and 3.9; the FIFO source test returns without blocking.
- Full suite `python3 -m unittest discover -s tests` (isolated `TMPDIR`, `GIT_CEILING_DIRECTORIES=/tmp`): 1046 tests OK, 2 skipped.
- Not run here: Windows and macOS (CI pending on the PR).

# Result

Implemented as specified. The takeover is explicit, the banner labels the copied text, uncommitted files are listed and not copied, and every refusal leaves both worktrees unchanged. Known limit: the copied text can be stale and is not verified; the source keeps its active status until its owner runs `standby`.
