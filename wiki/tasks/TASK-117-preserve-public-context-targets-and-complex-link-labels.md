---
id: "TASK-117"
type: task
title: "Preserve public context targets and complex link labels"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "9602975c3aa8"
completed: "2026-12-31"
---

Retain baseline link selections, including public files with private namesakes. Compare repository task exports.

<!-- lliki:managed:start id=task-checks -->
## Recorded checks

- `python3 -m unittest discover -s tests -p test_first_use.py`: passed, 9 tests at `0bd3ed5effc8` with uncommitted changes (2026-12-31)
- `env -u LLIKI_NO_INPUT python3 -m unittest discover -s tests`: passed, 1195 tests at `b58845b8aa6c` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

Resolve exact public paths before private aliases. Select Markdown destinations independently of label syntax and limit missing-file notices to clear links.

## Validation

Three changed tests failed on 9602975 and passed here. The label table passed at 9eada62 and here. All 56 task exports retained baseline linked items and files with no warnings. Full suite passed (1195 run), Python 3.9 passed 86 affected tests. Compileall, templates and strict validation passed.

<!-- lliki:managed:start id=task-completion -->
## Completion Evidence

- Commits: `9602975c3aa8` to `b58845b8aa6c`
- Files changed: 2, fingerprint `2682b9021c56`
  - `src/lliki/core/contextexport.py` @ `d891e1dfe3ed`
  - `tests/test_first_use.py` @ `be8d37e8409b`
- Checks: 2 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI
<!-- lliki:managed:end id=task-completion -->
