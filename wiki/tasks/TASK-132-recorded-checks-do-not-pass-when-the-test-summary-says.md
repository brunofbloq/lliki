---
id: "TASK-132"
type: task
title: "Recorded checks do not pass when the test summary says otherwise"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "97aa97f01f66"
completed: "2026-12-31"
---

# Goal

A recorded check must not say "passed" when the tests failed or no test ran.

# Context

`verify run` used the exit code only. `bash -c "python3 -m unittest test_x 2>&1 | tail -3"` was recorded as valid,
passed, 1 test, and with `--shared` the task file and the completion evidence repeated it. Version 1.3.0 does it too.

# Acceptance Criteria

- [ ] With exit code 0, a final unittest or pytest summary that reports failures or no tests is not a pass. The output,
  the JSON and the shared line say why, and the exit code is 1.
- [ ] Every reader (`status`, `rerun`, `contrast`, completion evidence) uses that one judgement.
- [ ] No false failure for inner summaries, skips, expected failures or commands that are not test runs.
- [ ] Old records stay readable and are not judged again.
- [ ] A shell command that can hide a failure gets a warning, not a refusal.
- [ ] The agent instructions, `VERIFY.md` and the changelog say it, with what is not noticed.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3 -m unittest discover -s tests`: passed, 1394 tests at `3a0c0e777d70` (2026-12-31)
- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3 -m unittest tests.test_hidden_failures tests.test_verify tests.test_capture tests.test_change_summary tests.test_completion_evidence tests.test_maintenance_loop`: passed, 127 tests at `3a0c0e777d70` (2026-12-31)
- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3.9 -m unittest tests.test_hidden_failures tests.test_verify tests.test_capture tests.test_change_summary tests.test_completion_evidence tests.test_maintenance_loop`: passed, 127 tests at `3a0c0e777d70` (2026-12-31)
- `python3 -m unittest tests.test_hidden_failures tests.test_capture tests.test_verify tests.test_change_summary`: passed, 100 tests at `18713a864f99` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

With exit code 0, the last `unittest` or `pytest` summary now decides too (DEC-075). `testoutput.read_summary` reads it,
`verify.execute` judges once, and the stored result has an optional `reason`. The shared line, `status`, `rerun`, `contrast`,
completion evidence, the change summary and plain `lliki` read that result. `capture` asks the same function before it closes
a failing entry, and the Claude Code hook now passes it the output.

| Command, with a failing `test_x` | Before (97aa97f) | After |
| --- | --- | --- |
| `python3 -m unittest test_x` | failed, exit 1 | the same |
| the same in `bash -o pipefail -c "... \| tail -3"` | failed, exit 1 | the same |
| `bash -c "... 2>&1 \| tail -3"` | valid, passed, 1 test | failed: the summary reports 1 failure |
| `bash -c "...; echo done"` | valid, passed, 1 test | failed: the summary reports 1 failure |
| `bash -c "... \|\| true"` | valid, passed, 1 test | failed: the summary reports 1 failure |
| `bash -c "... 2>&1 \| tail -1"` | valid, passed | failed: the summary reports 1 failure |
| prints `Ran 0 tests`, `OK` and exits 0 | valid, passed, 0 tests | failed: no test ran |

A run whose tests were all skipped passes and says `N skipped`. A shell command that can hide a failure gets a warning.
What is not noticed is listed in `wiki/docs/VERIFY.md`.

## Validation

- Full suite, split by module, Python 3.14: 1394 tests, 70 modules, no failure.
- `tests/test_hidden_failures.py` on 97aa97f: 14 of 18 tests fail. Eleven fail on behavior: a hidden failure was `valid` with
  exit 0, an entry of `capture` was closed, the old code "passed" in `contrast`, the warning or the skip note was missing. One
  guard test fails there only on the test count of two texts, not on the state. Two fail because the reader of shell text did
  not exist. The other four are guards and pass there.
- Without the line buffering in `verifyhook.py`, the test for a summary printed by an inner run fails.
- The summary reader was compared with the real output of pytest on Python 3.14 (16 runs, also colored, `-q`, subtests, `--collect-only`).

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `3b472a8e3531` to `18713a864f99`
- Files changed: 25, fingerprint `2c4ce0b2edb4`
  - `CHANGELOG.md` @ `07c4fb2b989a`
  - `CLAUDE.md` @ `d4130a278b74`
  - `EXTENSIONS.md` @ `1454436d85c8`
  - `skills/lliki/SKILL.md` @ `8a9b2b8e5c32`
  - `src/lliki/cli.py` @ `179c585d0d0d`
  - `src/lliki/core/capture.py` @ `e55ea1063787`
  - `src/lliki/core/changesummary.py` @ `30b7d76aa2ed`
  - `src/lliki/core/testoutput.py` @ `1f54244805aa`
  - `src/lliki/core/verify.py` @ `ade1e5a7e26d`
  - `src/lliki/core/verifyhook.py` @ `e930affaccb4`
  - `src/lliki/hooks.py` @ `efdfd6b031cd`
  - `src/lliki/templates/CLAUDE.md` @ `d4130a278b74`
  - `src/lliki/templates/integrations/claude/SKILL.md` @ `8a9b2b8e5c32`
  - `src/lliki/templates/integrations/generic/AGENTS.md` @ `38132a0b0e5e`
  - `src/lliki/templates/integrations/hermes/HERMES.md` @ `db8f6698a141`
  - `src/lliki/templates/prompts/maintenance-loop.md` @ `58233ac1ce68`
  - `src/lliki/templates/wiki/wiki-rules.md` @ `249dd9c8e2b1`
  - `tests/test_capture.py` @ `619285870086`
  - `tests/test_hidden_failures.py` @ `321ff2e8cd35`
  - `wiki/docs/CAPTURE.md` @ `d411e65feb50`
  - `wiki/docs/COMMANDS.md` @ `4e8fc3ee644a`
  - `wiki/docs/VERIFY.md` @ `00c6710a838b`
  - `wiki/docs/examples/minimal-repo/AGENTS.md` @ `38132a0b0e5e`
  - `wiki/docs/examples/minimal-repo/wiki/wiki-rules.md` @ `249dd9c8e2b1`
  - `wiki/wiki-rules.md` @ `249dd9c8e2b1`
- Checks: 1 valid, 3 outdated (see Recorded checks)
- Not verified: Native Windows, macOS, hosted CI and the full Python 3.9 suite.
<!-- lliki:managed:end id=task-completion -->

## Review follow-up

Pytest collection errors now fail even when a shell returns zero. Capture remembers the last test summary across long logs. Numeric fields are bounded, and shell warnings cover environment prefixes, background jobs and a directly nested shell.

At 18713a8 the Linux Python 3.14 suite ran 1,431 tests across 72 modules with four skips, five expected failures and no unexpected failures. The 100 affected tests passed on Python 3.9 and 3.14. A real pytest 9.2 collection error and a capture with 70,000 trailing characters reproduced the original problems and confirmed the fixes. Compilation, template validation and strict wiki checks passed.

Two false shell warnings of that follow-up are fixed: a PowerShell assignment whose value has spaces, and one background job whose exit code `wait ID` returns. With several jobs, or a plain `wait`, the warning stays.
