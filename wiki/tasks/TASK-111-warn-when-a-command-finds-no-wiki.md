---
id: "TASK-111"
type: task
title: "Warn when a command finds no wiki"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "03c0b754d189"
completed: "2026-12-31"
---

# Goal

A command that finds no wiki says so, so that nobody reads "no results" as "nothing recorded".

# Context

Without a `wiki/` folder, `lliki search`, `context`, `task list` and `task counter` printed an empty result and exited 0, also with `--json`. `notes list`, `decisions list` and others already fail with "Missing ...". An agent in the wrong folder would continue as if no decision or task existed.

# Acceptance Criteria

- The four commands warn, in text and in JSON.
- Exit codes, and all output with a wiki present, stay the same.
- The plain `context` document keeps its keys (DEC-029).
- "No such task" names the missing wiki.

# Implementation

- `src/lliki/core/paths.py`: `missing_wiki_warnings`, used by `core/search.py`, `core/contextexport.py` and `cli.py`.
- `src/lliki/core/tasks.py`: note on "No such task".
- `tests/test_missing_wiki_warning.py`, CHANGELOG, `wiki/docs/COMMANDS.md`.

A warning was chosen over exit code 2, because scripts may depend on exit 0 (EXTENSIONS.md section 6.2).

# Validation

- `tests/test_missing_wiki_warning.py` fails without the change and passes with it.
- Full test suite on Linux, Python 3.13 and 3.9.

# Result

The four commands warn in text and JSON, and "No such task" names the missing wiki. Bare `lliki` is unchanged. All 1185 tests pass on Linux with Python 3.13 and 3.9.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_missing_wiki_warning.py`: passed, 7 tests at `97a1f21021c8` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `03c0b754d189` to `97a1f21021c8`
- Files changed: 8, fingerprint `145478a510dd`
  - `CHANGELOG.md` @ `481aec4fa84a`
  - `src/lliki/cli.py` @ `9e61ac04e748`
  - `src/lliki/core/contextexport.py` @ `87194f618f0c`
  - `src/lliki/core/paths.py` @ `f50a7b770dc4`
  - `src/lliki/core/search.py` @ `65bc181370ca`
  - `src/lliki/core/tasks.py` @ `fee6f5dc6683`
  - `tests/test_missing_wiki_warning.py` @ `c7974aa51d2a`
  - `wiki/docs/COMMANDS.md` @ `21c412e63152`
- Checks: 1 valid (see Recorded checks)
- Not verified: Windows and macOS: left to CI.
<!-- lliki:managed:end id=task-completion -->
