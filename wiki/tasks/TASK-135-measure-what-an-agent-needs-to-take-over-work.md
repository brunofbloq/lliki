---
id: "TASK-135"
type: task
title: "Measure what an agent needs to take over work"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "1e886e1feb94"
completed: "2026-12-31"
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

Run 2026-12-31 (Linux, Python 3.14.10 and 3.9.25, Git 2.56.1):

- `tests/bench_handover.py` ran twice on the same commit: the report and JSON were identical.
- `tests.test_handover_benchmark` passed on Python 3.14 and 3.9 (10 tests each); recorded checks 1 and 2.
- `lliki templates validate` passed; recorded check 3.
- The full suite split by module (73 modules, at most four at a time) passed on Python 3.14.
- `lliki check --strict` in a clean clone of the final commit passed (exit 0).
- Not run: Windows, macOS and hosted CI.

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

## Result

Added tests/bench_handover.py and tests/test_handover_benchmark.py. The script builds five fixed repositories (normal handover, stopped before the note, another linked worktree of the clone, a clone on another machine, review of a finished task) and runs the calls that today's CLAUDE.md asks for in each, with the instruction sentence recorded for every call. Baseline on the 1.4.0 head 8c7993e: 6 to 9 calls, 8,321 to 8,891 bytes, 2,080.2 to 2,222.8 estimated tokens (characters / 4); no agent ran. Normal handover: 7 calls, 8,394 bytes, 2,098.5 tokens, all nine facts except the last failed command. The linked worktree misses next action, blocker and uncommitted files; the clone also misses failed and outdated checks. --ref extracts another commit with git archive and measures it. Machine data (base path, dates, durations) is normalized and named in machine_data; two runs produce the same report and JSON. Documented in wiki/docs/BENCHMARKS.md and wiki/docs/development-workflow.md, with a CHANGELOG.md entry.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `1e886e1feb94` to `b9b71880e8b8`
- Files changed: 5, fingerprint `a83b90eecd09`
  - `CHANGELOG.md` @ `bca66b57adb9`
  - `tests/bench_handover.py` @ `4a7562e8aa9e`
  - `tests/test_handover_benchmark.py` @ `6e52b44bc48f`
  - `wiki/docs/BENCHMARKS.md` @ `e9523ae3072e`
  - `wiki/docs/development-workflow.md` @ `7155d4025685`
- Checks: 3 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI
<!-- lliki:managed:end id=task-completion -->
