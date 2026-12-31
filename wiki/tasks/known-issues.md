# Known Issues

Open issues. An entry stays listed, also while a task works on it, until the fix
is confirmed: `lliki issues resolve` records the fix in the task and removes it.
Handovers and task files name the entry (`KI-nnn`) instead of copying it, and
`lliki context` exports only the entries a task names. Add only problems you
confirmed. Never add a security hole: report it privately. This file has no front
matter because it is not a task.

## KI-001: A scratchpad without its `## Task` file line is not recognised as active

- **Found in:** TASK-098 (2026-12-25)
- **Impact:** `task standby` saves no handover snapshot for such a scratchpad and does not say so, so the note does not reach another worktree, and `task show` does not report the task as active. The text stays in place until the next `task resume`, which replaces it with the default text. It warns that the old text was saved, but does not name the file: the note is then only in `lliki/handover/orphan-*.json` in the common Git directory of this machine.
- **Reproduce:** `lliki task -n "Demo" --start`, write a note under `## Next Action` in `wiki/tasks/scratchpad.md` and delete its `- **File:**` line. `lliki task standby TASK-001` prints no warning. `lliki task resume TASK-001` says "No saved recovery context was found" in the scratchpad, and the note is gone from it.
- **Workaround:** Keep the `## Task` section and its `- **File:**` line when editing the scratchpad by hand.
- **Task:** [[tasks/TASK-137-derive-the-state-of-a-task-from-git-since-its-last]]

<!--
## KI-001: Short title

- **Found in:** TASK-000 (YYYY-MM-DD)
- **Impact:** What goes wrong, and for whom
- **Reproduce:** The command or steps that show it
- **Workaround:** What to do until it is fixed, or TBD
-->

## KI-004: A FIFO in place of the scratchpad or a task file blocks several commands

- **Found in:** [[tasks/TASK-115-handover-snapshots-and-doctor-checks-from-the-overdue-review]] (2026-12-31)
- **Impact:** The command waits forever instead of reporting the file. A FIFO scratchpad blocks doctor, check, context, update, index, capture record and most task commands (list, show, start, standby, resume, complete); a FIFO task file blocks doctor, check, update, index and search, and context --task and task start of another task.
- **Reproduce:** In a repository with a wiki: `rm -f wiki/tasks/scratchpad.md; mkfifo wiki/tasks/scratchpad.md; timeout 5 lliki doctor` exits 124.
- **Workaround:** Remove the FIFO.
- **Task:** [[tasks/TASK-143-refuse-files-that-are-not-regular-instead-of-waiting-for]]

## KI-005: Some supersession sentences are missed or credited to the wrong decision

- **Found in:** [[tasks/TASK-115-handover-snapshots-and-doctor-checks-from-the-overdue-review]] (2026-12-31)
- **Impact:** `decision-supersession-unmarked` is a text heuristic. It does not recognise "Replaces DEC-001", and misses a target after `e.g.`, on the next line, or in a sentence that holds an unrelated "no" or "not", and it credits "DEC-003 supersedes DEC-001" to the entry that contains the sentence.
- **Reproduce:** Give DEC-002 the decision text "Supersedes parts (e.g. the limit) of DEC-001." while DEC-001 is Accepted: `lliki doctor` does not warn. With "Supersedes parts of DEC-001." it does.
- **Workaround:** Write "Supersedes DEC-nnn" as its own sentence in the superseding entry.
- **Task:** [[tasks/TASK-144-recognise-supersession-sentences-and-credit-the-right]]

## KI-010: `lliki task summary` and the notes of `task complete` name files of other work

- **Found in:** [[tasks/TASK-139-show-a-reviewer-only-the-work-of-the-task-and-what-no-check]] (2026-12-31)
- **Impact:** The summary compares with `main`, so on a branch that holds several tasks a reviewer sees the files of all of them. For TASK-128 at commit `7819343` that is 164 files; 72 since its `base_commit`, and 17 of its own, because it was rebased onto other work. `task complete` makes the same comparison for its notes, so it says that "this task changed" a file that an earlier task on the branch changed.
- **Reproduce:** On a branch, commit a file for one task, then start a second task, change another file and run `lliki task summary` for the second task: it counts both files. When a document in `wiki/docs/` names the first file, `lliki task complete` for the second task prints a note about it. In this repository: `git diff --name-only $(git merge-base 7819343 main) 7819343 | wc -l`.
- **Workaround:** `lliki task summary ID --base COMMIT` with the commit where the work of the task begins. For the notes: ignore a file that is not in the Completion Evidence of the task.
- **Task:** [[tasks/TASK-139-show-a-reviewer-only-the-work-of-the-task-and-what-no-check]]

## KI-011: A failure kept by `lliki capture` is not visible in another worktree

- **Found in:** [[tasks/TASK-137-derive-the-state-of-a-task-from-git-since-its-last]] (2026-12-31)
- **Impact:** Failures are stored for each worktree, and no command shows those of the others. An agent that takes over a task in another worktree of the same clone reads "0 failing, 0 passed later" and does not learn what failed.
- **Reproduce:** `lliki capture -- python3 -c 'raise SystemExit(3)'`, then `git worktree add ../other -b other` and `lliki capture --root ../other`: it prints "0 failing, 0 passed later".
- **Workaround:** Run `lliki capture --root PATH` with the path of the first worktree.
- **Task:** [[tasks/TASK-137-derive-the-state-of-a-task-from-git-since-its-last]]
