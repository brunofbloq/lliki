---
id: "TASK-150"
type: task
title: "Rename check to status and show the short status in it"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "ec69602c26a5"
completed: "2026-12-31"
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

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_status_command.py`: passed, 11 tests at `436fbf2f62cc` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_damaged_check_records.py`: passed, 4 tests at `436fbf2f62cc` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_skip_warning.py`: passed, 21 tests at `436fbf2f62cc` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_combined_check.py`: passed, 10 tests at `436fbf2f62cc` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_everyday_commands.py`: passed, 48 tests at `436fbf2f62cc` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_validation_hints.py`: passed, 10 tests at `436fbf2f62cc` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_ux1_help.py`: passed, 9 tests at `436fbf2f62cc` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_wp07_contract.py`: passed, 24 tests at `436fbf2f62cc` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_onboarding_examples.py`: passed, 11 tests at `436fbf2f62cc` (2027-01-01)
<!-- lliki:managed:end id=task-checks -->

## Result

`lliki status` shows the short status of plain `lliki` (recorded checks that need attention with number, state and command, a passed check with the skipped mark `(1 says skipped)`, `Next:`) and then the doctor and index validation in one call. No logo, no list of commands, no task id or title; a private task's command is shown neither in text nor JSON. All options of `check` with the same exit codes; the exit code speaks about the wiki only and the text adds `The exit code covers only the wiki, not the recorded checks.` when a recorded check failed, is outdated, passed with a skipped mark or cannot be read. A sound wiki takes one line (`Wiki: 0 errors, 0 warnings; indexes are current; no broken knowledge links.`); cut lists give the number left out and the command that shows all (`lliki doctor`, `lliki index --check`, `lliki task verify status`). `--json` keeps every key of `check --json` and adds `short_status`. `lliki check` is the older name of the same command, silent, out of both help lists, named once in COMMANDS.md; short `--help` lists `status`. DEC-080; EXTENSIONS 6.2 lists `status` (additive, contract 1.2); docs COMMANDS.md and README.md; CHANGELOG.md.

Measured (median of 25 in-process calls, Python 3.14): sound wiki status 154 chars, 46.5 ms; plain `lliki` 309 chars, 23.8 ms plus `check` 154 chars, 46.5 ms (463 chars, 70.3 ms). Failed recorded check, sound wiki: status 409 chars, 47.0 ms, exit 0; plain 502 chars, 23.8 ms plus check 409 chars, 46.8 ms (911 chars, 70.6 ms). Broken index with a failed check: status 1008 chars, 47.3 ms, exit 1; plain 502 chars, 24.5 ms plus check 1008 chars, 48.3 ms (1510 chars, 72.8 ms).

Validated: `tests/test_status_command.py` and the validation modules on 3.14 and 3.9; the full suite by module; templates validate; `check --strict` in a clean clone.

Corrections after the review of 6576d13: a passed run whose every counted test was skipped counts as "says skipped" in every count line (`lliki status`, plain `lliki`, `lliki context`, `task show`, completion evidence; DEC-077, a partly skipped run is unchanged); in a folder without a wiki the text names `lliki init` only and no `lliki update` hint (exit code and JSON stay); a damaged recorded-check file is never dropped silently or crashes: `verify._load` raises ValueError, plain `lliki` and `status` say `Checks: unknown`, `context` and `task show` say the checks cannot be read, `task verify run|status|rerun|contrast|forget` exit 2 with a clean error naming the record, no command overwrites it, and records of older versions stay readable. `tests/test_damaged_check_records.py` covers the six damaged forms, an unreadable file and an older record (`tests/test_skip_warning.py` the skipped counts).

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `ec69602c26a5` to `0b464d36a169`
- Files changed: 19, fingerprint `04aef65e329a`
  - `CHANGELOG.md` @ `a27f5b5e8f37`
  - `EXTENSIONS.md` @ `81739736e1ca`
  - `README.md` @ `5ccb71201ad3`
  - `src/lliki/cli.py` @ `cca9eb000bd7`
  - `src/lliki/core/completion.py` @ `c2e8e8813be3`
  - `src/lliki/core/contextexport.py` @ `6e275f2357cb`
  - `src/lliki/core/overview.py` @ `85279b90bf57`
  - `src/lliki/core/takeover.py` @ `1a03e61a3892`
  - `src/lliki/core/verify.py` @ `c92a3fcc1ca1`
  - `tests/test_combined_check.py` @ `f44d1bc80042`
  - `tests/test_context_notes_notice.py` @ `e90e2ad0afc1`
  - `tests/test_damaged_check_records.py` @ `6faecdfc375c`
  - `tests/test_everyday_commands.py` @ `296f9122cf7e`
  - `tests/test_skip_warning.py` @ `f004f606594c`
  - `tests/test_status_command.py` @ `0e52aa063313`
  - `tests/test_ux1_help.py` @ `2a0ae23bed47`
  - `tests/test_wp07_contract.py` @ `45531937117f`
  - `wiki/docs/COMMANDS.md` @ `bb8927b80aaa`
  - `wiki/docs/VERIFY.md` @ `9a65b15a5135`
- Checks: 9 valid (see Recorded checks)
- Not verified: Windows, macOS, hosted CI.
<!-- lliki:managed:end id=task-completion -->
