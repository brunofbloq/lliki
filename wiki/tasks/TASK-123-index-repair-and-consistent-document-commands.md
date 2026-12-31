---
id: "TASK-123"
type: task
title: "Index repair and consistent document commands"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "dc7f3164e728"
completed: "2026-12-31"
---

Add explicit check repair and command aliases, then grouped document operations with privacy and compatibility tests.

<!-- lliki:managed:start id=task-checks -->
## Recorded checks

- `env -u LLIKI_NO_INPUT python3.9 -m unittest tests.test_group_documents tests.test_combined_check tests.test_ux1_notes tests.test_ux1_help tests.test_maintenance_loop tests.test_append`: passed, 85 tests at `c81cae6d1958` with uncommitted changes (2026-12-31)
- `python3 -m compileall -q src tests`: passed at `c81cae6d1958` with uncommitted changes (2026-12-31)
- `python3 -m lliki templates validate`: passed at `c81cae6d1958` with uncommitted changes (2026-12-31)
- `python3.9 -m unittest tests.test_group_documents tests.test_combined_check tests.test_ux1_notes tests.test_ux1_help`: passed, 39 tests at `c81cae6d1958` with uncommitted changes (2026-12-31)
- `python3 -m lliki check --strict`: passed at `c81cae6d1958` with uncommitted changes (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

Added explicit index repair, sync and evidence aliases, scoped document reads and notes-style appends. See [[decisions|DEC-070]].

## Validation

All 64 unittest modules succeeded in isolation (1288 tests, 2 skipped). Python 3.9 passed 85 targeted tests. Compilation, template validation and strict wiki checks passed. Both alias pairs produced identical dry-run JSON.

<!-- lliki:managed:start id=task-completion -->
## Completion Evidence

- Commits: `dc7f3164e728` to `c81cae6d1958`, with uncommitted changes
- Files changed: 10, fingerprint `39edc1ddbabd`
  - `CHANGELOG.md` @ `b7eb6dda63fc`
  - `EXTENSIONS.md` @ `eff71cb810d1`
  - `README.md` @ `128de7a60fea`
  - `skills/lliki/SKILL.md` @ `aba935810c8f`
  - `src/lliki/cli.py` @ `25d923ec4411`
  - `src/lliki/core/notes.py` @ `2e953fd9443b`
  - `src/lliki/templates/integrations/claude/SKILL.md` @ `aba935810c8f`
  - `tests/test_combined_check.py` @ `581a01c4a8b5`
  - `tests/test_group_documents.py` @ `9152bcfda8a6`
  - `wiki/docs/COMMANDS.md` @ `8aabcf119e3c`
- Checks: 5 valid (see Recorded checks); 1 recorded privately, without `--shared`
- Not verified: Windows, macOS and hosted CI.
<!-- lliki:managed:end id=task-completion -->
