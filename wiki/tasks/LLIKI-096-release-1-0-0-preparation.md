---
id: LLIKI-096
type: task
title: Release 1.0.0 preparation
status: completed
priority: high
created: 2026-12-20
updated: 2026-12-20
tags: ["release", "v1.0", "packaging", "changelog"]
---
# LLIKI-096: Release 1.0.0 preparation

## Goal

Prepare the single public release `1.0.0` locally: version, changelog, texts
that name the current version, build and install verification. Nothing is
published (DEC-047).

## Scope

- `pyproject.toml` `version = "1.0.0"` (the one authorized edit of that protected
  file for this change), written without a BOM (LL-007).
- Tests, docs and examples that hardcode `0.9.0` or describe it as the current
  version (`tests/test_ux1_version.py` fixtures, the `version --contract`
  example in `EXTENSIONS.md`). History entries (decisions, tasks, LLIKI-093 and
  DEC-041) keep the `0.9.0` they recorded.
- `CHANGELOG.md`: the Unreleased bullets become one `1.0.0 - 2026-12-20` entry
  for a user upgrading from 0.4.1 (upgrade notes first, then areas), above a
  fresh empty `Unreleased` header. Heading style follows the existing entries
  (`## 0.4.1 - 2026-09-30`).
- Wiki bookkeeping: this task, DEC-047, status notes in LLIKI-075 and
  RELEASE-001, tasks index.
- Out of scope: push, pull request, tag of any kind, PyPI publication,
  `.github/`, `scripts/`, `packaging/`, `MANIFEST.in`, any other
  `pyproject.toml` key, and any source change.

## Acceptance Criteria

- Every interface reports `1.0.0` from a wheel installed into a fresh virtual
  environment; `pyproject.toml` has no BOM and parses.
- Wheel and sdist are named `1.0.0`; the sdist contains `EXTENSIONS.md`,
  `examples/extension-integration/*`, `LICENSE`, `README.md`, `CHANGELOG.md` and
  the templates; the wheel contains the templates and the entry point
  `lliki = lliki.cli:main`; `twine check` passes.
- Full unittest suite, compile and Python 3.9 grammar checks pass; the template
  pack, `doctor`, `doctor --strict` and `index --check` pass in a clean clone.
- No tag, push or pull request is created by this task.

## Result

- Version `1.0.0` in `pyproject.toml`; `lliki.__version__`, `lliki version`,
  `lliki --version`, `lliki version --contract` and the init banner follow it
  (DEC-041). The extension contract version stays `0.9`.
- `CHANGELOG.md` carries the `1.0.0 - 2026-12-20` entry with "Upgrade notes /
  behavior changes": a bare `tasks` no longer refreshes the index, `notes list
  --json` is an object, `init`/`update` create the git-ignored `wiki/raw/`,
  `cleanup` removes strict-name legacy backups, `append decision|lesson`
  assigns ids and refuses duplicates, and the interactive agent menu.
- DEC-047 records the single-release decision; LLIKI-075 and RELEASE-001 carry
  factual status notes and stay open.
- Commits on `release/v1.0.0` (local only): `Release v1.0.0` (version, test
  fixtures, `EXTENSIONS.md` example), the changelog, and this bookkeeping.

## Validation

See the Validation section below for the numbers recorded at the end of the
run.

## Open Items (not part of this task)

- Linux, macOS and Python 3.9 CI evidence for the release commit: not run here
  (local runs are Windows, Python 3.13).
- PyPI publication by the user and creation of tag `v1.0.0` by the orchestrator.
- `EXTENSIONS.md` says the contract becomes `1.0` with the stabilization
  release; the contract version is still `0.9`. Needs an owner decision.
- Pre-existing, found by the wheel smoke test and not changed here: in a fresh
  repository a private `lliki notes -n` leaves `wiki/notes/notes-index.md` stale
  by one blank line (`render_region` in `src/lliki/core/indexing.py` appends a
  blank line when a folder has documents even if all are private), so
  `lliki index --check` exits 1 and `doctor --strict` warns until `lliki index`.

Related: [[decisions]] (DEC-047), [[tasks/LLIKI-075-v1-stabilization]],
[[tasks/RELEASE-001-public-release]], [[tasks/LLIKI-093-ux-feedback-1]].
