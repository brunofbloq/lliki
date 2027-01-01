<!-- lliki:managed:start id=generic-agent-contract -->
# Repository Agent Instructions

This section is the stable repository-wide contract for coding agents.

Take over work with one call: `lliki context --no-json` (text view; `LLIKI_AGENT=1` makes
it JSON). It names the goal, open criteria, next action, blocker (private notes),
commits, files, uncommitted files, failed and outdated checks, last failed command,
named decisions, files to read with size.

Continue from its next action; read the files it names. For other work,
`lliki task standby <id>` the current task, then start the other. Without the
CLI, read `wiki/tasks/scratchpad.md` if it names an active task (verify its commit),
else `wiki/wiki-index.md` and named folder indexes. If lliki lacks a command it is older: skip it and tell the user. `wiki/wiki-rules.md` (about 14 KB): read only
its `Finish a task` section when finishing, or the section for your wiki work.

Use `wiki/tasks/scratchpad.md` as the only local handover file; keep it bounded, replace
obsolete content, no transcripts or copied specs. Update the next action and what
failed after each step, and commit half-finished work with a clear message.

Use the `lliki` CLI internally for inspection, validation, routing, template sync or
index refresh; the user need not run it. From a script or non-interactive agent set
`LLIKI_NO_INPUT=1` (or `--non-interactive`) so a prompt fails fast; supply text inline,
with `--file` or `--stdin`. `--json` output is compact.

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
- complete: `lliki task complete --json --not-verified "..."`; it writes the evidence, so
  do not write that by hand
- validate: `lliki status --strict --json`, refresh indexes with `lliki status --fix`
<!-- lliki:managed:end id=generic-agent-contract -->
