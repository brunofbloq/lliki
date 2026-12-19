---
id: LLIKI-090
type: task
title: Support or explicitly scope last-session import for every supported agent
status: completed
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

## Result

Completed by documentation 2026-12-19 (user decision: "document source-only for
now", [[decisions#DEC-039: Session `--last` Stays Claude-Only; Other Agents Are Documented as Source-Only|DEC-039]]).
Claude `--last` is supported; Codex, OpenCode, Pi and Hermes require `--source`
or `sessions.source_overrides.<agent>`; OpenCode and Hermes SQLite databases are
refused. No `--last` was implemented for the other agents. The CLI refusal now
says "`<agent>` is source-only (only Claude Code supports --last)", and
`wiki/docs/SESSION_IMPORT.md` and the README carry the support matrix. Enabling
`--last` later needs per-agent validation (verified storage, content-free
repository match, synthetic fixtures).

## Validation

`tests/test_wp06_session_import.py` asserts the refusal text, exit code 2 and an
unchanged destination for all four agents. Synthetic fixtures only; no real
agent session was read. Full-suite results: see final validation in the
follow-up commit history.
