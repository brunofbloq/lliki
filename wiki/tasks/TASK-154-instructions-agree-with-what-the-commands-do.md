---
id: "TASK-154"
type: task
title: "Instructions agree with what the commands do"
status: active
priority: normal
created: "2027-01-01"
updated: "2027-01-01"
tags: []
base_commit: "7b116f9d5d96"
---

# Goal

The agent instructions agree with what plain `lliki`, `lliki task complete` and the setup commands do, after TASK-138 and TASK-141.

# Context

- The second read (SHOULD 1, 2, 3 at 7b116f9) found three conflicts: the skill says plain `lliki` prints the active task, finishing instructions reset the scratchpad before completing (and `complete` without an explicit id), and the skill asks before `lliki init` when a wiki exists but lacks only its index.
- TASK-149 and TASK-150 made plain `lliki` a short status that names no task; TASK-136 put the task in `lliki context --no-json`.
- `lliki task complete` clears the scratchpad when it succeeds; a failed one keeps it.
- `lliki status` says `lliki update` when a wiki lacks only its index; `lliki init` asks setup questions.

# Scope

- Both copies of `SKILL.md` (one text): what plain `lliki` prints, and the difference between no wiki and a wiki that lacks only its index.
- Finishing instructions: no reset before `lliki task complete`; completion clears the scratchpad; the manual reset is only for work without the CLI, after completion; the explicit task ID everywhere.
- One pass over every instruction file (templates, prompts, skills, README, wiki/docs) for sentences about plain `lliki`, the scratchpad reset and `init` that are no longer true.
- A test that fails when an instruction resets the scratchpad before completing.

Out of scope: behaviour changes in `src/lliki/core` (TASK-152 and TASK-153 work there), new commands and new dependencies.

# Acceptance Criteria

- Both SKILL.md copies say plain `lliki` prints the short status (checks and next command), and that the active task comes from `lliki context --no-json`.
- Both SKILL.md copies distinguish no wiki (`lliki init`, ask first) from a wiki that lacks only its index (`lliki update`, as `lliki status` says).
- No instruction resets the scratchpad before completing; `lliki task complete` uses the explicit task ID in contracts, prompts, skill and wiki-rules; the manual reset is only the no-CLI fallback after completion.
- A test fails when an instruction resets the scratchpad before completing.
- A test shows that a successful `lliki task complete` clears the scratchpad and a failed one keeps it.
- No instruction file says plain `lliki` names the active task, or asks before `lliki init` for a wiki that only lacks its index.
- SKILL.md is at most 4362 bytes, large-handover at most 4717.8 estimated tokens, and no situation is above 1.4.0.

# Validation

`tests/test_agent_context_contract.py`, `tests/test_maintenance_loop.py`, affected tests, the script of [[tasks/TASK-135-measure-what-an-agent-needs-to-take-over-work]], `lliki templates validate`, and `lliki status --strict` in a clean clone.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/templates/`, `skills/lliki/SKILL.md`, `CLAUDE.md`, `AGENTS.md`, `README.md`, `wiki/wiki-rules.md`, `wiki/wiki-index.md`, `wiki/docs/`, `tests/`, `CHANGELOG.md`

# Dependencies

- [[tasks/TASK-138-name-lliki-context-as-the-first-call-in-the-agent]] and [[tasks/TASK-141-link-acceptance-criteria-to-recorded-checks]] give the current text. Decision number if one is needed: DEC-088.
