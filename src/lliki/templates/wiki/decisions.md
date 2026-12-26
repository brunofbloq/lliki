# Architecture Decision Log

This file is append-only. Supersede decisions; do not erase history. A replaced entry's Status becomes
`Superseded by DEC-nnn` (or `Accepted; partly superseded by DEC-nnn` for a narrow change), and the new entry
says `supersedes DEC-nnn`. `lliki doctor` warns when the replaced entry does not say so.

Each rejected option in `Options considered` carries its reason as `Option — why not: reason`, with options
separated by `; ` (so a reason is written without `; `). The chosen option goes in `Decision`, not in the list. Entries written before this rule keep
their text; `lliki doctor` reports options without a reason only in entries that already give reasons for some
options (advisory).

<!--
## DEC-001: Decision title

- **Date:** YYYY-MM-DD
- **Status:** Proposed | Accepted | Rejected | Superseded
- **Context:** Why a decision was required
- **Options considered:** Rejected alternatives, each `Option — why not: reason`; separated by `; `
- **Decision:** What was decided
- **Consequences:** Benefits, costs, constraints, and follow-up work
- **Evidence:** Datasheet, measurement, code, test, or analysis references
- **Related tasks:** [[tasks/task-file]]
-->
