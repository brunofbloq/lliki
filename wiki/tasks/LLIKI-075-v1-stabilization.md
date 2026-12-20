---
id: LLIKI-075
type: task
title: v1.0 stabilization - compatibility, performance validation, documentation
status: planned
priority: normal
created: 2026-12-19
updated: 2026-12-20
baseline_commit: e08244b30a2f2a9c1183946975d6ed95c326fd1f
tags: ["roadmap", "v1.0", "stabilization", "compatibility", "performance", "docs"]
---
# LLIKI-075: v1.0 stabilization

## Goal

Cut a stable open-source v1.0 after all 15 features exist: compatibility
guarantees, measured performance, production-quality documentation, and a full
check of the global acceptance checklist. No new features. Target release:
**v1.0**.

## Background

Roadmap section 6 defines v1.0 as "Stabilization - All features:
compatibility guarantees, performance validation and production-quality
documentation." Section 8 (global acceptance) lists 26 criteria that have no
other single owner. Source: approved roadmap specification, supplied as a
read-only attachment, not stored in the repository. Baseline v0.4.1 (HEAD
`e08244b`).

## Dependencies and Order

- Final package. Requires v0.5 (WP01+WP02: LLIKI-054 and its sibling
  tasks), v0.6 (LLIKI-070, LLIKI-071), v0.7 (LLIKI-072), v0.8 (LLIKI-073), v0.9
  (LLIKI-074).
- Related: RELEASE-001 (public release publishing) is an independent existing
  task and is not modified here.
- Planning tag: `v1.0.0` (local marker only).

## Scope

In scope:

- Walk the section 8 checklist (architecture, compatibility, reliability and
  security, engineering governance, validation) and record per-item evidence
  or an explicit gap.
- Compatibility pass: every pre-0.5 CLI command and alias, document format and
  identifier still works; migration verified on v0.4.1-initialized repos and
  on each intermediate release's output.
- Performance validation with measurements (search, index check, context
  export, task allocation) on synthetic large wikis; only claims supported by
  measurements go into docs.
- Documentation: README, command reference, config schema, metadata
  conventions, migration guide, CI examples; `lliki --help` consistency.
- Bug fixes for gaps found by the above (small, scoped).

Out of scope:

- New features, additional agents, MCP server, semantic search, dashboards,
  dynamic plugins, competitor migration adapters (spec section 9).
- Publishing/release mechanics (RELEASE-001; tags beginning with `v` trigger
  PyPI publishing per `wiki/docs/RELEASE_PROCESS.md`).

## Constraints

- Python 3.9; zero mandatory third-party runtime dependencies; offline.
- Never claim a result that was not actually measured or run; mark unknowns
  `Needs validation`.
- Windows, Linux and macOS must be covered by automated CI validation, not
  only local runs.

## Requirements

- Evidence table for the 26 acceptance items (can live in this task's Result
  or a `wiki/docs/` page).
- Stated compatibility policy (deprecation, migration, config
  `schema_version` handling).
- Benchmark methodology and results recorded; docs reviewed for accuracy
  against implementation (`review-wiki` semantic lint).

## Primary Code Regions

- Whole package (regression/bug fixes only), `README.md`, `CHANGELOG.md`,
  `wiki/docs/`, `.github/workflows/ci.yml`, tests.

## Acceptance Criteria

(from spec section 6 and 8; keep stable)

- Compatibility guarantees documented and tested; performance claims backed by
  measurements; documentation complete for new commands, configuration and
  metadata conventions.
- All applicable section 8 criteria met with traceable evidence, or gaps
  explicitly recorded.
- Existing CI tests pass on the full matrix.

## Expected Validation Evidence

- Full CI matrix results (Windows/Linux/macOS, Python 3.9 through current).
- Migration test logs from v0.4.1 and each intermediate release.
- Benchmark outputs with environment details.
- Checklist evidence table.

## Open Questions / Needs Decision

1. Whether a separate stabilization task is wanted at all: the roadmap lists
   v1.0 as a release, not a work package; this task is optional and can be
   folded into RELEASE-001. Needs owner decision.
2. Compatibility-guarantee wording and support window (Unknown).
3. Performance targets (none stated in the spec; "claims supported by
   measurements" only).
4. Python versions to keep in CI at v1.0 (3.9 minimum is a spec constraint).

## Result

Not completed. Status note, 2026-12-20:

- Done elsewhere: every roadmap feature work package is closed in the
  repository (LLIKI-054, -060, -065 to -067, -070 to -074, and the follow-ups
  LLIKI-090 to LLIKI-095). The single public release `1.0.0` is prepared
  locally (`pyproject.toml` version, `CHANGELOG.md` entry `1.0.0 - 2026-12-20`,
  DEC-047, [[tasks/LLIKI-096-release-1-0-0-preparation]]); the v0.5 to v0.9
  milestones are not released separately.
- Not recorded in this task, so `Needs validation`: the section 8 evidence
  table, performance measurements and migration logs for v0.4.1-initialized
  repositories.
- Remaining before the release is public: CI evidence on Linux, macOS and
  Python 3.9 for the release commit (local runs so far are Windows with
  Python 3.13), the PyPI publication by the user, and the creation of tag
  `v1.0.0` by the orchestrator. The open questions above are unchanged.
