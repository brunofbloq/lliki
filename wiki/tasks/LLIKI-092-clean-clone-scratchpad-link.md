---
id: LLIKI-092
type: task
title: Keep generated task index valid in clean clones without local scratchpad
status: completed
priority: high
created: 2026-12-19
updated: 2026-12-19
tags: ["index", "clean-clone", "functional-gap"]
---
# LLIKI-092: Clean-clone scratchpad index link

## Goal

Ensure a fresh clone passes strict doctor and index consistency checks when
the intentionally ignored local scratchpad is absent.

## Exact Gap

At commit `1d435f8`, a clean `git clone --no-local` produces no
`wiki/tasks/scratchpad.md`, but the tracked tasks index contains
`[[tasks/scratchpad|Agent Scratchpad]]`. `doctor --strict` exits 2 with
missing-file, missing-scratchpad, stale-index and broken-link warnings;
`index --check` exits 1 with stale and broken-link findings.

## Acceptance Criteria

- A clean clone with no ignored scratchpad has no broken tracked link and
  `doctor --strict` plus `index --check` succeed according to documented
  behavior.
- Local scratchpad creation and current-task routing still work in initialized
  working repositories.
- Index generation remains deterministic and does not commit private/local
  handover content.

## Expected Evidence

- `git clone --no-local` fixture followed by exact doctor/index exit codes.
- Regression checks for scratchpad present, absent, and active-task routing.
- Updated generated-index behavior and passing full test suite.

## Result

Completed 2026-12-19 ([[decisions#DEC-038: The Tracked Tasks Index Never Links the Ignored Scratchpad; An Absent Ignored Scratchpad Is Not a Doctor Finding|DEC-038]]).
The generated tasks index no longer links the gitignored scratchpad, so its
bytes do not depend on the file's presence. `doctor` reports `missing-file` /
`missing-scratchpad` only when the scratchpad is absent and not covered by the
`.gitignore` entry. Scratchpad creation (`init`/`update`) and `Current Task`
routing from the local scratchpad are unchanged. The example CI workflow lost
its placeholder-scratchpad step. Residual: `Current Task` is still derived from
the local scratchpad, so an index committed while a task is active is stale in
a clean clone; resetting the scratchpad at task completion keeps it consistent.

## Validation

`tests/test_clean_clone_scratchpad.py` covers scratchpad present, absent,
active-task routing, `update` recreation, doctor with/without ignore entry and a
real `git clone --no-local` fixture (`doctor --strict` and `index --check` both
exit 0). A `git clone --no-local` of the follow-up branch (no
`scratchpad.md`) gave `doctor --strict` exit 0 and `index --check` exit 0. Full
suite: 540 tests, OK, 1 skipped.
