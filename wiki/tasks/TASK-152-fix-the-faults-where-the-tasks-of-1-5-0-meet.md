---
id: "TASK-152"
type: task
title: "Fix the faults where the tasks of 1.5.0 meet"
status: active
priority: high
created: "2027-01-01"
updated: "2027-01-01"
tags: []
base_commit: "4a60c89b86d1"
---

# Goal

No record is lost, no secret is printed and no failure is hidden where two features of 1.5.0 meet.

# Context

- An independent read of the whole release found eight faults that no single task covers. Each was repeated before this task began.
- The faults 1, 3, 7, 8 and the summary part of 2 are in 1.4.0 too. The others came with 1.5.0.
- The rules of [[tasks/TASK-137-derive-the-state-of-a-task-from-git-since-its-last]] (DEC-082) and [[tasks/TASK-139-show-a-reviewer-only-the-work-of-the-task-and-what-no-check]] (DEC-083) stay. This task closes gaps in them.

# Scope

The eight points of the criteria, and the same two patterns elsewhere: an error that is read as "none", and a stored command that is printed as it is.

Out of scope: a detector for every kind of secret, and how a check is judged.

# Acceptance Criteria

- A check record with a number that is there twice is damaged: every reader says that it cannot be read, and no command writes the file. The same holds for captures.
- No stored command is printed with a recognizable secret or a home folder in the short status, in `lliki context`, in `task summary`, in the task file or in a known issue, as text or JSON. One function does this. `task verify rerun` shows what it runs.
- The same command in another folder is another check, also in the lines of the task file and when they are joined with the local record. Lines of 1.4.0 without a folder stay readable, and a failure stays visible when its folder is not clear.
- Two commands that differ only in a masked part are two commands. The secret itself is not stored with a capture.
- A pass that began before a failure was recorded, or in the same second, does not hide it, in both stores. A mark that is older than its failure is refused when it is read.
- In a shallow clone, the commit at the cut is not taken for the creation of its files. The output says that the history is cut and how to get the rest. A range that is complete works as in a full clone.
- Only a missing file means "no record". When Git is there and does not answer, the command says so and does not use `.lliki-state`. A project without Git works as before.
- A Markdown file is found by its ending in any case (`.MD`, `.Md`) in every scan, also by the check for tracked private files.
- The output of plain `lliki context` does not grow in the five repositories of `tests/bench_handover.py`.

# Validation

A test for each point that fails without the change, the affected modules on Python 3.14 and 3.9, the full suite on 3.14, and `lliki check --strict` in a clean clone.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- JSON may gain keys; none is removed or changes its meaning. Records of 1.3.0 and 1.4.0 stay readable.

# Allowed Paths

- `src/lliki/**`
- `tests/**`
- `wiki/docs/**`
- `wiki/tasks/**`
- `wiki/decisions.md`
- `wiki/lessons_learned.md`
- `CHANGELOG.md`

# Result
