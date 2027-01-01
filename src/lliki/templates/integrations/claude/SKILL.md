---
name: lliki
description: Work with a repository that keeps its project knowledge in a lliki wiki (a wiki/ folder with wiki-index.md). Use when starting, resuming or finishing a task, when tests or checks were run and the result must be recorded, when a command fails and the problem stays open, when a decision, lesson or known issue should be written down, or when a colleague or another agent takes over the work.
license: MIT
compatibility: Needs the lliki command (Python 3.9 or newer) and Git.
---

<!-- lliki:managed:start id=claude-lliki-skill -->
# Lliki Workflow

The repository instruction file (`AGENTS.md`, `CLAUDE.md` or the one your tool
reads) is the contract; this skill shows the command for each step. Where they
differ, follow the instruction file.

- `lliki doc new "API"`, `lliki doc list`, `lliki doc show api`, `lliki explore show experiment` work by name. `lliki doc append <target> "text"` takes Markdown, `--stdin` or `--file PATH`, for a document, note, exploratory or task target.
- Search with `lliki search --scope docs TERM`; group searches work.
- `lliki status --fix` refreshes folder indexes before validation; plain `status` stays read-only.
- `lliki lessons sync` and `lliki task evidence refresh TASK-001` also work as `lliki learning sync` and `lliki task evidence capture TASK-001`.

## Before the first command

- `lliki version` fails: lliki is not installed. Ask before you install it (`pipx install lliki`); without it, edit the wiki files directly.
- `wiki/wiki-index.md` is missing: ask before `lliki init`.
- lliki does not know a command below: it is older. Leave the step out and tell the user that `pipx upgrade lliki` adds it.
- Set `LLIKI_NO_INPUT=1`, so no command waits for an answer. Add `--json` to parse a result.

## Start or resume

1. Take over with one call: `lliki context --no-json`. It shows the goal, open criteria, next action, blocker, commits, files, checks and the last failed command; continue from it and read the files it names.
2. Without the CLI: `wiki/tasks/scratchpad.md` (verify its commit), else `wiki/wiki-index.md` and named indexes. `lliki search "words"` finds a page.
3. New work: `lliki task -n "Title" --start`, then write its goal and acceptance criteria; known issue: `lliki task new --from-issue KI-003`. Other work: `lliki task standby <id>` the current task, then start the other.
4. Export one task: `lliki context --task <id> --format json`.

## While you work

- After each meaningful step overwrite `wiki/tasks/scratchpad.md` with the state, next action and what failed; commit half-finished work with a clear message. It is the only handover file.
- Record a check: `lliki task verify run <id> --shared -- <command>`. Give the test command itself, no pipe, no `|| true`, no secrets. Before repeating one, `lliki task verify status <id>`: valid means it can be skipped, not that anyone reviewed the work. Both use the scratchpad's task without `<id>`.
- `lliki` alone prints the active task, failed or outdated checks, and the next command.
- A command fails and you do not fix it: `lliki capture -- <command>` keeps the error; `lliki capture` lists what still fails. Real problem: `lliki issues new --title "..." --from-capture <n>`; fixed: `lliki issues resolve KI-003 --task <id>`.
- A real choice: `lliki decisions new --title "..."`. A confirmed finding: `lliki lessons new --title "..."`.
- Durable behavior changed: update the page in `wiki/docs/`, or `lliki doc -n "Title"`.

Tracked files are read by others. Never write a secret, a security hole or private output to the wiki, or a secret in a recorded command.

## Finish

Read the `Finish a task` section of `wiki/wiki-rules.md` (it can be read alone). Then:

1. Write a result: `lliki task append TASK-... --heading Result --file result.md`; update docs, `lliki status --fix`, commit.
2. `lliki task complete <id> --no-json --not-verified "what was not checked"` writes the evidence, so do not write that by hand. Read its notes, commit the record.
3. `lliki task verify status <id>` names a listed file that changed since; `lliki task summary <id>` prints the review summary.
4. `lliki status --strict --json`.

Never report a check that did not run. Work that stops before it is finished: `lliki task standby <id>` saves it, not a task that is done.
<!-- lliki:managed:end id=claude-lliki-skill -->
