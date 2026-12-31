---
title: "Recorded Checks"
created: "2026-12-27"
updated: "2026-12-27"
tags: []
---

# Recorded Checks

`lliki task verify` records what a check returned and which files it read, so the
next agent or colleague session can see whether a "tests pass" still holds without
running anything. See DEC-058.

```text
lliki task verify run [TASK] [--watch PATH]... [--timeout SECONDS] [--cwd PATH] [--shared] [--json] -- COMMAND [ARG ...]
lliki task verify status [TASK] [--check] [--json]
lliki task verify rerun [TASK [N ...]] [--all] [--yes] [--json]
lliki task verify contrast [TASK [N]] [--base REF] [--yes] [--json]
lliki task verify forget TASK N [--json]
```

Without `TASK`, the task that this worktree's scratchpad names is used and its name is
printed. With no such task, more than one, or one that is completed or cancelled,
the command stops with exit 2 (`no-active-task` with `--json`) and runs nothing.

| State | Meaning | Next step |
| --- | --- | --- |
| `valid` | It passed, and the files it watches are unchanged | Skip it |
| `outdated` | It passed, but a file it watches changed | Repeat this one |
| `failed` | The last run failed or timed out | Start here |

`status` also reports `unrecorded` when a task describes a validation and this
machine has no record of one, and which files of a finished task's
[completion evidence](TASK_CONTINUITY.md) changed since. `task complete` warns when
a task describes a validation and no check is recorded.

## Which files are watched

1. **Python commands** (`python ...`, or a script such as `pytest` that starts with
   Python): an audit hook lists the repository files the process opens, and follows
   child Python processes that keep the environment. The hook is a `sitecustomize`
   module in a temporary directory, for that run only.
2. **`--watch PATH`**: files or directories you name. A new file in a named
   directory also makes the result outdated.
3. **Otherwise every tracked or new file**, except `wiki/tasks/`. This is also the
   fallback when a Python check starts a child that cannot be followed, such as
   Node, a shell or `python -I`, or loads compiled code that can open files unseen
   (below). It is safe and saves little, so prefer `--watch` for those. Git as a
   child is ignored.

### Compiled code

Python reports the files that Python code opens. A compiled module can open files
without that, so a check that loads one watches every file, and `run` says which
module it was (DEC-063). `--watch PATH` narrows it again: name the files that module
reads. Three cases do not need it:

- SQLite: the database a check connects to is watched, with its `-wal` file. A
  database attached with `ATTACH` is not seen;
- the standard library, except `dbm` and libraries loaded with `ctypes`;
- packages that only work on data they are given, or open files through Python:
  the list is `DATA_ONLY` in `src/lliki/core/verifyhook.py`.

Dependency lockfiles in the repository root are always added. Files that Git
ignores, and files the command wrote itself, are not watched unless you name them.
A tracked file that the command read and then changed makes the result outdated: it
passed for the content from before.

The environment is not stored. A command that needs `PYTHONPATH` or another variable
needs it again for `rerun`.

`contrast` runs a check on the code from before the change; see
[CHANGE_SUMMARY.md](CHANGE_SUMMARY.md).

## What `valid` does not cover

- files that did not exist and were not looked for by name, such as a new test;
- installed packages without a lockfile, environment variables, the interpreter,
  services and the network;
- files opened by compiled code when `--watch` names other files, and the
  certificates `ssl` loads;
- anything the check itself does not test.

Hashes are compared, not times or commits, so an edit that is reverted, or a commit
of the same content, leaves a result valid.

## Safety

- Only `run`, `rerun` and `contrast` start a command. `status`, `doctor`, `context`, the
  lifecycle commands and the agent hooks never do.
- `rerun` and `contrast` print the stored commands and ask. Without a terminal they
  need `--yes`.
- Commands run without a shell, without standard input, and stop after 900 seconds
  (`--timeout`).
- Records live in `<git-common-dir>/lliki/verify/`, which Git never tracks or
  pushes, so a clone or a fork cannot bring a command with it. The command line is
  stored: do not put a secret in it. Output is shown when a check fails and is
  never stored.
- `--shared` adds one line (command, result, number of `unittest` or `pytest` tests,
  commit, date) to the task file. Another machine can read that line but cannot
  check it. Without it the completion evidence counts the check and does not show
  its command.
- A default context export shows only counts; `--include-private` adds the commands.

Before a Python run lliki deletes cache files (`__pycache__/*.pyc`) of the
repository that would hide an edit of the same size made in the same second.

Exit codes: `0` passed, or a successful query; `1` a check did not pass, or
`status --check` found none or one that is not valid; `2` error.

## Tests

`tests/test_verify.py`. A test process that rebuilds `PYTHONPATH` for its children
falls back to watching every file.
