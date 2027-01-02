---
id: "TASK-154"
type: task
title: "Instructions agree with what the commands do"
status: completed
priority: normal
created: "2027-01-01"
updated: "2027-01-01"
tags: []
base_commit: "7b116f9d5d96"
completed: "2027-01-01"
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

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_agent_context_contract.py`: passed, 19 tests at `8cecf48ca5ac` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_isolation.py`: passed, 8 tests at `8cecf48ca5ac` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_maintenance_loop.py`: passed, 16 tests at `8cecf48ca5ac` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_onboarding_examples.py`: passed, 11 tests at `8cecf48ca5ac` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_handover_benchmark.py`: passed, 22 tests at `8cecf48ca5ac` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_agent_matrix.py`: passed, 21 tests at `8cecf48ca5ac` (2027-01-01)
- `python -m lliki templates validate`: passed at `8cecf48ca5ac` (2027-01-01)
<!-- lliki:managed:end id=task-checks -->

## Result

The instructions now agree with the commands. Both SKILL.md copies say bare `lliki` prints the short status (failed or outdated checks and the next command) and the active task comes from `lliki context --no-json`; they separate no `wiki/` folder (ask before `lliki init`) from an existing lliki wiki without `wiki/wiki-index.md` (`lliki update`). Finishing instructions use `lliki task complete <id> --no-json --not-verified "..."` in the contracts, skill, prompt and `wiki-rules.md`; no instruction resets the scratchpad before completing, and successful completion clears it (a failed one keeps it), with a manual reset only without the CLI after completing. `prompts/complete-task.md`, `CLAUDE.md`, `wiki-rules.md` (Promotion and Scratchpad workflows), `README.md`, `wiki/docs/OBSIDIAN.md` (including its resume route) and `wiki/docs/INTEGRATIONS.md` were corrected; wiki-rules is about 15 KB. `tests/test_agent_context_contract.py` scans every instruction file and wiki doc for a reset before completion (the real old sentences placed in the new files are caught), and checks that a failed completion keeps the scratchpad and a successful one clears it. No change in `src/lliki/core`.

Numbers: normal 2107.2, large 4700.8, stopped 2078.8, linked 2171.2, clone 2083.0, review 2249.2 estimated tokens; all at or below 1.4.0 and no fact lost. CLAUDE.md 6330 bytes, AGENTS.md 2611, HERMES.md 2575, SKILL.md 4358. The skill says the instruction file wins where they differ, and AGENTS/HERMES say index refresh.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `7b116f9d5d96` to `b35555408805`
- Files changed: 19, fingerprint `a82fbef7cb9b`
  - `CHANGELOG.md` @ `d7759d8bb4f0`
  - `CLAUDE.md` @ `a0148e2651a5`
  - `README.md` @ `51b4d2fdb717`
  - `skills/lliki/SKILL.md` @ `d8bffb9e6cff`
  - `src/lliki/templates/CLAUDE.md` @ `a0148e2651a5`
  - `src/lliki/templates/integrations/claude/SKILL.md` @ `d8bffb9e6cff`
  - `src/lliki/templates/integrations/generic/AGENTS.md` @ `ba3592be4e4a`
  - `src/lliki/templates/integrations/hermes/HERMES.md` @ `88224173c97a`
  - `src/lliki/templates/prompts/complete-task.md` @ `12ad3124e933`
  - `src/lliki/templates/prompts/maintenance-loop.md` @ `c4aceec3c136`
  - `src/lliki/templates/wiki/wiki-rules.md` @ `6407d98468ec`
  - `tests/test_agent_context_contract.py` @ `33fe3950ed6e`
  - `tests/test_maintenance_loop.py` @ `a091fd103809`
  - `wiki/docs/BENCHMARKS.md` @ `266e47cb12ed`
  - `wiki/docs/INTEGRATIONS.md` @ `86683e6a81f8`
  - `wiki/docs/OBSIDIAN.md` @ `ef9f6ef1c3f6`
  - `wiki/docs/examples/minimal-repo/AGENTS.md` @ `ba3592be4e4a`
  - `wiki/docs/examples/minimal-repo/wiki/wiki-rules.md` @ `6407d98468ec`
  - `wiki/wiki-rules.md` @ `6407d98468ec`
- Checks: 7 valid (see Recorded checks)
- Not verified: Windows, macOS, hosted CI; no agent session ran the new instructions
<!-- lliki:managed:end id=task-completion -->
