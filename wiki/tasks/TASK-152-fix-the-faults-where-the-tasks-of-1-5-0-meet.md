---
id: "TASK-152"
type: task
title: "Fix the faults where the tasks of 1.5.0 meet"
status: completed
priority: high
created: "2027-01-01"
updated: "2027-01-01"
tags: []
base_commit: "7b116f9"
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

Numbers: the output of `lliki context` has the same size. Reading the task file adds 3.5 tokens in five of the six repositories of the bench, for the folder in two shared lines. All six stay below 1.4.0: normal 2104.5 against 2173.0, large 4694.5 against 4717.8.

For a user of 1.4.0: captures with a masked part that 1.4.0 wrote are joined with nothing, so they are dropped by hand.

After the first review, six variants were corrected as general rules, with tables of cases in `tests/test_masking.py` and `tests/test_meeting_points.py`:

- A value is masked up to the end of its word, and the whole name of an option decides (`core/masking.py`). In text, a value without a clear end is masked to the end. Home folders go up to the next separator.
- A shown command in which a secret or a home folder was replaced joins nothing. Only the record that wrote a failed line replaces it.
- The rule of the same second holds for `task verify run` and `rerun` too. A quick repeat waits for the next second, so only a hook can still need one more run.
- One function reads every time in both stores. A time that is not exact, or a mark that does not fit, is damage. So are a negative length of a run and a hash of another form.

Full suite after these corrections, split by module: 87 modules and 1918 tests, green on Python 3.14 and on 3.9. The handover numbers did not change.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_masking.py`: passed, 11 tests at `f6307410675e` (2027-01-01) in `.`
- `python3 -m unittest discover -s tests -p test_meeting_points.py`: passed, 41 tests at `f6307410675e` (2027-01-01) in `.`
- `python3 -m unittest discover -s tests -p test_verify.py`: passed, 38 tests at `f6307410675e` (2027-01-01) in `.`
- `python3 -m unittest discover -s tests -p test_capture.py`: passed, 22 tests at `f6307410675e` (2027-01-01) in `.`
- `python3 -m unittest discover -s tests -p test_checkpoint.py`: passed, 72 tests at `f6307410675e` (2027-01-01) in `.`
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `7b116f9d5d96` to `f6307410675e`
- Files changed: 41, fingerprint `ba9186527de9`
  - `CHANGELOG.md` @ `84340eeed98f`
  - `src/lliki/cli.py` @ `e58da872c3a2`
  - `src/lliki/core/append.py` @ `17bf9fe8dda7`
  - `src/lliki/core/capture.py` @ `f3f102384a1f`
  - `src/lliki/core/change.py` @ `957fd04af015`
  - `src/lliki/core/changesummary.py` @ `7721603592f6`
  - `src/lliki/core/checkpoint.py` @ `91bf1cdf9bd2`
  - `src/lliki/core/completion.py` @ `22d00f02326d`
  - `src/lliki/core/context.py` @ `29d29e2ddeaa`
  - `src/lliki/core/contextexport.py` @ `b17e8ed84eb6`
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
  - `src/lliki/core/masking.py` @ `b106b1a2ffb4`
  - `src/lliki/core/notes.py` @ `c5098b6d721d`
  - `src/lliki/core/overview.py` @ `49ac5db42c9b`
  - `src/lliki/core/takeover.py` @ `2099f5c8830d`
  - `src/lliki/core/taskids.py` @ `20bcefc52959`
  - `src/lliki/core/tasks.py` @ `988373df2473`
  - `src/lliki/core/verify.py` @ `7fd61aeb6613`
  - `tests/test_capture.py` @ `610ef8126df7`
  - `tests/test_checkpoint.py` @ `3b12bfec66e4`
  - and 11 more (`git diff --stat 7b116f9d5d96 f6307410675e`)
- Checks: 5 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI; no agent session ran with these changes.
<!-- lliki:managed:end id=task-completion -->
