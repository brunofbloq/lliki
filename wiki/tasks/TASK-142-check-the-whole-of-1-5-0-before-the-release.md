---
id: "TASK-142"
type: task
title: "Check the whole of 1.5.0 before the release"
status: completed
priority: normal
created: "2026-12-31"
updated: "2027-01-01"
tags: []
base_commit: "1f1a74f87088"
completed: "2027-01-01"
---

# Goal

Show with numbers what 1.5.0 changes, and find what the single tasks could not see.

# Scope

- The script of [[tasks/TASK-135-measure-what-an-agent-needs-to-take-over-work]] on the result, next to the baseline of 1.4.0.
- Documentation, `CHANGELOG.md` and EXTENSIONS.md (contract 1.2) against the commands as they are.
- An upgrade from 1.4.0: a repository and local records made with 1.4.0, then `lliki update`.
- The whole difference between `8c7993e` and the result, read by someone who wrote little of it.

Out of scope: the version number, tag, publishing, new features, and runs with a real agent.

# Acceptance Criteria

- One table gives calls, bytes, estimated tokens and missing facts for each repository of [[tasks/TASK-135-measure-what-an-agent-needs-to-take-over-work]], before and after. Any value that got worse is named.
- By that table, a take-over needs at most 3 calls after the agent instructions are loaded, in a normal handover, after a stop before the note, and in a linked worktree. Each repository, `large-handover` included, needs no more estimated tokens than its own 1.4.0 baseline. No fact that is present in the baseline is missing.
- "Last failed command" is present in the four small repositories with local records: normal handover, stop before the note, linked worktree, and review of a finished task. The clone has the line that local records do not travel instead.
- After a stop before the note, next action and blocker cannot be known: the view says "not written" and shows what Git and the records know. The table names them so, not as present.
- After the upgrade from 1.4.0, `lliki check` reports no new error; the saved handover, recorded checks and captures are still readable; text outside managed sections is unchanged.
- After the upgrade, `lliki check`, `lliki index` and `lliki append` with their options still work with the exit codes of 1.4.0. Their output differs only as TASK-149 and TASK-150 state. A hook and a CI file of 1.4.0 that call `lliki check --strict` give the same result.
- Every command named in the documents that changed since `8c7993e` exists, and each example was run or is listed as not run.
- The changelog has an entry for each change that a user can see.
- `wiki/tasks/known-issues.md` no longer lists the issues that TASK-137, TASK-139, TASK-143 and TASK-144 fix. Each has a "Resolved" line in its task. New problems are listed with steps to reproduce.
- The review names the commit range it read. Each finding is fixed or listed with a reason.
- The full test suite passes on Python 3.14, the affected tests on 3.9, and `lliki check --strict` in a clean clone.

# Validation

The commands above. What was not run here, such as Windows, macOS and hosted CI, is stated with `--not-verified`.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Dependencies

- All other tasks of 1.5.0: [[tasks/TASK-135-measure-what-an-agent-needs-to-take-over-work]], [[tasks/TASK-136-show-what-is-needed-to-continue-in-plain-lliki-context]], [[tasks/TASK-137-derive-the-state-of-a-task-from-git-since-its-last]], [[tasks/TASK-138-name-lliki-context-as-the-first-call-in-the-agent]], [[tasks/TASK-139-show-a-reviewer-only-the-work-of-the-task-and-what-no-check]], [[tasks/TASK-140-shorten-the-task-export-and-say-what-it-leaves-out]], [[tasks/TASK-141-link-acceptance-criteria-to-recorded-checks]], [[tasks/TASK-143-refuse-files-that-are-not-regular-instead-of-waiting-for]], [[tasks/TASK-144-recognise-supersession-sentences-and-credit-the-right]], [[tasks/TASK-145-report-relative-markdown-links-whose-target-does-not-exist]], [[tasks/TASK-146-replace-personal-names-in-example-paths]], [[tasks/TASK-147-show-the-logo-and-a-short-status-on-plain-lliki]], [[tasks/TASK-148-treat-ctrl-d-at-a-question-like-ctrl-c]], [[tasks/TASK-149-fold-index-into-status-and-append-into-doc]], [[tasks/TASK-150-rename-check-to-status-and-show-the-short-status-in-it]].

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_agent_context_contract.py`: passed, 19 tests at `726fcad8760c` (2027-01-01) in `.`, id 02fbccfa
- `python3 -m unittest discover -s tests -p test_first_use_guide.py`: passed, 10 tests at `726fcad8760c` (2027-01-01) in `.`, id f609dbc6
- `python3 -m unittest discover -s tests -p test_onboarding_examples.py`: passed, 11 tests at `726fcad8760c` (2027-01-01) in `.`, id 910ce5c8
<!-- lliki:managed:end id=task-checks -->

## Result

Release candidate of 1.5.0. The code is that of `1f1a74f`; this task changed only documents and records. No release blocker was found.

| Repository | Calls 1.4.0 | Calls 1.5.0 | Tokens (~) 1.4.0 | Tokens (~) 1.5.0 | Difference | Facts lost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `normal-handover` | 7 | 4 | 2173.0 | 2117.2 | -55.8 | 0 |
| `large-handover` | 7 | 4 | 4717.8 | 4700.8 | -17.0 | 0 |
| `stopped-before-note` | 7 | 4 | 2162.2 | 2088.8 | -73.4 | 0 |
| `linked-worktree` | 8 | 4 | 2268.2 | 2181.2 | -87.0 | 0 |
| `clone-other-machine` | 8 | 4 | 2187.5 | 2093.0 | -94.5 | 0 |
| `review-finished-task` | 6 | 5 | 2292.2 | 2259.2 | -33.0 | 0 |

- Measured with `tests/bench_handover.py` at `1f1a74f` and `45cb984`; tokens are characters / 4, no agent ran. The calls include the agent instructions, so a take-over needs 3 after them. No value is worse than 1.4.0. The last failed command is shown in the five repositories with local records; in the clone it is missing, because local records do not travel. After a stop before the note, next action and blocker are "not written".
- Full suite at `1f1a74f`, 91 modules, 2014 tests, 4 skipped, without a failure: Python 3.14, Python 3.9, and 3.14 with LLIKI_NO_INPUT, LLIKI_AGENT and LLIKI_NO_BANNER set. With a clock 40 days ahead 89 modules passed; `test_checkpoint` and `test_verify` failed while only the clock was moved and not the file times, and passed when both were moved.
- Repositories made by 1.3.0 and 1.4.0: `lliki update` exits 0, `check` has no error, and the saved handover, recorded checks, captures and own text are kept. `check --strict`, `index` and `append` keep their exit codes.
- New repository, no Git, 80 and 40 columns, pipe, LLIKI_NO_BANNER: as documented. Ctrl+D at each question of `init` and `task new --template` exits 130 and writes nothing; `templates sync` asked nothing here, its questions are covered by `test_cancel_on_eof`.
- Of 403 command texts in the documents, 278 were run in throwaway repositories and the others (placeholders, alternatives, prose) had their command and options compared with the parser. Two old faults were corrected: the order of options in CONFIGURATION.md and `lliki hook` in project-overview.md.
- Package build and `twine check` passed in a temporary folder; nothing was uploaded.
- KI-001, KI-004, KI-005, KI-010 and KI-011 were resolved by their tasks before. KI-012 to KI-025 are new entries; the open findings of the last reviews are among them by decision of the user. Parked corrections, not reviewed and not merged: `v150/152-parked`, `v150/155-stale-handover`.
- Another agent read `8c7993e..4a60c89` and `4a60c89..7b116f9` completely; TASK-152 to TASK-154 fix what it found. The commits after that, up to `a97d1d1` and `e28d340`, were read in the reviews of those tasks; the last corrections of TASK-153 after `e28d340` were not read again.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `1f1a74f87088` to `726fcad8760c`
- Files changed: 3, fingerprint `104d32f3f6ee`
  - `CHANGELOG.md` @ `17be86d20378`
  - `wiki/docs/CONFIGURATION.md` @ `974d6cb637df`
  - `wiki/docs/project-overview.md` @ `d0620b7726fc`
- Checks: 3 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI; the PowerShell examples; a run with a real agent.
<!-- lliki:managed:end id=task-completion -->
