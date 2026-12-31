---
id: "TASK-118"
type: task
title: "Resolve task links through local folder aliases"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "96b333527d50"
completed: "2026-12-31"
---

Restore public document selection and private exclusion through symlinked folders within the repository.

<!-- lliki:managed:start id=task-checks -->
## Recorded checks

- `python3 -m unittest discover -s tests -p test_first_use.py`: passed, 12 tests at `96b333527d50` with uncommitted changes (2026-12-31)
- `env -u LLIKI_NO_INPUT python3 -m unittest discover -s tests`: passed, 1198 tests at `3d1726a72942` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

Resolve repository link destinations before checking private documents, selecting public pages or listing file references. Exclude escaping links.

## Validation

Three symlink regressions failed on 96b3335 and passed here. All 57 task exports retained baseline linked items and files with no warnings. Full suite passed (1198 run), Python 3.9 passed 89 affected tests. Compileall, templates and strict validation passed.

<!-- lliki:managed:start id=task-completion -->
## Completion Evidence

- Commits: `96b333527d50` to `3d1726a72942`
- Files changed: 2, fingerprint `6d32f3bebd42`
  - `src/lliki/core/contextexport.py` @ `885fe5d34cef`
  - `tests/test_first_use.py` @ `c5f8879c218d`
- Checks: 2 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI
<!-- lliki:managed:end id=task-completion -->
