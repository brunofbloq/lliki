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
<!-- lliki:managed:end id=generic-agent-contract -->
