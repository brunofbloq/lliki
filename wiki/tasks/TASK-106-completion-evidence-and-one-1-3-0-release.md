---
id: "TASK-106"
type: task
title: "Completion evidence and one 1.3.0 release"
status: active
priority: normal
created: "2026-12-27"
updated: "2026-12-27"
tags: []
base_commit: "f1064ae917d9"
---

# Goal

A finished task shows which commits and files it covers and which checks ran, without the agent writing that by hand.

# Context

DEC-062 records the design. The changes planned as 1.2.1, 1.3.0 and 1.4.0 ship as one release, 1.3.0.

# Acceptance Criteria

- `lliki task complete` writes the commit range, the changed files with Git hashes, the recorded checks and what was not verified.
- A committed, squashed or rebased change keeps its file hashes, and `verify status` names the files that changed since.
- The command of a check recorded without `--shared` never reaches the task file, and no output does.
- Finished tasks cause no `doctor` warning, and a context export shows one line instead of the file list.
- `task complete` warns, and does not refuse, when a validation has no recorded check.
- `CHANGELOG.md` has one 1.3.0 section.

# Implementation

- `src/lliki/core/completion.py`: the block, `evidence capture` and the comparison with the present files.
- `lifecycle.py`, `verify.py`, `evidence.py`, `contextexport.py`, `cli.py`; agent contracts and wiki rules (template pack 0.12.0), `TASK_CONTINUITY.md`, `VERIFY.md`, `COMMANDS.md`, `EXTENSIONS.md`, CHANGELOG.

# Validation

# Result
