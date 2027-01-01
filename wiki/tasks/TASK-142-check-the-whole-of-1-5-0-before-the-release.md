---
id: "TASK-142"
type: task
title: "Check the whole of 1.5.0 before the release"
status: active
priority: normal
created: "2026-12-31"
updated: "2027-01-01"
tags: []
base_commit: "1f1a74f87088"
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
