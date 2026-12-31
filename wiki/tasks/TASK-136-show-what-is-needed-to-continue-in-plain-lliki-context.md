---
id: "TASK-136"
type: task
title: "Show what is needed to continue in plain lliki context"
status: planned
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
---

# Goal

Plain `lliki context` answers "what do I need to continue?" in one call.

# Context

- Today the text output lists file routes. In another worktree it says `mode: new-work`, although the task is active elsewhere in the clone.
- `lliki task resume ID --from-worktree PATH` takes a task over. `lifecycle.other_worktrees_active` already finds the worktrees.
- DEC-029 keeps the routing view "unchanged"; EXTENSIONS.md 6.2 says "byte-identical" for `context --json`. Text output is not part of the contract (EXTENSIONS.md 1.2).
- The view names `wiki/decisions.md`: 143 KB, about 36,000 tokens (characters / 4). `lliki decisions --brief` is 8.0 KB, about 2,000. One entry is about 430 at the median and 1,100 at most.
- The next action is private local text. The maintainer decided that this view shows it, marked as private. The exports keep their rules.

# Scope

- Text view: goal, open criteria, next action (marked private), blocker, commits and uncommitted changes since the last checkpoint, check results, decision titles with status, and one command for more. Until [[tasks/TASK-137-derive-the-state-of-a-task-from-git-since-its-last]] defines the checkpoint, use the saved start commit and say so.
- Task active in another worktree: name the task and the take-over command.
- Decisions: name the command, not the file. Give the estimated tokens of each file the view suggests.
- JSON: every current key keeps its value; new keys only. Contract version 1.2 and a new decision that replaces this part of DEC-029. The decision also says whether JSON holds the next action.

# Acceptance Criteria

- For the normal handover of [[tasks/TASK-135-measure-what-an-agent-needs-to-take-over-work]] the view is under 1,000 estimated tokens and holds all listed facts.
- By the measurement of P0, a normal take-over needs at most 3 reads and stays under 8,000 estimated tokens in total.
- When text is cut, a line says what was cut and which command shows it. Failed and outdated checks and the blocker are never cut without such a line.
- Without a task, Git, wiki or commits, the output is not empty, says what is missing and exits 0.
- A test compares all 1.4.0 keys of `context --json` and their values with the new output.
- `context --task` and `--format` give the same bytes as before. A private task is not named by title or path.

# Validation

`tests/test_wp07_contract.py`, `tests/test_wp05_context.py`, new tests, and the script of P0 before and after.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/core/context.py`, `src/lliki/core/takeover.py`, `src/lliki/cli.py`, `src/lliki/__init__.py`, `tests/`, `EXTENSIONS.md`, `wiki/docs/`, `CHANGELOG.md`

# Dependencies

- [[tasks/TASK-135-measure-what-an-agent-needs-to-take-over-work]] gives the baseline and measures the result.
- [[tasks/TASK-143-refuse-files-that-are-not-regular-instead-of-waiting-for]] gives the safe way to read the scratchpad and the task.
