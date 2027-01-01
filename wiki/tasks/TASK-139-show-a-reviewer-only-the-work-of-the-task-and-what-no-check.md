---
id: "TASK-139"
type: task
title: "Show a reviewer only the work of the task and what no check covers"
status: active
priority: normal
created: "2026-12-31"
updated: "2027-01-01"
tags: []
base_commit: "8ad67b76a2f1"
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
