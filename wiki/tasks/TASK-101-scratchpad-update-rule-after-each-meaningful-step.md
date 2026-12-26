---
id: "TASK-101"
type: task
title: "Scratchpad update rule after each meaningful step"
status: completed
priority: normal
created: "2026-12-26"
updated: "2026-12-26"
tags: []
completed: "2026-12-26"
---

# Goal

Agents update the scratchpad after each meaningful step, so a stop at any point leaves a current task reference, state and next action.

# Context

The rules said to keep the scratchpad current but named no trigger, so a stop between steps could lose the state of the step just finished. Review finding on PR #6 and the user's request.

# Acceptance Criteria

- `wiki/wiki-rules.md` (Scratchpad Workflow) and the `CLAUDE.md` handover section state the rule, in the template and in the repository copies.
- The template pack moves to 0.7.0 so `lliki update` carries the rule to existing repositories.
- A test pins the rule text in both files and their templates.

# Implementation

- `wiki/wiki-rules.md`, `src/lliki/templates/wiki/wiki-rules.md`, `CLAUDE.md`, `src/lliki/templates/CLAUDE.md`: the rule sentence.
- `src/lliki/templates/template-pack.json`: 0.6.0 to 0.7.0.
- `wiki/docs/examples/minimal-repo/wiki/wiki-rules.md`: refreshed copy of the template rules (the example is a frozen fixture).
- `tests/test_knowledge_hygiene.py`: `ScratchpadRuleTests`.

# Validation

- Full suite `python3 -m unittest discover -s tests` (isolated `TMPDIR`, `GIT_CEILING_DIRECTORIES=/tmp`): 1047 tests OK, 2 skipped.
- `lliki doctor --strict`: 0 errors, 0 warnings.

# Result

The rule is stated in the rules and the agent contract. It names no tool and adds no automatic behaviour; it is a documented obligation that a reviewer can check, not something the CLI enforces.
