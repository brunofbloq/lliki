---
title: "Change Summary"
created: "2026-12-27"
updated: "2027-01-01"
tags: []
---

# Change Summary

`lliki task summary` gives the reviewer of a change one short page: what was asked,
which files the task changed, which checks still hold, what no check covers and what is
missing. It is built from the task, the records on this machine ([VERIFY.md](VERIFY.md),
[CAPTURE.md](CAPTURE.md)) and Git, without a language model and without running a check.
See DEC-060, DEC-061 and DEC-083.

```bash
lliki task summary TASK-042 > summary.md               # the work of the task
lliki task summary > summary.md                        # the active task; its name goes to stderr
lliki task summary TASK-042 --since 3b1c0de84a55       # only what changed after this commit
lliki task summary TASK-042 --base main                # everything that differs from main
```

| Part | Source |
| --- | --- |
| Goal | First paragraph of the task's Goal section |
| Decisions that apply | `DEC-nnn` ids the task names |
| Checks | Recorded checks with their state now, the shared lines of the task file without a record here, and the command that repeats them |
| Acceptance criteria | Only when a check is [linked](VERIFY.md#link-a-check-to-an-acceptance-criterion) to one: each criterion with the state of the checks that the author linked. Not a judgement of the criterion |
| Missing or open | No check, a failed, outdated or skipped check, criteria without a linked check, no changed test file, open `KI-nnn` issues the task names |
| Captured failures that never passed | `lliki capture`, all worktrees of the clone: command, exit code and time of each failure in this task, no output. Failures without a task are counted |
| Files and Commits | The work of the task, see below |
| Not watched by a valid check | Changed files, for example a new test file: a check that passed before it existed stays valid. A check whose tests were all skipped does not count |
| Outside the paths this task may change | See below |

Valid means that a check passed and the files it watched are unchanged, so it can be
skipped. It does not mean that somebody looked at the code.

A failed or outdated check, and a criterion linked to one, is never cut from the page. Any other list that is cut says how
many entries are missing, and the page names the `--json` command that prints all of them.
Private files are counted and not named. The page shows command lines, with recognizable secrets masked
and home folders as `~`. It does not recognize every secret, so read it before you share it. A private task is refused. The summary reports facts; it does not say that a
change is correct.

## Which files belong to the task

The work starts where `task start` ran and ends at the current state, or, for a completed
task, where its [completion evidence](TASK_CONTINUITY.md) says. Later commits on the same
branch are then counted only, with the `--since` command that shows them. Of the commits in
between, those that came by a merge, a rebase or a fast forward from another branch, or that
are on main, are counted and their files are not listed. This is the rule of plain
`lliki context` (DEC-082), and the completion evidence and the notes of `task complete`
use it too.

The page says so when Git cannot separate the work:

- a clone has no reflog, so nothing says which commits were made on the branch;
- other work changed the same file, so the line counts include it;
- a completed task was squashed, and a file is not in its completion evidence;
- the start commit is gone, or no start is known. Then name it with `--base`;
- the clone is shallow and its history ends inside the task. The commit at the cut looks as if it had
  created every file, so its files are not listed. `git fetch --unshallow` gets the rest. What is
  complete after the cut works as in a full clone, for example with `--since`;
- another task ran on the same branch at the same time. Nothing is left out for it: the page says
  that its commits may be in here. It says so only when the other task was started at a commit of
  this range, before the end, and has a commit after that in the range.

Work of the task that is on main, because the branch was made later, is counted as "on main or from
other branches" and not listed. `--base COMMIT` counts it. The completion evidence and the block
below have the same lines.

Not noticed: a commit without a task that was made on the same branch while the task was
open, and another task that started at the same commit as this one, before it, or whose start
commit a rebase replaced. `--since` takes the commit that was read last. After a rebase, a commit with an
unchanged diff is not listed again; one that changed is listed as a whole.

## The block of `task complete`

`lliki task complete` ends with a short text to copy for the reviewer: the commit range, the
open points and the summary command, to run in the project folder. The number of files is that
of the commit range; uncommitted files, without the task records, have their own number. With `--json` it is in
`review`. A private task has none, and so does a repository without a commit.

```text
TASK-042: Fix the parser
- Commits: `f1064ae917d9..3b1c0de84a55` (2 commits, 3 files)
- Open points:
  - 1 uncommitted file is not in this range: commit it first
  - 1 changed file that no valid check watched
  - not verified: Windows
- In the project folder: `lliki task summary TASK-042`
```

## Allowed paths

Add this section to a task to limit it:

```markdown
## Allowed Paths

- `src/auth/`
- `tests/**/test_auth*.py`
```

A folder covers everything in it; `*` stays inside one folder and `**` does not. The
summary lists every changed file outside these paths. Without the section nothing is
checked. Files in `wiki/tasks/`, `wiki/decisions.md` and `wiki/lessons_learned.md`
are always allowed. This cannot notice an unwanted change inside an allowed file, and
nothing is blocked.

## Do the new tests notice the change?

```bash
lliki task verify run TASK-042 -- python -m unittest discover -s tests
lliki task verify contrast TASK-042
```

`contrast` takes a recorded check that is `valid`, checks out the code from before
the change in a temporary worktree, copies the change's test files in and runs the
command there. Your checkout is not touched and repository hooks do not run.

| On the old code the test | Meaning |
| --- | --- |
| fails | It notices this change |
| passes | It protects existing behaviour, but does not show that the change works. This is often intended |
| is inconclusive | It could not run, for example because the old code lacks a function it uses |

Each new or changed test is reported for `python -m unittest` and `pytest`. For any
other command the whole command is reported, and only when it passes on the old code
without the new tests. If the command reads the new code, for example through an
installed copy, every result is inconclusive.

`contrast` runs project code: it shows the stored command and asks first, and needs
`--yes` without a terminal. A test counts as a test file by its folder (`tests/`) or
name (`test_*.py`, `*.test.ts`, `*_test.go`).

## Tests

`tests/test_change_summary.py`, `tests/test_review_scope.py`, `tests/test_meeting_points.py`.
