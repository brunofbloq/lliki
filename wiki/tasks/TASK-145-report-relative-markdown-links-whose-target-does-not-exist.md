---
id: "TASK-145"
type: task
title: "Report relative Markdown links whose target does not exist"
status: active
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "f979094b5264"
---

# Goal

`lliki doctor` and `lliki check` report an ordinary relative Markdown link that leads nowhere.

# Context

Tried at `8c7993e` with a document in `wiki/docs/`:

- Silent: `[the guide](missing-guide.md)` and `[two](../docs/gone.md)`.
- Reported: `[three](wiki/docs/gone3.md)` and dead repository paths in code, as `doc-missing-path`; a dead `[[link]]`, as a broken wiki link.

The cause is in `core/docrefs.py`: `_candidate` drops every path that begins with `..`, and `path_references` keeps a path only when its first part is a known top folder. `doc-missing-path` covers `wiki/docs/` only; the check of `[[links]]` covers all shared wiki documents.

# Scope

- Relative links in the shared wiki documents that the `[[link]]` check reads, resolved from the folder of their own document.
- Remove the anchor, decode `%20`, and read targets in `<...>`.
- Fix the real dead links that the check finds in this repository.

Out of scope: checking that an anchor exists, web links, and following a link that leaves the repository.

# Acceptance Criteria

- Both silent examples are reported by `doctor` and `check`. A link to an existing file or folder is not, also with an anchor, `%20`, `<...>` or a title.
- Silent: web and mail links, a pure anchor, placeholders, code, and HTML comments.
- A link that leaves the repository is not followed, and no file outside is touched.
- Each dead link gives one finding; none is reported here and as `doc-missing-path`.
- A private document is not named, neither as source nor as target.
- Names that differ only in case give the same result on every system, or the documentation states the limit.
- The result gives the number of findings in this repository before the fixes, how many were real, and how each false one was handled. Afterwards `lliki check --strict` passes in a clean clone.
- The changelog says that `--strict` can now report links that were silent before.

# Validation

`tests/test_knowledge_hygiene.py`, `tests/test_index_consistency.py`, `tests/test_private_routes.py`, new tests, and a slow-input test for the pattern.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/core/docrefs.py`, `src/lliki/core/doctor.py`, `src/lliki/core/links.py`, `tests/`, `wiki/`, `CHANGELOG.md`

# Dependencies

- [[tasks/TASK-144-recognise-supersession-sentences-and-credit-the-right]] changes the same files.
