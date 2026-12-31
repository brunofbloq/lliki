---
id: "TASK-111"
type: task
title: "Warn when a command finds no wiki"
status: active
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "03c0b754d189"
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
