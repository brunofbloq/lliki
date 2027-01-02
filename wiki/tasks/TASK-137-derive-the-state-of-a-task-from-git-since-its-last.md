---
id: "TASK-137"
type: task
title: "Derive the state of a task from Git since its last checkpoint"
status: completed
priority: normal
created: "2026-12-31"
updated: "2027-01-01"
tags: []
base_commit: "39056a38a105"
completed: "2027-01-01"
---

# Goal

Say what happened since the last note, from Git and local records, so that a forgotten or old note does not mislead.

# Context

- KI-001: without the `- **File:**` line of the scratchpad, `task standby` saves nothing and does not say so. `task resume` then replaces the text and warns; the note survives only in a local `orphan-*.json` snapshot.
- KI-011: `lliki capture` keeps one file per worktree in the common Git directory. Its name is a hash of the path and the file does not hold the path, so an old record can be labelled only when the path of an existing worktree gives the same hash.
- `task start` writes `base_commit`. That commit alone does not separate the work: TASK-128 was rebased, its `base_commit` is still an ancestor, and the 72 files since then include other tasks. Its own part is 17 files.
- File times are a hint, no proof (DEC-067).
- The baseline of P0 finds the last failed command missing in every repository. Two sources know it: `lliki capture` (also filled by the agent hook) and failed recorded checks. Neither sees a pass in the other: `task verify run` does not update a capture. A capture that passes in another worktree stays "failing" in the first one.
- A recorded check belongs to a task, not to a worktree, and its record does not say where it ran. Its command is not masked; a captured one is. Both times are in whole seconds.

# Scope

- One definition, in one place, of "last checkpoint": the last handover save of the task, else the commit where it started. [[tasks/TASK-136-show-what-is-needed-to-continue-in-plain-lliki-context]] and [[tasks/TASK-139-show-a-reviewer-only-the-work-of-the-task-and-what-no-check]] use it.
- Commits and changed files since then, limited, with total counts. Private files are counted, not named.
- A line when the next action is still the default text, and "may be older than the code" when commits or edits came later.
- The last failed command in plain `lliki context`, from both sources. [[tasks/TASK-136-show-what-is-needed-to-continue-in-plain-lliki-context]] shows the simple case, a capture of the same worktree; this task completes it. Captures are visible in all worktrees of one clone, labelled with the worktree. New check records store their worktree too.
- Which one wins: the failure with the latest time; at the same second, the capture. The same command in the same folder is one entry, and its latest result decides, whichever source has it. Other commands that still fail are counted, with the command that lists them.
- What counts as passed: the same command in the same folder passed later, in the same worktree or for the same task. A pass for other work in another worktree does not count.

# Acceptance Criteria

- Tests cover the checkpoint after a commit, a merge of other work, a rebase onto other work, and a start commit that is gone. Files of other work are not listed as work of the task. Where Git cannot separate them, a line says so.
- The default next action and a note older than a later commit are both reported. A current note is not.
- After a stop before the note, the view says "not written" for next action and blocker, and shows what Git and the records know. A blocker "None" next to a written next action is shown as none.
- Plain `lliki context` shows the last failed command that has not passed since, with its exit code, when it ran, and the worktree when it is another one: in a normal handover, after a stop before the note, and in a linked worktree. Without an exit code, or with exit code 0 and a failed test summary (DEC-075), it gives the reason.
- Tests cover each source alone, both with different times, both in the same second, and a pass in the other source. A command that passed later is not shown as failing, also when it failed before a take-over and passed in the new worktree.
- Without local records, as in a clone on another machine, a line says that none are here and that local records do not travel. It does not say that nothing failed. A failed check that was shared in the task file is still shown as such.
- Only the command text is shown, masked as in a capture, never its output. The rules for private tasks stay: a failure of another, private task does not name that task.
- `task standby` with the scratchpad of KI-001 keeps the note, or refuses and says why; after `task resume` the note is in the scratchpad, or the output names the file that holds it.
- A failure captured in one worktree is listed in another one with its label. Records of 1.4.0 stay readable; one without a known worktree is shown as such.
- A private changed file appears only in a count.
- KI-001 and KI-011 are removed with `lliki issues resolve`.

# Validation

`tests/test_worktree_handover.py`, `tests/test_capture.py`, `tests/test_verify.py`, new tests, and the script of [[tasks/TASK-135-measure-what-an-agent-needs-to-take-over-work]].

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/core/checkpoint.py`, `src/lliki/core/lifecycle.py`, `src/lliki/core/capture.py`, `src/lliki/core/verify.py`, `src/lliki/core/completion.py`, `src/lliki/core/change.py`, `src/lliki/core/context.py`, `src/lliki/core/takeover.py`, `src/lliki/core/gitinfo.py`, `src/lliki/core/localstate.py`, `src/lliki/hooks.py`, `src/lliki/cli.py`, `EXTENSIONS.md`, `tests/`, `wiki/docs/`, `CHANGELOG.md`

# Dependencies

- [[tasks/TASK-136-show-what-is-needed-to-continue-in-plain-lliki-context]] has the view that shows this state.

## Result

`core/checkpoint.py` is the only definition of the last checkpoint (DEC-082): the commit of the last handover save, else the start commit. Plain `lliki context` lists the commits and files since then with totals, counts what a merge, a rebase, a fast forward or main brought in without listing it, and says when Git cannot tell. That also holds on a detached HEAD and during a rebase. A next action that is the default text is "not written"; a note older than a later commit or edit is marked. The last failed command comes from the captures of all worktrees and the checks of the task; a pass in either source counts for the same worktree or the same task.

Also corrected: absolute paths in messages about damaged evidence, capture and check records and unreadable task files; the fixed text for unreadable checks in the Markdown export; deeply nested JSON; a folder in place of a record.

Deliberate limits: a failure of another task in another worktree is only counted. Within one second the capture wins; an edit counts as later than the note after two seconds. Files outside the allowed paths: `fsutil.py`, `evidence.py`, `contextexport.py` (path leaks), `wiki/decisions.md`, `wiki/lessons_learned.md`.

Measured with `tests/bench_handover.py --profile context-view`, tokens as characters / 4, before and after: normal 2182.2 and 2196.8; large 4775.8 and 4790.2; stopped before the note 2155.5 and 2168.2; linked worktree 2250.0 and 2260.8; clone 2153.0 and 2172.5. Against 1.4.0 that is +23.8, +72.4, +6.0, -7.4 and -15.0.

Corrections after the review of eb3f59b: the age of a note survives a save and a take-over, and a deleted file can make it old; a capture record without one of its keys, with a wrong type or with values that do not fit together is damaged; one line names where each `[cut]` text is in full, and that command shows it; `task standby` and `task resume` name saved texts without the absolute path (the JSON keys `handover.kept` and `handover.others` of 1.4.0 keep theirs); a note with the ID line only is not called nameless; a folder outside the repository is not named; counts over 2000 commits say "at least"; another worktree is named by its relative path.

Corrections after the second review (`f0ae18c` and the commit after it, rebased on TASK-149): the age of a note is judged by every later commit since the task started, whoever made it, also one on main and a merge. Without a start commit the commits count from the first one that has the task file, also on a branch; when no commit has it, the view says that the start is unknown. It never says that main left main. The token numbers did not change.

- Resolved KI-001: A scratchpad without its `## Task` file line is not recognised as active (standby and block save the note by its ID line or refuse; resume names the file)
- Resolved KI-011: A failure kept by `lliki capture` is not visible in another worktree (lliki capture lists every worktree of the clone with its folder name)

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_capture.py`: passed, 22 tests at `6f557311caab` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_verify.py`: passed, 38 tests at `6f557311caab` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_takeover_view.py`: passed, 32 tests at `6f557311caab` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_worktree_handover.py`: passed, 49 tests at `6f557311caab` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_checkpoint.py`: passed, 72 tests at `6f557311caab` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_damaged_check_records.py`: passed, 7 tests at `6f557311caab` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_handover_benchmark.py`: passed, 21 tests at `6f557311caab` (2027-01-01)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `9f80b9b20b69` to `6f557311caab`
- Files changed: 21, fingerprint `c4fb72f996a2`
  - `CHANGELOG.md` @ `0000c0f3eecb`
  - `EXTENSIONS.md` @ `cfeeac04d23d`
  - `src/lliki/cli.py` @ `027c09f8d4e5`
  - `src/lliki/core/capture.py` @ `73c5bcf611ad`
  - `src/lliki/core/checkpoint.py` @ `fe6570ec7154`
  - `src/lliki/core/contextexport.py` @ `388d438c4b74`
  - `src/lliki/core/evidence.py` @ `22d60d2ae9cf`
  - `src/lliki/core/fsutil.py` @ `0c843ecebb6c`
  - `src/lliki/core/lifecycle.py` @ `e33293a98605`
  - `src/lliki/core/localstate.py` @ `2490aea09fba`
  - `src/lliki/core/takeover.py` @ `e367800503ce`
  - `src/lliki/core/verify.py` @ `96326e86fc7b`
  - `tests/test_checkpoint.py` @ `aec169419ce6`
  - `tests/test_damaged_check_records.py` @ `49c3eb9fc2d6`
  - `tests/test_regular_files.py` @ `0332259c0bdb`
  - `tests/test_takeover_view.py` @ `3c032014f383`
  - `tests/test_worktree_handover.py` @ `0806e06d4978`
  - `wiki/docs/BENCHMARKS.md` @ `49818a61be52`
  - `wiki/docs/CAPTURE.md` @ `91384d3b1b99`
  - `wiki/docs/COMMANDS.md` @ `4ee63bcf4dc7`
  - `wiki/docs/TASK_CONTINUITY.md` @ `673a2681036b`
- Checks: 7 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI; no agent session ran with the new view; the full suite ran on Python 3.14 only, 58 affected modules on 3.9.
<!-- lliki:managed:end id=task-completion -->
