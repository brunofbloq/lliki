---
id: "TASK-135"
type: task
title: "Measure what an agent needs to take over work"
status: active
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "1e886e1feb94"
---

# Goal

Measure, without running an agent, what it costs to continue work in a repository and which facts are missing, so that 1.5.0 can show its effect with numbers.

# Context

Version 1.5.0 makes a handover cheaper and more complete. Today `lliki context` prints only file routes, so the agent opens the scratchpad, the task and more files one by one. No benchmark in `tests/` measures this path: `bench_cli.py` times commands, and `bench_retrieval.py` scores search and export.

# Scope

- One script in `tests/` that builds fixed repositories: a normal handover; work stopped before the note was written; another worktree of the same clone; a clone on another machine; the review of a finished task.
- For each repository: the calls and bytes that today's agent instructions ask for, and the estimated tokens (characters / 4).
- For each repository, whether these facts are present: goal, open criteria, next action, blocker, commits, uncommitted files, failed checks, outdated checks, last failed command.
- The baseline, run on the 1.4.0 head `8c7993e`, in `wiki/docs/BENCHMARKS.md`.

Out of scope: runs with a real agent, and changes in `src/`.

# Acceptance Criteria

- Two runs on the same commit give the same result, byte for byte, apart from fields named as machine data.
- The report has one row per repository with calls, bytes, estimated tokens, and present or missing for each of the nine facts.
- The list of calls for each repository is data in the script, with the instruction text that asks for it, so it can be changed when the instructions change.
- The script can measure another commit of lliki, so [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] can repeat it.
- The output and the document say that tokens are an estimate and that no agent ran.
- A fact counts as present only when its fixed value is in the output. A test with a removed fact reports it as missing.
- The script writes only to a temporary folder and uses no Git configuration or home folder of the user.

# Validation

Run the script twice and compare. Run its tests on Python 3.14 and 3.9, and `lliki templates validate`.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `tests/`, `wiki/docs/BENCHMARKS.md`, `wiki/docs/development-workflow.md`, `CHANGELOG.md`

# Dependencies

- None. The other 1.5.0 tasks use its numbers.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python -m unittest tests.test_handover_benchmark`: passed, 10 tests at `1e886e1feb94` with uncommitted changes (2026-12-31)
- `python3.9 -m unittest tests.test_handover_benchmark`: passed, 10 tests at `1e886e1feb94` with uncommitted changes (2026-12-31)
- `python -m lliki templates validate`: passed at `1e886e1feb94` with uncommitted changes (2026-12-31)
<!-- lliki:managed:end id=task-checks -->
