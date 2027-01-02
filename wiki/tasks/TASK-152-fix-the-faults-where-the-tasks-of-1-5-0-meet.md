---
id: "TASK-152"
type: task
title: "Fix the faults where the tasks of 1.5.0 meet"
status: completed
priority: high
created: "2027-01-01"
updated: "2027-01-01"
tags: []
base_commit: "79f65ce"
completed: "2027-01-01"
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

All eight faults are fixed, and each has tests in `tests/test_meeting_points.py`. The rules are in DEC-086.

- **1 Numbers:** two checks with one number are damage. Every reader says so and no command writes the file.
- **2 Display:** `capture.shown` is the only function that prints a stored command. `task verify run`, `status` and `rerun` still show the whole command, because that is where a person reads what `rerun --yes` will run.
- **3 Folders:** shared lines name their folder. A failed line of 1.4.0 without a folder stays until its own record replaces it.
- **4 Masked parts:** a capture keeps the masked text and a slow hash with a random salt of the clone. Two secrets are two commands.
- **5 Order:** a pass counts only when its run began in a later second than the failure. A failure recorded while the same check ran stays.
- **6 Shallow clones:** the files of the commit at the cut are not listed, and the page names `git fetch --unshallow`.
- **7 Unreadable stores:** only a missing file means that nothing was recorded. A Git that does not answer is exit 2.
- **8 Endings:** `fsutil.is_markdown` is the only test for a Markdown name.

The search for the same pattern also found: a list of known issues, a handover save and an untracked file that could not be read were taken for empty or left out, and a secret with spaces was masked only in part.

After the rebase on TASK-141 two points were added: the summary names the folder of a linked check, and a `--for` link given to a run whose pass is not stored is kept.

Numbers: the output of `lliki context` has the same size. All six handovers stay below 1.4.0 (`wiki/docs/BENCHMARKS.md`).

For a user of 1.4.0: captures with a masked part that 1.4.0 wrote are joined with nothing, so they are dropped by hand.

After the first review, six variants were corrected as general rules, with tables of cases in `tests/test_masking.py` and `tests/test_meeting_points.py`:

- A value is masked up to the end of its word, and the whole name of an option decides (`core/masking.py`). In text, a value without a clear end is masked to the end. Home folders go up to the next separator.
- A shown command in which a secret or a home folder was replaced joins nothing. Only the record that wrote a failed line replaces it.
- The rule of the same second holds for `task verify run` and `rerun` too. A quick repeat waits for the next second, so only a hook can still need one more run.
- One function reads every time in both stores. A time that is not exact, or a mark that does not fit, is damage. So are a negative length of a run and a hash of another form.

Full suite after these corrections, split by module: 87 modules and 1918 tests, green on Python 3.14 and on 3.9. The handover numbers did not change.

After the second review:

- Each shared line carries a random id that the record of its check keeps, also after a run without `--shared`. A failed line goes only with that id, or when folder and command are the same and nothing in the command was replaced. A line of 1.4.0 that failed stays, and `verify run` says how to remove it. `shared` now means that the line was written, `share` that it was asked for.
- The option before a value decides first (a header, a login), then the name, then the text. Every pair of rules is in a test.
- One table for each store holds the order of its times, and one function reads it.
- A pass whose failure has a time in the future names the way out, also when the other tool recorded the failure.
- No cut of a long command splits `[masked]`. Commands are always masked before they are cut.
- `tests/test_histories.py` plays random histories against a plain model. It finds six faults that were planted to test it. 600 histories (seeds 1, 1001, 2001 and 3001, 150 each) found no fault in lliki. One difference came from the test itself, which replaced `time.sleep` for the whole process; that is corrected.

Full suite, split by module: 88 modules and 1932 tests, green on Python 3.14 and on 3.9. The task file with two shared lines costs 10 tokens more than before this task; all six handovers stay below 1.4.0.

After the third review, two simpler rules took the place of the special cases:

- **Lines:** `verify.belongs` says whose line it is: its id and its whole text must be what this record published. Reading and writing use it, and every other line is shown with its result. A pass also removes the failed lines of the same command and folder that were in the file when its run began, from any clone. A line that somebody edited stays and is named.
- **Masking:** each rule reads the complete word and says from where to where it would mask; the union is masked. The output of commands follows the same rule. A word with spaces is also read as a command, as after `ssh HOST`. Every pair of rules is in a generated test, in both orders.
- **Clock:** the new random test found that a failure recorded after the clock was set back was hidden by an older pass with a later time. A failure now never gets a time before a recorded pass.
- **A run that is not the latest any more** when it writes its line writes none, and says so. Found by reading the code.
- `tests/test_histories.py` gives each run an identity and plays two worktrees and two other clones, with copied, edited, deleted and doubled lines, lines of 1.4.0 and a clock that goes back. 600 histories (seeds 1, 1001, 2001 and 3001, 150 each) agree with the model. Of twelve planted faults, with the four of the review among them, the twelve histories of the suite find eleven; the other one needs more histories.

Full suite, split by module: 88 modules and 1940 tests, green on Python 3.14 and on 3.9. One new test needed a correction for 3.9, and its module ran again on both. The handover numbers are the same as after the second review.

After the fourth review, again one rule instead of cases in each of three places:

- **Order:** inside one record store no clock decides. Each stored result has a number of the store, a run remembers the numbers when it begins, and its pass clears only failures up to them. The waiting for the next second, the rules for a time in the future and for a clock that was set back, and the table of times are gone.
- **Writing a line:** the lines that go are replaced in place, and every other byte of the section stays. With a damaged or doubled marker nothing is written. A line about a check in an unknown form is shown as "a line that cannot be read" in the context, the summary and their JSON (`readable`).
- **Short options in one word:** a `u` or an `H` anywhere before the first colon is enough, without a list of letters. The exception for containers holds only for its exact forms.
- `tests/test_histories.py` now knows each byte of the task files, gives each place its own clock, and lets a second run begin, end, or end later in the middle of another one. Any character of the section can change. It found two more faults: two lines joined by a deleted line end were read as one passed line, and the summary left the unreadable lines out of its list. Both are fixed and have a test.
- 600 histories (150 each from seeds 4001, 4151, 4301 and 4451) agree with the model. Eleven faults were planted, with the three of the review among them, one of these in three places. The twelve histories of the suite find nine, all of the review included. One more is found at history 16. The last one, joined lines, was not found in 40 histories of the final version; it has a test of its own.

Full suite, split by module: 88 modules and 1941 tests, green on Python 3.14 and on 3.9. The handover numbers are the same as before.

After the fifth review:

- **Which failure a pass closes:** each stored result has its own random id, also when the same check fails again. A run remembers the ids of the failures that are there when it begins and closes no other one. The counter of the fourth round is gone: a store that comes back from a copy could give its numbers again. An order is left only to choose what is shown last.
- **Reported passes:** a hook or `capture record` does not say when its run began, so its pass closes nothing. The entry stays failing and says that a pass was reported and the order is not known, in the list, the summary, the context and their JSON (`pass_reported`). Such entries come after the surely open ones.
- **Lines of the task file:** a line is read only when writing again what was read gives the same line. A result with other words is "a line that cannot be read" and is never removed. Why a program did not start is no longer written into the line, since that text can hold a path.
- Counts, numbers and exit codes of both stores are whole numbers, and `false` or `0.0` is damage.
- `tests/test_histories.py` also tells results of hooks late and in another order, puts copies of a store back or removes it during a run, gives failures another id or none, and adds words to results.
- The histories found one more difference: with a lone carriage return before a line, the context read it and the summary did not. Both read the same text now.
- 600 histories (150 each from seeds 6001, 6151, 6301 and 6451) agree with the model. Twelve faults were planted, with the three of the review among them, and the twelve histories of the suite find all of them.

Full suite, split by module: 88 modules and 1948 tests on Python 3.14 and on 3.9. One test of another module still expected that a reported pass closes a failure; it was corrected, got a second one beside it, and the two changed modules ran again on both versions. The handover numbers are the same as before.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_histories.py`: passed, 1 test at `2ccd036ce957` (2027-01-01) in `.`, id ca2cc8fd
- `python3 -m unittest discover -s tests -p test_masking.py`: passed, 16 tests at `2ccd036ce957` (2027-01-01) in `.`, id b71b6d63
- `python3 -m unittest discover -s tests -p test_meeting_points.py`: passed, 56 tests at `2ccd036ce957` (2027-01-01) in `.`, id 7fa51cef
- `python3 -m unittest discover -s tests -p test_checkpoint.py`: passed, 72 tests at `2ccd036ce957` (2027-01-01) in `.`, id 5d7b698f
- `python3 -m unittest discover -s tests -p test_verify.py`: passed, 38 tests at `2ccd036ce957` (2027-01-01) in `.`, id e233011b
- `python3 -m unittest discover -s tests -p test_capture.py`: passed, 23 tests at `2ccd036ce957` (2027-01-01) in `.`, id 1a1fb3d8
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `79f65ce0771a` to `84f869f010c2`
- Files changed: 45, fingerprint `fa702439b3d7`
  - `CHANGELOG.md` @ `4c70ba7ad820`
  - `EXTENSIONS.md` @ `c3020a6fa3cd`
  - `src/lliki/cli.py` @ `2b9bf1582204`
  - `src/lliki/core/append.py` @ `17bf9fe8dda7`
  - `src/lliki/core/capture.py` @ `52ebb0b44f6f`
  - `src/lliki/core/change.py` @ `957fd04af015`
  - `src/lliki/core/changesummary.py` @ `814247d89c7a`
  - `src/lliki/core/checkpoint.py` @ `91bf1cdf9bd2`
  - `src/lliki/core/completion.py` @ `22d00f02326d`
  - `src/lliki/core/context.py` @ `29d29e2ddeaa`
  - `src/lliki/core/contextexport.py` @ `33b4ef30a238`
  - `src/lliki/core/doctemplates.py` @ `69b40e758425`
  - `src/lliki/core/doctor.py` @ `dd3f38ca3cf8`
  - `src/lliki/core/evidence.py` @ `a72689419f2d`
  - `src/lliki/core/fsutil.py` @ `c0064dd2b461`
  - `src/lliki/core/gitinfo.py` @ `3cf9a7b579d1`
  - `src/lliki/core/indexing.py` @ `58a7ee3e3c0e`
  - `src/lliki/core/issues.py` @ `07cddeee02d6`
  - `src/lliki/core/knowledge.py` @ `149296b52004`
  - `src/lliki/core/lifecycle.py` @ `3749f5804161`
  - `src/lliki/core/links.py` @ `14b4378fa401`
  - `src/lliki/core/localstate.py` @ `c44f8fbf61cc`
  - `src/lliki/core/masking.py` @ `1c974cf5e15d`
  - `src/lliki/core/notes.py` @ `c5098b6d721d`
  - `src/lliki/core/overview.py` @ `3bfb9db64408`
  - `src/lliki/core/takeover.py` @ `5c2fe3f1f418`
  - `src/lliki/core/taskids.py` @ `20bcefc52959`
  - `src/lliki/core/tasks.py` @ `988373df2473`
  - `src/lliki/core/testoutput.py` @ `aa9fd795d760`
  - `src/lliki/core/verify.py` @ `d1be22635eee`
  - and 15 more (`git diff --stat 79f65ce0771a 84f869f010c2`)
- Checks: 6 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI; no agent session ran with these changes.
<!-- lliki:managed:end id=task-completion -->
