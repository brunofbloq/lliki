---
id: "TASK-098"
type: task
title: "Handover across linked worktrees: reproduce and close the gap"
status: completed
priority: normal
created: "2026-12-25"
updated: "2026-12-25"
tags: ["lifecycle", "worktrees", "handover"]
completed: "2026-12-25"
---

# Goal

Establish whether `lliki task standby` followed by `lliki task resume` (or
`start`) carries a task's handover between two linked worktrees of one clone,
and close only the gap that a reproduction shows. A new worktree starts with no
scratchpad; the scratchpad must stay per worktree and must never be a link.

# Context

- Snapshots are written by `standby`/`block`/`complete`/`cancel` to
  `<git-common-dir>/lliki/handover/` (DEC-031), which linked worktrees share.
- Benchmark evidence (external A/B benchmark, not copied here): agents linked the
  ignored scratchpad between worktrees to keep handover, which broke the write
  path (LL-003), and the handover did not reach the other checkout.
- Across clones and machines only committed files travel; snapshots never do.

# Acceptance Criteria

- The standby-then-start path across two linked worktrees is verified by a test
  and its documented behaviour is stated.
- A task left active in one worktree without a standby is named from another
  worktree (`task show --json` and the activation warning) without copying,
  following or changing that worktree's scratchpad.
- Nothing is refused for this reason; no scratchpad is shared or linked.
- Documentation states the handover path and the cross-clone limit.
- Python 3.9 compatible; no new dependency; no change to the snapshot format.

# Implementation

- Reproduction (scratch repositories under the temporary directory, not in the
  worktree): standby in worktree A, then start in worktree B restores the marker
  (works); active in A without standby, then start in B claims a fresh scratchpad
  with no warning and both worktrees show the task active (the gap).
- `src/lliki/core/gitinfo.py`: `linked_worktrees()` (reads Git's `worktrees/*/gitdir`
  records; no extra Git process, so the per-command call count is unchanged).
- `src/lliki/core/lifecycle.py`: `other_worktrees_active()` (skips symlinked
  scratchpads, requires the other route and an `active` task file), reported by
  `show_task` and as an activation warning.
- `src/lliki/cli.py`: one text line per other worktree in `task show`.
- `tests/test_worktree_handover.py`: real `git worktree add` fixtures.
- Docs: `wiki/docs/TASK_CONTINUITY.md` (linked worktrees), `EXTENSIONS.md`
  (`task show --json` key). Decision: DEC-051.
- Known limit, recorded in the known-issues list: a scratchpad rewritten without
  its `## Task` file line is not recognised as active, so `standby` does not
  snapshot it.

# Validation

- Reproduction in scratch repositories, before and after the change (see
  Implementation).
- `tests/test_worktree_handover.py` (6 tests, real `git worktree add` fixtures)
  pass; `tests/test_gitinfo_overhead.py` still pins one Git call per command (the
  first version used `git worktree list` and broke that pin; it now reads Git's
  records instead).
- Full unittest suite: 1005 tests OK, 2 skipped (before this task: 989 OK).
- `compileall`, `templates validate`, Python 3.9 lifecycle tests, `doctor --strict`
  and `index --check`: see the commit log for the run on this tree.

# Result

- The standby-then-start handover across linked worktrees already worked; it is
  now covered by a test and documented, with no change to the snapshot format.
- The gap was visibility only: unsaved active work in another worktree was not
  named anywhere. `task show` now names those worktrees (JSON key
  `active_in_other_worktrees`), and an activation that leaves another worktree
  holding the task warns with the `standby` step. Nothing is copied, linked or
  refused.
- Not done, by decision (DEC-051): automatic snapshot on start, scratchpad
  sharing, and refusing activation while another worktree holds the task.
- Across clones and machines only committed files travel (documented).
