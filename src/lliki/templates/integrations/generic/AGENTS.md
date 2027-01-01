<!-- lliki:managed:start id=generic-agent-contract -->
# Repository Agent Instructions

This section is the stable repository-wide contract for coding agents.

Take over work with one call: `lliki context --no-json` (the text view; `LLIKI_AGENT=1`
makes plain `lliki context` print larger JSON). It names the goal, open criteria, next
action, blocker (private local notes), commits and files, uncommitted files, failed
and outdated checks, last failed command, named decisions and the files to read with
their size.

Continue from its next action; read the files it names. Without the CLI, read
`wiki/tasks/scratchpad.md` if it names an active task (verify its commit), else
`wiki/wiki-index.md` and named folder indexes. `wiki/wiki-rules.md` (14 KB): read only
its `Finish a task` section when finishing, or the section for your wiki work.

Use `wiki/tasks/scratchpad.md` as the only local handover file; keep it bounded, replace
obsolete content, never store transcripts or copied task specs. At each milestone update
the next action and what failed, and commit half-finished work with a clear message.

Use the `lliki` CLI internally for mechanical inspection, validation, context routing,
template sync or index refresh; the user need not run it during normal
development. From a script or non-interactive agent set `LLIKI_NO_INPUT=1` (or
`--non-interactive`) so a prompt fails fast; supply text inline, with `--file` or
`--stdin`. `--json` output is compact.

## LLIKI Maintenance Loop

Edit ordinary wiki Markdown directly under repository rules; use the `lliki` CLI for IDs, records, locks, indexes and validation:

- create/start: `lliki task -n "Title" --json`, `lliki task start <id>`
- export: `lliki context --task <id> --format json`
- create a doc: `lliki doc -n "Title"`
- decision or lesson: `lliki decisions new`, `lliki lessons new`
- append: `lliki doc append TASK-... --heading Result --file result.md`
- check: `lliki task verify run <id> --shared -- <command>` (the test command itself, no
  pipe, no `|| true`, no secrets); before repeating one, `lliki task verify status <id>`
  says whether it still holds
- keep a failure you do not fix: `lliki capture -- <command>`; if real,
  `lliki issues new --title "..." --from-capture <n>`
- summarise for its reviewer: `lliki task summary <id>`
- complete: `lliki task complete --json --not-verified "..."`; it writes the evidence
  (commits, file hashes, checks), so do not write that by hand
- validate: `lliki status --strict --json`, refreshing indexes with `lliki status --fix`
<!-- lliki:managed:end id=generic-agent-contract -->
