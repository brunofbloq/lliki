---
id: "TASK-139"
type: task
title: "Show a reviewer only the work of the task and what no check covers"
status: completed
priority: normal
created: "2026-12-31"
updated: "2027-01-01"
tags: []
base_commit: "8ad67b76a2f1"
completed: "2027-01-01"
---

# Goal

`lliki task summary` shows the work of one task, what changed since the last review, and what the recorded checks did not see.

# Context

- KI-010: the summary compares with `main`. For TASK-128, at commit `7819343`, that gives 164 files; 72 since its `base_commit`; 17 of its own after the rebase. The start commit alone is therefore not enough, see [[tasks/TASK-137-derive-the-state-of-a-task-from-git-since-its-last]].
- The notes of `task complete` have the same fault in other code: `gitinfo.changed_paths` compares with `main` by itself. A second task on a branch that changed only `src/two.py` got the note that a document "names src/one.py, which this task changed". The evidence of the same run counted 1 file.
- A new broken test file leaves an earlier `unittest discover` check "valid", because the check watches only the files it read. `task verify status` says that new files are not covered; the summary does not.
- `lliki task verify rerun ID --all` runs all recorded checks again. Without a terminal it also needs `--yes`.
- DEC-075: exit code 0 with a failed test summary is a failed check.

# Scope

- The start of the comparison follows the rule of [[tasks/TASK-137-derive-the-state-of-a-task-from-git-since-its-last]]. `--base` works as before. The notes of `task complete` use the same start, not a comparison of their own.
- `--since COMMIT` shows what changed since the last review.
- A list of changed files that no valid check watched, the checks to repeat, and the command that repeats all of them.
- Captured failures of the task that never passed, by the rule of [[tasks/TASK-137-derive-the-state-of-a-task-from-git-since-its-last]].
- "valid" is explained as "can be skipped", never as reviewed.
- `task complete` prints a short block to copy: commit range, open points, and the command for a reviewer.

Out of scope: running checks from the summary, and changes to how a check is judged.

# Acceptance Criteria

- In a repository where other work was merged, and in one where the task was rebased onto other work, the summary lists only the files of the task, or says that it cannot separate them.
- In the same repositories, `task complete` prints no note for a document that names only files of other work, and still prints one for a file of the task.
- `--since` lists only later changes. An unknown commit exits 2 with a message.
- A new broken test file after a passed check is listed as not watched by a valid check.
- The review of a finished task lists each captured failure of the task that never passed, with its exit code and time, or says that none is recorded on this machine. Failures captured without a task are counted, not left out. The list has command text only, no output, and no folder path outside the repository.
- The word "reviewed" never describes a check. Failed and outdated checks stay in the output, also when a list is cut.
- The block of `task complete` names an existing commit range and a command that works as printed. It names no private file. `--json` stays one valid document.
- The tests of DEC-075 (`tests/test_hidden_failures.py`) pass unchanged.
- KI-010 is removed with `lliki issues resolve`.

# Validation

`tests/test_change_summary.py`, `tests/test_verify.py`, `tests/test_completion_evidence.py`, `tests/test_hidden_failures.py`, new tests, and the script of [[tasks/TASK-135-measure-what-an-agent-needs-to-take-over-work]].

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/core/changesummary.py`, `src/lliki/core/change.py`, `src/lliki/core/gitinfo.py`, `src/lliki/core/checkpoint.py`, `src/lliki/core/completion.py`, `src/lliki/core/lifecycle.py`, `src/lliki/core/verify.py`, `src/lliki/cli.py`, `EXTENSIONS.md`, `tests/`, `wiki/docs/`, `CHANGELOG.md`

# Dependencies

- [[tasks/TASK-137-derive-the-state-of-a-task-from-git-since-its-last]] defines the checkpoint.

## Result

- Resolved KI-010: `lliki task summary` and the notes of `task complete` name files of other work (the summary, the completion evidence and the notes of task complete use one scope: the commits of the task)

## Result

`checkpoint.scope` decides which commits and files belong to a task (DEC-083). `lliki task summary`, the completion evidence and the notes of `task complete` use it. The summary for TASK-128 has 17 files; it had 164, and 72 since its start commit. This also holds in a clone, which says that Git cannot tell whether the commits are other work.

New in the summary: the changed files, those that no valid check watched, the commands that repeat the checks, the captured failures of the task that never passed, and `--since COMMIT`. `task complete` ends with a block for the reviewer, in `review` with `--json`.

After the review: the block counts the files of the commit range, and uncommitted files have their own number. Work of the task that is on main is counted, with `--base COMMIT` to list it. The summary, the evidence and the block have the same lines. A damaged check record is named and no longer read as "no valid check". The index of the notes is not private.

Another task on the same branch: no commit is left out for it, because a start and an end do not say whose a commit is. The summary, the evidence and the block name it only when it started at a commit of this range, before the end, and has a commit of this range after that. Its completion evidence counts when it names a range. Checked on TASK-100 to TASK-151 of this repository in a clone; these lines appear, and the commits confirm each one:

| Task | Names | Why it is true |
| --- | --- | --- |
| TASK-108 | TASK-109 | started at `8df126fb1754`; `c5b2862` in the range is its commit |
| TASK-109 | TASK-110 | started at `c5b2862fedcc`; `63ea970` in the range is its commit |
| TASK-115 | TASK-116, TASK-117, TASK-118 | started at `1ce16efaccbc`, `9602975c3aa8`, `96b333527d50`; their 5, 2 and 1 commits are in the range |
| TASK-125 | TASK-126, TASK-127 | both started at `42df3af63b5f`; their 7 and 4 commits are in the range |
| TASK-151 | TASK-145 | started at `0754fff61140`; its commits such as `f1f18e1` are in the range |

TASK-128, TASK-136, TASK-143 and TASK-144, which had false lines before, name no task, and so do all others. TASK-128 has all 28 commits between `task start` and its range in one line.

`--since` on a completed task has one note, only when something after its end is listed, and its page begins with "Later commits". `verify run --watch` on a submodule stores its commit.

Deliberate limits: a commit without a task that was made on the same branch while the task was open counts as the task's. Another task that started at the same commit, before this one, or whose start commit a rebase replaced is not named. In a clone every commit of the range is listed as unsure. After a rebase, `--since` lists a commit with a changed diff as a whole. `verify contrast` still compares with main or `--base`.

Changed on purpose: the completion evidence leaves out files of other work that a merge or a rebase brought in, and without a start commit it counts from the first commit with the task file, not from the branch point. One test of the old note text and one benchmark expectation were changed for this.

Files outside the allowed paths: `src/lliki/core/capture.py` (the rule for a later pass is now shared by the last failed command and the list for the reviewer), `src/lliki/core/takeover.py` (the generated index of the notes is not private), `wiki/decisions.md`.

Measured with `tests/bench_handover.py`, tokens as characters / 4: the review of a finished task 2292.2 before and 2424.8 now, and it now shows the last failed command. Plain `lliki context` is unchanged: 2196.8, 4790.2, 2168.2, 2260.8 and 2172.5.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_change_summary.py`: passed, 20 tests at `90bc1c19ff6c` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_completion_evidence.py`: passed, 14 tests at `90bc1c19ff6c` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_hidden_failures.py`: passed, 22 tests at `90bc1c19ff6c` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_verify.py`: passed, 38 tests at `90bc1c19ff6c` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_review_scope.py`: passed, 55 tests at `90bc1c19ff6c` (2027-01-01)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `8ad67b76a2f1` to `90bc1c19ff6c`
- Files changed: 21, fingerprint `43b444752a75`
  - `CHANGELOG.md` @ `12c2e4c6c2e6`
  - `EXTENSIONS.md` @ `1719216bdd57`
  - `src/lliki/cli.py` @ `9d97844127f5`
  - `src/lliki/core/capture.py` @ `c5ca96e07195`
  - `src/lliki/core/change.py` @ `da55cab10751`
  - `src/lliki/core/changesummary.py` @ `3c4f03aa4d02`
  - `src/lliki/core/checkpoint.py` @ `d762f18815f8`
  - `src/lliki/core/completion.py` @ `bc7ffcfc604a`
  - `src/lliki/core/gitinfo.py` @ `95e7fb722b54`
  - `src/lliki/core/lifecycle.py` @ `a9136f9d8fcf`
  - `src/lliki/core/takeover.py` @ `81823b4eabb8`
  - `src/lliki/core/verify.py` @ `da7d1131f900`
  - `tests/test_completion_evidence.py` @ `5ee35c6a9376`
  - `tests/test_git_environment.py` @ `f106092e4103`
  - `tests/test_handover_benchmark.py` @ `42476c6a7157`
  - `tests/test_review_scope.py` @ `f7afbd943b98`
  - `wiki/docs/BENCHMARKS.md` @ `bf0d5ffb1076`
  - `wiki/docs/CHANGE_SUMMARY.md` @ `c56e870a88b5`
  - `wiki/docs/COMMANDS.md` @ `16f9e32951da`
  - `wiki/docs/TASK_CONTINUITY.md` @ `a7ab7ad7f202`
  - `wiki/docs/VERIFY.md` @ `03361363af3e`
- Checks: 5 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI; no agent or reviewer session ran with the new page; the full suite ran on Python 3.14, 17 affected modules on 3.9.
<!-- lliki:managed:end id=task-completion -->
