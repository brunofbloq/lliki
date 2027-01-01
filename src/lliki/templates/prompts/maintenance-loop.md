---
id: maintenance-loop
title: Run the LLIKI maintenance loop
expected_total_tokens: 800-2000
---
Edit ordinary wiki Markdown directly under repository rules; use the `lliki` CLI
for IDs, records, locks, indexes and validation.

Take over work with one call: `lliki context --no-json`; without the CLI, read
`wiki/tasks/scratchpad.md` when it names an active task, else `wiki/wiki-index.md`.

1. Create or start a task: `lliki task -n "Title" --json`, `lliki task start <id>`.
2. Export a task: `lliki context --task <id> --format json`.
3. Create a doc: `lliki doc -n "Title"`.
4. Record a decision or lesson: `lliki decisions new --title "..."`, `lliki lessons new --title "..."`.
5. Append a result: `lliki task append TASK-... --heading Result --file result.md`.
6. Record a check: `lliki task verify run <id> --shared -- <command>` (the test command
   itself, no pipe, no `|| true`, no secrets); before repeating one,
   `lliki task verify status <id>` says whether it still holds.
7. Keep a failure you do not fix: `lliki capture -- <command>`; if real,
   `lliki issues new --title "..." --from-capture <n>`.
8. Summarise for its reviewer: `lliki task summary <id>`.
9. Complete: `lliki task complete <id> --no-json --not-verified "..."`; it writes the evidence
   (commits, file hashes, checks), so do not write that by hand.
10. Validate: `lliki status --strict --json`, refreshing indexes with `lliki status --fix`.
11. Run non-interactively with `LLIKI_NO_INPUT=1` (or `--non-interactive`); `--json`
    output is compact.
