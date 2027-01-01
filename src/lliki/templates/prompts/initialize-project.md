---
id: initialize-project
title: Initialize project wiki
expected_total_tokens: 3000-7000
---
Review this repository and initialize its project wiki.

1. Read the repository agent contract (`AGENTS.md`) and the relevant sections of `wiki/wiki-rules.md`.
2. Read `wiki/wiki-index.md` as the new-work project context entry point. After
   initialization, taking over work starts with `lliki context --no-json`; without the CLI,
   read `wiki/tasks/scratchpad.md` when it names an active task.
3. Inspect the repository selectively. Do not recursively load the entire repository.
4. Update:
   - `wiki/wiki-index.md`
   - `wiki/docs/project-overview.md`
   - `wiki/docs/development-workflow.md`
   - `wiki/docs/repository-rules.md`
   - `wiki/tasks/scratchpad.md` only if active handover state is needed
5. Keep the agent contract files (`AGENTS.md` and any agent-specific entry file) stable and project-neutral.
6. Store durable project-specific information under maintained `wiki/` pages and
   temporary active handover in `wiki/tasks/scratchpad.md`.
7. Do not invent missing facts. Use `Unknown`, `TBD`, or `Needs validation`.
8. Preserve existing content unless it is clearly obsolete or contradictory.
9. Report unresolved assumptions and the evidence used for the initialization.
