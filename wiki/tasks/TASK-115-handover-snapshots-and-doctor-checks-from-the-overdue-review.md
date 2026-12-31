---
id: "TASK-115"
type: task
title: "Handover snapshots and doctor checks from the overdue review"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "9eada627dfbf"
completed: "2026-12-31"
---

# Goal

A saved task handover is never lost, takeover reads only this repository's own worktrees, and doctor warnings do not depend on history shape or on local folders.

# Context

An overdue review of `c9f7f4c` reported one data loss in the handover snapshots and six smaller defects in takeover, linked worktrees and the document checks. Each one is reproduced by a regression test before its fix.

# Scope

`lifecycle.py` (snapshots and takeover, not `complete`), `gitinfo.py`, `docrefs.py`, the related doctor checks, their tests and documentation. No change to the completion branch, the context export or indexing.

# Acceptance Criteria

- A saved handover with different text stays readable after any later save, and the output says where it is.
- `resume` restores the text that was edited last, not the text that was saved last.
- Takeover refuses a source behind a linked `wiki/` or `wiki/tasks`, and an unrelated repository at a stale worktree path.
- Worktrees with a relative `gitdir` record are recognised.
- `doc-backing-changed` compares content with the reviewed commit.
- A backed-by marker in inline code is ignored.
- `check --strict` gives the same result with and without a local `.claude/` folder, and KI-002 is resolved.
- Each fix has a test that fails without it.

# Result

1. Handover: a different saved text is written to `kept-<task>-<hash>.json` instead of being overwritten; `resume` restores the newer text and names the other file (DEC-067). A text never outranks one that was made from it, whatever the file times say; two separate edits of one source are both kept with a warning. An unreadable snapshot now stops the command, as DEC-031 already required.
2. Takeover refuses, and `task show` skips, a source behind a linked `wiki/` or `wiki/tasks`.
3. A worktree counts only when its `.git` file points back to this repository's record.
4. A relative `gitdir` record is resolved from its own folder. Also seen with a real `git worktree add --relative-paths` (Git 2.56.1).
5. `doc-backing-changed` compares the file on disk with the reviewed commit, with the path taken literally.
6. Backed-by markers in inline code are skipped, also when the code span goes over several lines.
7. Paths under `.claude/` are never reported as missing, also when a repository tracks that folder.

- Resolved KI-002: An ignored `.claude/` folder makes `lliki check --strict` fail in this repository (paths under .claude/ are no longer checked, so a local folder cannot change the result)

Minor findings: the repeated worktree warning after a takeover is fixed. The FIFO hang is KI-004, because the reads are spread over many commands, some in files outside this task. The supersession wording is KI-005.

# Validation

- Each fix: its regression test failed before the change and passes after it.
- Full suite, one process per test module: 1207 tests, 2 skipped, no failure, on Python 3.14.10 and on 3.9.25 (Linux).
- compileall and `templates validate` pass.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_worktree_handover.py`: passed, 30 tests at `be1c93ebd1f7` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_knowledge_hygiene.py`: passed, 49 tests at `be1c93ebd1f7` (2026-12-31)
- `python3 -m lliki templates validate`: passed at `be1c93ebd1f7` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `9eada627dfbf` to `be1c93ebd1f7`
- Files changed: 7, fingerprint `22bfaaef82cf`
  - `CHANGELOG.md` @ `081a8a4643b6`
  - `src/lliki/core/docrefs.py` @ `e6c439c880ba`
  - `src/lliki/core/gitinfo.py` @ `51d893728e4e`
  - `src/lliki/core/lifecycle.py` @ `6afb58dcbd5f`
  - `tests/test_knowledge_hygiene.py` @ `fc5edfac4b2d`
  - `tests/test_worktree_handover.py` @ `8259466c2bb4`
  - `wiki/docs/TASK_CONTINUITY.md` @ `0d5971549ea6`
- Checks: 3 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI: nothing is pushed.
<!-- lliki:managed:end id=task-completion -->
