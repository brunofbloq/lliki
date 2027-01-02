---
id: "TASK-140"
type: task
title: "Shorten the task export and say what it leaves out"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "afc1ebbce47f"
completed: "2026-12-31"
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

Run 2026-12-31 (Linux, Python 3.14.10 and 3.9.25, Git 2.56.1):

- Checks 1 to 6 on the rebased TASK-140 branch (Recorded checks): new tests `tests/test_short_export.py` (21), `test_wp05_context.py` (21), `test_context_entries.py` (14), `test_wp07_contract.py` (23), `test_retrieval_benchmark.py` (27) and `tests/bench_retrieval.py` passed.
- The full suite split by module (77 modules, at most four at a time) passed on Python 3.14; the affected modules passed on Python 3.9.
- `tests/bench_handover.py --profile context-view` gave the same numbers as TASK-136: 2182.2 / 4775.8 / 2155.5 / 2250.0 / 2153.0.
- `lliki templates validate` passed; `lliki check --strict` in a clean clone of the final commit passed (exit 0).
- Not run: Windows, macOS and hosted CI. No agent ran, tokens are characters / 4.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/core/contextexport.py`, `src/lliki/cli.py`, `tests/`, `EXTENSIONS.md`, `wiki/docs/`, `CHANGELOG.md`

# Dependencies

- [[tasks/TASK-136-show-what-is-needed-to-continue-in-plain-lliki-context]] comes first in the order; both show decisions in a short form.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_short_export.py`: passed, 27 tests at `6b08541b26da` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_wp05_context.py`: passed, 21 tests at `6b08541b26da` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_context_entries.py`: passed, 14 tests at `6b08541b26da` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_wp07_contract.py`: passed, 23 tests at `6b08541b26da` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_retrieval_benchmark.py`: passed, 27 tests at `6b08541b26da` (2026-12-31)
- `python3 tests/bench_retrieval.py`: passed at `6b08541b26da` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

The task export is shorter and names everything it leaves out (DEC-079, which changes the export part of DEC-029). The short decision form of TASK-136 moved to `core/contextexport.py` and both the view and the export use it; the view's numbers are unchanged. Default export: `AGENTS.md` and `CLAUDE.md` are named, not copied (`--include-instructions`); a current decision is `id [status] title`, the `Decision` field on one line cut at 200 characters, and `Full text: lliki decisions show DEC-nnn` (`--include-decision-text`); a replaced decision keeps its one-line mark; a history-only task section is skipped and named in one line and in `skipped_sections` (`--include-history`). The rule is defined in `wiki/docs/TASK_CONTINUITY.md`; Goal, acceptance criteria, criteria, blocker, validation and result are never skipped, and a task without such a section is exported whole. Every 1.4.0 JSON key keeps its meaning; `options` gains three flags and shortened items gain additive keys only. JSON and Markdown name the same things, every printed command runs as copied (also for a private task), and no private content is added.

Measured in clean clones at `afc1ebb` (the integration branch head) and the TASK-140 branch head (`lliki context --task`, Markdown, default budget, characters / 4) over the 89 task files: median export 5981.0 -> 5893.0 estimated tokens; median items left out 7.0 -> 3.0 (total 650 -> 505: decisions 212 -> 115, documents 368 -> 329, instructions 60 -> 53, lessons 8 -> 6, private 2 -> 2). The saved budget buys more documents: instruction text 19.5% -> 1.1% of exported content, decision text 25.0% -> 6.6% (the short line carries the date), document text 635,604 -> about 1,310,000 characters; 8 history sections in 4 tasks are skipped. Six repositories of TASK-135 (export call only, bytes / tokens): normal-handover 10989/2748 -> 2021/506, large-handover 23006/5752 -> 12975/3244, stopped-before-note 10989/2748 -> 2021/506, linked-worktree 10989/2748 -> 2021/506, clone-other-machine 10909/2728 -> 1941/486, review-finished-task 11202/2801 -> 2234/559; the nine facts are the same before and after. Three real tasks (bytes / tokens, left out before -> after): TASK-112 23222/5806, 0 -> 17088/4272, 0; TASK-128 26188/6547, 21 -> 25028/6257, 12 (5 history sections skipped); TASK-132 24165/6038, 8 -> 23341/5834, 3 (1 skipped). No longer in the export, all named there: the instruction file text (`--include-instructions`); a decision's Context, Options considered, Consequences, Evidence and Related tasks fields and the Decision field after 200 characters (`--include-decision-text` or `lliki decisions show DEC-nnn`); the body of a history-only task section (`--include-history`).

Review correction (`review-140-1.md`): ranked decisions carried the status left over from the linked loop, so a Proposed or Rejected entry showed as Accepted; the ranked tuple now carries status and date, tested with four statuses linked and ranked and over this repository (268 short decisions, 189 ranked, each with its own status and date). The short decision line has the decision date; the view line stays as in TASK-136 and its numbers are unchanged (2182.2 / 4775.8 / 2155.5 / 2250.0 / 2153.0). Only finished history headings are skipped (`Next correction` and `Rebase strategy` stay); a skipped part ends at any task section heading whatever its level (`--heading Result` stays), and a part with an open checkbox stays.

Last review correction (`fix-140-2.md`): the end of a skipped part compares the start of a task section heading as whole words, so `Result (second run)` and `Blocker: missing key` stay while `Results of others` and `Blockers removed in 2024` do not end the skip; headings nested in a skipped part are named on the skip line (the first three, then `and N more`); the benchmark text no longer lists the decision date as left out. The numbers are unchanged.

Tests updated where the old text was pinned: the budget-omission test uses `--include-decision-text`, the benchmark guard's lower size bound, and the conflicting-decisions test checks the decisions' dates and sentences. `core/takeover.py` changed only to import the moved short form; `wiki/decisions.md` holds DEC-079; the task file and tasks index are bookkeeping. Rules and numbers are in `wiki/docs/TASK_CONTINUITY.md`, `wiki/docs/COMMANDS.md`, `wiki/docs/BENCHMARKS.md`, `EXTENSIONS.md` and `CHANGELOG.md`. Validated: checks 1 to 6 on the rebased branch, full suite by module on Python 3.14 (77 modules), affected modules on 3.9, templates valid, strict check in a clean clone. Not verified: Windows, macOS and hosted CI.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `afc1ebbce47f` to `6b08541b26da`
- Files changed: 12, fingerprint `44ee740f3ea1`
  - `CHANGELOG.md` @ `845bf3128bc0`
  - `EXTENSIONS.md` @ `9ee833d37628`
  - `src/lliki/cli.py` @ `70cb692fbe0c`
  - `src/lliki/core/contextexport.py` @ `ce8adbe126bf`
  - `src/lliki/core/takeover.py` @ `adaebe5a4e1a`
  - `tests/test_benchmark_guard.py` @ `86c569f9c6ed`
  - `tests/test_context_entries.py` @ `fce3b9208850`
  - `tests/test_retrieval_benchmark.py` @ `43e516f599f6`
  - `tests/test_short_export.py` @ `051bcd3e4495`
  - `wiki/docs/BENCHMARKS.md` @ `e4c11dbeaa23`
  - `wiki/docs/COMMANDS.md` @ `8e42a60d6be6`
  - `wiki/docs/TASK_CONTINUITY.md` @ `0b34eb1b88d9`
- Checks: 6 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI. No agent ran, tokens are characters / 4.
<!-- lliki:managed:end id=task-completion -->
