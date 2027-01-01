<!-- lliki:managed:start id=lliki-contract -->
# CLAUDE.md - Repository Agent Contract

This file defines stable repository-wide behavior for coding agents: not project status
or documentation. Project knowledge lives under `wiki/`.

## Context Routing

Take over work with one call: `lliki context --no-json` (with `LLIKI_AGENT=1` plain
`lliki context` prints larger JSON; `--no-json` is the text view). It names the
mode, goal, open criteria, next action and blocker (local notes, marked private),
commits and files since the last checkpoint, uncommitted files, failed and outdated
checks, the last failed command, the decisions the task names, and the files to read
with their estimated size. It writes nothing and runs no check.

Continue from its next action. Read the task and the files it names; read other files
only as the work needs them. When the user asks for other work, `lliki task standby <id>` the current task,
then start or resume the other. Without the
`lliki` CLI, read `wiki/tasks/scratchpad.md` when it names an active task (verify the
commit it records), else start from `wiki/wiki-index.md` and named folder indexes. If
lliki lacks a command, it is older: leave it out and tell the user.

Do not recursively load the whole wiki or repository. `wiki/wiki-rules.md` is about 15 KB:
read only its `Finish a task` section when you finish a task, or the section for a new
document type, placement or maintenance.

## Active Task Handover

Use `wiki/tasks/scratchpad.md` as the only local handover state. Keep it bounded, replace
obsolete content, and never keep a terminal transcript, full command output, or copy of
the task specification. It is local, ignored by Git, non-authoritative, and holds one
active task and one writing agent per worktree; parallel tasks use separate worktrees.
Start or replace it for new work.

Update the scratchpad after each meaningful step (a decision, a changed file, a validation
run, a blocker, a change of plan): record the next action and what failed, and commit
half-finished work with a clear message, so a stop at any point leaves a current task,
state and next action.

## Evidence and Scope

Prefer explicit user instructions and repository evidence over assumptions. Treat
measurements, authoritative specifications, source code, accepted decisions and
maintained documentation by the authority order of `wiki/wiki-rules.md`.

Do not invent requirements, hardware values, commands, protected paths, architecture,
task status, build results, or validation outcomes. Mark missing information as
`Unknown`, `TBD`, or `Needs validation`.

Before editing, understand the task's goal, scope, constraints, acceptance criteria and
expected evidence. Make the smallest coherent change; avoid unrelated refactors,
formatting sweeps, renames, dependency upgrades, generated-file churn and cleanup outside
scope. Keep acceptance criteria stable; record progress in the scratchpad, not by
checking boxes in the task file.

Project commands and toolchain belong in `wiki/docs/development-workflow.md`;
protected paths and modification procedures in `wiki/docs/repository-rules.md`. Do not
duplicate them here.

## Agent and Skill Usage

Use specialist skills, subagents or agent tools only when available and materially
relevant; inspect their actual instructions first. Project evidence and the user's intent
remain authoritative over generic guidance.

When the `lliki` CLI is available, use it internally for mechanical operations such as
structural inspection, template checks, index refresh, safe appends, context routing and
validation. The user should not need to run these commands during development.

When running `lliki` from a script or non-interactive agent, set `LLIKI_NO_INPUT=1` (or
`--non-interactive`) so a prompt fails fast; supply content with inline text, `--file` or
`--stdin`. `--json` output is compact.

## LLIKI Maintenance Loop

Edit ordinary wiki Markdown directly under repository rules; use the `lliki` CLI for IDs, records, locks, indexes and validation:

- create/start: `lliki task -n "Title" --json`, `lliki task start <id>`
- export: `lliki context --task <id> --format json`
- create a doc: `lliki doc -n "Title"`
- decision or lesson: `lliki decisions new --title "..."`, `lliki lessons new --title "..."`
- append: `lliki task append TASK-... --heading Result --file result.md`
- check: `lliki task verify run <id> --shared -- <command>` (the test command itself, no
  pipe, no `|| true`, no secrets); before repeating one, `lliki task verify status <id>`
  says if it still holds
- keep a failure you do not fix: `lliki capture -- <command>`; if real,
  `lliki issues new --title "..." --from-capture <n>`
- summarise: `lliki task summary <id>`
- complete: `lliki task complete <id> --no-json --not-verified "..."`; it writes the evidence, so
  do not write that by hand
- validate: `lliki status --strict --json`, refresh indexes with `lliki status --fix`

## Wiki Updates

The implementing agent owns the wiki updates its work causes. After meaningful
task events and at the end of each request, review whether the wiki needs an update; when
project truth did not change, do not edit the wiki merely to update a timestamp. Apply
focused changes only: the active task's concise result and validation summary, an accepted
decision only when a real decision was made, a confirmed reusable lesson, maintained
documentation only when durable truth changed, the tasks index when task metadata changed;
`lliki task complete` clears the scratchpad, and without the CLI reset it after completing.
Ingest, lint, promotion, provenance, staleness
and contradiction rules are in `wiki/wiki-rules.md`.

## Completion and Reporting

A task is complete when its acceptance criteria are met with traceable evidence,
applicable validation was performed or omissions are explicit, the diff is focused,
durable project knowledge is current, the task has a concise result and validation
summary, the tasks index is refreshed when needed, and the scratchpad is reset.

The final report names the changed files, validation performed, verified results, omitted
checks, remaining assumptions or risks, and follow-up work. Never claim a build, flash,
test, measurement, or target result that was not actually performed.
<!-- lliki:managed:end id=lliki-contract -->
