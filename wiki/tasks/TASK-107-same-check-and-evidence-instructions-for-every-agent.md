---
id: "TASK-107"
type: task
title: "Same check and evidence instructions for every agent"
status: completed
priority: normal
created: "2026-12-27"
updated: "2026-12-27"
tags: []
base_commit: "55ab653f0587"
completed: "2026-12-27"
---

# Goal

Every supported coding agent gets the same instructions for recorded checks, the change summary and completion evidence.

# Context

The three agent contracts already carried them. `lliki prompt show maintenance-loop` and `INTEGRATIONS.md`, which describe the same loop for any agent, did not. The README badge that counts agents is replaced by total downloads in the same change.

# Acceptance Criteria

- The maintenance loop is word for word the same in the generic, Claude and Hermes contracts, and names no agent. A test checks it.
- The instruction file each supported agent reads holds the new commands after `lliki init --agent`.
- The prompt and `INTEGRATIONS.md` name the same commands.
- The README shows the all-time download badge.

# Validation

Full suite on Linux, Python 3.13, in four recorded parts. `lliki init --agent` was run for all nine agents, and the file each one reads holds the same loop.

# Result

Implemented as specified. The three contracts already had the same text; the prompt and `INTEGRATIONS.md` were behind.

<!-- lliki:managed:start id=task-checks -->

# Recorded checks

- `python -m unittest discover -s tests -p 'test_[ab]*.py'`: passed, 173 tests at `357b9f91c4b5` (2026-12-27)
- `python -m unittest discover -s tests -p 'test_[w-z]*.py'`: passed, 404 tests at `357b9f91c4b5` (2026-12-27)
- `python -m unittest discover -s tests -p 'test_[c-i]*.py'`: passed, 231 tests at `357b9f91c4b5` (2026-12-27)
- `python -m unittest discover -s tests -p 'test_[j-v]*.py'`: passed, 333 tests at `357b9f91c4b5` (2026-12-27)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `55ab653f0587` to `357b9f91c4b5`
- Files changed: 4, fingerprint `f9e62578521a`
  - `README.md` @ `8e547c74d561`
  - `src/lliki/templates/prompts/maintenance-loop.md` @ `26fcf41bcec7`
  - `tests/test_maintenance_loop.py` @ `413b37409524`
  - `wiki/docs/INTEGRATIONS.md` @ `273112641440`
- Checks: 4 valid (see Recorded checks)
- Not verified: that each agent follows the instructions, because no agent was run; how the badge looks, because its host was not reachable here
<!-- lliki:managed:end id=task-completion -->
