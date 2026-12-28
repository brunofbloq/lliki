---
id: "TASK-109"
type: task
title: "Capture commands that failed"
status: completed
priority: normal
created: "2026-12-28"
updated: "2026-12-28"
tags: []
base_commit: "8df126fb1754"
completed: "2026-12-28"
---

# Goal

A command that failed during a session and was never fixed is not forgotten: it can become a known issue, and one that was fixed can become a lesson.

# Context

Agents see many errors in the terminal, and most are gone after the session. Known issues and lessons are written only when an agent thinks of it. DEC-064 records the design.

# Acceptance Criteria

- `lliki capture -- COMMAND` works with any agent; hooks can record failures without the agent's help.
- A capture that passed later is told apart from one that still fails.
- Command output stays in the Git directory. Nothing reaches a tracked file without a command that names the capture.
- `task complete` mentions what still fails.

# Implementation

- `src/lliki/core/capture.py`, `src/lliki/cli.py`, `src/lliki/hooks.py`, `src/lliki/integrations/install.py`, `src/lliki/core/agents.py`, `src/lliki/core/lifecycle.py`.
- `wiki/docs/CAPTURE.md` and the command, integration, extension and repository-rule docs; `tests/test_capture.py`.

# Validation

- `tests/test_capture.py` on Linux, Python 3.13 and 3.9; the hooks are tested with the input that the Claude Code documentation describes, not in a real session.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `8df126fb1754` to `c5b2862fedcc`, with uncommitted changes
- Files changed: 16, fingerprint `d15db86e74c2`
  - `CHANGELOG.md` @ `61bc00030571`
  - `EXTENSIONS.md` @ `cfa6405b2f1b`
  - `src/lliki/cli.py` @ `95e0c7b459ef`
  - `src/lliki/core/agents.py` @ `f0233121c050`
  - `src/lliki/core/capture.py` @ `3e83ceeae269`
  - `src/lliki/core/lifecycle.py` @ `fc4a66d053bb`
  - `src/lliki/hooks.py` @ `889b5bbfcb11`
  - `src/lliki/integrations/install.py` @ `f3d08cd94ec4`
  - `tests/test_capture.py` @ `33e6bb8b9786`
  - `tests/test_ux1_help.py` @ `feb5f759863b`
  - `wiki/docs/CAPTURE.md` @ `4abcc885d2f5`
  - `wiki/docs/COMMANDS.md` @ `7e1f2687fd66`
  - `wiki/docs/INTEGRATIONS.md` @ `822aa40de839`
  - `wiki/docs/TASK_CONTINUITY.md` @ `c3e82eafd480`
  - `wiki/docs/docs-index.md` @ `7549a1f295ea`
  - `wiki/docs/repository-rules.md` @ `219fad4b6575`
- Checks: none recorded
- Not verified: the hooks in a real agent session; macOS and Windows before CI
<!-- lliki:managed:end id=task-completion -->
