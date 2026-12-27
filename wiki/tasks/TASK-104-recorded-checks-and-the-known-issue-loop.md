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
