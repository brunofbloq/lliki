---
id: LLIKI-090
type: task
title: Support or explicitly scope last-session import for every supported agent
status: planned
priority: normal
created: 2026-12-19
updated: 2026-12-19
tags: ["sessions", "functional-gap", "v0.6"]
---
# LLIKI-090: Session last-session import coverage

## Goal

Resolve the gap between the requested local-session copy workflow for Claude,
Codex, OpenCode, Pi and Hermes and the current Claude-only `--last` support.

## Exact Gap

Synthetic `--source` imports work for all five agents, but `sessions import
--agent <codex|opencode|pi|hermes> --last` refuses and requires an explicit
source or configured override. The tested implementation documents the same
limitation.

## Acceptance Criteria

- Verify reliable per-agent storage and repository matching before enabling
  `--last`; otherwise explicitly document source-only behavior against the
  user requirement.
- Each supported mode selects only a session belonging to the current repo,
  or fails clearly without modifying the destination.
- Preserve byte identity, private-by-default handling, conflict refusal,
  dry-run safety and symlink refusal.

## Expected Evidence

- Synthetic fixtures for each agent verify selected session, SHA-256 identity,
  identical skip, conflict, dry-run, privacy and unsupported fallback.
- Exact CLI output and exit codes for all five `--last` invocations.
- Updated session integration documentation and passing focused/full suite.
