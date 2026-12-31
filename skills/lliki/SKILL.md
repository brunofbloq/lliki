---
name: lliki
description: Work with a repository that keeps its project knowledge in a lliki wiki (a wiki/ folder with wiki-index.md). Use when starting, resuming or finishing a task, when tests or checks were run and the result must be recorded, when a command fails and the problem stays open, when a decision, lesson or known issue should be written down, or when a colleague or another agent takes over the work.
license: MIT
compatibility: Needs the lliki command (Python 3.9 or newer) and Git.
---

<!-- lliki:managed:start id=claude-lliki-skill -->
# Lliki Workflow

The repository's own instruction file (`AGENTS.md`, `CLAUDE.md` or the one your tool
reads) is the contract; this skill shows which command does each step. Where they
differ, follow the instruction file.

- Use `lliki doc new "API"`, `lliki doc list`, `lliki doc show api` and `lliki explore show experiment`.
- `task append` takes a task ID or full file name. Like `explore append` and `doc append`,
  it accepts Markdown as text, `--stdin` or `--file PATH` using the general `append` rules.
- Search with `lliki search --scope docs TERM`. Group searches still work.
- `lliki check --fix` refreshes folder indexes before validation. Plain `check` stays read-only.
- `lliki lessons sync` and `lliki task evidence refresh TASK-001` also work as
  `lliki learning sync` and `lliki task evidence capture TASK-001`.

## Before the first command

- `lliki version` fails: lliki is not installed. Ask the user before you install it
  (`pipx install lliki`). Without it, edit the wiki files directly.
- `wiki/wiki-index.md` is missing: ask the user before you run `lliki init`.
- lliki does not know a command below: the installed version is older. Leave that step
  out and tell the user that `pipx upgrade lliki` adds it.
- Set `LLIKI_NO_INPUT=1`, so that no command waits for an answer. Add `--json` to parse a result.

## Start or resume

1. Read `wiki/tasks/scratchpad.md`. If it names an active task, read that task, check
   that the recorded branch and commit still match, and continue from its next action.
2. Otherwise start from `wiki/wiki-index.md` and open only the pages the work needs.
   `lliki search "words"` finds a page.
3. New work: `lliki task -n "Title" --start`, then write its goal and acceptance criteria.
   To fix a known issue: `lliki task new --from-issue KI-003`.
4. `lliki context --task <id> --format json` exports the task with the decisions,
   lessons and known issues it needs.

## While you work

- After each meaningful step, overwrite `wiki/tasks/scratchpad.md` with the current state
  and the next action. It is the only handover file; do not keep a log in it.
- Record a check: `lliki task verify run <id> --shared -- <command>`. Give it the
  test command itself, no pipe and no `|| true`. Before you repeat one,
  `lliki task verify status <id>`: a `valid` result does not need another run.
  These two and `lliki task summary` use the scratchpad's task when you leave `<id>` out.
- `lliki` alone prints the active task, checks that failed or are outdated, and the next command.
- A command fails and you do not fix it at once: `lliki capture -- <command>` keeps the
  error on this machine. `lliki capture` shows what still fails and what passed later.
- A failure is a real problem that stays open:
  `lliki issues new --title "..." --from-capture <n>`. When it is fixed:
  `lliki issues resolve KI-003 --task <id>`.
- A real choice between options was made: `lliki decisions new --title "..."`.
- A confirmed finding will help again: `lliki lessons new --title "..."`.
- Durable behavior changed: update the page in `wiki/docs/`, or `lliki doc -n "Title"`.

Tracked files are read by others. Never write a secret, a security hole or private
output to the wiki, or put a secret in a recorded command.

## Finish

1. Write a short result: `lliki append <id> --heading Result --file result.md`.
2. `lliki task complete <id> --json --not-verified "what was not checked"`. It writes the
   evidence (commits, file hashes, checks), so do not write that by hand. Read its notes.
3. `lliki task summary <id>` prints a summary for the reviewer.
4. `lliki check --strict --json`.

Never report a check that did not run. Work that stops before it is finished:
`lliki task standby <id>` saves the handover.
<!-- lliki:managed:end id=claude-lliki-skill -->
