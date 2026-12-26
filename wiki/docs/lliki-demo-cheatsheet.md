# lliki Demo Cheat Sheet

A compact, presenter-ready command sheet for demonstrating lliki's continuity, focused-context, and durable-knowledge workflows.

## Quick start for demo presenters

1. Run from an initialized repository root, or add `--root PATH` to project commands.
2. Replace `TASK-042` with a real task ID; create one with `lliki task -n "Demo: retry login"`.
3. Write handover exports to a non-tracked local path and check the exit status before using them.
4. For scripted or agent demos, set `LLIKI_AGENT=1` (non-interactive defaults plus compact JSON) or `LLIKI_NO_INPUT=1`.
5. Keep raw sessions and private wiki content out of tracked files and shared output.

Suggested demo order: 2 → 3 → 4 → 5 → 6 → 1 → 7.

```bash
lliki check --strict
lliki tasks list --brief
lliki task -n "Demo: retry login"
```

## 1. Recover after compaction, reset, or agent switch

```bash
lliki tasks resume TASK-042 && \
lliki context --task TASK-042 --max-tokens 4000 --format markdown
```

- `resume` restores the saved handover and reactivates a `standby`/`blocked` task; if the task is already active, it is an idempotent no-op.
- `context` reloads the focused task context for the new agent or session.
- If the task is already active, only the `context` line is needed.

## 2. Keep work atomic: one task, one handover, one focused context

```bash
lliki tasks list --brief
lliki task -n "Demo: retry login"
```

- `tasks list --brief` shows the current task state and identifies the active task.
- `task -n` creates one new task document and refreshes the task index.
- To claim the new task, run `lliki task start <new-id>`; add `--standby-current` if another task is already active.

## 3. Minimize whole-repo and whole-wiki loading

```bash
lliki context --task TASK-042 --max-tokens 2500 --format markdown
```

- Exports a deterministic, token-budgeted bundle containing the task, linked documents, ranked decisions/lessons/docs, and references.
- Avoids loading the entire repository or wiki; lower `--max-tokens` to tighten the budget.

## 4. Stop repeated debugging and rediscovery

```bash
lliki search "login timeout" --limit 5
```

- Runs deterministic lexical search across docs, notes, tasks, decisions, lessons, and exploratory documents.
- Run before investigating; capture new findings with `lliki note -n "Debug: ..." --tag debug --index`.

## 5. Keep durable decisions and lessons

```bash
lliki decisions new --title "Retry login once" \
  --decision "Retry once" --task TASK-042

lliki lessons new --title "Login timeout needs retry" \
  --resolution "Retry once" --task TASK-042
```

- Appends durable entries with the next `DEC-nnn` / `LL-nnn` ID under a file lock.
- Existing entries are never rewritten; omitted fields are recorded as `TBD`.
- Add `--dry-run` to preview or `--json` for scripted output.

## 6. Consistent agent behavior as code evolves

```bash
lliki update
lliki index
lliki doctor --strict --json
lliki integration status
```

- `update` brings managed wiki content, templates, and agent contracts forward.
- `index` refreshes generated folder indexes.
- `doctor --strict --json` validates structural health and reports actionable fixes.
- `integration status` shows repository-local agent contract/integration state.
- For one combined CI check, use `lliki check --strict --json`.

## 7. Raw session handover

```bash
lliki sessions import --agent claude --last
lliki context --task TASK-042 \
  --session wiki/raw/sessions/claude/<session-file>.jsonl \
  -b <prompt-id-or-line> \
  --max-tokens 8000 --format markdown \
  > /tmp/TASK-042-handover.md
```

- `sessions import` copies the session privately into `wiki/raw/sessions/`; use `--source FILE` for other agents or explicit files.
- `context --session` includes the selected raw session verbatim in the handover export.
- `-b` starts at a prompt ID, UUID, distinctive text, or 1-based line number; omit it to include the whole file.
- Write the export to a local non-tracked path and check the exit status. Raw sessions may contain secrets; never share them.
