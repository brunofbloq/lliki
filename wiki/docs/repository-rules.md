# Repository Rules and Protected Paths

This is the authoritative location for project-specific modification boundaries.

## Protected or Sensitive Paths

- `src/lliki/templates/`: source of generated wiki, prompt, and integration
  text. Changes here affect future `lliki init`, `templates sync`, prompt
  rendering, and documentation bootstrap behavior.
- `CLAUDE.md`: contains a managed Lliki contract section. Keep it stable and
  project-neutral; put changing project facts under `wiki/`.
- `wiki/`: durable project knowledge for this repository. Update selectively
  after meaningful task events and completed requests.
- `.github/workflows/`: CI and release automation, including PyPI publish.
- `pyproject.toml`, `MANIFEST.in`, `packaging/`, `scripts/`, `dist/`, and
  `SHA256SUMS`: packaging and distribution-related files.
- `wiki/tasks/scratchpad.md`: ignored local handover state. Keep it bounded and
  non-authoritative.
- `.lliki/`, when present, is legacy local state. New Lliki behavior must not
  create or depend on it.

## Modification Procedures

- Prefer focused edits that preserve deterministic CLI behavior and template
  idempotency.
- Use `lliki update` as the normal deterministic migration path for existing
  repositories after upgrading Lliki.
- When changing templates, validate with `lliki templates validate` and review
  generated differences with `lliki templates diff` where relevant.
- When changing bootstrap, patching, task, prompt, context, doctor, or CLI behavior,
  run the unittest suite and relevant Lliki command checks.
- Do not overwrite existing wiki or agent files wholesale unless the user
  explicitly asks for regeneration; preserve unmanaged user content and managed
  section boundaries.
- If adding optional integrations, keep them repository-local and opt-in.

## Repository Structure and Ownership

- `src/lliki/`: Python package implementation.
- `src/lliki/core/`: deterministic mechanics and data handling.
- `src/lliki/integrations/`: repository-local integration installers.
- `src/lliki/templates/`: built-in Markdown/template pack.
- `tests/`: unittest coverage.
- `benchmarks/`: public evidence about lliki. `EVIDENCE.md`, `EXACT.md` and `evidence.json` are generated from `data/` by
  `evidence.py`; `exact.py` measures `data/exact.json` without an agent; a number without its data there is not public. `continuity/` is frozen by `FROZEN.sha256`: change it only
  before the first comparison run. Not part of the package.
- `wiki/docs/`: maintained documentation, design and implementation notes
  (`BENCHMARKS.md`, `COMMANDS.md`, `CONFIGURATION.md`, `INTEGRATIONS.md`,
  `OBSIDIAN.md`, `SAFETY.md`, `TRIAL_EVIDENCE.md`, plus the design and
  integration pages).
- `wiki/docs/examples/`: copyable user-facing examples (`minimal-repo`,
  `github-actions`, `extension-integration`); validated by
  `tests/test_onboarding_examples.py` and `tests/test_wp07_contract.py`.
  Not CI for this repository. This fixture tree is excluded from the
  repository's own wiki indexing, doctor, search and collections walks.
- `EXTENSIONS.md` (repository root): public, versioned extension contract
  (LLIKI-074). Keep it consistent with `tests/test_wp07_contract.py` and the
  contract documents under `wiki/docs/`; documented JSON shapes, exit codes and
  the contract version change only through a deliberate contract revision
  (DEC-034). `wiki/docs/examples/extension-integration/` is a standalone
  example that Lliki never runs.
- `scripts/` and `packaging/`: installer and package-manager support.
- `wiki/`: initialized project knowledge for this working repository.
  `wiki/templates/{notes,tasks,exploratory}/` holds repository document
  templates (LLIKI-070); it is excluded from generated indexes and doctor
  orphan checks. Private documents (`private: true` front matter) are excluded
  from tracked indexes and from Git through `.git/info/exclude`, never through
  the tracked `.gitignore`.

## Prohibited Changes

- Do not introduce mandatory LLM/API/network dependencies into default CLI
  mechanics.
- Do not create `.lliki/`, `state.json`, or runtime logs in new behavior.
  The only allowed exceptions are the task counter (DEC-011):
  `.git/lliki/task-counter.json` and `.git/lliki/locks/`, resolved through Git,
  and local task metadata (DEC-031): handover snapshots in
  `<git-common-dir>/lliki/handover/`, a note on the source of each active
  scratchpad in `lliki/handover/` of its worktree's own Git directory (DEC-067),
  and private evidence references in
  `<git-common-dir>/lliki/evidence/`, with the self-ignoring `.lliki-state/`
  directory as the non-Git fallback, and recorded checks (DEC-058) in
  `<git-common-dir>/lliki/verify/`, without command output, and failed
  commands with the masked end of their output (DEC-064) in
  `<git-common-dir>/lliki/capture/`. No other runtime state is permitted.
- Do not store project-specific changing facts in `CLAUDE.md`.
- Do not treat `.lliki/` as authoritative durable knowledge.
- Do not claim validation, packaging, publish, or release results unless they
  were actually run and recorded.
