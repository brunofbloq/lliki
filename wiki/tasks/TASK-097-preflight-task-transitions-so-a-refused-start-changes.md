---
id: "TASK-097"
type: task
title: "Preflight task transitions so a refused start changes nothing"
status: completed
priority: normal
created: "2026-12-25"
updated: "2026-12-25"
tags: ["lifecycle", "scratchpad", "safety"]
completed: "2026-12-25"
---

# Goal

`lliki task start|standby|block|resume|complete|reopen|cancel` never leaves a
task half-changed when a write target is refused. A symlinked
`wiki/tasks/scratchpad.md` must make the command refuse before any file changes,
and the message must say what to do.

# Context

- Benchmark LL-003 (in the external A/B benchmark, not copied here): with the
  scratchpad symlinked, `lliki task start` set the task `active`, wrote a backup,
  then failed with `Refusing to write through symlink` (exit 2).
- Cause: `lifecycle.transition` wrote the task file before the scratchpad; the
  refusal came from `fsutil.atomic_write_bytes` after the first write.
- Reproduced on 2026-12-25 with the CLI in a scratch repository before the change.

# Acceptance Criteria

- For every task transition that writes the scratchpad (start, resume, standby,
  block, complete, cancel, reopen, and `--standby-current` switching), a symlinked
  scratchpad is refused before any effect: the task file, the handover snapshot,
  the tasks index and the other task of a switch are unchanged (byte-identical
  tree, including `.git`).
- A symlinked or non-regular task file or tasks index is refused the same way.
- A transition that does not write the scratchpad (for example `block` of a
  non-active task) still works with a symlinked scratchpad.
- The refusal keeps the symlink rule (no write through a link), uses the same
  refusal path as the other lifecycle refusals (exit 1, JSON `error`), and says
  what to do: keep a copy, replace the link with a regular file, rerun, and use
  `standby`/`resume` for handover between worktrees.
- `--dry-run` reports the same refusal and writes nothing.
- Python 3.9 compatible; no new dependency.

# Implementation

- `src/lliki/core/lifecycle.py`: `transition` computes the write targets of the
  call (task file, scratchpad and its handover snapshot when written, tasks
  index when the call changes something, the switched-out task and its snapshot,
  the orphan snapshot when unsaved scratchpad text would be kept) and preflights
  them before the switch-out step and before any write.
- `src/lliki/core/localstate.py`: `state_path()` exposes the snapshot file path
  for the preflight without creating it.
- `tests/test_lifecycle_preflight.py`: refusal per transition and per target,
  unchanged-tree checks, the allowed non-scratchpad transition.
- Decision: DEC-050.

# Validation

- Before the change: reproduction shows the task `active` after a refused start
  (see Context).
- `tests/test_lifecycle_preflight.py`: 10 tests; 9 fail on `main` and all 10
  pass on the branch (the one that passes on `main` is the non-regression case).
- Full unittest suite: 999 tests OK, 2 skipped (main: 989 OK, 2 skipped).
- `compileall -q src`, `lliki templates validate`, Python 3.9.25 (`uv`) run of the
  lifecycle tests and an AST parse of the changed files: all pass.
- CLI reproduction in a scratch repository: before, `task start` left the task
  `active` and wrote a backup, exit 2; after, exit 1 with nothing changed.

# Result

- Fixed: a refused lifecycle command changes nothing. The refusal is
  `unsafe-target` (exit 1) with recovery steps; `--dry-run` reports it too.
- Documented in `wiki/docs/TASK_CONTINUITY.md` and `EXTENSIONS.md` section 5.1;
  CHANGELOG under Unreleased; DEC-050.
- Not changed: the symlink rule itself; `doctor` and the index refresh behaviour.
- Remaining limit: preflight checks the state at call time. A file that becomes
  a link between preflight and write still fails mid-command; the idempotent
  repeat then completes the remaining effects.
