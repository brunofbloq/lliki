---
title: "Change Summary"
created: "2026-12-27"
updated: "2026-12-27"
tags: []
---

# Change Summary

`lliki task summary` gives the reviewer of a change one short page: what was asked,
which checks still hold, what is missing and which files are out of scope. It is
built from the task, its recorded checks ([VERIFY.md](VERIFY.md)) and Git, without a
language model and without running a check. See DEC-060 and DEC-061.

```bash
lliki task summary TASK-042 --base main > summary.md
lliki task summary --base main > summary.md            # the active task; its name goes to stderr
```

| Part | Source |
| --- | --- |
| Goal | First paragraph of the task's Goal section |
| Decisions that apply | `DEC-nnn` ids the task names |
| Checks | Recorded checks with their state now |
| Missing or open | No check, a failed or outdated check, no changed test file, open `KI-nnn` issues the task names |
| Files | Everything that differs from the point where the branch left `--base`, committed or not |
| Outside the paths this task may change | See below |

Without `--base`, the first of `main`, `master`, `origin/main` and `origin/master`
is used. The page shows the recorded command lines, so read it before you share it.
A private task is refused. The summary reports facts; it does not say that a change
is correct.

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

`tests/test_change_summary.py`.
