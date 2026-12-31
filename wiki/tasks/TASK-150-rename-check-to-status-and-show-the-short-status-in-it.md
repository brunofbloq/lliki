---
id: "TASK-150"
type: task
title: "Rename check to status and show the short status in it"
status: active
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "ec69602c26a5"
---

# Goal

`lliki status` shows the current state in one call: the recorded checks of the task, the next command, and whether the wiki and its indexes are sound. An agent uses it instead of plain `lliki`.

# Context

- `lliki check` runs `doctor` and `index --check`. It says nothing about the recorded checks of a task; plain `lliki` shows those, but not the wiki.
- `lliki status` does not exist today (exit 2, invalid choice). `lliki task verify status` lists the recorded checks of one task; `lliki integration status` shows the installed agent files.
- `check --json` is Stable (EXTENSIONS.md 6.2). Exit codes: 0 sound, 1 an index or a knowledge link, 2 a doctor error, or a warning with `--strict`. CI files and hooks call `check --strict`.
- A sound wiki takes two lines today, one for `doctor` and one for the indexes.
- `check` is on the list in `cli.py` of commands that never look for an update.

# Scope

- `lliki status` prints the short status of plain `lliki` (number, state and command of the failed or outdated checks, then `Next:`), then the validation as `check` does it. One function makes the short status for both; [[tasks/TASK-147-show-the-logo-and-a-short-status-on-plain-lliki]] adds it.
- No logo, no list of commands, no line that names the active task.
- All options of `check` with the same exit codes. These speak about the wiki only; the text says so when a recorded check failed or is outdated.
- JSON: all keys of `check --json`, and one new key for the short status. EXTENSIONS.md 6.2 lists `status`.
- `lliki check` stays as an older name of the same command, without a warning. It leaves both help lists and is named once in COMMANDS.md. The short `lliki --help` lists `status` in its place.
- COMMANDS.md says in one line each what `status`, `task verify status` and `integration status` are for.
- A new decision. It says why a failed recorded check does not change the exit code: `check --strict` in CI is about the wiki, and recorded checks exist only on one machine.

Out of scope: the names `index` and `append` ([[tasks/TASK-149-fold-index-into-status-and-append-into-doc]]) and the agent instructions ([[tasks/TASK-138-name-lliki-context-as-the-first-call-in-the-agent]]).

# Acceptance Criteria

- `status` and `check` give the same output, exit code and file bytes for every option, tested for a sound wiki, a warning with and without `--strict`, a broken index with and without `--fix`, a broken link, and a folder without a wiki.
- For the same state, `status` and plain `lliki` show the same lines for checks and `Next:`.
- With a failed recorded check and a sound wiki, the exit code is 0, the check is listed, and a line says that the exit code covers only the wiki.
- A sound wiki takes one line. When a list is cut, a line gives the number left out and the command that shows all.
- A test finds no logo, command list, task ID or task title in the output. The command of a check of a private task is shown neither in text nor in JSON.
- All keys of `check --json` at `8c7993e` are there with the same meaning. The output stays one JSON document.
- Without `--fix`, `status` writes nothing and takes no lock. It never runs a stored command or uses the network.
- The result gives characters and time of `status` against plain `lliki` plus `check`, for a sound wiki, a failed check and a broken index.

# Validation

`tests/test_combined_check.py`, `tests/test_everyday_commands.py`, `tests/test_validation_hints.py`, `tests/test_ux1_help.py`, `tests/test_wp07_contract.py`, `tests/test_onboarding_examples.py`, new tests.

# Constraints

- Python 3.9 or later, no new dependency, and the same result on Windows.
- A failed or outdated check is never left out to save tokens, and "valid" is never presented as "reviewed".

# Allowed Paths

- `src/lliki/cli.py`, `src/lliki/core/overview.py`, `src/lliki/core/doctor.py`, `src/lliki/core/indexcheck.py`, `tests/`, `EXTENSIONS.md`, `README.md`, `wiki/docs/`, `CHANGELOG.md`

# Dependencies

- [[tasks/TASK-147-show-the-logo-and-a-short-status-on-plain-lliki]] and [[tasks/TASK-148-treat-ctrl-d-at-a-question-like-ctrl-c]] change the same file and come first.
