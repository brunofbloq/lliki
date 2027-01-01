---
id: "TASK-113"
type: task
title: "Repair first-use task and context blockers"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "9eada627dfbf"
completed: "2026-12-31"
---

Cover completion without HEAD, private resume Markdown, bracket-safe task labels and missing linked files with regressions.

<!-- lliki:managed:start id=task-checks -->
## Recorded checks

- `python3 -m unittest discover -s tests -p test_first_use.py`: passed, 4 tests at `1ca41f345df3` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_context_resume.py`: passed, 17 tests at `1ca41f345df3` (2026-12-31)
- `python3 -m unittest discover -s tests`: failed, 1189 tests at `1ca41f345df3` with uncommitted changes (2026-12-31)
- `env -u LLIKI_NO_INPUT python3 -m unittest discover -s tests`: passed, 1189 tests at `595a7b862c25` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

Fixed completion without HEAD (DEC-066), private resume Markdown, task aliases with brackets and missing link warnings.

## Validation

Six regressions failed on 9eada62 and passed here. Full suite passed after clearing the inherited noninteractive guard for prompt tests. Python 3.9 passed 80 affected tests. Compileall, templates and strict checks passed.

<!-- lliki:managed:start id=task-completion -->
## Completion Evidence

- Commits: `9eada627dfbf` to `595a7b862c25`
- Files changed: 10, fingerprint `53f03d60fe35`
  - `CHANGELOG.md` @ `31ab36dd7b92`
  - `README.md` @ `c4db93d2c256`
  - `src/lliki/core/contextexport.py` @ `20b324852cc4`
  - `src/lliki/core/indexing.py` @ `6b954450d3f2`
  - `src/lliki/core/lifecycle.py` @ `c25fb0afca66`
  - `src/lliki/core/tasks.py` @ `e43310f30a46`
  - `tests/test_context_resume.py` @ `83f5fe564c33`
  - `tests/test_first_use.py` @ `85e98124609a`
  - `wiki/docs/COMMANDS.md` @ `e68e000fc7c3`
  - `wiki/docs/TASK_CONTINUITY.md` @ `959e709bb694`
- Checks: 3 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI
<!-- lliki:managed:end id=task-completion -->
