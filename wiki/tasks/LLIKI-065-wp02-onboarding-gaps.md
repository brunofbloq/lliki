---
id: LLIKI-065
type: task
title: WP02 - Complete onboarding and CI examples
status: planned
priority: high
created: 2026-12-19
updated: 2026-12-19
baseline_commit: e08244b30a2f2a9c1183946975d6ed95c326fd1f
tags: ["wp02", "onboarding", "ci"]
---
# LLIKI-065: WP02 - Complete onboarding and CI examples

## Goal

Complete the F13 onboarding interface and provide a minimal, reproducible
example repository and GitHub Actions usage example.

## Exact Gap Found

The roadmap specifies `lliki init --non-interactive`, GitHub Actions examples,
and a minimal example repository. Current CLI help exposes `--yes` but not
`--non-interactive`; invoking the specified flag exits 2 with “unrecognized
arguments”. No example repository directory or GitHub Actions usage example
was found. The repository's own `.github/workflows/ci.yml` has an OS/Python
matrix, but is not a minimal user example.

## Scope

- Add and document `init --non-interactive` while preserving `--yes` behavior.
- Provide a minimal repository example that can be initialized and checked.
- Provide a copyable GitHub Actions example for validating a wiki without
  modifying it, using the supported strict doctor and index-check commands.
- Add focused CLI and documentation checks.

## Acceptance Criteria

- `lliki init --non-interactive` completes without prompting and has documented
  exit behavior; existing `--yes` remains compatible.
- A minimal example repository can be initialized and validated using the
  documented commands.
- A GitHub Actions example demonstrates read-only wiki validation and is
  consistent with the supported CLI.
- Tests cover non-interactive behavior and the example validation workflow.

## Expected Evidence

- CLI help and subprocess test output for `init --non-interactive`.
- Example repository contents and successful initialization/validation output.
- GitHub Actions example path and a check that its commands remain valid.
- Full unittest, compileall, and template validation results.
