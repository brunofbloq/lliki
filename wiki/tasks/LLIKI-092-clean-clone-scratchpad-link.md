---
id: LLIKI-092
type: task
title: Keep generated task index valid in clean clones without local scratchpad
status: planned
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
