---
title: "Captured Failures"
created: "2026-12-28"
updated: "2026-12-28"
tags: []
---

# Captured Failures

`lliki capture` keeps commands that failed, so an error seen once in the terminal is
not lost with the session. When the same command passes later, the entry says so. What
still fails can become a known issue. See DEC-064.

## Use it

```bash
lliki capture -- npm test            # runs it, prints its output, returns its exit code
lliki capture                        # what failed: "failing" or "passed later"
lliki capture show 3                 # the command and the end of its output
lliki issues new --title "Tests need a lockfile" --from-capture 3
lliki capture drop 3                 # not a real problem
```

- `lliki capture -- COMMAND` works in every agent, script and terminal. It starts the
  program without a shell. A command that passes and never failed leaves nothing.
- `issues new --from-capture N` fills in Reproduce with the command and its exit code,
  and Found in with the active task, unless that task is private. Then it drops the
  entry. `--include-error` also copies the one line that names the error.
- An entry stays failing when the command exits with 0 but its `unittest` or `pytest` summary
  reports failures or no tests ([VERIFY.md](VERIFY.md#exit-code-0-is-not-always-a-pass)).
- An entry that passed later was fixed. If the fix is worth remembering, record a lesson.
- `lliki task complete` names the commands that failed in that task and did not pass
  later. It prints nothing when there are none.

lliki never adds a known issue by itself: `known-issues.md` is tracked by Git, and only
a person or an agent can tell a real problem from a typing mistake.

## Record failures without the agent's help

Claude Code can report each shell command to lliki through its hooks:

```bash
lliki integration install claude --capture-hooks
```

This adds `PostToolUseFailure` and `PostToolUse` entries for `Bash` to
`.claude/settings.json`. They run in the background and add nothing to the
conversation. That file is usually tracked, so the hooks also apply to everyone who
uses the repository with Claude Code and has `lliki` installed.
Everyone needs a version with `lliki capture`; an older one reports a usage error.
`lliki integration remove claude` takes them out.

For another agent, call this from its hook when the hook gives the exit code:

```bash
lliki capture record --command "npm test" --exit-code 1 --stdin < output.txt
lliki capture record --command "npm test" --exit-code 0      # a pass is reported; it does not close the failure
```

Hooks and `record` leave out failures that say nothing: `grep` or `diff` with exit
code 1, reading a file that does not exist, an interrupted command, and lliki's own
commands. In `pytest && cat report.txt` either command may have failed, so that line is
kept. `lliki capture -- COMMAND` keeps every failure.

## What is stored, and where

`<git-common-dir>/lliki/capture/`, one file per worktree, never tracked by Git. Without
Git it is `.lliki-state/`. An entry holds the command, its folder, the exit code, the
times, the active task and the last 30 lines of output (at most 4,000 characters). The
list keeps 50 entries; one that passed goes first, then the oldest.

`lliki capture` also lists the captures of the other worktrees of the clone, below its own
and labelled with the folder name of the worktree, never its path. `show` and `drop` take
`--worktree NAME`, also for a worktree that is gone. A record of a development state before the release of 1.4.0 has no label: it gets
the name of the worktree that is still at its path, otherwise `unknown-` and a part of its
file name. A file that cannot be read, or that lacks a key or has one of the wrong type, is a
warning or an error, never "nothing failed". The folder name stays in local output and local
records: it is not written to a tracked file, a shared check line, the completion evidence or
an export. A command that ran outside the repository is listed as such, without its folder.

A command passed when it passes later in the same worktree or for the same task in another
one, through `lliki capture -- COMMAND` or `lliki task verify run`. A pass for other work in
another worktree changes nothing. A failed check stays failed until it runs again, but plain
`lliki context` no longer shows it as the last failed command.

A pass counts only for a failure that was recorded before its run began. A failure that another process
records during the run stays, because nobody knows whether both ran the same code, and a line says so: run the
command once more. Each failure has its own random id, also when the same command fails again. A run remembers
the ids that are there when it begins and closes no other one. No clock and no count decides; the times are for reading.

**A pass from a hook or `lliki capture record` closes nothing.** It tells a result and not when its run began, and two reports
can arrive in another order than their runs. So the entry stays `failing` with the words `a pass was reported after
it, the order is not known` (`pass_reported` in JSON). To close it, run the command with `lliki capture -- COMMAND` or `lliki
task verify run`, or remove it with `lliki capture drop N`. Such entries do not pile up in the way of real failures:

- `lliki capture` lists them after the others, and `task summary` and `task complete` count them apart;
- `lliki context` shows one as the last failure only when no other failure is open;
- another reported pass changes nothing, and a new failure of the command takes the words away;
- when the list is full (50), they go after those that passed and before the open ones.

Recognizable secrets are masked before anything is stored ([the list](VERIFY.md#what-is-masked)). Two commands that differ only in such a part are still
two commands. To tell them apart, the entry holds a hash of the whole command, made with a random text
of this clone (`capture/salt.json`). It never leaves the `lliki` folder of Git. Somebody who can read
that folder could still test guesses, slowly, so a short password is not safe there. An entry of a
development state before the release of 1.4.0 has no hash: when a part is masked or the command was cut, no later pass counts for it, so remove it with `lliki capture drop`.
What is printed also writes a home folder as `~`. This is not a secret detector: a secret
in another form is stored on this machine. Use `lliki capture drop` to remove it.

## Limits

- Two failures are the same only when the command text, apart from its quotes, and the
  folder are the same. When
  the agent fixes a problem by changing the command, the old entry stays "failing".
- `make | tail` returns the exit code of `tail`, so a hook sees it as passed.
- The hooks depend on how Claude Code reports a failure ("Exit code N"). If that
  changes, they stop recording and do not break the session.
- Codex documents no exit code in its hook input, so there is no Codex hook.
- `--json` with `-- COMMAND` prints the command's output on standard error.
