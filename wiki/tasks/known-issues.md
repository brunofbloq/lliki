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

## KI-012: An issue made from a capture can drop a newer failure of the same command

- **Found in:** [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] (2027-01-01)
- **Impact:** When the same command fails again while `lliki issues new --from-capture N` is writing, the capture with the newer failure is dropped; the issue shows the older one. Needs two processes at the same moment. New since 1.3.0, which has no `lliki capture`.
- **Reproduce:** Seen with a test script that records a second failure between the writing of the issue and the drop: exit 0, the issue holds the first failure and the capture list is empty.
- **Workaround:** Do not run the command while you make the issue from it. Run it again with `lliki capture -- COMMAND` afterwards. A fix exists on the branch v150/152-parked, not reviewed.

## KI-013: With more than 50 captured failures the oldest open ones go without a word

- **Found in:** [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] (2027-01-01)
- **Impact:** `lliki capture` keeps 50 entries for each worktree. The 51st failure removes an older one that still fails, and no line says so. New since 1.3.0, which has no `lliki capture`.
- **Reproduce:** Capture 52 different failing commands, for example `lliki capture -- false 1` to `false 52`, then `lliki capture list`: 50 entries, the first two are gone, no warning.
- **Workaround:** Drop entries you no longer need with `lliki capture drop N`, and turn a real problem into a known issue. A fix exists on the branch v150/152-parked, not reviewed.

## KI-014: A count of more than 4300 digits in Recorded checks stops lliki context

- **Found in:** [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] (2027-01-01)
- **Impact:** One such line, possible only after an edit by hand, hides the other checks of the task: `lliki context` and `lliki task summary` exit 2 with a Python message about 4300 digits. Seen on Python 3.14. New since 1.3.0.
- **Reproduce:** In the Recorded checks section of the active task, write a line such as `passed, 999... tests` with 5000 digits, then run `lliki context`.
- **Workaround:** Correct or delete that line in the task file. A fix exists on the branch v150/152-parked, not reviewed.

## KI-015: A second copy of a failure line that arrives during a check is removed too

- **Found in:** [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] (2027-01-01)
- **Impact:** When the same failure line is added to the Recorded checks section while `lliki task verify run --shared` runs and passes, both copies are replaced by the pass. Also in 1.3.0.
- **Reproduce:** Put one failed line for `python duplicate.py` in the section, let duplicate.py add a second copy of it to the task file, and run that command with `lliki task verify run --shared`: only the passed line is left.
- **Workaround:** Do not merge or edit the task file while a check runs; Git still holds the older text. A fix exists on the branch v150/152-parked, not reviewed.

## KI-016: Markers in wiki-index.md that are moved in by 2 or 3 spaces are refused

- **Found in:** [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] (2027-01-01)
- **Impact:** `lliki update`, `init`, `status --fix` and `index` stop with exit 2 and write nothing; 1.3.0 accepted such a file. One space is accepted, and docs-index.md is not affected. New since 1.3.0.
- **Reproduce:** Put two spaces before both `lliki:generated` comments in wiki/wiki-index.md and run `lliki update`.
- **Workaround:** Move both markers back to the left margin. The message names their lines.

## KI-017: Completing a standby or blocked task leaves its note in the scratchpad

- **Found in:** [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] (2027-01-01)
- **Impact:** The scratchpad still says that the task waits and how to resume it, although it is completed. `lliki context` is right and says that no task is active. Also in 1.3.0.
- **Reproduce:** Run `lliki task start TASK-001`, `lliki task standby TASK-001 --reason x`, `lliki task complete TASK-001 --not-verified x`, then look for TASK-001 in wiki/tasks/scratchpad.md. The same with `task block`.
- **Workaround:** Delete the note by hand, or start the next task, which replaces the scratchpad. A fix exists on the branch v150/155-stale-handover, not reviewed.

## KI-018: lliki update takes over a wiki folder that is not from lliki

- **Found in:** [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] (2027-01-01)
- **Impact:** In a repository with its own wiki/ folder, `lliki update` exits 0, adds lliki's files there and extends AGENTS.md. A start page wiki/index.md is renamed to wiki/wiki-index.md, which breaks links of other tools. Also in 1.3.0.
- **Reproduce:** Make a repository with only wiki/index.md (or wiki/Home.md) and AGENTS.md, commit, run `lliki update`, then `git status`.
- **Workaround:** Run `lliki update` only where lliki is in use. To undo it, restore the changed files with Git and delete the new ones. A fix exists on the branch v150/155-stale-handover, not reviewed.

## KI-019: lliki task start drops an own section of the scratchpad without a copy

- **Found in:** [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] (2027-01-01)
- **Impact:** When no task is active, `lliki task start` replaces the scratchpad. Text that a person wrote under an own heading is then gone, without a warning. Text in the scratchpad of an active task is saved by `task standby`. Also in 1.3.0.
- **Reproduce:** With no active task, add `## Mine` and a line to wiki/tasks/scratchpad.md and run `lliki task start TASK-002`: the line is nowhere under wiki/ or .git/lliki.
- **Workaround:** Keep own text in a note (`lliki note -n Title`), or add it after the task is started. A fix exists on the branch v150/155-stale-handover, not reviewed.

## KI-020: Windows line ends of the scratchpad are changed

- **Found in:** [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] (2027-01-01)
- **Impact:** After `task start` or `task standby` a scratchpad with CRLF line ends has LF. No words are lost. Also in 1.3.0.
- **Reproduce:** Save wiki/tasks/scratchpad.md of an active task with CRLF, run `lliki task standby`, and count the CRLF line ends: 21 before, 0 after.
- **Workaround:** None needed: the file is local and Git ignores it. A fix exists on the branch v150/155-stale-handover, not reviewed.

## KI-021: Two task starts at the same moment can both succeed

- **Found in:** [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] (2027-01-01)
- **Impact:** Both commands exit 0 and both tasks are marked active, but the scratchpad names only one. Needs two processes in one worktree. Also in 1.3.0.
- **Reproduce:** Run `lliki task start TASK-001 & lliki task start TASK-002 & wait` several times: 2 of 6 tries left two active tasks.
- **Workaround:** Use one agent in each worktree. Put the other task on standby with `lliki task standby ID`. A fix exists on the branch v150/155-stale-handover, not reviewed.

## KI-022: A killed command can leave a lock that blocks the next one for an hour

- **Found in:** [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] (2027-01-01)
- **Impact:** When a command is killed (kill -9, a time limit) while it writes, its `.NAME.lliki.lock` file stays. Commands that write the same file wait 10 s and exit 2 until the lock is one hour old. 1.3.0 has the same rule.
- **Reproduce:** Kill `lliki task start TASK-001` with `kill -9` 60 to 330 ms after its start: 5 of 30 tries left wiki/tasks/.TASK-001-one.md.lliki.lock.
- **Workaround:** When no lliki command runs, delete the lock file that the message names. A fix exists on the branch v150/155-stale-handover, not reviewed.

## KI-023: A number of a resolved issue can be given again

- **Found in:** [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] (2027-01-01)
- **Impact:** `lliki issues new` does not see a resolved number that only a linked (symlink) task file, or a task file in another worktree, names. Two issues then share a number. Also in 1.3.0.
- **Reproduce:** In a second worktree, add an issue and resolve it into a task there; then run `lliki issues new` in the first worktree: both are KI-001.
- **Workaround:** Record and resolve issues in one worktree, or merge first. Change the number by hand when it is there twice.

## KI-024: An ID with more than 4300 digits stops the reader of its list

- **Found in:** [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] (2027-01-01)
- **Impact:** Such an ID in a heading of decisions.md, lessons_learned.md or known-issues.md, possible only after an edit by hand, makes the command that lists them exit 2 with a Python message. For decisions and issues `lliki doctor` stops too; `lliki context` still works. Seen on Python 3.14. Also in 1.3.0.
- **Reproduce:** Add a heading `## DEC-999...: Long` with 5000 digits to wiki/decisions.md and run `lliki decisions`.
- **Workaround:** Correct the heading.

## KI-025: The tasks index is stale in a clone when it was committed with an active task

- **Found in:** [[tasks/TASK-142-check-the-whole-of-1-5-0-before-the-release]] (2027-01-01)
- **Impact:** `wiki/tasks/tasks-index.md` names the current task of the local scratchpad, which does not travel. In a fresh clone `lliki check --strict` then exits 2, for example in CI. Also in 1.3.0.
- **Reproduce:** Run `lliki task start TASK-001`, commit, clone the repository and run `lliki index --check` in the clone: stale; the refresh changes the Current Task line to None.
- **Workaround:** Complete the task or put it on standby before the commit that CI checks, or run `lliki status --fix` in the clone.

## KI-026: Work committed on main is not counted after HEAD leaves main

- **Found in:** [[tasks/TASK-156-release-the-work-of-1-5-0-as-1-4-0]] (2027-01-01)
- **Impact:** When a task was committed on main, and HEAD is then detached at that commit or a new branch is made from it, `lliki task summary` and the completion evidence of `lliki task complete` leave these commits out: 0 changed files. Both say how many commits are not counted and name `--base`. Work that stays on main, is pushed from main, or is on a branch that main was fast-forwarded to is counted. New since 1.3.0, whose completion evidence listed the files.
- **Reproduce:** On main, run `lliki task start TASK-001`, commit a change, then `git checkout --detach` or `git checkout -b topic`, and run `lliki task summary TASK-001`.
- **Workaround:** Name the commit before the work: `lliki task summary TASK-001 --base COMMIT` and `lliki task complete TASK-001 --base COMMIT`. Tried in both situations.

## KI-027: task complete --result stops after a result was appended

- **Found in:** [[tasks/TASK-156-release-the-work-of-1-5-0-as-1-4-0]] (2027-01-01)
- **Impact:** `lliki task append ID --heading Result`, which the agent instructions name, writes a second heading `## Result` below the empty `# Result` of the task template. `lliki task complete ID --result TEXT` then exits 2 with "the task has 2 Result headings; refusing to choose one" and changes nothing. Nothing is lost, and `complete` without `--result`, as in the instructions, works. Also in 1.3.0, with `lliki append`.
- **Reproduce:** In a fresh project, run `lliki task -n "Fix sum" --start`, `lliki task append TASK-001 --heading Result "done half"` and `lliki task complete TASK-001 --result r`.
- **Workaround:** Leave out `--result`: the appended text is the result, and `--validation` can still be given. Removing the empty heading alone does not help, because `--result` does not overwrite a section that has content.
