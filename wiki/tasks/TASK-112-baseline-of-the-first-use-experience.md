---
id: "TASK-112"
type: task
title: "Baseline of the first-use experience"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "c9f7f4c89024"
completed: "2026-12-31"
---

# Goal

Find the actual onboarding blockers and record measurements and supported behavior before any 1.4.0 change.

# Context

Baseline is `c9f7f4c` compared with public 1.3.0 installed from PyPI. This is card L01 of the 1.4.0 work; the fixes (L02) and the help changes (L05) follow in their own tasks.

# Scope

Task evidence, known issues and the generated tasks index. No change to source, tests, README or maintained documentation.

# Acceptance Criteria

- Commit, release and CI status are pinned with evidence.
- A baseline matrix that can be repeated: exact commands and exit codes on both versions.
- Every mismatch found between the documentation and the behavior is listed.
- At most four ranked onboarding blockers with steps to reproduce.
- Byte counts of plain `lliki` and `lliki --help`, and `tests/bench_cli.py` with at least 15 repeats.

# Implementation

No product change. Public 1.3.0 was installed from PyPI into a new virtual environment and compared with the source of `c9f7f4c`. Every command ran on both, in throwaway folders with their own home and temporary directory, with standard input closed. The setup wizard ran on a pseudo-terminal. Linux, Python 3.14.10 (test suite also on 3.9), 2026-12-31.

# Result

## Pinned state

| Item | Observed |
| --- | --- |
| Commit | `c9f7f4c`, clean, `v1.3.0-14-gc9f7f4c` (14 commits after the tag) |
| Version | `lliki 1.3.0` for both; the version text cannot tell the checkout from the release |
| PyPI | 1.3.0 is the latest version, uploaded 2026-12-28, not yanked. `uv pip install` from PyPI took 0.6 s |
| GitHub release | v1.3.0, marked latest |
| CI on `c9f7f4c` | run 52875856843: success, 6 of 6 jobs (Ubuntu 3.9, 3.11, 3.13; Windows 3.9, 3.13; Intel macOS 3.13) |
| CI on `03c0b75` | run 52872159537: failure, only `test_masking_a_long_line_stays_fast` on Intel macOS (8.1 s against a limit of 5 s); replaced in `d9280fd` |
| GitHub issue 4 | already closed on 2026-12-31; no open issues |

## Baseline matrix

The exit code is the same on 1.3.0 and `c9f7f4c` in every row. "Differs" names a change in output.

| Step | Exit | Observed |
| --- | --- | --- |
| `lliki init --dry-run` | 0 | writes no file |
| `lliki init`, folder name with a space and an accent | 0 | works; a second `init` and `update` change nothing |
| Wizard: default, then `n` at the summary | 1 | "Cancelled; nothing was changed.", no files |
| Wizard: Ctrl-C | 130 | no files |
| Wizard: Enter, Enter | 0 | 15 files |
| Wizard: custom, Claude Code, then `n` | 1 | summary lists `CLAUDE.md` and the skill; no files |
| `init --yes` where `CLAUDE.md`, `AGENTS.md`, `README.md` and `.gitignore` exist | 0 | existing text kept; `CLAUDE.md` and `README.md` untouched |
| `init --agent claude`, `gemini`, `codex`, `claude,gemini`, `none` | 0 | `AGENTS.md` always; `CLAUDE.md` and `GEMINI.md` when chosen; no skill (KI-003) |
| `init --agent bogus` | 2 | lists the valid names |
| `lliki check` after a new setup | 0 | 3 `needs-context` warnings |
| `lliki check --strict` after a new setup | 2 | same 3 warnings, until the project pages are filled in |
| `task -n "Implement API"`, `task start TASK-001` | 0 | created, then active |
| `context --task TASK-001` | 0 | about 716 estimated tokens, 677 on 1.3.0 (longer agent text); most of it is `AGENTS.md` |
| `context` with no, then with an active task | 0 | `mode: new-work`, then `mode: resume` with the task path; also from a subdirectory |
| `task show TASK-001` | 0 | status, file and allowed commands |
| No wiki: `search`, `context`, `task list`, `task counter` | 0 | Differs: `c9f7f4c` warns, 1.3.0 looks like an empty wiki |
| No wiki: `context --task TASK-001` | 2 | Differs: `c9f7f4c` names the missing wiki |
| No wiki: `notes`, `decisions`, `issues list`, `check`, `doctor` | 2 | clear error |
| No wiki: plain `lliki` | 0 | same overview as with a wiki; no hint that there is none |

Checks on `c9f7f4c`: 1185 tests pass on Python 3.14 and on 3.9 (2 skipped on each), run as one process per test module; the total equals the discovery count. compileall and `templates validate` pass. `check --strict` exits 0 in a clean clone and 2 in a worktree with a `.claude/` folder (KI-002).

## L02 candidates

| No. | Candidate | 1.3.0 | `c9f7f4c` |
| --- | --- | --- | --- |
| 1 | A missing wiki looks like an empty one | confirmed | fixed by TASK-111 |
| 2 | Next action missing from the task context | confirmed | confirmed |
| 3 | A renamed file disappears silently | confirmed | confirmed |
| 4 | Completing fails before the first commit | confirmed | confirmed |
| 5 | Square brackets break the tasks index | confirmed | confirmed |

No finding should replace one of candidates 2 to 5.

## Ranked blockers

Setup for each: an empty folder, `git init`, `lliki init --yes`.

1. **Completing a task fails before the first commit (candidate 4).** The agent instructions recommend this exact command.
   - `lliki task -n "Implement API"`; `lliki task start TASK-001`; `lliki task complete TASK-001 --not-verified "Windows"`
   - Exit 2: `the completion evidence was not changed: use lliki task evidence capture TASK-001 for a completed task, inside a Git repository`. The task stays active. Outside Git and with `--json`: the same.
   - Without `--not-verified`: exit 0. After the first commit: exit 0. Source: the `elif` after `completion.head(root) is not None` in `src/lliki/core/lifecycle.py`.
2. **The next action cannot be reached in Markdown (candidate 2).** Handover is the main promise of the tool.
   - Start a task, write a line under `## Next Action` in `wiki/tasks/scratchpad.md`, then search for it in the output.
   - Present only in `context --task TASK-001 --format json --include-private`. Absent, with exit 0 and no notice, from `context --task` in Markdown, in Markdown with `--include-private`, in JSON without it, and from `context`, `task show` and plain `lliki`.
3. **Square brackets in a title leave the task out of the index (candidate 5).**
   - `lliki task -n "Use [x] in title"`; `lliki check`
   - `WIKI003-orphan-document`, so `check --strict` exits 2 also when the project pages are filled in. The hint says to run `lliki index tasks`, which exits 0 with `unchanged` and does not help.
   - Any title with a `]` before its end fails (`a[0] bug`, `close] only`, `[x] starts`). `Fix [ALPHA`, `ends [x]` and `x ]] y` pass. Only tasks are affected: the docs and exploratory indexes replace brackets with spaces, which the fix can reuse.
4. **A renamed file drops out of the context (candidate 3).**
   - A task with the Markdown link `[a](../../a.py)`, commit, `git mv a.py b.py`, then `lliki context --task TASK-001 --format json`.
   - Exit 0 with `references.files`, `omitted` and `warnings` all empty; before the rename the file is listed. A renamed `wiki/docs/` page linked the same way is dropped too. `lliki check` does not report the Markdown link; it does report a broken `[[link]]`.
   - A name in backticks is never listed, before or after the rename.

## Documentation and behavior that do not match

| Where | Says | Observed |
| --- | --- | --- |
| README, Get started | `lliki context --task TASK-001` | right only for the first task of a repository; in one with a task already, it exports that other task with exit 0. The command that creates the task prints the real ID |
| README, whole file | "The agent resumes from the scratchpad" | `task start` is never mentioned. Without it the scratchpad stays empty, `context` says `new-work`, and `task complete` is refused with exit 1 |
| README tip | "v1.0.0 is the first stable release" | the current release is 1.3.0; nothing after 1.0.0 is named |
| README comment | TODO: record the demo | there is no recording in `assets/`. `assets/demo.tape` also leaves out `task start` |
| README, Commands at a glance | list of commands | `check`, `issues`, `capture` and `learning` are missing |
| README and INTEGRATIONS.md | Claude Code gets `CLAUDE.md` and the skill | not with `--agent claude` (KI-003) |
| COMMANDS.md, command tables | "Every `lliki` command" | `issues` has no row, and the `tasks` row leaves out `verify` and `summary`; later sections describe them |
| Setup and strict check | agents are told to run `doctor --strict` | exits 2 on a new setup until the three project pages are filled in |

Known and left for the README work: none of these stops a user, so they are not ranked above.

## Baseline for the help changes

Standard output in bytes, not on a terminal:

| Command | 1.3.0 | `c9f7f4c` |
| --- | --- | --- |
| `lliki` | 1807 | 1807 |
| `lliki --help` | 1626 (24 commands) | 1707 (25 commands) |

`lliki --help --all` prints the same text as `lliki --help` today, with exit 0.

`python3 tests/bench_cli.py --repeat 15`, run with nothing else from this task running:

| Command | Median ms | Min ms | Bytes |
| --- | --- | --- | --- |
| `tasks list --brief` | 125.5 | 117.7 | 239 |
| `tasks list --json` | 122.8 | 119.9 | 776 |
| `context --task TASK-001 --format json` | 132.4 | 126.7 | 4173 |
| `doctor --json` | 147.6 | 142.8 | 807 |
| `index --check --json` | 137.6 | 122.2 | 306 |
| `search budget --json` | 126.5 | 122.1 | 2861 |
| `learning sync --json` | 135.4 | 121.6 | 147 |
| `version` | 131.2 | 119.6 | 12 |
| `--help` | 116.6 | 114.1 | 1707 |

A paired run against `v1.3.0` (15 repeats) gave the same output for all but `--help`. The medians moved by -20 to +26 ms without a pattern, so it shows no speed difference either way.

# Validation

- The matrix, candidates and wizard cases ran on both versions; see above.
- Not run: Windows, macOS and hosted CI for this branch, `pipx` (not installed here; `uv` was used), and recording the demo.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_onboarding_examples.py`: passed, 11 tests at `c9f7f4c89024` (2026-12-31)
- `python3 -m lliki templates validate`: passed at `c9f7f4c89024` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `c9f7f4c89024` to `426a15652c4c`
- Files changed: 0
- Checks: 2 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI for this branch: nothing is pushed. pipx install: pipx is not available here, uv was used.
<!-- lliki:managed:end id=task-completion -->
