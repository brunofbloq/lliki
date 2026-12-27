---
id: "TASK-104"
type: task
title: "Recorded checks and the known-issue loop"
status: completed
priority: normal
created: "2026-12-27"
updated: "2026-12-27"
tags: []
completed: "2026-12-27"
---

# Goal

The next agent can see whether a recorded check still holds without running it, and a problem found while testing is kept until its fix is confirmed.

# Context

A task file can only claim that tests passed. Known issues were edited by hand and left the list when a task took them up. DEC-058 and DEC-059 record the design.

# Acceptance Criteria

- A recorded check reports `valid`, `outdated` or `failed` after an edit, a revert and a commit.
- No deliberate break of watched code leaves a passing result `valid`.
- Only `verify run` and `verify rerun` start a command; `rerun` needs consent.
- Command output and private commands never reach a tracked file or a default export.
- `lliki issues` adds, takes up and resolves an issue without changing any other entry.

# Implementation

- `src/lliki/core/verify.py`, `src/lliki/core/verifyhook.py`: run, watch, compare, rerun.
- `src/lliki/core/issues.py`, `records.py`: create, assign, resolve, number allocation.
- `lifecycle.py`, `contextexport.py`, `doctor.py`, `cli.py`: advisories, counts and commands.
- Agent contracts, wiki rules, known-issues template (template pack 0.10.0), `wiki/docs/VERIFY.md`, `COMMANDS.md`, `repository-rules.md`, `EXTENSIONS.md`, CHANGELOG.

# Validation

- Full suite on Linux, Python 3.13: 56 modules pass (`tests/test_verify.py`: 29 tests, `tests/test_issues.py`: 7).
- Python 3.9 on Linux: `test_verify`, `test_issues`, `test_context_entries` and `test_records` pass.
- Deliberate breaks: a `raise` in 24 random functions, checked against 6 test modules (144 results). All 23 results that broke were reported `outdated`; 101 were reported `outdated` without breaking; 20 stayed `valid` and still passed.
- Status with 50 records reads each watched file once.
- macOS and Windows run in the CI matrix.

# Result

Implemented as specified. Most of this repository's tests load most modules, so a typical source edit still makes most of its checks outdated. Checks that start non-Python programs need `--watch` to save work.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python -m unittest discover -s tests -p test_issues.py`: passed, 7 tests at `a5fe471e64bf` (2026-12-27)
- `python -m unittest discover -s tests -p test_verify.py`: passed, 29 tests at `a5fe471e64bf` (2026-12-27)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `845d9f87bca9` to `69b3538386ca`
- Files changed: 28, fingerprint `738e0f231b3e`
  - `CHANGELOG.md` @ `4b23456aa7ce`
  - `CLAUDE.md` @ `0b4f191d9ef1`
  - `EXTENSIONS.md` @ `4a92f313d207`
  - `src/lliki/cli.py` @ `303696fff3e6`
  - `src/lliki/core/contextexport.py` @ `23b5f2df4fa9`
  - `src/lliki/core/doctor.py` @ `9679fa27ba1a`
  - `src/lliki/core/issues.py` @ `8b488a01f3ee`
  - `src/lliki/core/lifecycle.py` @ `8f014b658287`
  - `src/lliki/core/records.py` @ `db57ed9fdc06`
  - `src/lliki/core/verify.py` @ `417afbfd34fc`
  - `src/lliki/core/verifyhook.py` @ `04e3ca7cbb02`
  - `src/lliki/templates/CLAUDE.md` @ `0b4f191d9ef1`
  - `src/lliki/templates/integrations/generic/AGENTS.md` @ `7678c07d22a6`
  - `src/lliki/templates/integrations/hermes/HERMES.md` @ `bd40865b9655`
  - `src/lliki/templates/template-pack.json` @ `85f7da8f6d76`
  - `src/lliki/templates/wiki/tasks/known-issues.md` @ `c782649da310`
  - `src/lliki/templates/wiki/wiki-rules.md` @ `d79f0415fbcc`
  - `tests/test_issues.py` @ `e4fb2093118a`
  - `tests/test_ux1_help.py` @ `bbbf520f00f3`
  - `tests/test_verify.py` @ `3a36ef732a76`
  - `wiki/docs/COMMANDS.md` @ `3af2121d6f02`
  - `wiki/docs/VERIFY.md` @ `f7232adf00a6`
  - `wiki/docs/docs-index.md` @ `11c17ec6094e`
  - `wiki/docs/examples/minimal-repo/AGENTS.md` @ `7678c07d22a6`
  - `wiki/docs/examples/minimal-repo/wiki/tasks/known-issues.md` @ `a05c2c0c2187`
  - `wiki/docs/examples/minimal-repo/wiki/wiki-rules.md` @ `d79f0415fbcc`
  - `wiki/docs/repository-rules.md` @ `d051eaa475dc`
  - `wiki/wiki-rules.md` @ `d79f0415fbcc`
- Checks: 2 valid (see Recorded checks)
- Not verified: checks that start non-Python programs without --watch save little; the recorded checks ran later, on the 1.3.0 code
<!-- lliki:managed:end id=task-completion -->
