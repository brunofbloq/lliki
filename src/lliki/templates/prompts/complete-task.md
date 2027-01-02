---
id: complete-task
title: Complete task and synchronize durable context
expected_total_tokens: 1500-4000
---
Review the work completed for the current request and update the project wiki only where project knowledge changed.

1. Take over with one call: `lliki context --no-json`. Without the CLI, read
   `wiki/tasks/scratchpad.md` when it names active work; otherwise start from
   `wiki/wiki-index.md`.
2. Read the active task file and relevant evidence.
3. Keep acceptance criteria stable; do not check boxes off step by step.
4. Record only a concise final result and validation summary in the task.
5. Append a decision only if an architectural or engineering decision was accepted.
6. Append a lesson only for a confirmed, reusable finding.
7. Update maintained documentation only when durable project truth changed.
8. Refresh the tasks index with `lliki status --fix` when task metadata changed.
9. Complete the task with `lliki task complete <id> --no-json --not-verified "..."`; it
   clears `wiki/tasks/scratchpad.md` when it succeeds. Without the CLI, reset
   `wiki/tasks/scratchpad.md` to the inactive template after completing.
10. Do not copy scratchpad history or long evidence dumps into the completed task.
11. Do not rewrite unrelated files or create timestamp-only edits.
12. Preserve unresolved risks, assumptions, and untested conditions explicitly.
13. Use `lliki` internally for mechanical validation or index refresh when available.
14. Follow the `Finish a task` section of `wiki/wiki-rules.md`; the whole file is not needed.
