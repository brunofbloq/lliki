---
id: "TASK-109"
type: task
title: "Capture commands that failed"
status: planned
priority: normal
created: "2026-12-28"
updated: "2026-12-28"
tags: []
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
