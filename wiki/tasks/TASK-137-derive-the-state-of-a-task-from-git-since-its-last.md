---
id: "TASK-137"
type: task
title: "Derive the state of a task from Git since its last checkpoint"
status: planned
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
---

# Goal

Say what happened since the last note, from Git and local records, so that a forgotten or old note does not mislead.

# Context

- KI-001: without the `- **File:**` line of the scratchpad, `task standby` saves nothing and does not say so. `task resume` then replaces the text and warns; the note survives only in a local `orphan-*.json` snapshot.
- KI-011: `lliki capture` keeps one file per worktree in the common Git directory. Its name is a hash of the path and the file does not hold the path, so an old record can be labelled only when the path of an existing worktree gives the same hash.
- `task start` writes `base_commit`. That commit alone does not separate the work: TASK-128 was rebased, its `base_commit` is still an ancestor, and the 72 files since then include other tasks. Its own part is 17 files.
- File times are a hint, no proof (DEC-067).

# Scope

- One definition, in one place, of "last checkpoint": the last handover save of the task, else the commit where it started. [[tasks/TASK-136-show-what-is-needed-to-continue-in-plain-lliki-context]] and [[tasks/TASK-139-show-a-reviewer-only-the-work-of-the-task-and-what-no-check]] use it.
- Commits and changed files since then, limited, with total counts. Private files are counted, not named.
- A line when the next action is still the default text, and "may be older than the code" when commits or edits came later.
- The last failed command. Captures are visible in all worktrees of one clone, labelled with the worktree.

# Acceptance Criteria

- Tests cover the checkpoint after a commit, a merge of other work, a rebase onto other work, and a start commit that is gone. Files of other work are not listed as work of the task. Where Git cannot separate them, a line says so.
- The default next action and a note older than a later commit are both reported. A current note is not.
- `task standby` with the scratchpad of KI-001 keeps the note, or refuses and says why; after `task resume` the note is in the scratchpad, or the output names the file that holds it.
- A failure captured in one worktree is listed in another one with its label. Records of 1.4.0 stay readable; one without a known worktree is shown as such.
- A private changed file appears only in a count.
- KI-001 and KI-011 are removed with `lliki issues resolve`.

# Validation

`tests/test_worktree_handover.py`, `tests/test_capture.py`, new tests, and the script of [[tasks/TASK-135-measure-what-an-agent-needs-to-take-over-work]].

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/core/checkpoint.py`, `src/lliki/core/lifecycle.py`, `src/lliki/core/capture.py`, `src/lliki/core/completion.py`, `src/lliki/core/change.py`, `src/lliki/core/context.py`, `src/lliki/core/takeover.py`, `src/lliki/core/gitinfo.py`, `src/lliki/core/localstate.py`, `src/lliki/hooks.py`, `src/lliki/cli.py`, `EXTENSIONS.md`, `tests/`, `wiki/docs/`, `CHANGELOG.md`

# Dependencies

- [[tasks/TASK-136-show-what-is-needed-to-continue-in-plain-lliki-context]] has the view that shows this state.
