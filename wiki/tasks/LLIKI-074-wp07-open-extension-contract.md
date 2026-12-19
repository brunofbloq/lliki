---
id: LLIKI-074
type: task
title: WP07 - Open extension contract (F06)
status: completed
priority: normal
created: 2026-12-19
updated: 2026-12-19
completed: 2026-12-19
baseline_commit: e08244b30a2f2a9c1183946975d6ed95c326fd1f
tags: ["roadmap", "wp07", "v0.9", "extensions", "documentation"]
---
# LLIKI-074: WP07 - Open extension contract

## Goal

Publish a versioned extension specification (`EXTENSIONS.md`) and stabilize
the machine-readable CLI, filesystem and metadata contracts so independent
tools can integrate around LLIKI without changing its core source. Target
release: **v0.9**.

## Background

Source: approved roadmap specification (sections 1.1, 1.8, 3 WP07, 4-6, 8,
9), supplied as a read-only attachment, not stored in the repository.
Baseline v0.4.1 (HEAD `e08244b`). The optional `ccc`/CocoIndex pilot
(LLIKI-051) is the existing external reference integration and must stay
external.

## Dependencies and Order

- Roadmap order: **7 of 7**. Requires **stable interfaces from all prior
  packages**: LLIKI-070 (config, creation, IDs), LLIKI-071 (session layout),
  LLIKI-072 (search JSON, revision metadata), LLIKI-073 (context JSON, task
  lifecycle, evidence), plus WP01/WP02 (exit codes, `doctor --json`).
- Do not start until those interfaces are implemented and their JSON schemas
  and exit codes are settled; the contract documents behavior, it does not
  invent it.
- Target release: v0.9. Planning tag: `plan/v0.9` (local marker only).

## Scope

In scope:

- `EXTENSIONS.md` with a version number and compatibility/migration policy.
- Documentation of: knowledge directory structure, Markdown metadata schemas,
  task and document lifecycle conventions, stable machine-readable CLI outputs
  (JSON), exit-code conventions, safe file modification interfaces, indexing
  and context-retrieval interfaces, privacy and security boundaries.
- Opt-in rules for integrations; examples of independent integration
  development; CocoIndex/CCC kept as an optional external reference.
- Small core changes only where needed to make an output stable or
  versioned (for example a `schema_version` field in JSON outputs).
- Tests that lock documented JSON shapes and exit codes.

Out of scope (spec section 9):

- Dynamic plugin loader or any automatic execution/download of third-party
  integrations; built-in MCP server (deferred); built-in LLM or mandatory
  semantic search; web dashboard; competitor-specific migration adapters.

## Constraints

- Integrations explicitly opt-in, repository-local (repository-rules.md);
  external integration failures must never break core LLIKI.
- Python 3.9; zero mandatory third-party runtime dependencies; offline core.
- No new runtime state; documentation of existing state locations only.
- Documented interfaces must be those actually implemented; do not document
  planned behavior as stable. Mark unverified items `Needs validation`.
- Documentation placement per `wiki/wiki-rules.md`: current validated behavior
  in `wiki/docs/`; `EXTENSIONS.md` location (root vs docs) see Open Question 1.

## Decisions Already Made (spec sections 1.1, 1.8, 3 WP07)

- External integrations use documented interfaces (versioned CLI, filesystem
  and metadata contracts), not a dynamic plugin engine.
- MCP server deferred; no background services; core stays deterministic and
  does not depend on AI agents.
- Potential integrations listed for documentation: AGENTS.md, Git, GitHub/
  GitLab, Obsidian, Planning with Files, ripgrep, CocoIndex/CCC, MCP
  (potential future layer).

## Requirements

Per spec F06 (condensed): versioned specification; supported directory
structures; metadata schemas; lifecycle conventions; stable machine-readable
outputs; exit-code conventions; safe file modification interfaces; indexing
and context-retrieval interfaces; privacy/security boundaries; compatibility
and migration policies; opt-in integrations; no automatic execution/download of
third-party integrations; CocoIndex/CCC as optional external reference;
examples of independent integration development; core isolation from
integration failures.

## Primary Code Regions

- `EXTENSIONS.md` (new).
- `src/lliki/cli.py` (output/exit-code stability only).
- `src/lliki/core/documents.py`, `indexing.py`, `context.py`, `config.py`.
- `README.md`, `wiki/docs/` pointers; `wiki/decisions.md` if a contract
  version policy is accepted.
- Tests: `tests/` contract/golden tests.

## Acceptance Criteria

(from spec; keep stable during execution)

- An independent developer can implement an external integration using the
  documented interfaces without modifying LLIKI's core source code.
- Documented JSON outputs and exit codes match actual behavior (verified by
  tests), and integrations remain opt-in with failure isolation.

## Expected Validation Evidence

- Contract tests asserting documented JSON fields/exit codes for `doctor
  --json`, `search --json`, `context --format json`, `task list/show` (as
  implemented).
- A worked example integration built **only** from the documentation (for
  example a script that reads `lliki search --json` and writes via documented
  safe interfaces), executed and recorded; proves the acceptance criterion.
- Link/accuracy check of `EXTENSIONS.md` against the CLI help.
- Regression suite, `compileall`, CI matrix (Windows/Linux/macOS; Python 3.9).

## Open Questions / Needs Decision

Do not resolve silently.

1. `EXTENSIONS.md` location: repository root (as the roadmap lists it) vs
   `wiki/docs/`; protected-path and packaging implications (MANIFEST.in).
2. Contract versioning scheme and compatibility window (semver of the
   contract vs package version) is Unknown.
3. Which commands are declared stable vs experimental at v0.9.
4. Whether a `lliki` command should expose the contract version
   (for example in `--version --json`); not in the spec.
5. Treatment of the `.git/lliki/` or other runtime state in the documented
   filesystem contract (depends on LLIKI-070 Open Question 1).
6. Scope of a CocoIndex/CCC reference example given LLIKI-051 is a pilot.

## Result

Completed on branch `wp07/extension-contract`. Delivered: `EXTENSIONS.md` at
the repository root (contract version 0.9; compatibility and migration policy;
directory layout and ownership; metadata schemas; task and document
lifecycles; stable `--json` shapes and exit codes consolidated from the
KNOWLEDGE_SEARCH, TASK_CONTINUITY and SESSION_IMPORT contracts; safe write
interfaces and atomic-write guidance; indexing and retrieval; privacy,
security and failure isolation; CocoIndex/`ccc` as an optional external
reference) linking, not duplicating, the earlier contract documents. Additive
code changes: `schema_version` in `doctor --json`, `sessions import --json`
and `config show --json`; `lliki version --contract [--json]` exposes the
contract version. Example integration:
`examples/extension-integration/wiki_health_report.py` (standard library,
never run by lliki). README section and CHANGELOG entry added. Decisions:
DEC-033 (root location, packaging untouched), DEC-034 (versioning), DEC-035
(stable/provisional tiers, additive keys), DEC-036 (local state internal,
ccc documentation-only). The `context` routing view stays unversioned because
DEC-029 requires it unchanged.

Open questions resolved by DEC-033 to DEC-036 (1 to 6). Follow-ups: add
`include EXTENSIONS.md` to `MANIFEST.in` if the sdist should carry the spec
(packaging file left untouched); promote provisional outputs (creation
`-n --json`, `integration status`, `update`) to stable with `schema_version`
in a later release.

## Validation

- `python -m unittest discover -s tests` (PYTHONPATH=src, PYTHONUTF8=1):
  523 tests OK, 1 skipped (pre-existing), including 22 new tests in
  `tests/test_wp07_contract.py` (documented keys, `schema_version`, exit codes,
  read-only guarantees, spec/CLI version agreement, relative-link check of
  `EXTENSIONS.md`, example integration incl. failure isolation).
- An earlier full run failed once (WP05 routing view must stay unversioned);
  fixed by keeping the routing view unchanged, then the full suite passed.
- `python -m compileall -q src`: OK. `python -m lliki templates validate`:
  valid. `python -m lliki doctor`: 0 errors. `python -m lliki index --check`:
  clean after the tasks index refresh.
- Example run: `wiki_health_report.py` executed against a scratch Git
  repository (report, `--write-note` private note, `--mark-stale`), exit codes
  0/1/3 and missing/unsupported-lliki isolation verified by tests.
- Not run: real Python 3.9, Linux and macOS (left to the CI matrix); only
  Windows with the local Python 3.13 interpreter was used.
