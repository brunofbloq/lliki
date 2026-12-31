---
id: "TASK-122"
type: task
title: "L05 step 2: optional task ID, plain lliki and short help"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "93879c5a26e5"
completed: "2026-12-31"
---

Fewer commands and ids to remember, without changing any old form other than
plain `lliki` and `lliki --help`.

## Acceptance

- `task verify run|status|rerun|contrast` and `task summary` use the task named by
  this worktree's scratchpad when no id is given, and name it. `verify forget`
  still needs the id.
- Without one clear active task they stop with exit 2, say why, and list tasks
  marked active. A bare check number gets an explanation, not "No such task: 1".
- Plain `lliki` shows the active task, failed or outdated checks and the next
  command. It is read-only and offline, and works without a wiki, Git or commits.
  Its time in a large repository is measured.
- `lliki --help` lists eight everyday commands; `lliki --help --all` lists all.
- A decision supersedes those parts of DEC-008 and DEC-042.
- Help sizes are recorded in bytes before and after.
- Docs and both copies of the skill match the new behaviour.

<!-- lliki:managed:start id=task-checks -->
## Recorded checks

- `python3 -m unittest tests.test_everyday_commands tests.test_ux1_help`: passed, 45 tests at `b7a57c54d56e` (2026-12-31)
- `python3 -m lliki templates validate`: passed at `b7a57c54d56e` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

- `task verify run|status|rerun|contrast` and `task summary` use the task that this
  worktree's scratchpad names when no id is given, and print its name on stderr. Without
  exactly one they exit 2 (`no-active-task`) and list the tasks marked active. A
  completed or cancelled task is refused too, with the form that names its id. A bare
  check number is explained. `verify forget` still needs the id.
- Plain `lliki` shows the active task, failed or outdated checks and the next command.
  With `LLIKI_AGENT=1` it prints the same text, because it has no `--json`.
  Of a private task it shows the id and the number and state of its checks only. The
  suggested command runs as printed.
- `lliki --help` lists eight everyday commands; `lliki --help --all` prints the former
  text byte for byte. Decision: DEC-069.

| Output | Before | After |
| --- | --- | --- |
| `lliki --help` | 1707 bytes, 25 commands | 841 bytes, 8 commands |
| `lliki --help --all` | 1707 bytes | 1707 bytes |
| plain `lliki` | 1807 bytes | 240 bytes with valid checks, more when it lists checks |

| Plain `lliki`, median of 15 runs on Linux | Time |
| --- | --- |
| This repository, before / after | 122 ms / 136 ms |
| 50,000 tracked files, no recorded check | 151 ms |
| the same, with a check that watches every file | 280 ms |
| the same, plus a check with `--watch` on 50,000 files | 937 ms |

Existing tests changed on purpose: the exact help text, the group and alias tests in
`tests/test_ux1_help.py` and `test_help_lists_all_public_commands` now read
`--help --all`; the plain `lliki` test in `tests/test_lliki.py` expects the next command;
the `--help` size bounds in `tests/test_benchmark_guard.py` are 500 to 1000 bytes. The
test of the removed command panel is gone.

## Validation

- Before the corrections after review: old and new CLI compared on identical fixtures: 60 command lines with and without
  `LLIKI_AGENT=1`. Exit code, stdout and stderr are the same, except that the usage line
  of `verify rerun` now reads `[TASK]`.
- Full suite on Python 3.14: 1280 tests, 2 skipped, no failure. 15 affected modules
  on Python 3.9: 329 tests, no failure. `compileall` and `templates validate`: clean.

Not verified: Windows, macOS and hosted CI, because nothing is pushed.

<!-- lliki:managed:start id=task-completion -->
## Completion Evidence

- Commits: `0b5a3399173f` to `b7a57c54d56e`
- Files changed: 19, fingerprint `72c9397ad63a`
  - `CHANGELOG.md` @ `1fd8f68074ec`
  - `EXTENSIONS.md` @ `4912a81c076e`
  - `README.md` @ `934622ccbf46`
  - `skills/lliki/SKILL.md` @ `b0782af9e39d`
  - `src/lliki/branding.py` @ `bfa5928b9104`
  - `src/lliki/cli.py` @ `bcd067e1a73d`
  - `src/lliki/core/context.py` @ `6685215df563`
  - `src/lliki/core/overview.py` @ `19c125bcfca0`
  - `src/lliki/core/tasks.py` @ `afd3b0dd5e89`
  - `src/lliki/templates/integrations/claude/SKILL.md` @ `b0782af9e39d`
  - `tests/test_benchmark_guard.py` @ `5a66e483186e`
  - `tests/test_everyday_commands.py` @ `935d45e4340d`
  - `tests/test_lliki.py` @ `f90cbd5f50ab`
  - `tests/test_ux1_help.py` @ `f982fe72fcd6`
  - `wiki/docs/CHANGE_SUMMARY.md` @ `1127b64b0472`
  - `wiki/docs/COMMANDS.md` @ `497843b776c9`
  - `wiki/docs/CONFIGURATION.md` @ `f9c405cca60b`
  - `wiki/docs/VERIFY.md` @ `dd8e4b0c52fb`
  - `wiki/docs/project-overview.md` @ `c25c61f94640`
- Checks: 2 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI (nothing is pushed)
<!-- lliki:managed:end id=task-completion -->
