---
id: "TASK-147"
type: task
title: "Show the logo and a short status on plain lliki"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "0754fff61140"
completed: "2026-12-31"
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

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_everyday_commands.py`: passed, 48 tests at `ade152773c17` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_ux1_help.py`: passed, 9 tests at `ade152773c17` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_ux1_setup.py`: passed, 33 tests at `ade152773c17` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_lliki.py`: passed, 47 tests at `ade152773c17` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_first_use_guide.py`: passed, 10 tests at `ade152773c17` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

Plain `lliki` prints the logo in a terminal (large from 78 columns, compact below) and then the short status: `lliki VERSION`, the failed or outdated checks with their number, state and command, and `Next:`. No line names the task of the scratchpad any more; `Next:` is `lliki context` when all checks are valid, when they cannot be read and for a planned, standby or blocked task, and `lliki task complete` is never suggested. A pipe prints the same status without the logo, and `LLIKI_NO_BANNER` turns the logo off. Below it come always the same four commands: `lliki context`, `lliki search TEXT`, `lliki task` and `lliki notes`. New decision DEC-078 replaces these parts of DEC-069. Docs: COMMANDS.md, CONFIGURATION.md, project-overview.md, README.md.

`tests/test_everyday_commands.py` covers a real pseudo terminal at 100 and 60 columns, a pipe, `LLIKI_NO_BANNER`, no wiki, no task, an active task, a failed check, every task status with and without checks, private tasks, cp1252 output, the four commands as printed, and that the status is identical with and without a terminal. The five validation modules pass on Python 3.14 and on 3.9.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `afc1ebbce47f` to `ade152773c17`
- Files changed: 17, fingerprint `00f7fcbb1cd8`
  - `CHANGELOG.md` @ `9b242ba019ee`
  - `README.md` @ `51ce3553583d`
  - `src/lliki/branding.py` @ `965225e76b21`
  - `src/lliki/cli.py` @ `7f763e82839b`
  - `src/lliki/core/bootstrap.py` @ `625c9c44840c`
  - `src/lliki/core/creation.py` @ `68bf2735141c`
  - `src/lliki/core/interaction.py` @ `85bfb9885e7c`
  - `src/lliki/core/overview.py` @ `a0fbd0ae3945`
  - `tests/test_agent_independence.py` @ `26cf4f7f02ed`
  - `tests/test_agent_matrix.py` @ `3ad700260c56`
  - `tests/test_cancel_on_eof.py` @ `981a612846db`
  - `tests/test_everyday_commands.py` @ `1cfd98bca613`
  - `tests/test_regular_files.py` @ `d5f342c9cf80`
  - `tests/test_verify.py` @ `8120ee803b5a`
  - `wiki/docs/COMMANDS.md` @ `9705ad55ba84`
  - `wiki/docs/CONFIGURATION.md` @ `e3e8530c59de`
  - `wiki/docs/project-overview.md` @ `21376341f379`
- Checks: 5 valid (see Recorded checks)
- Not verified: Windows, macOS, hosted CI.
<!-- lliki:managed:end id=task-completion -->
