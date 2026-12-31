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

- One script in `tests/` that builds fixed repositories: a normal handover; the same at the sizes of a real project (`large-handover`); work stopped before the note was written; another worktree of the same clone; a clone on another machine; the review of finished work.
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
- A fact counts as present only when its fixed value is in the output. Each fact text comes from one source, and a test that removes that source reports that fact as missing while the others stay present.
- Each call records the characters it gives, so a later comparison shows where a difference comes from.
- The script writes only to a temporary folder and uses no Git configuration or home folder of the user.

# Validation

Run the script twice and compare. Run its tests on Python 3.14 and 3.9, and `lliki templates validate`.

Run 2026-12-31 (Linux, Python 3.14.10 and 3.9.25, Git 2.56.1):

- `tests/bench_handover.py` ran twice on the same commit: the report and JSON were identical.
- `tests.test_handover_benchmark` passed on Python 3.14 and 3.9 (12 tests each); recorded checks 1 and 2, including the source-removal check for every fact and the large-handover size assertions.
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

- `python -m unittest tests.test_handover_benchmark`: passed, 12 tests at `44c2c38c570e` (2026-12-31)
- `python3.9 -m unittest tests.test_handover_benchmark`: passed, 12 tests at `44c2c38c570e` (2026-12-31)
- `python -m lliki templates validate`: passed at `44c2c38c570e` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

Added tests/bench_handover.py and tests/test_handover_benchmark.py. The script builds six fixed repositories: normal handover; large-handover at sizes read once from this repository at 8c7993e (task file at the 75th percentile, 5353 bytes; decisions.md with 75 entries and 143062 bytes, three named by the task; 20 other tasks; 23 docs totalling 197648 bytes); stopped before the note; another linked worktree of the clone; a clone on another machine; and the review of a finished task. The calls stay what the 1.4.0 CLAUDE.md asks for, with the instruction sentence recorded for every call; no unasked call is added (reading decisions.md whole is not). Each call records its characters and bytes (JSON and --calls). Each fact text comes from only its own source; tests remove each source in turn and check that the fact is missing and the others stay present.

Baseline on the 1.4.0 head 8c7993e: normal 7 calls, 8364 bytes, 2091.0 estimated tokens; large 7 / 18437 / 4609.2; stopped 7 / 8321 / 2080.2; linked worktree 9 / 8745 / 2186.2; clone 9 / 8460 / 2115.0; review 6 / 8891 / 2222.8 (characters / 4; no agent ran). Normal and large miss only the last failed command; the linked worktree also misses next action, blocker and uncommitted files, and the clone also misses failed and outdated checks.

The 8,000-token target is replaced (in TASK-136, TASK-138 and TASK-142, by lliki-87) by at most 3 calls after the contract is loaded, no more estimated tokens than the 1.4.0 baseline of the same repository, and no fact present today may go missing: the old small fixtures cost about 2,100 tokens and would pass the old target without any change. --ref extracts another commit with git archive and measures it. Machine data (base path, dates, durations) is normalized and named in machine_data; two runs produce the same report and JSON. Documented in wiki/docs/BENCHMARKS.md and wiki/docs/development-workflow.md, with a CHANGELOG.md entry.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `965422eec387` to `44c2c38c570e`
- Files changed: 5, fingerprint `06a9268ecbc0`
  - `CHANGELOG.md` @ `38e6d3044feb`
  - `tests/bench_handover.py` @ `1c306d8c60b1`
  - `tests/test_handover_benchmark.py` @ `51617811eca1`
  - `wiki/docs/BENCHMARKS.md` @ `b39ecb2a7108`
  - `wiki/docs/development-workflow.md` @ `023cc5d73270`
- Checks: 3 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI
<!-- lliki:managed:end id=task-completion -->
