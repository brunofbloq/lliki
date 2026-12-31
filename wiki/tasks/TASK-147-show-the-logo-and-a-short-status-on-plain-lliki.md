---
id: "TASK-147"
type: task
title: "Show the logo and a short status on plain lliki"
status: active
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "0754fff61140"
---

# Goal

Plain `lliki` shows the logo in a terminal and below it a short status that cannot name an outdated task.

# Context

- 1.4.0 replaced the logo and a command box with a status (DEC-069). `init` still shows the logo through `branding.render_welcome`, with purpose, privacy, version and a rule. The large logo is used from 78 columns.
- The large logo has 287 characters, the compact one 161. Both are plain ASCII; the rule is not, and cp1252 cannot encode it.
- The status names the task of the scratchpad, which can be out of date at that moment. With all checks valid it suggests `lliki task complete`; for a planned, standby or blocked task, and when the checks cannot be read, a command with the task ID.
- `LLIKI_NO_BANNER` works for `init` only.

# Scope

- In a terminal: only the logo, large or compact by width, then version, checks, `Next:` and the four commands. With or without a wiki or a task. `LLIKI_NO_BANNER` turns the logo off.
- When the output is not a terminal: the same status without the logo.
- Remove the lines "Active task:", "No active task:" and "Marked active:", and the marks `[standby]` and `[blocked]`. Checks and `Next:` stay.
- `Next:` suggests `lliki context` when all checks are valid, when the checks cannot be read, and for a planned, standby or blocked task. It never holds a task ID and never names `lliki task complete`.
- No task ID or title appears at all. Of the task, only its checks are shown: their count, and the number, state and command of those that failed or are outdated.
- The last part always lists exactly four commands, one line each: `lliki context` (pick up the work), `lliki search TEXT` (find something in the wiki), `lliki task` (list, start and finish tasks) and `lliki notes` (capture and list notes). Then "Run `lliki --help` for the everyday commands."
- One function returns the lines for checks and `Next:`, without logo, version and commands, so that [[tasks/TASK-150-rename-check-to-status-and-show-the-short-status-in-it]] can use it.
- A new decision that replaces this part of DEC-069.

Out of scope: the command box, the commands in the short `lliki --help`, `init`, and the task named by `lliki context` and the task commands.

# Acceptance Criteria

- Tests cover a terminal at two widths, a pipe, `LLIKI_NO_BANNER`, no wiki, no task, an active task and a failed check. The status is the same with and without a terminal.
- For each task status, with and without checks, a test finds no ID or title of the task, no removed line or mark, and no `lliki task complete` in the output.
- `Next:` is `lliki context` for a planned, a standby and a blocked task. Every `Next:` runs as printed, apart from words in capitals.
- Failed and outdated checks are listed as before; those of a private task without their command.
- The four lines are the same in every case, also when `Next:` names one of them. `lliki context`, `lliki task` and `lliki notes` exit 0 as printed, without arguments; `lliki search` without a text exits 2, so its line shows `TEXT`.
- Output encoded as cp1252 does not fail.
- Plain `lliki` still writes nothing, runs no stored command, uses no network and exits 0.

# Validation

`tests/test_everyday_commands.py`, `tests/test_ux1_help.py`, `tests/test_ux1_setup.py`, `tests/test_lliki.py`, `tests/test_first_use_guide.py`.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/branding.py`, `src/lliki/cli.py`, `src/lliki/core/overview.py`, `tests/`, `wiki/docs/`, `README.md`, `CHANGELOG.md`

# Dependencies

- [[tasks/TASK-136-show-what-is-needed-to-continue-in-plain-lliki-context]] changes the same area of `cli.py`, and its view names the task that plain `lliki` no longer names.
- Done together with [[tasks/TASK-148-treat-ctrl-d-at-a-question-like-ctrl-c]].
