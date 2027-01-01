---
name: lliki
description: Work with a repository that keeps its project knowledge in a lliki wiki (a wiki/ folder with wiki-index.md). Use when starting, resuming or finishing a task, when tests or checks were run and the result must be recorded, when a command fails and the problem stays open, when a decision, lesson or known issue should be written down, or when a colleague or another agent takes over the work.
license: MIT
compatibility: Needs the lliki command (Python 3.9 or newer) and Git.
---

<!-- lliki:managed:start id=claude-lliki-skill -->
# Lliki Workflow

The repository instruction file (`AGENTS.md`, `CLAUDE.md` or the one your tool
reads) is the contract; this skill shows each command. Where they differ, the
instruction file wins.

- `lliki doc new "API"`, `lliki doc list`, `lliki doc show api`, `lliki explore show experiment` work by name. `lliki doc append <target> "text"` takes Markdown, `--stdin` or `--file PATH`, for any target.
- Search with `lliki search --scope docs TERM`; group searches work.
- `lliki status --fix` refreshes folder indexes before validation; plain `status` stays read-only.
- `lliki lessons sync` and `lliki task evidence refresh TASK-001` also work as `lliki learning sync` and `lliki task evidence capture TASK-001`.

## Before the first command

- `lliki version` fails: lliki is not installed. Ask before installing it (`pipx install lliki`); without it, edit wiki files directly.
- No `wiki/` folder: ask before `lliki init`. Without `wiki/wiki-index.md` in an existing lliki wiki: `lliki update`.
- lliki does not know a command below: it is older; leave it out and say that `pipx upgrade lliki` adds it.
- Set `LLIKI_NO_INPUT=1` so no command waits for an answer; add `--json` to parse a result.

## Start or resume

1. Take over with one call: `lliki context --no-json`. It shows the goal, open criteria, next action, blocker, commits, files, checks and last failed command; continue from it and read the files it names.
2. Without the CLI: `wiki/tasks/scratchpad.md` (verify its commit), else `wiki/wiki-index.md` and indexes. `lliki search "words"` finds a page.
3. New work: `lliki task -n "Title" --start`, then write its goal and acceptance criteria; known issue: `lliki task new --from-issue KI-003`. Other work: `lliki task standby <id>` the current task, then the other.
4. Export one task: `lliki context --task <id> --format json`.

## While you work

- After each meaningful step overwrite `wiki/tasks/scratchpad.md` with state, next action and what failed; commit half-finished work with a clear message. It is the only handover file.
- Record a check: `lliki task verify run <id> --shared -- <command>`. Give the test command itself, no pipe, no `|| true`, no secrets. Before repeating one, `lliki task verify status <id>`: valid means it can be skipped, not that anyone reviewed the work. Both use the scratchpad's task without `<id>`.
- `lliki` alone prints the short status: failed or outdated checks, and the next command. The active task comes from `lliki context --no-json`.
- A failure you leave: `lliki capture -- <command>` keeps the error; `lliki capture` shows what still fails and what passed later. Real problem: `lliki issues new --title "..." --from-capture <n>`; fixed: `lliki issues resolve KI-003 --task <id>`.
- A real choice: `lliki decisions new --title "..."`. A confirmed finding: `lliki lessons new --title "..."`.
- Durable change: update `wiki/docs/`, or `lliki doc -n "Title"`.

Tracked files are read by others. Never write a secret, a security hole or private output to the wiki, or a secret in a recorded command.

## Finish

Read the `Finish a task` section of `wiki/wiki-rules.md` (it can be read alone). Then:

1. Write a result: `lliki task append TASK-... --heading Result --file result.md`; update docs, `lliki status --fix`, commit.
2. `lliki task complete <id> --no-json --not-verified "what was not checked"` writes the evidence, so do not write that by hand. Read its notes, commit the record.
3. `lliki task verify status <id>` names a listed file that changed since; `lliki task summary <id>` prints the review summary.
4. `lliki status --strict --json`.

Never report a check that did not run. Work that stops before the end: `lliki task standby <id>` saves it, not a task that is done.
<!-- lliki:managed:end id=claude-lliki-skill -->
