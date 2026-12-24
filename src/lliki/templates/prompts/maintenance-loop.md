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
6. Complete the task: `lliki task complete --json`.
7. Validate: `lliki doctor --strict --json`, `lliki index --check --json`.
8. Run non-interactively with `LLIKI_NO_INPUT=1` (or `--non-interactive`); `--json`
   output is compact.
