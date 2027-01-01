---
id: "TASK-153"
type: task
title: "Keep criteria links true when the task file changes"
status: completed
priority: high
created: "2027-01-01"
updated: "2027-01-01"
tags: []
base_commit: "a97d1d1"
completed: "2027-01-01"
---

# Goal

A link from a check to an acceptance criterion never names another text, never shows private text, and is gone when the visible text changes.

# Context

An independent read of [[tasks/TASK-141-link-acceptance-criteria-to-recorded-checks]] found three faults, each repeated before this task began:

- `task verify run --for N` read the private mark before the command and the text of criterion `N` after it. An edit during the run printed private text, or the text of another criterion as the linked one.
- The key of a criterion left out `<!-- ... -->` also inside code, so a changed code literal kept a valid link.
- A block that begins with four backticks was closed by three, so the criteria below it were not seen. About a dozen places read fenced code, each in its own way.

# Scope

The three faults, and the same patterns elsewhere: a flag that is read before the file it speaks of, and an own reading of fenced code.

Out of scope: the agent instructions, the templates and the prompts.

# Acceptance Criteria

- After a run, text and JSON take the links, the private mark and the id of the task from one reading of the task file, made after the command. No criterion text is shown when the task is private then, has another id or cannot be read.
- A criterion that changed while the command ran is a lost link, and the output says so. The number of `--for` never selects other text.
- Plain `lliki context`, `task summary` and `task verify status` take the private mark, the id and the text of a task from one reading.
- Any edit inside a criterion, also in code, of white space or in a comment, removes the link. Only the kind of line end, the tick in its box and empty lines after it do not count.
- A link that was stored with the key of TASK-141 is a lost link, not a damaged record and not a valid link.
- One scanner decides what is fenced code, by the rules of CommonMark for the character, the length, the indentation and the end of a block. Every reader of sections, headings, criteria, links and markers in `src/lliki` uses it.
- No malformed file takes more than linear time.
- The output of plain `lliki context` does not grow in the repositories of `tests/bench_handover.py`.

# Validation

A test for each reproduction, as text and JSON, with the public and the private variant; the affected modules on Python 3.14 and 3.9, the full suite on 3.14, and `lliki check --strict` in a clean clone.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- JSON may gain keys; none is removed or changes its meaning. Records of 1.3.0 and 1.4.0 stay readable.

# Allowed Paths

- `src/lliki/cli.py`
- `src/lliki/core/**`
- `tests/**`
- `wiki/docs/**`
- `wiki/tasks/**`
- `wiki/decisions.md`
- `CHANGELOG.md`
- `EXTENSIONS.md`

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_criteria_links.py`: passed, 57 tests at `2ccd036ce957` (2027-01-01) in `.`, id e82dd19d
- `python3 -m unittest discover -s tests -p test_fences.py`: passed, 8 tests at `2ccd036ce957` (2027-01-01) in `.`, id 02a5b26b
- `python3 -m unittest discover -s tests -p test_hidden_sections.py`: passed, 19 tests at `2ccd036ce957` (2027-01-01) in `.`, id 4c450f3c
- `python3 -m unittest discover -s tests -p test_verify.py`: passed, 38 tests at `2ccd036ce957` (2027-01-01) in `.`, id a6e084e0
- `python3 -m unittest discover -s tests -p test_change_summary.py`: passed, 20 tests at `2ccd036ce957` (2027-01-01) in `.`, id efa7cfbc
- `python3 -m unittest discover -s tests -p test_context_resume.py`: passed, 18 tests at `2ccd036ce957` (2027-01-01) in `.`, id 15ae58f3
- `python3 -m unittest discover -s tests -p test_takeover_view.py`: passed, 32 tests at `2ccd036ce957` (2027-01-01) in `.`, id 544923b6
<!-- lliki:managed:end id=task-checks -->

## Result

A run reads the task file again after the command, and the links, the private mark and the id come from that one reading. A criterion that changed meanwhile is a lost link; nothing is shown or shared when the file is private then, holds another task or cannot be read. Plain context, summary, export and `verify status` use one reading too (DEC-087).

- No shared line is written into the file of a private task. `shared` is true only while the file has the line that was written for the last result, unchanged (`verify.belongs` of TASK-152); `share` is the wish.
- The key of a criterion is its exact text in the file. Only the line end, the tick and empty lines after it do not count. It ends at a heading or the next item of the outer list. What lliki writes between its markers is taken out first (`patching.regions`), whatever heading it has. Keys of TASK-141, never released, are lost links.
- The scanner says which lines begin an item of an outer list, so up to three spaces before it are fine. Criteria that are written but are no list, and a heading that is indented or underlined, are named with their line and not called "none written". TASK-126 and TASK-129 have such criteria.
- `core/fences.py` is the only scanner for fenced code, code spans, comments and headings. Before the third correction, on about 290,000 random documents it differed from `markdown-it-py` in 283; of these, five examples were checked and the CommonMark reference implementation agreed with lliki in all five. After it, the items of outer lists were compared on 40,000 more, each read in two ways: 76 of the 80,000 readings differed, in the eight that were looked at by an empty or numbered bullet after an unmarked line that continues a block quote.
- `test_criteria_links.BuiltSectionTests` builds random criteria sections together with the criteria that must come out, and edits single characters: 400 in the suite, 20,000 by hand with the final version without a difference. Five planted faults, among them those of the fourth review, were found.
- `patching.regions` is the one function that says where the sections of lliki are, for all files, readers and writers. A Markdown file with a damaged or misspelled marker is not written at all: the guard is in `fsutil.atomic_write_bytes`, and commands that change several files ask for all of them first; readers show what they find there and name the lines. `tests/test_managed_regions.py` runs the writers on random whole files: 1,500 in the suite, 30,000 more by hand with the final version, and compares the whole repository after each writing command on thirteen forms of damage.
- Repositories made by 0.2.1 to 1.4.0 with their own code: `update`, `init`, `integration install`, `status --fix` and `check` give the same files and exit codes as before the change. With the markers moved in by one to three spaces the files are the same too, because an end after the same spaces as its start closes a section that ends in a list. One file is refused from two spaces on: `wiki/wiki-index.md`, where a list stands before the start marker, so the start is inside its last item.
- With TASK-152 on a97d1d1: `verify run --shared` takes the place of its section from `patching.regions` too and changes only its own line in it. On a damaged file the check runs and is recorded, and no line is written. The histories of TASK-152 expect that readers still find each failed line there: 12 in the suite, 40 more by hand.
- Left as they are: `records.scan` has its own rule for comments (a template in a log may begin anywhere), three small readers of a goal, allowed paths and a summary remove comments also in code, and block quotes are not followed.
- A fenced block that is never closed hides the headings after it. `context`, `task summary`, `task complete`, `task verify` and `lliki doctor` name the line where it opens, and `context` still shows the next action and the blocker that stand in it.
- Full suite on a3fd9df, split by module: 90 modules, 1992 tests, 4 skipped, without a failure on Python 3.14 and 3.9.
- Plain `lliki context` in `tests/bench_handover.py`: the same as before the task, and below 1.4.0 in all six repositories (2088.8 to 4700.8 tokens, was 2162.2 to 4717.8).

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `a97d1d1c8315` to `1f1a74f87088`
- Files changed: 51, fingerprint `f4157813422b`
  - `CHANGELOG.md` @ `63a9585b7c6c`
  - `EXTENSIONS.md` @ `d025406df3f7`
  - `src/lliki/cli.py` @ `201797165611`
  - `src/lliki/core/append.py` @ `ccd060e28ad4`
  - `src/lliki/core/backups.py` @ `ae87a7466db3`
  - `src/lliki/core/bootstrap.py` @ `e00f43f61d9e`
  - `src/lliki/core/changesummary.py` @ `de5e1094d980`
  - `src/lliki/core/checkpoint.py` @ `f3411ea4c2c3`
  - `src/lliki/core/cleanup.py` @ `557a72e0600a`
  - `src/lliki/core/completion.py` @ `2f1481967c60`
  - `src/lliki/core/context.py` @ `ab11760a0d47`
  - `src/lliki/core/contextexport.py` @ `7e51bffbe000`
  - `src/lliki/core/creation.py` @ `322d7a4c94ac`
  - `src/lliki/core/criteria.py` @ `f7d8b3dcac0d`
  - `src/lliki/core/docappend.py` @ `764fd82a0b70`
  - `src/lliki/core/docrefs.py` @ `4be0feebd6da`
  - `src/lliki/core/doctor.py` @ `2a01f4e51ff5`
  - `src/lliki/core/evidence.py` @ `7f17a2e8ceea`
  - `src/lliki/core/fences.py` @ `463a3a2c5038`
  - `src/lliki/core/fsutil.py` @ `a7d7d1a420ce`
  - `src/lliki/core/indexing.py` @ `b064ca0a337b`
  - `src/lliki/core/issues.py` @ `2117fbef21d7`
  - `src/lliki/core/knowledge.py` @ `032187ff46ca`
  - `src/lliki/core/lifecycle.py` @ `9f302dcce79d`
  - `src/lliki/core/links.py` @ `457bd1068b7a`
  - `src/lliki/core/notes.py` @ `daf822a99572`
  - `src/lliki/core/patching.py` @ `db02cfdadd01`
  - `src/lliki/core/readme.py` @ `dec61cdc8dec`
  - `src/lliki/core/records.py` @ `f4a1583cccba`
  - `src/lliki/core/revision.py` @ `582503383bdf`
  - and 21 more (`git diff --stat a97d1d1c8315 1f1a74f87088`)
- Checks: 4 valid, 3 outdated (see Recorded checks)
- Not verified: Windows, macOS and hosted CI; no check is linked to criterion 8, its numbers are in the result.
<!-- lliki:managed:end id=task-completion -->
