# Known Issues

Open issues. An entry stays listed, also while a task works on it, until the fix
is confirmed: `lliki issues resolve` records the fix in the task and removes it.
Handovers and task files name the entry (`KI-nnn`) instead of copying it, and
`lliki context` exports only the entries a task names. Add only problems you
confirmed. Never add a security hole: report it privately. This file has no front
matter because it is not a task.

<!--
## KI-001: Short title

- **Found in:** TASK-000 (YYYY-MM-DD)
- **Impact:** What goes wrong, and for whom
- **Reproduce:** The command or steps that show it
- **Workaround:** What to do until it is fixed, or TBD
-->

## KI-010: `lliki task summary` and the notes of `task complete` name files of other work

- **Found in:** [[tasks/TASK-139-show-a-reviewer-only-the-work-of-the-task-and-what-no-check]] (2026-12-31)
- **Impact:** The summary compares with `main`, so on a branch that holds several tasks a reviewer sees the files of all of them. For TASK-128 at commit `7819343` that is 164 files; 72 since its `base_commit`, and 17 of its own, because it was rebased onto other work. `task complete` makes the same comparison for its notes, so it says that "this task changed" a file that an earlier task on the branch changed.
- **Reproduce:** On a branch, commit a file for one task, then start a second task, change another file and run `lliki task summary` for the second task: it counts both files. When a document in `wiki/docs/` names the first file, `lliki task complete` for the second task prints a note about it. In this repository: `git diff --name-only $(git merge-base 7819343 main) 7819343 | wc -l`.
- **Workaround:** `lliki task summary ID --base COMMIT` with the commit where the work of the task begins. For the notes: ignore a file that is not in the Completion Evidence of the task.
- **Task:** [[tasks/TASK-139-show-a-reviewer-only-the-work-of-the-task-and-what-no-check]]
