---
id: "TASK-110"
type: task
title: "One importable skill for every agent"
status: active
priority: normal
created: "2026-12-28"
updated: "2026-12-28"
tags: []
base_commit: "c5b2862fedcc"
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

# Implementation

- `skills/lliki/SKILL.md` and its copy `src/lliki/templates/integrations/claude/SKILL.md`; one line about `lliki capture` in every agent contract; template pack 0.13.0.
- `src/lliki/integrations/install.py`: a skill folder that is a link belongs to the tool that made it, so update, install and remove leave it alone.
- `README.md`, `wiki/docs/INTEGRATIONS.md`, `wiki/docs/AGENT_INTEGRATIONS.md`, CHANGELOG, `tests/test_maintenance_loop.py`.

# Validation

- `tests/test_maintenance_loop.py` checks the format, the equality of the two copies, that the skill names no agent, and that every command in it is accepted by the parser.
- `npx skills add` with a local path found the skill and installed it for two agents in a trial project.
