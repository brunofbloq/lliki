---
id: "TASK-140"
type: task
title: "Shorten the task export and say what it leaves out"
status: active
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "0754fff61140"
---

# Goal

`lliki context --task` spends its budget on the task, not on text the agent already has.

# Context

Measured on 73 tasks at `8c7993e` with the default budget of 6,000 (characters / 4): median export 5,924 estimated tokens. Of all exported characters, `CLAUDE.md` and `AGENTS.md` take 20% and decisions 24%. Half of the exports leave out 6 or more items.

- Links that the task names already come before ranked matches (`PRIORITY` in `contextexport.py`). This must stay so.
- Repair rounds have no fixed heading. TASK-128 has "Repair round", "Third review round", "Rebase onto ..." and "Correction after ..." below different sections.
- The export is stable JSON (EXTENSIONS.md 6.2) and DEC-029 fixes the selection.

# Scope

- Name `CLAUDE.md` and `AGENTS.md` instead of copying them; an option includes them.
- Decisions as title, status and decision sentence; `lliki decisions show` or an option gives the full text.
- Skip a section of the task that is only history, with a line that names it. Define the rule in the documentation.
- A new decision that changes this part of DEC-029.

# Acceptance Criteria

- The export names both instruction files and holds no text of them, unless the option is given.
- Each short decision has id, title, status and decision sentence, and the output names the command for the full text. The replaced mark stays.
- A skipped history section is named in Markdown and in JSON. Goal, criteria, blocker, validation and result are never skipped. A task without such a section is exported whole.
- A test shows that a document linked by the task comes before a ranked one, and stays when the budget cuts the ranked one.
- The report gives, before and after over all tasks of this repository, the median export and the number and kind of items left out. The median number of items left out does not grow.
- All 1.4.0 JSON keys are present with the same meaning. The same input gives the same bytes.

# Validation

`tests/test_wp05_context.py`, `tests/test_context_entries.py`, `tests/test_wp07_contract.py`, `tests/bench_retrieval.py`, new tests, and the script of [[tasks/TASK-135-measure-what-an-agent-needs-to-take-over-work]].

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/core/contextexport.py`, `src/lliki/cli.py`, `tests/`, `EXTENSIONS.md`, `wiki/docs/`, `CHANGELOG.md`

# Dependencies

- [[tasks/TASK-136-show-what-is-needed-to-continue-in-plain-lliki-context]] comes first in the order; both show decisions in a short form.
