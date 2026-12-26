---
id: "TASK-102"
type: task
title: "Advisory check for documented statements backed by a file"
status: completed
priority: normal
created: "2026-12-26"
updated: "2026-12-26"
tags: []
completed: "2026-12-26"
---

# Goal

A documented statement can name the file that backs it, and doctor warns when that file changed after the commit where the statement was last checked.

# Context

Review finding on PR #6 and the user's request. Statements in `wiki/docs/` drifted from code without any link between them. DEC-056 records the design: explicit markers only, no guessed links.

# Acceptance Criteria

- A marker `backed-by: path[, path]; reviewed: COMMIT` in an HTML comment, after a statement in `wiki/docs/`, is read only outside fenced code.
- Doctor warns `doc-backing-changed` for a committed change after COMMIT or an uncommitted change; `doc-backing-missing` for an absent or outside path; reports an unknown COMMIT as information (`doc-backing-unknown-reference`).
- Outside Git no marker is checked; no marker means no check and no output.
- The rule is stated in the rules (template and repository copies); the template pack moves to 0.8.0.

# Implementation

- `src/lliki/core/docrefs.py`: `backing_markers`.
- `src/lliki/core/gitinfo.py`: `changed_since` (read-only `rev-parse`, `log`, `status`; a ref must not start with `-`).
- `src/lliki/core/doctor.py`: the `wiki/docs/` loop and three hints.
- `tests/test_knowledge_hygiene.py`: `BackingMarkerParserTests`, `BackingMarkerDoctorTests`, `BackingMarkerOutsideGitTests`, `BackingMarkerRuleTests`.
- `wiki/docs/TASK_CONTINUITY.md`: one marker on the takeover statement, reviewed at the takeover commit.
- Rules (both copies), template pack 0.8.0, example rules refreshed, CHANGELOG, DEC-056.

# Validation

- `test_knowledge_hygiene` passes on Python 3 and 3.9.
- Full suite `python3 -m unittest discover -s tests` (isolated `TMPDIR`, `GIT_CEILING_DIRECTORIES=/tmp`): 1056 tests OK, 2 skipped.
- `lliki doctor --strict` on this repository: 0 errors, 0 warnings, including the marker in `wiki/docs/TASK_CONTINUITY.md`.

# Result

Implemented as specified. The check is advisory in the sense that it only fires on explicit markers; because it is a warning, a stale marker counts toward `--strict` until it is checked again. A marker records a person's check; it never verifies a statement.
