---
id: LLIKI-065
type: task
title: WP02 - Complete onboarding and CI examples
status: completed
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

## Result

- `lliki init --non-interactive` added (`src/lliki/cli.py`): never prompts,
  shows no banner, reads no stdin, applies the same defaults as `--yes`;
  `--yes` unchanged. Exit codes: `0` success, `2` invalid arguments or a
  refused/unsafe operation (documented in `--help` and `README.md`).
- `examples/minimal-repo/`: tiny initialized repository (`app.py`, `AGENTS.md`,
  `wiki/` with the three project docs filled in, example `README.md` with the
  documented commands). The local scratchpad is intentionally not shipped (it is
  gitignored state).
- `examples/github-actions/lliki-validate.yml`: copyable read-only workflow
  (`permissions: contents: read`, `lliki doctor --strict`,
  `lliki index --check`). It lives outside `.github/workflows/` (protected).
- Finding: a fresh CI checkout never has the gitignored scratchpad, and
  `doctor --strict` treats its absence as warnings (`missing-file`,
  `missing-scratchpad`), so strict validation fails on any such clone. The
  example works around it with a runner-local inactive scratchpad placeholder
  step. Doctor behavior was NOT changed; a product decision is a follow-up
  (e.g. treat a missing ignored scratchpad as informational).
- A freshly initialized wiki still reports `needs-context` warnings under
  `doctor --strict` until its project docs are filled in (documented in the
  example README).

## Validation

- New `tests/test_onboarding_examples.py` (11 tests): help/exit-code text,
  `--non-interactive` equals `--yes` output and is idempotent (subprocess, stdin
  closed), no prompt even with a mocked TTY, invalid arguments exit 2 without
  writing, example init idempotent and rewrites nothing, `doctor --strict` and
  `index --check` pass on the example with the workflow's scratchpad step,
  workflow commands parse with the real CLI parser, read-only run leaves the
  tree byte-identical, stale index detected (exit 1), fresh app-only repo
  initializes.
- `python -m unittest discover -s tests`: 244 tests OK (1 skipped).
- `python -m compileall -q src` OK; `lliki templates validate`: pack valid.
- Not run: the workflow on real GitHub Actions (no push allowed); `pip install
  lliki` from PyPI (workflow assumes a release containing `--strict` and
  `index --check`; installed PyPI version not checked).
