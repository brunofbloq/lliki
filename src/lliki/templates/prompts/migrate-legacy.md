---
id: migrate-legacy
title: Review legacy context migration
expected_total_tokens: 4000-12000
---
Review the legacy project-context files detected in this repository and propose a safe migration into `wiki/`.

1. Take over with one call: `lliki context --no-json`. Without the CLI, read
   `wiki/tasks/scratchpad.md` when active, else `wiki/wiki-index.md`.
2. Read the relevant sections of `wiki/wiki-rules.md`.
3. Inspect only the detected legacy context directories and files.
4. Map useful content into tasks, decisions, lessons, exploratory reports, or maintained documentation according to the wiki rules.
5. Identify duplicates, contradictions, obsolete content, and unresolved information.
6. Do not delete, move, or overwrite legacy files.
7. Present a migration plan with source, destination, content to preserve, content to omit or archive, and conflicts requiring human review.
8. Keep `wiki/wiki-index.md` concise and use it only as a routing entry point.
