---
id: explore-impact
title: Explore codebase impact
expected_total_tokens: 2500-8000
---
Explore the impact of the requested change on this repository.

1. Take over with one call: `lliki context --no-json`. Without the CLI, read
   `wiki/tasks/scratchpad.md` when resuming active local work; otherwise start from
   `wiki/wiki-index.md`.
2. Inspect only relevant code and project documents.
3. Record findings under `wiki/exploratory/`.
4. Include affected modules and interfaces, dependencies, risks, unknowns,
   validation impact, and recommended implementation tasks.
5. Link the exploration from the relevant task or exploratory index when useful.
6. Do not treat exploratory findings as accepted decisions.
7. Do not modify production code unless explicitly requested.
