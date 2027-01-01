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

- `python3 -m lliki check --strict`: passed at `c81cae6d1958` with uncommitted changes (2026-12-31)
- `python3.9 -m unittest tests.test_group_documents tests.test_combined_check tests.test_ux1_notes tests.test_ux1_help tests.test_maintenance_loop tests.test_append`: passed, 89 tests at `bdc4a37876ad` with uncommitted changes (2026-12-31)
- `python3 -m compileall -q src tests`: passed at `bdc4a37876ad` with uncommitted changes (2026-12-31)
- `python3 -m lliki templates validate`: passed at `bdc4a37876ad` with uncommitted changes (2026-12-31)
- `python3.9 -m unittest tests.test_group_documents tests.test_combined_check tests.test_ux1_notes tests.test_ux1_help`: passed, 43 tests at `bdc4a37876ad` with uncommitted changes (2026-12-31)
- `env -u LLIKI_NO_INPUT python3.9 -m unittest tests.test_group_documents tests.test_combined_check tests.test_ux1_notes tests.test_ux1_help tests.test_maintenance_loop tests.test_append`: passed, 89 tests at `bdc4a37876ad` with uncommitted changes (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

Added explicit index repair, sync and evidence aliases, scoped document reads and folder-scoped Markdown appends. See [[decisions|DEC-070]].

## Validation

All 65 Python 3.14 unittest modules succeeded in isolation (1319 tests, 2 skipped, 6 expected failures). Python 3.9 passed 89 targeted tests. Compilation, template validation and strict wiki checks passed. Both alias pairs produced identical dry-run JSON.

<!-- lliki:managed:start id=task-completion -->
## Completion Evidence

- Commits: `34e7279bb86b` to `bdc4a37876ad`, with uncommitted changes
- Files changed: 11, fingerprint `67642ff4ceb0`
  - `CHANGELOG.md` @ `b2f9b3c902ed`
  - `EXTENSIONS.md` @ `39e7915fa340`
  - `README.md` @ `99ac6261dab2`
  - `skills/lliki/SKILL.md` @ `96f8e5efe15f`
  - `src/lliki/cli.py` @ `51dd9af25c31`
  - `src/lliki/core/notes.py` @ `c77376a38e7f`
  - `src/lliki/templates/integrations/claude/SKILL.md` @ `96f8e5efe15f`
  - `tests/test_combined_check.py` @ `3f26b5eb5161`
  - `tests/test_group_documents.py` @ `3eda9f883c4e`
  - `tests/test_ux1_help.py` @ `74f90324e114`
  - `wiki/docs/COMMANDS.md` @ `c9d37c759155`
- Checks: 6 valid (see Recorded checks); 1 recorded privately, without `--shared`
- Not verified: Windows, macOS and hosted CI.
<!-- lliki:managed:end id=task-completion -->
