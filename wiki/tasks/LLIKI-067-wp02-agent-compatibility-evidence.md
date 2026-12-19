---
id: LLIKI-067
type: task
title: WP02 - Validate agent compatibility claims
status: planned
priority: normal
created: 2026-12-19
updated: 2026-12-19
baseline_commit: e08244b30a2f2a9c1183946975d6ed95c326fd1f
tags: ["wp02", "agents", "compatibility"]
---
# LLIKI-067: WP02 - Validate agent compatibility claims

## Goal

Validate the published agent compatibility tiers and adapter behavior against
authoritative harness documentation rather than relying only on Lliki's own
selection logic and tests.

## Exact Gap Found

The implementation and tests classify Claude Code and Gemini as adapter
targets and several other targets as native `AGENTS.md` readers. The
repository-local tests verify selection, generated files, and aliases, but do
not include external compatibility evidence for the roadmap's P0/P1/P2
targets. The roadmap explicitly says published adapter compatibility must be
validated rather than assumed. This local-only verification could not consult
external harness documentation or run each harness.

## Scope

- Check the current authoritative documentation for Claude Code, Codex,
  GitHub Copilot, Cursor, OpenCode, Gemini CLI, JetBrains AI/Junie, Pi, and
  Hermes against the claims Lliki publishes.
- Distinguish documented native support from adapter-based support and
  unknown behavior.
- Correct compatibility claims or selection behavior that the evidence does
  not support.
- Record source/version evidence and the validation method.

## Acceptance Criteria

- Every published P0/P1/P2 compatibility claim has attributable evidence or is
  clearly marked unsupported/unknown.
- Adapter generation and removal are checked against the documented harness
  contract.
- Tests cover the compatibility distinctions without presenting unverified
  assumptions as confirmed behavior.

## Expected Evidence

- A compatibility table with authoritative documentation references and
  versions or review dates.
- Focused tests for each changed claim or behavior.
- Full unittest, compileall, and template validation results.
