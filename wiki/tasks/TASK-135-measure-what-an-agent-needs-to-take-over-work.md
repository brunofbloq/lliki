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

- One script in `tests/` that builds fixed repositories: a normal handover; the same at the sizes of a real project (`large-handover`, measured at `8c7993e` by its `--sizes` function); work stopped before the note was written; another worktree of the same clone; a clone on another machine; the review of finished work.
- For each repository: the calls and bytes that today's agent instructions ask for, and the estimated tokens (characters / 4).
- For each repository, whether these facts are present: goal, open criteria, next action, blocker, commits, uncommitted files, failed checks, outdated checks, last failed command.
- The baseline, run on the 1.4.0 head `8c7993e`, in `wiki/docs/BENCHMARKS.md`.

Out of scope: runs with a real agent, and changes in `src/`.

# Acceptance Criteria

- Two runs on the same commit give the same result, byte for byte, apart from fields named as machine data.
- The report has one row per repository with calls (asked + assumed), bytes, estimated tokens, and present, missing or not applicable for each of the nine facts.
- The list of calls for each repository is data in the script, with the instruction text that asks for it; one list exists per contract version and is chosen by the measured commit. An unknown command or a sentence missing from the measured contract stops the script.
- The script can measure another commit of lliki, so [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] can repeat it.
- The output and the document say that tokens are an estimate and that no agent ran.
- A fact counts as present only when its fixed value is in the output; a failed or outdated check also needs its state on the same line. Each fact text comes from one source, and a test that removes every present source on every repository reports that fact as missing while the others stay unchanged.
- Each call records the characters it gives, so a later comparison shows where a difference comes from.
- The script writes only to a temporary folder and uses no Git configuration or home folder of the user.

# Validation

Run the script twice and compare. Run its tests on Python 3.14 and 3.9, and `lliki templates validate`.

Run 2026-12-31 (Linux, Python 3.14.10 and 3.9.25, Git 2.56.1):

- `tests/bench_handover.py` ran twice on the same commit: the report and JSON were identical.
- `tests.test_handover_benchmark` passed on Python 3.14 and 3.9 (17 tests each, about 26 s); recorded checks 1 and 2, including source removal on every repository, the same-line check test, sizes at `8c7993e`, validation and unknown-ref tests.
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

- `python -m unittest tests.test_handover_benchmark`: passed, 17 tests at `d211873a52b3` (2026-12-31)
- `python3.9 -m unittest tests.test_handover_benchmark`: passed, 17 tests at `d211873a52b3` (2026-12-31)
- `python -m lliki templates validate`: passed at `d211873a52b3` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

Added tests/bench_handover.py and tests/test_handover_benchmark.py. The script builds six fixed repositories: normal handover; large-handover at sizes read from `8c7993e` by its `--sizes` function (top-level TASK-*/LLIKI-* task files 72, nearest-rank 75th percentile 5769 bytes; decisions.md 143062 bytes and 75 headings, three ids named by the task; top-level docs 23 files, 193392 bytes, median 5427; subfolders not counted; 20 other tasks); stopped before the note; another linked worktree of the clone; a clone on another machine; and the review of a finished task. Only the task file and the linked focus page change today's number; decisions, the other tasks, the rest of the docs and src/widget.py are there for TASK-136 and TASK-140. Calls are data in one profile per contract version, chosen by the measured commit's contract; each asked sentence must be in it and each command must exist, or the script stops. `linked-worktree`, `clone-other-machine` and `review-finished-task` use the new-work sentences; `git log` and `git status` are marked assumed (the table gives asked + assumed). The review skips the scratchpad and both indexes (stated reason), and its next action, blocker and uncommitted files are not applicable. Checks are recorded with `--shared` and the task file is committed, so the clone has the failed check; its outdated check stays missing. Failed and outdated facts count only when marker and state stand on the same line; source removal is tested on every repository. Each call records chars and bytes; JSON stores lliki_commit and contract.

Baseline on the 1.4.0 head 8c7993e: normal 7 (7+0) / 8692 B / 2173.0 tokens; large 7 (7+0) / 18871 / 4717.8; stopped 7 (7+0) / 8649 / 2162.2; linked 8 (6+2) / 9073 / 2268.2; clone 8 (6+2) / 8750 / 2187.5; review 6 (4+2) / 9169 / 2292.2 (characters / 4; no agent ran). Normal and large miss only the last failed command; the linked worktree also misses next action, blocker and uncommitted files; the clone also misses outdated checks; review has three not-applicable facts.

The 8,000-token target is replaced (in TASK-136, TASK-138 and TASK-142, by lliki-87) by at most 3 calls after the contract is loaded, no more estimated tokens than the 1.4.0 baseline of the same repository, and no fact present today may go missing: the old small fixtures cost about 2,100 tokens and would pass the old target without any change. --ref resolves the commit id, extracts it with git archive and uses the call profile for its contract; an unknown ref prints one line and exits 2. Machine data is normalized; two runs produce the same report and JSON. Documented in BENCHMARKS.md, development-workflow.md and CHANGELOG.md.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `f395d0eab55f` to `d211873a52b3`
- Files changed: 5, fingerprint `2803ea69fd80`
  - `CHANGELOG.md` @ `c30021283f25`
  - `tests/bench_handover.py` @ `cde049d63600`
  - `tests/test_handover_benchmark.py` @ `1a40993d0963`
  - `wiki/docs/BENCHMARKS.md` @ `b4d2d9d52633`
  - `wiki/docs/development-workflow.md` @ `4ad70cb77e61`
- Checks: 3 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI
<!-- lliki:managed:end id=task-completion -->
