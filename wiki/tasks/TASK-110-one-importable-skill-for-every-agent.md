---
id: "TASK-110"
type: task
title: "One importable skill for every agent"
status: planned
priority: normal
created: "2026-12-28"
updated: "2026-12-28"
tags: []
---

# Goal

Any agent that supports the Agent Skills format can use lliki from an imported skill, without lliki editing its instruction files first.

# Context

The only skill was for Claude Code and did not know the commands of 1.3.0. Agents often do not open a skill by themselves, so the skill adds to `AGENTS.md` and `CLAUDE.md` and does not replace them. DEC-065 records the design.

# Acceptance Criteria

- `skills/lliki/SKILL.md` names no agent and can be installed from the repository.
- `lliki integration install claude` installs the same text, and `lliki update` refreshes an older copy.
- The skill covers every command of the maintenance loop, `lliki capture` and `lliki issues`.
- When lliki is not installed, it tells the agent to ask before installing it.
