---
id: "TASK-116"
type: task
title: "Correct context link warnings and private resume size reporting"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "1ce16efaccbc"
completed: "2026-12-31"
---

Protect private aliases, restrict warnings to unresolved local links and disclose fenced resume size outside the item budget.

<!-- lliki:managed:start id=task-checks -->
## Recorded checks

- `python3 -m unittest discover -s tests -p test_first_use.py`: passed, 7 tests at `e2d6dd39e548` with uncommitted changes (2026-12-31)
- `python3 -m unittest discover -s tests -p test_context_resume.py`: passed, 18 tests at `e2d6dd39e548` with uncommitted changes (2026-12-31)
- `env -u LLIKI_NO_INPUT python3 -m unittest discover -s tests`: passed, 1193 tests at `de1012b80b88` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

Count private aliases without naming them in warnings. Restrict warnings to explicit local links. Fence private resume text and disclose its size separately from the item budget. Use the ID for bracket-only task titles.

## Validation

Four regression tests failed on 1ce16ef and passed here. Full suite passed (1193 run), Python 3.9 passed 84 affected tests. Compileall, templates and strict validation passed.

<!-- lliki:managed:start id=task-completion -->
## Completion Evidence

- Commits: `1ce16efaccbc` to `de1012b80b88`
- Files changed: 6, fingerprint `d9642d0b13cc`
  - `CHANGELOG.md` @ `6e4fa306e195`
  - `src/lliki/core/contextexport.py` @ `9f14b9d97e66`
  - `src/lliki/core/tasks.py` @ `773dedf30f34`
  - `tests/test_context_resume.py` @ `c61e635e73e3`
  - `tests/test_first_use.py` @ `685de8cde578`
  - `wiki/docs/COMMANDS.md` @ `18df7227cea7`
- Checks: 3 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI
<!-- lliki:managed:end id=task-completion -->
