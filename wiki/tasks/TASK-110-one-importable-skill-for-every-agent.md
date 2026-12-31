---
id: "TASK-110"
type: task
title: "One importable skill for every agent"
status: completed
priority: normal
created: "2026-12-28"
updated: "2026-12-28"
tags: []
base_commit: "c5b2862fedcc"
completed: "2026-12-28"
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

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python -m unittest discover -s tests -p test_maintenance_loop.py`: passed, 16 tests at `63ea970c71c3` (2026-12-28)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `c5b2862fedcc` to `63ea970c71c3`, with uncommitted changes
- Files changed: 17, fingerprint `eb5107826eb2`
  - `CHANGELOG.md` @ `ee988a21d10b`
  - `CLAUDE.md` @ `885e0b49c906`
  - `README.md` @ `1082c4761bf2`
  - `skills/lliki/SKILL.md` @ `53180436c5b5`
  - `src/lliki/integrations/install.py` @ `1a55ba33f2ae`
  - `src/lliki/templates/CLAUDE.md` @ `885e0b49c906`
  - `src/lliki/templates/integrations/claude/SKILL.md` @ `53180436c5b5`
  - `src/lliki/templates/integrations/generic/AGENTS.md` @ `98eb0b075ee9`
  - `src/lliki/templates/integrations/hermes/HERMES.md` @ `06bfe1372a2f`
  - `src/lliki/templates/prompts/maintenance-loop.md` @ `4973f5075862`
  - `src/lliki/templates/template-pack.json` @ `527f56409b5b`
  - `tests/test_maintenance_loop.py` @ `fd6f2c2f8ac3`
  - `wiki/docs/AGENT_INTEGRATIONS.md` @ `bf594c3cbebf`
  - `wiki/docs/CAPTURE.md` @ `4ecd537e3f9e`
  - `wiki/docs/INTEGRATIONS.md` @ `098948e6e978`
  - `wiki/docs/TASK_CONTINUITY.md` @ `c3e82eafd480`
  - `wiki/docs/examples/minimal-repo/AGENTS.md` @ `98eb0b075ee9`
- Checks: 1 valid (see Recorded checks)
- Not verified: whether agents open the skill by themselves; the hooks in a real agent session
<!-- lliki:managed:end id=task-completion -->
