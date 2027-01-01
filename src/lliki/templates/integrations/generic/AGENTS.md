<!-- lliki:managed:start id=generic-agent-contract -->
# Repository Agent Instructions

This section is the stable repository-wide contract for coding agents.

When resuming active local work, read `wiki/tasks/scratchpad.md` first. If it names
an active task, read that task, verify the snapshot, load only relevant focus
files, and continue from the next action.

For new work, missing scratchpad, inactive scratchpad, or workstream switches,
start from `wiki/wiki-index.md` and follow only relevant links. Follow named
folder indexes before scanning folders. Follow
`wiki/wiki-rules.md` when maintaining project knowledge.

Use `wiki/tasks/scratchpad.md` as the only local handover file. Keep it bounded,
overwrite obsolete information, and never store terminal transcripts or copied
task specifications there.

Use the `lliki` CLI internally for mechanical inspection, validation, context
routing, template synchronization, or index refresh when
it is
available. The user should not need to invoke it during normal development.

When running `lliki` from a script or non-interactive agent, set
`LLIKI_NO_INPUT=1` (or pass `--non-interactive`) so a prompt fails fast
instead of waiting for terminal input. Supply content explicitly with inline
text, `--file` or `--stdin`.

## LLIKI Maintenance Loop

Edit ordinary wiki Markdown directly under repository rules; use the `lliki` CLI
for IDs, records, locks, indexes and validation:

- create/start a task: `lliki task -n "Title" --json`, `lliki task start <id>`
- export task context: `lliki context --task <id> --format json`
- create a maintained doc: `lliki doc -n "Title"`
- record a decision or lesson: `lliki decisions new --title "..."`,
  `lliki lessons new --title "..."`
- append a task result: `lliki append TASK-... --heading Result --file result.md`
- record a check: `lliki task verify run <id> --shared -- <command>` (no secrets in
  it): the test command itself, no pipe and no `|| true`; before repeating one,
  `lliki task verify status <id>` shows whether it still holds
- keep a failure that you do not fix at once: `lliki capture -- <command>`; if it is a
  real problem, `lliki issues new --title "..." --from-capture <n>`
- summarise a change for its reviewer: `lliki task summary <id>`
- complete a task: `lliki task complete --json --not-verified "..."`; it writes the
  evidence (commits, file hashes, checks), so do not write that by hand
- validate: `lliki check --strict --json`

Run non-interactively with `LLIKI_NO_INPUT=1` (or `--non-interactive`); `--json`
output is compact.
<!-- lliki:managed:end id=generic-agent-contract -->
