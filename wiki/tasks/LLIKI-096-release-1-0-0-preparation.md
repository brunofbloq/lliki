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
  (DEC-041). The extension contract version was still `0.9` at this point (see
  the Addendum).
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

All on Windows with Python 3.13, `python -m lliki` with `PYTHONPATH=<worktree>\src`
(never the globally installed `lliki`), scratch repositories and virtual
environments under the system temp directory.

- Full suite: `python -m unittest discover -s tests` ran 715 tests in 722 s on
  commit `6836009`, OK (skipped=1); baseline was 715 tests, 1 skip. An earlier
  run failed `test_lliki.test_updatecheck_policy_no_network_first_launches`
  only because that shell had `LLIKI_NO_UPDATE_CHECK=1` exported, which the test
  expects unset; it passes with a clean environment, which is how the green run
  was made.
- `python -m compileall -q src tests` exit 0; `ast.parse(feature_version=(3, 9))`
  over 82 files in `src` and `tests` OK; `pyproject.toml` has no BOM and parses
  (`tomllib` reads `1.0.0`).
- Worktree: `templates validate` 0, `doctor` 0, `doctor --strict` 2 only for
  `missing-private-directory: wiki/raw` (the git-ignored directory is absent in
  this worktree).
- Clean `git clone --no-local` of the release commit `6836009`: `templates
  validate` 0, `doctor` 0 (0 errors, 0 warnings), `doctor --strict` 0,
  `index --check` 0.
- Build, from a clean clone of `ad28baf` (version and changelog final; the later
  commit only touches the wiki) with `build` 1.6.1 in a temporary virtual
  environment: `lliki-1.0.0-py3-none-any.whl` (200 KB) and `lliki-1.0.0.tar.gz`
  (308 KB); `twine` 7.0.0 `check` PASSED on both (setuptools prints its known
  license-metadata deprecation warning, non-blocking). Wheel: 80 files, 22 under
  `lliki/templates/`, `entry_points.txt` has `lliki = lliki.cli:main`, metadata
  `Name: lliki`, `Version: 1.0.0`, `Requires-Python: >=3.9`. sdist: `EXTENSIONS.md`,
  `examples/extension-integration/` (`README.md`, `wiki_health_report.py`),
  `LICENSE`, `README.md`, `CHANGELOG.md`, `pyproject.toml`, `MANIFEST.in` and the
  templates are present.
- The wheel installed into a fresh virtual environment printed `1.0.0` from
  `lliki version`, `lliki --version`, `lliki version --contract` (`extension
  contract 0.9 (lliki 1.0.0)`), `lliki.__version__`, `importlib.metadata`, `pip
  show lliki` and the `lliki init` banner text; `templates validate` passed.
- Smoke with that installed wheel in a temporary Git repository: `init --default
  --non-interactive` 0, `index --check` 0, `notes -n` 0, `tasks new` 0 (`LLIKI-001`),
  `tasks list` 0, `decisions new` 0 (`DEC-001`), `decisions list` 0, `search` 0,
  `task list` 0. `doctor --strict` on the fresh repository exits 2 because of
  the documented `needs-context` warnings for the unfilled project docs; after
  `notes -n` it also reported the stale `notes-index.md` (see Open Items).
- Not run: Linux, macOS and Python 3.9 execution (the 3.9 grammar was only
  parsed), the GitHub Actions workflows, an upload to PyPI or TestPyPI, a remote
  install. No tag, push or pull request was created.

## Addendum: notes-index fix and extension contract 1.0 (2026-12-20)

Both items left open above were resolved on the local branch
`fix/notes-index-and-contract` (on top of `e1ef90f`; no push, tag or pull
request). Scope stayed out of `pyproject.toml`, packaging, `.github/` and
`scripts/`.

- Bug fixed: a private `lliki notes -n --private` in a fresh repository left
  `wiki/notes/notes-index.md` one blank line off, so `index --check` exited 1.
  `render_region` appended a blank line whenever a folder held any document,
  but creating a private document refreshes no index. Private documents no
  longer shape the generated region (`src/lliki/core/indexing.py`); a full
  `lliki index` and the refresh after creation now give identical bytes.
  Public documents linked by hand still count, because the root
  `wiki/wiki-index.md` (decisions, lessons, rules) depends on it: a first
  attempt that ignored them made every existing wiki index stale for
  `index --check` until `lliki update`, and was replaced. The tasks folder never
  had the bug and is covered by the tests anyway.
- Regression tests `tests/test_index_consistency.py` (24): notes, exploratory
  and tasks with no, only private, private+public, public+private and only
  public documents; `index --check` exits 0 right after creation, a full
  `index` run changes no byte of the tree (hash), a rebuilt index file carries
  the same region, and the historical root index form is pinned. 7 of them fail
  on the previous code.
- Contract `1.0` (DEC-048): `EXTENSION_CONTRACT_VERSION = "1.0"`; the
  `EXTENSIONS.md` header, `version --contract` examples, compatibility bullet
  (stable `1.x`: a breaking change needs a new MAJOR, as the document already
  said) and change history; the README example. The example integration gates
  on contract major `1` and refuses `0.9` and `2.x`; `tests/test_wp07_contract.py`
  locks `1.0`. JSON shapes, `schema_version`, key sets and exit codes are
  unchanged; no package/contract version coupling exists in code.
- `CHANGELOG.md`: one line each in the `1.0.0` entry.
- Validation (Windows, Python 3.13, `python -m lliki`, scratch repositories and
  virtual environments under the system temp directory): full suite on
  `676891e`: 740 tests in 643 s, OK (skipped=1; baseline 715 plus the 24 index
  tests and 1 contract test); `compileall -q src tests` 0; `ast.parse`
  with `feature_version=(3, 9)` over 85 files in `src`, `tests` and `examples`
  OK. Clean `git clone --no-local` of `676891e`: `templates validate` 0,
  `doctor` 0 (0 errors, 0 warnings), `doctor --strict` 0, `index --check` 0,
  `decisions list` shows DEC-048. Fresh scratch repository: private note,
  exploratory document and task, then `index --check` 0 (it was 1 before), and
  a full `index` changed nothing.
- Build from a clean clone of `676891e` with `build` 1.6.1: `lliki-1.0.0-py3-none-any.whl`
  (205 KB) and `lliki-1.0.0.tar.gz` (318 KB); `twine check` PASSED on both. Wheel:
  80 files, 22 templates, `lliki = lliki.cli:main`, `Version: 1.0.0`; sdist has
  `EXTENSIONS.md`, `examples/extension-integration/*`, `LICENSE`, `README.md`,
  `CHANGELOG.md`, `pyproject.toml`, `MANIFEST.in`. Installed into a fresh
  virtual environment: `lliki version` and `--version` print `1.0.0`,
  `version --contract` prints `extension contract 1.0 (lliki 1.0.0)`, the JSON
  form reports `"extension_contract": "1.0"`; with that wheel a private
  `notes -n` leaves `index --check` at 0 and the example integration exits 0
  reporting `Extension contract: 1.0`.
- Not run: Linux, macOS and Python 3.9 execution, the GitHub Actions workflows,
  PyPI or TestPyPI. The worktree itself fails `doctor --strict` only for the
  git-ignored `wiki/raw`, which a worktree does not contain.

## Open Items (not part of this task)

- Linux, macOS and Python 3.9 CI evidence for the release commit: not run here
  (local runs are Windows, Python 3.13).
- PyPI publication by the user and creation of tag `v1.0.0` by the orchestrator.
- The contract-version decision and the private-note index bug found by the
  wheel smoke test were resolved after this task; see the Addendum.

Related: [[decisions]] (DEC-047), [[tasks/LLIKI-075-v1-stabilization]],
[[tasks/RELEASE-001-public-release]], [[tasks/LLIKI-093-ux-feedback-1]].
