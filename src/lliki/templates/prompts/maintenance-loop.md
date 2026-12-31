---
id: maintenance-loop
title: Run the LLIKI maintenance loop
expected_total_tokens: 800-2000
---
Edit ordinary wiki Markdown directly under repository rules; use the `lliki` CLI
for IDs, records, locks, indexes and validation.

1. Create or start a task: `lliki task -n "Title" --json`, `lliki task start <id>`.
2. Export context: `lliki context --task <id> --format json`.
3. Create a maintained doc: `lliki doc -n "Title"`.
4. Record a decision or lesson: `lliki decisions new --title "..."`,
   `lliki lessons new --title "..."`.
5. Append a concise task result:
   `lliki append TASK-... --heading Result --file result.md`.
6. Record a check: `lliki task verify run <id> --shared -- <command>` (no secrets in
   it): the test command itself, no pipe and no `|| true`; before repeating one,
   `lliki task verify status <id>` shows whether it still holds.
7. Keep a failure that you do not fix at once: `lliki capture -- <command>`; if it is a
   real problem, `lliki issues new --title "..." --from-capture <n>`.
8. Summarise a change for its reviewer: `lliki task summary <id>`.
9. Complete the task: `lliki task complete --json --not-verified "..."`; it writes the
   evidence (commits, file hashes, checks), so do not write that by hand.
10. Validate: `lliki check --strict --json`.
11. Run non-interactively with `LLIKI_NO_INPUT=1` (or `--non-interactive`); `--json`
    output is compact.
