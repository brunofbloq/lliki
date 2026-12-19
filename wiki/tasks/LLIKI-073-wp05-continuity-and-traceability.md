---
id: LLIKI-073
type: task
title: WP05 - Development continuity and traceability (F10, F12, F15)
status: completed
priority: high
created: 2026-12-19
updated: 2026-12-19
baseline_commit: e08244b30a2f2a9c1183946975d6ed95c326fd1f
tags: ["roadmap", "wp05", "v0.8", "context", "lifecycle", "evidence"]
completed: "2026-12-19"
---
# LLIKI-073: WP05 - Development continuity and traceability

## Goal

Deliver portable context export (`lliki context`), a human-supervised task
lifecycle with `standby` and recoverable handover (`lliki task ...`), and task
evidence linking, so interrupted work can be suspended, recovered and
completed without hand-editing Markdown. Target release: **v0.8**. This is the
roadmap's primary differentiation.

## Background

Source: approved roadmap specification (sections 1.4, 1.5, 1.8, 3 WP05, 4-6,
8, 9), supplied as a read-only attachment, not stored in the repository.
Baseline v0.4.1 (HEAD `e08244b`). Existing `lliki context`, `lliki tasks`
and scratchpad routing behavior must be preserved. `src/lliki/core/tasks.py`
currently supports statuses including `planned`, `in-progress`/`active`,
`blocked`, done/completed/cancelled aliases (verify exact set; `standby` is not
present at baseline).

## Dependencies and Order

- Roadmap order: **6 of 7**. Prerequisites: WP03 (LLIKI-070: ID/config/document
  engine) and WP04 (LLIKI-072: search, revision metadata, privacy exclusion).
- **Sequential** with WP03 and WP04 (heavy overlap in `tasks.py`,
  `documents.py`, `indexing.py`, `context.py`, `cli.py`).
- Uses LLIKI-071 session files as `session`-type evidence (soft dependency).
- Target release: v0.8. Planning tag: `plan/v0.8` (local marker only).

## Scope

In scope:

- **F10** context export (Markdown/JSON on stdout, token budget, dedupe,
  provenance, stale/revision warnings, private exclusion).
- **F12** task lifecycle (list/show/start/standby/block/resume/complete/
  reopen/cancel, transition validation, scratchpad sync, standby handover
  snapshots).
- **F15** task evidence (add/list/remove, types, shared vs private refs,
  missing detection).

Out of scope (spec section 9 and WP05 exclusions):

- Background agent monitoring/daemons; MCP server; web dashboard; full project
  management platform; built-in LLM or semantic selection.
- Parsing or evaluating evidence content; deleting evidence files.
- Automatically inferring that acceptance criteria or validation passed.
- Extension contract documentation (LLIKI-074).

## Constraints

- Python 3.9; zero third-party runtime dependencies; offline; deterministic.
- No `.lliki/`, `state.json` or runtime logs; private evidence associations and
  suspended-task snapshots live in **ignored local metadata** (location see
  Open Question 1) keyed by task ID.
- Preserve existing `lliki context`, `tasks`, scratchpad semantics and status
  aliases (`done`, `todo`, `in-progress`).
- Use WP01 safe writes; lifecycle commands preserve existing implementation and
  validation sections and never fabricate evidence or results.
- Private content excluded from context export by default; private filenames,
  snippets and evidence references must not leak into tracked indexes or
  default exports.
- Existing tracked files never automatically untracked or deleted.

## Decisions Already Made (spec sections 1.4, 1.5, 1.8)

- Canonical statuses: `planned`, `active`, `standby`, `blocked`, `completed`,
  `cancelled`; aliases `done`, `todo`, `in-progress` stay readable.
- Scratchpad policy: one active task selected at a time; starting another
  task must not silently discard previous handover; standby preserves recovery
  context and clears the active designation; completing clears the active
  reference; resuming restores available handover; completion does not imply
  acceptance criteria or validation passed. Multiple suspended tasks use
  local, task-scoped handover snapshots instead of growing the scratchpad.
- Evidence: stored as existing files (`wiki/raw/...` or other repo paths) with
  portable Markdown-relative links; optional type and description; linking
  never transfers ownership; removing a reference never deletes the file.
  Private references stored locally outside tracked metadata; shared references
  in a managed `Evidence` section of the task file. Raw evidence private unless
  explicitly shared.
- Context: explicit links, task references, metadata and ranked lexical
  matches; estimated token budget with documented approximation; Markdown and
  JSON to stdout; evidence referenced by default, contents only on explicit
  request; stale excluded by default, revision-needed with warning.
- Evidence layout example: `wiki/raw/{sessions,tests,reports,references}/`.

## Requirements

### F10 - Portable context export

```text
lliki context
lliki context --task TASK-042 --format markdown
lliki context --task TASK-042 --format json
lliki context --task TASK-042 --max-tokens 4000
lliki context --task TASK-042 --format markdown > context.md
```

- Active or explicitly selected task; relevant repository instructions;
  applicable decisions, lessons, docs; task requirements and acceptance
  criteria; focus-file and evidence references.
- Reuse deterministic search (LLIKI-072); deduplicate; estimated size limits;
  flag stale/revision-needed; exclude private content by default; provenance
  paths; clearly report omitted/truncated content.
- Preserve existing context-routing command behavior.

### F12 - Task lifecycle

```text
lliki task list [--status active]
lliki task show TASK-042
lliki task start TASK-042
lliki task standby TASK-042 --reason "Agent stopped unexpectedly"
lliki task block TASK-042 --reason "Waiting for hardware"
lliki task resume TASK-042
lliki task complete TASK-042
lliki task reopen TASK-042
lliki task cancel TASK-042
lliki task standby          # omitted ID only when active task unambiguous
lliki task complete
```

- List/inspect/filter; transitions with optional reasons; update metadata and
  timestamps; synchronize tasks index and active scratchpad route.
- Preserve recovery context; never silently lose previous handover; keep
  implementation/validation sections; validate allowed transitions
  (additional recovery transitions explicit); repeated equivalent transitions
  idempotent; alias compatibility; no fabricated evidence; no background
  monitoring. Otherwise require an explicit task ID.

### F15 - Task evidence and traceability

```text
lliki task evidence add TASK-042 wiki/raw/tests/results.log
lliki task evidence add TASK-042 wiki/raw/reports/validation.pdf \
  --type validation --description "Integration test results"
lliki task evidence add TASK-042 wiki/raw/sessions/codex/session.jsonl
lliki task evidence list TASK-042
lliki task evidence remove TASK-042 wiki/raw/tests/results.log
```

- Link existing repo files of any format; portable relative references;
  multiple per task; optional type (`validation`, `implementation`,
  `research`, `session`, `investigation`, `general`) and description; list and
  remove; prevent duplicates; detect missing evidence; preserve underlying
  files; separate private from shared references; include appropriate
  references in context exports; distinguish availability from validation
  success; do not parse or evaluate evidence content.

## Primary Code Regions

- `src/lliki/cli.py`, `core/tasks.py`, `core/documents.py`, `core/context.py`,
  `core/indexing.py`, `core/doctor.py`, `core/search.py` (from LLIKI-072).
- `core/evidence.py` (proposed new; add only if complexity warrants, else
  extend `tasks.py`).
- `src/lliki/templates/content/task.md`, `templates/wiki/tasks/scratchpad.md`
  (managed `Evidence` section, standby handover wording).
- Tests: `tests/`.

## Acceptance Criteria

(from spec; keep stable during execution)

- F10: same repository snapshot and configuration produce equivalent context
  selections independent of the coding agent.
- F12: after an agent crash or stop, the user can suspend, recover or complete
  the task without manually editing Markdown files.
- F15: a task can reference multiple supporting artifacts, and removing an
  association never deletes the original evidence.
- Global: task completion is distinct from validation success; interrupted
  tasks manually recoverable; evidence references traceable; stale documents
  identified during context selection; private metadata excluded from default
  exports; existing commands/IDs/aliases remain valid.

## Expected Validation Evidence

- Tests: context determinism (repeat runs, order stability), token-budget
  truncation reporting, dedupe, stale/revision handling, private exclusion
  (no leak of private paths/snippets), JSON schema stability; lifecycle
  transition matrix (allowed/refused/idempotent), alias reading,
  scratchpad sync, standby snapshot preserved and restored on resume,
  starting a second task not discarding handover; evidence add/list/remove,
  duplicates, missing detection, file never deleted (hash/exists check),
  private vs shared separation.
- Regression suite, `compileall`, `lliki templates validate`, `lliki doctor`,
  CI matrix (Windows/Linux/macOS; Python 3.9).
- Migration test against v0.4.1 repositories with existing task files and
  scratchpad: no loss of content, old aliases still parse.
- Token-estimate approximation documented and tested for stability, no claim
  of exact tokenizer parity.

## Open Questions / Needs Decision

Do not resolve silently.

1. Location and format of ignored local metadata for private evidence and
   standby snapshots (relates to LLIKI-070 Open Question 1 and the repository
   rule against new `.lliki/`/state files).
2. Full allowed-transition table (spec lists the primary transitions
   non-explicitly; which recovery transitions are allowed, e.g. `completed ->
   active` via `reopen`, `cancelled -> planned`).
3. Whether `task start` on a second task refuses, auto-standbys the first, or
   prompts; the spec only forbids silently discarding handover.
4. Token estimation approximation (for example chars/4) - documented choice
   needed.
5. Name collision: existing `lliki tasks` (refresh index) vs new `lliki task
   list`; and WP03's `task -n`/`task counter`. Command grammar needs
   consolidation.
6. How `context` selects "applicable" decisions/lessons without semantic
   inference (links, tags, search terms) - selection algorithm Unknown.
7. Whether evidence section in the task file is managed with the existing
   managed-section marker convention.

## Result

Implemented on branch `wp05/context-lifecycle-evidence` (base `1911b66`); not
released, no version bump. Contract, JSON shapes and exit codes:
[[docs/TASK_CONTINUITY]].

- **F10:** `lliki context --task ID [--format markdown|json] [--max-tokens N]
  [--include PATH] [--include-stale] [--include-private] [--evidence-content]`
  (`core/contextexport.py`): fixed, deterministic selection (task, explicit and
  linked documents, evidence references, instructions, ranked decisions,
  lessons and docs), provenance paths, dedupe, `ceil(characters / 4)` token
  estimate with truncation and omission reporting, revision state through
  `knowledge.selection_policy`, private content excluded and only counted.
  Plain `lliki context` is unchanged. This also closes the context-export half
  of the LLIKI-072 revision criterion (LLIKI-072 is now completed).
- **F12:** `lliki task list|show|start|standby|block|resume|complete|reopen|cancel`
  (`core/lifecycle.py`; `task` stays an alias of `tasks`): new `standby`
  status, validated and idempotent transitions, alias compatibility, one
  active scratchpad task, local task-scoped handover snapshots
  (`core/localstate.py`), orphan-content protection, `--standby-current`, a
  `Standby` index group. Completing never implies validation.
- **F15:** `lliki task evidence add|list|remove` (`core/evidence.py`): portable
  repository-relative references, private by default (local metadata) or
  `--shared` in a managed `Evidence` section, duplicate prevention, missing
  detection (`list --check`, `doctor` warning), files never modified or deleted,
  evidence listed in the context export.
- Decisions DEC-029 to DEC-032 resolve the open questions: 1 -> DEC-031
  (git common dir, `.lliki-state/` fallback, extends DEC-011); 2 and 3 and 5 ->
  DEC-030; 4 and 6 -> DEC-029; 7 -> DEC-032.

All acceptance criteria are met. Runs on real Python 3.9, Linux and macOS and the CI
matrix were not executed (see Validation).

## Validation

Run on Windows 11, Python 3.13, `PYTHONPATH=<worktree>\src PYTHONUTF8=1`.

- Full suite `python -m unittest discover -s tests`: baseline 439 tests;
  after the work 501 tests OK (1 skipped). New: `tests/test_wp05_context.py`
  (17: determinism, JSON shape, revision-state policy, explicit stale in four
  path forms, dedupe, private exclusion without names, private task opt-in,
  budget truncation/omission, token-estimate stability, routing view
  unchanged, wiki read-only), `tests/test_wp05_lifecycle.py` (25: crash,
  standby, resume, complete flow without Markdown edits, full transition matrix
  over every status alias and command, refused transitions leave bytes
  untouched, idempotent repeats write nothing, second `start` refused and
  handover kept, `--standby-current`, orphan scratchpad saved, omitted-id rules,
  index Standby group, CRLF/body/front-matter preservation, v0.4.1-style legacy
  repository, non-Git fallback, dry run), `tests/test_wp05_evidence.py` (20:
  multiple references, private vs shared separation, relative links, special
  characters, duplicates, remove keeps file hash, missing detection and
  `--check`, invalid paths, directories and binary files, private tasks,
  CRLF, evidence in the export, determinism).
- `python -m compileall -q src` OK; `python -m lliki templates validate` OK
  (no template was changed); `python -m lliki doctor`: 0 errors.
- Scratch-repository run with `python -m lliki`: start, evidence add (Windows
  `\` path), refused visibility change, two context exports byte-identical
  (`cmp`), private document and evidence names absent, standby, resume,
  complete, evidence remove with the file kept, `index --check`.
- Syntax checked against the Python 3.9 grammar with
  `ast.parse(feature_version=(3, 9))` for every new or changed module and test.

**Not run:** real Python 3.9, Linux and macOS (CI matrix); concurrent use of
two agents on one repository beyond the file locks; Windows-specific behaviour
verified only on the development machine.
