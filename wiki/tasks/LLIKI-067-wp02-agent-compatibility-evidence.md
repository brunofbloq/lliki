---
id: LLIKI-067
type: task
title: WP02 - Validate agent compatibility claims
status: completed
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

## Result

Evidence review dated 2026-12-19 (vendor documentation pages fetched and read;
no harness executed). The compatibility table, with source URLs, tiers and
Needs-validation items, is in `wiki/docs/AGENT_INTEGRATIONS.md` (rewritten; it
also referenced a stale `wiki/index.md`).

Claims confirmed: Codex, Cursor, OpenCode, Pi, JetBrains Junie (CLI and AI
Assistant agent table) read `AGENTS.md`; Claude Code reads `CLAUDE.md`; Gemini
CLI needs `GEMINI.md` or `context.fileName` and supports `@file.md` imports
(matches the generated `@./AGENTS.md` adapter); `.aiassistant/rules` is a
separate JetBrains mechanism.

Claims contradicted or refined, and the change made:

- GitHub Copilot: `AGENTS.md` is documented only for cloud agent, Copilot CLI
  and VS Code chat; other chat surfaces use `.github/copilot-instructions.md`.
  Lliki no longer lists Copilot as a universal native reader: new
  `PARTIAL_NATIVE` in `core/agents.py`, `support: partial` in
  `integration status --json`, accurate notes in status/install/help/init
  prompt, and a manual-copy proposal when `.github/copilot-instructions.md`
  exists. Selection is unchanged (AGENTS.md only; the Copilot file is never
  generated or modified). Whether to generate it is left as a product decision.
- Claude Code: `AGENTS.md` is read directly only on v2.1.277+ and only when no
  `CLAUDE.md` exists. The note now says so and the unmanaged-`CLAUDE.md`
  proposal explains Claude will not see the lliki contract.
- Hermes: loads one project context type, first match wins, so `.hermes.md`
  hides `AGENTS.md`; notes and proposal updated. The adapter already carries
  the full contract.
- Gemini proposal now states `context.fileName` is needed to read `AGENTS.md`.
- Unverified (marked Unknown/Needs validation in the doc): any runtime
  behavior, Junie IDE plugin page, Pi hosted docs (README of
  `@earendil-works/pi-coding-agent` 0.83.0 used), OpenCode latest docs set
  (v1 pages used), Cursor page naming inconsistencies.

## Validation

- New `tests/test_agent_compatibility_evidence.py` (13 tests): table covers all
  ten targets with tier, https source and review date; unknown items listed;
  doc tiers match `CONTRACTS`/`NATIVE_READERS`/`PARTIAL_NATIVE`; only Copilot is
  partial; status/install/help text does not overclaim; Copilot selection
  writes only `AGENTS.md` and leaves a user `.github/copilot-instructions.md`
  byte-identical through init and update; proposals for unmanaged
  `CLAUDE.md`/`GEMINI.md`; adapter templates (full contract for Claude/Hermes,
  documented import for Gemini); generation/removal preserve user content and
  leave `AGENTS.md`.
- `python -m unittest discover -s tests`: 257 tests OK (1 skipped).
- `python -m compileall -q src` OK; `lliki templates validate`: pack valid.
  `src/lliki/templates/` was not modified.
- Not run: any agent harness; re-review of the sources after 2026-12-19.
