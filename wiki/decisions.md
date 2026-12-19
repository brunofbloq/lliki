# Architecture Decision Log

This file is append-only. Supersede decisions; do not erase history.

## DEC-001: Add `lliki update` as the Existing-Wiki Migration Entry Point

- **Date:** 2026-08-01
- **Status:** Accepted
- **Context:** Existing repositories can lag behind the installed Lliki template
  model and may still contain legacy `.lliki/` state or mutable
  `wiki/index.md` sections.
- **Options considered:** Keep documenting a multi-command update sequence;
  make `lliki init` responsible for migration; add a dedicated deterministic
  `lliki update` command.
- **Decision:** Add `lliki update` as the human-first deterministic migration
  command. It applies only safe mechanical updates and reports semantic
  migration work instead of rewriting user-authored wiki content.
- **Consequences:** Existing repos have one recommended migration command;
  semantic conversion remains a human/LLM responsibility; `--json` remains
  available for agents and scripts.
- **Evidence:** `src/lliki/core/update.py`, `src/lliki/cli.py`,
  `tests/test_lliki.py`, `tests/test_cli_subprocess.py`.
- **Related tasks:** [[tasks/LLIKI-004-update-command]]

## DEC-002: Include a Baseline Git Commit in Task Specs

- **Date:** 2026-08-01
- **Status:** Accepted
- **Context:** A task may rely on the exact source state that existed when it
  was created or planned.
- **Options considered:** Rely on task creation date only; ask agents to infer
  baseline from Git history; record an explicit baseline commit in task
  metadata.
- **Decision:** New implementation tasks should include a baseline Git commit
  reference, preferably in front matter as `baseline_commit`.
- **Consequences:** Agents can detect staleness and reason about whether the
  task was written against the current code state.
- **Evidence:** Current LLIKI-004 task updated with
  `baseline_commit: 6b29cd75412d13a978478cda30895f2b27854854`.
- **Related tasks:** [[tasks/LLIKI-004-update-command]]

## DEC-003: Store Active Scratchpad Under `wiki/tasks/`

- **Date:** 2026-08-01
- **Status:** Accepted
- **Context:** The scratchpad is local handover/debug context for active task
  execution, not durable project knowledge.
- **Options considered:** Keep `wiki/scratchpad.md`; remove scratchpad
  entirely; move it under `wiki/tasks/scratchpad.md`.
- **Decision:** Use `wiki/tasks/scratchpad.md` as the canonical local
  scratchpad path and ignore `/wiki/tasks/scratchpad.md` in Git.
- **Consequences:** The knowledge map stays durable and cleaner; task execution
  state lives beside task files; legacy `wiki/scratchpad.md` is preserved and
  reported for manual migration.
- **Evidence:** `src/lliki/core/paths.py`, `src/lliki/core/gitignore.py`,
  `src/lliki/core/context.py`, `src/lliki/core/doctor.py`,
  `tests/test_lliki.py`.
- **Related tasks:** [[tasks/LLIKI-005-task-scratchpad-path]]

## DEC-004: Keep Task Routing Token-Cheap

- **Date:** 2026-08-01
- **Status:** Superseded by DEC-005 (dashboard replaced by tasks-index and resume)
- **Context:** Task routing should stay cheap for agents and friendly to
  concurrent work.
- **Options considered:** Keep completed history in `dashboard.md`; add a
  task archive folder; keep the dashboard focused on current routing only.
- **Decision:** Generate a compact dashboard with active, blocked, and planned
  tasks only. Store dashboard backups in `wiki/tasks/.backup/`, keep temporary
  execution progress in `wiki/tasks/scratchpad.md`, and keep durable history in
  decisions, lessons, and concise completed task results.
- **Consequences:** Agents read less task history by default; completed tasks
  remain available directly; backup files no longer pollute task navigation.
- **Related tasks:** [[tasks/LLIKI-006-token-cheap-task-workflow]]

<!--
## DEC-001: Decision title

- **Date:** YYYY-MM-DD
- **Status:** Proposed | Accepted | Rejected | Superseded
- **Context:** Why a decision was required
- **Options considered:** Alternatives evaluated
- **Decision:** What was decided
- **Consequences:** Benefits, costs, constraints, and follow-up work
- **Evidence:** Datasheet, measurement, code, test, or analysis references
- **Related tasks:** [[tasks/task-file]]
-->

## DEC-005: Named Folder Indexes as Mandatory Wiki Collection Nodes

- **Date:** 2026-09-29
- **Status:** Accepted
- **Context:** 0.3 indexes (`index.md`, `dashboard.md`) were ambiguous across
  folders, mixed routing with generated state, and gave agents no bounded entry
  point per collection.
- **Options considered:** Keep generic `index.md` per folder; one global
  generated dashboard; named `<folder>-index.md` collection nodes with a
  separate lean `resume.md` execution route.
- **Decision:** Every `wiki/` directory owns a `<folder>-index.md` generated in
  a managed `folder-index` region (references-only, recursive, LLM-free);
  `wiki/index.md` is renamed `wiki/wiki-index.md`; `dashboard.md` is superseded
  by `tasks-index.md` (collection) + `resume.md` (route that never
  auto-selects the next task).
- **Consequences:** Obsidian graph and agent routing share one deterministic
  hierarchy; migration renames preserve manual content and are idempotent;
  doctor enforces the contract via WIKI001-007.
- **Evidence:** `src/lliki/core/indexing.py`, `src/lliki/core/migration.py`,
  `wiki/tasks/LLIKI-040..043`, 44/44 unittest pass, doctor 0/0 on this repo.
- **Related tasks:** [[tasks/LLIKI-040-information-architecture]]
- **Superseded aspect:** the separate `resume.md` execution route was retired
  by DEC-007; the named-folder index contract remains accepted.

## DEC-006: Keep a Small Scratchpad Checkpoint Alongside Raw Provenance

- **Date:** 2026-09-29
- **Status:** Accepted
- **Context:** Raw session capture was proposed as a replacement for the local scratchpad; session dumps do not provide a cheap, current next-action route.
- **Options considered:** Remove scratchpad in favor of raw sessions; retain verbose handover sections; retain a minimal local checkpoint.
- **Decision:** Keep `wiki/tasks/scratchpad.md` ignored and limited to task, current state, next action, and blocker. Raw session capture, if implemented, adds provenance rather than replacing handover.
- **Consequences:** Existing context routing and hooks remain valid; fresh templates and doctor accept the compact form while old scratchpads remain readable. Raw capture remains future work.
- **Evidence:** `src/lliki/templates/wiki/tasks/scratchpad.md`, `src/lliki/core/doctor.py`, `tests/test_lliki.py`.
- **Related tasks:** [[tasks/LLIKI-005-task-scratchpad-path]]

## DEC-007: Retire resume.md; Tasks Index Is the Single Execution Entry

- **Date:** 2026-09-29
- **Status:** Accepted
- **Context:** `resume.md` only mirrored scratchpad-selected state while costing a second generator, doctor checks, and refresh plumbing; the contract already declares the scratchpad the single handover source.
- **Options considered:** Keep two files; fold current-task route into `tasks-index.md`; drop the rendered route entirely and rely on the scratchpad.
- **Decision:** Delete `resume.md` and the `resume-route` generator. `tasks-index.md` gains a generated `## Current Task` region (scratchpad-selected task or None, plus scratchpad link). The transition rule survives as one sentence in `wiki-rules.md`.
- **Consequences:** One generated execution file; doctor stale-index check covers route drift for free; existing `resume.md` files migrate to `wiki/tasks/.backup/`; legacy-path check flags leftovers.
- **Evidence:** `src/lliki/core/indexing.py`, `src/lliki/core/migration.py`, `tests/test_lliki.py`, [[tasks/LLIKI-050-retire-resume]].
- **Related tasks:** [[tasks/LLIKI-050-retire-resume]], supersedes DEC-005 resume route

## DEC-008: Bare `lliki` Is a Read-Only Command Overview

- **Date:** 2026-09-29
- **Status:** Accepted
- **Context:** Bare `lliki` silently aliased to `init` and jumped into the setup TUI, hiding other commands and risking unintended writes.
- **Options considered:** Keep init alias; landing screen with setup still prompting; landing screen that exits.
- **Decision:** Bare `lliki` prints welcome plus a common-commands panel (init, update, doctor, index, tasks, context, prompt) and exits without writing; `lliki --help` lists all commands; setup runs only via `lliki init`. Panel help text is derived from the argparse subparsers (single source of truth).
- **Consequences:** One-time workflow change for users expecting bare-lliki setup; safer non-interactive behavior; tests guard no-write startup.
- **Evidence:** `src/lliki/cli.py`, `src/lliki/branding.py`, `tests/test_lliki.py::test_bare_lliki_shows_command_overview_without_writing`.
- **Related tasks:** [[tasks/LLIKI-052-landing-overview]]

## DEC-009: Compact Command Surface; Bare Commands Perform Their Default Action

- **Date:** 2026-09-29
- **Status:** Accepted
- **Context:** The surface carried deprecated stubs (`state`, `--runtime`, `--scratchpad`, `--update-index`), mandatory subcommands for single-action verbs, an `inspect` CLI duplicating doctor's read-only role, and `hook` as a top-level command only agents invoke.
- **Options considered:** Keep the 0.3 surface for familiarity; delete deprecated stubs and simplify; alias everything to `doctor`.
- **Decision:** Remove deprecated commands and flags outright (0.4 unreleased, no compat duty). Bare `tasks` refreshes the tasks index, bare `index` refreshes all folder indexes, bare `integration` shows status. `inspect` is deleted; `doctor --json` carries `inspection.locations/signals`. `hook` becomes `lliki integration hook` with a rewrite alias for installed settings.json.
- **Consequences:** 14 visible top-level commands with consistent verb-first ergonomics; agent installers emit the canonical hook path; old settings files keep working via the alias.
- **Evidence:** `src/lliki/cli.py`, `tests/test_lliki.py`, `tests/test_cli_subprocess.py` (51/51 pass).
- **Related tasks:** [[tasks/LLIKI-053-command-surface]]

## DEC-010: CLAUDE.md Stays a Protected Managed Contract; New Init Stops Creating It Unconditionally

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** Roadmap F01 (agent-neutral setup) makes `AGENTS.md` the primary agent contract, which conflicts with the repository rule that protects `CLAUDE.md`.
- **Options considered:** Remove `CLAUDE.md` handling entirely; keep creating `CLAUDE.md` unconditionally; keep `CLAUDE.md` protected and managed but stop creating it unconditionally.
- **Decision:** `CLAUDE.md` remains a protected managed contract. The only F01 change is that new `lliki init` no longer creates `CLAUDE.md` unconditionally; `AGENTS.md` is the primary contract. Existing managed `CLAUDE.md` sections are never removed or overwritten wholesale.
- **Consequences:** Existing repositories keep working unchanged; new repositories are agent-neutral by default; migration code must preserve managed sections.
- **Evidence:** User decision relayed through the project orchestrator (2026-12-19); see [[tasks/LLIKI-070-wp03-markdown-creation-config-templates]] Open Question 7.
- **Related tasks:** [[tasks/LLIKI-070-wp03-markdown-creation-config-templates]]

## DEC-011: Task Counter Is the Only Allowed Runtime State

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** F07 needs a repository-local, lock-protected task counter, while `wiki/docs/repository-rules.md` prohibits `.lliki/`, `state.json`, and runtime logs in new behavior.
- **Options considered:** Counter inside the wiki tree; scan all task files on every creation; local state under Git's private directory.
- **Decision:** A single exception to the no-runtime-state rule is allowed for the task counter only: `.git/lliki/task-counter.json` and `.git/lliki/locks/`, resolved through Git. No `.lliki/` directory, no logs, and no other runtime state are permitted.
- **Consequences:** Allocation is fast and race-safe locally; clones keep independent counters, so collisions are detected rather than prevented globally; the non-Git fallback location is still to be decided in LLIKI-070.
- **Evidence:** User decision relayed through the project orchestrator (2026-12-19); see [[tasks/LLIKI-070-wp03-markdown-creation-config-templates]] Open Question 1.
- **Related tasks:** [[tasks/LLIKI-070-wp03-markdown-creation-config-templates]]

## DEC-012: New Tasks Default to the TASK-001 Prefix; Existing LLIKI-xxx IDs Stay Valid

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** F07 introduces configurable task identifiers with default prefix `TASK`, while this repository already uses `LLIKI-nnn` identifiers.
- **Options considered:** Rename existing tasks; set this repository's prefix to `LLIKI`; default to `TASK` and keep existing IDs untouched.
- **Decision:** New tasks default to `TASK-001`-style identifiers. Existing `LLIKI-xxx` identifiers remain valid and are never renamed. The counter is shared across prefixes and reconciles against both.
- **Consequences:** No link breakage; mixed prefixes coexist; counter reconciliation must read numeric suffixes of all prefixes.
- **Evidence:** User decision relayed through the project orchestrator (2026-12-19); see [[tasks/LLIKI-070-wp03-markdown-creation-config-templates]] Open Question 2.
- **Related tasks:** [[tasks/LLIKI-070-wp03-markdown-creation-config-templates]]

## DEC-013: WP01/WP02 Implementation Is the v0.5 Baseline on feat/optimus-plan

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** The WP01 safe filesystem layer and WP02 agent-neutral setup work existed only as uncommitted changes, so later work packages had no stable baseline.
- **Options considered:** Keep it uncommitted until all WP02 follow-ups finish; commit it now as the baseline; split it per feature.
- **Decision:** The WP01/WP02 implementation is committed on `feat/optimus-plan` as the v0.5 baseline. Follow-up tasks (LLIKI-060, LLIKI-065, LLIKI-066, LLIKI-067) build on that commit; later packages (LLIKI-070 onward) are sequenced after it.
- **Consequences:** WP03 and later tasks can record the commit as `baseline_commit`; the planning tags created earlier remain local markers on the v0.4.1 commit.
- **Evidence:** User decision relayed through the project orchestrator (2026-12-19); see [[tasks/LLIKI-070-wp03-markdown-creation-config-templates]] Dependencies.
- **Related tasks:** [[tasks/LLIKI-054-core-filesystem-reliability]], [[tasks/LLIKI-070-wp03-markdown-creation-config-templates]]

## DEC-014: Private Documents Use Front Matter plus the Local Git Exclude File

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** Notes created with `note -n` are private by default and must not leak into tracked indexes; a per-file entry in the tracked `.gitignore` would disclose the file name and cause merge churn.
- **Options considered:** Per-file `.gitignore` entries; a hidden private subfolder; front matter flag plus `.git/info/exclude`.
- **Decision:** A private document carries `private: true` in its front matter. Generated indexes (`lliki index`, creation refresh, task groups) skip such documents, and the file is added to `.git/info/exclude` (resolved via Git, local only). `--index` explicitly shares a note (it stops being private); `--private` together with `--index` is refused; private documents are never indexed. Private files already tracked by Git are reported by `lliki doctor` (`private-document-tracked`) and never untracked. Outside Git no ignore entry is written and a warning is shown.
- **Consequences:** No tracked file changes when a private note is created; exclusion is per clone; legacy notes without the flag keep being indexed.
- **Evidence:** `src/lliki/core/creation.py`, `src/lliki/core/gitinfo.py`, `src/lliki/core/indexing.py`, `tests/test_wp03_note_creation.py`.
- **Related tasks:** [[tasks/LLIKI-070-wp03-markdown-creation-config-templates]]

## DEC-015: Task Counter Details - Git Common Directory, Scan Fallback, Initial Value

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** DEC-011 allows the counter under `.git/lliki/` and left the non-Git fallback and DEC-012 the initial value open.
- **Options considered:** Counter per worktree; a counter file inside the wiki; scan-only allocation.
- **Decision:** The counter (`task-counter.json`: `schema_version`, `highest`, `count`) and its lock live in `<git-common-dir>/lliki/`, so linked worktrees share it. It is used only when the wiki root is the repository top level; otherwise (no Git, or a wiki in a subdirectory) nothing is persisted and the next number is derived from existing tasks under the tasks folder lock. The normal path compares the counter with a directory listing (file count, highest file-name suffix); any mismatch triggers one reconciling metadata scan. The effective highest is the maximum numeric suffix over front-matter ids and file names of every prefix, so the first new task in a repository with `LLIKI-054` is `TASK-055`. A recorded counter is never lowered implicitly (deleted ids are not reused when persisted); `tasks counter rebuild` recomputes it and may lower it. Duplicate ids are reported by `tasks counter`, at reconciliation and by doctor.
- **Consequences:** Without Git, ids of deleted trailing tasks can be reissued; independent clones can still collide and are detected, not prevented.
- **Evidence:** `src/lliki/core/taskids.py`, `tests/test_wp03_task_ids.py`.
- **Related tasks:** [[tasks/LLIKI-070-wp03-markdown-creation-config-templates]]

## DEC-016: Document Template Resolution and Placement Rules

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** The roadmap fixes template precedence but leaves the repository-default location, the built-in named set and body placement open (Open Question 4).
- **Options considered:** Adding named templates to the protected template pack; embedding them in code; a config key for the repository default.
- **Decision:** Repository templates live in `wiki/templates/<notes|tasks|exploratory>/<name>.md`; `default.md` there is the repository default. Built-in named templates `meeting` (note) and `bug`, `feature` (task) are embedded in `core/doctemplates.py`, so `src/lliki/templates/` is untouched; `default` maps to the pack file `content/<kind>.md` (honouring `LLIKI_TEMPLATE_DIR`). Placeholders are a fixed whitelist replaced in one pass (unknown ones are refused; other braces stay literal; nothing is evaluated). `{body}` marks where supplied content goes; without it the content follows the front matter and a `# {title}` line, and sections that are only empty headings are omitted. `wiki/templates/` is excluded from indexes and doctor orphan checks.
- **Consequences:** No protected-path change; template authors control placement; task templates must define `id`.
- **Evidence:** `src/lliki/core/doctemplates.py`, `tests/test_wp03_config_templates.py`.
- **Related tasks:** [[tasks/LLIKI-070-wp03-markdown-creation-config-templates]]

## DEC-017: Input Capture and Metadata Conventions for Creation Commands

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** Open Questions 3 and 5 of LLIKI-070: behavior of a bare `-n` without a terminal and the creation metadata fields.
- **Options considered:** Reading stdin implicitly when piped; new metadata fields; using `--filename` as a title source.
- **Decision:** A bare `-n` without an interactive terminal is refused; piped input requires `--stdin` (no hang risk in CI). Metadata stays the existing front matter (`type`, `title`, `created`, `updated`, `tags`; tasks add `id`, `status`, `priority`) plus `private: true` where applicable. Front matter inside supplied content is not kept (only its `title` is used, after the first H1) and a warning names the dropped keys. The title fallback "file name stem" uses the supplied `--file` name only; `--filename` never changes the title. Input is UTF-8 (BOM dropped, CRLF normalized, 2 MiB limit); stdin is read as bytes.
- **Consequences:** Predictable non-interactive behavior; user metadata in imported files is not silently merged.
- **Evidence:** `src/lliki/core/creation.py`, `tests/test_wp03_note_creation.py`.
- **Related tasks:** [[tasks/LLIKI-070-wp03-markdown-creation-config-templates]]

## DEC-018: backups.retention_days Belongs to the User Config

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** Open Question 6: whether the proposed 7-day backup retention is part of WP03 configuration.
- **Options considered:** Omit it; accept and validate only; make it the default for `lliki cleanup`.
- **Decision:** `backups.retention_days` (default 7, non-negative number) is part of the schema and is the default for `lliki cleanup` when `--retention-days` is not given; the flag still overrides it.
- **Consequences:** Same behavior as before without a config file; one extra optional key.
- **Evidence:** `src/lliki/core/config.py`, `src/lliki/cli.py`, `tests/test_wp03_config_templates.py`.
- **Related tasks:** [[tasks/LLIKI-070-wp03-markdown-creation-config-templates]]

## DEC-019: `sessions import --last` Is Enabled Only Where Location and Repository Match Are Verified

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** LLIKI-071 Open Question 1: the five agents' storage and repository association were Unknown. Verification (vendor docs plus read-only name/size/mtime inspection, no content read) is recorded in [[docs/SESSION_IMPORT]].
- **Options considered:** Enable all five agents from third-party descriptions; enable only agents with a path-based match verified on a real machine; parse session headers to match repositories.
- **Decision:** `--last` works for Claude Code only (per-session files, repository encoded in the folder name, observed on the development machine). Codex (no repository marker in the path, `.zst` rollouts), OpenCode and Hermes (shared SQLite databases) and Pi (documented rule, not installed, not machine-verified) refuse `--last` with a message naming `--source` and the configured override. Parsing session content to match a repository is rejected (copy only, no parsing; privacy).
- **Consequences:** Enabling Pi or Codex later is a small change once verified; every agent already accepts `--source`.
- **Evidence:** `src/lliki/core/sessions.py` (`LAST_UNSUPPORTED`), `tests/test_wp06_session_import.py`, [[docs/SESSION_IMPORT]].
- **Related tasks:** [[tasks/LLIKI-071-wp06-local-session-import]]

## DEC-020: Session Unit, "Most Recent" and Conflict Granularity

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** Open Questions 2 and 3: how recency is decided and whether a session spans several files.
- **Options considered:** Session start time or per-agent metadata (needs parsing); modification time; per-session conflict.
- **Decision:** "Most recent" is the newest file modification time of the session file (ties: file name). A Claude Code session is `<id>.jsonl` plus its sibling `<id>/` directory (subagent transcripts, tool results) when present; folders such as `memory/` and `.orphaned`/`.superseded` variants are never candidates. Conflicts are reported per file; non-conflicting files of the same import are still copied, and the exit code is 1 when any conflict exists. A conflicting destination is never overwritten (rename or remove it to import again), so re-importing a session that kept growing reports a conflict.
- **Consequences:** No parsing; an active session may be copied mid-write and later conflict by design.
- **Evidence:** `src/lliki/core/sessions.py`, `tests/test_wp06_session_import.py`.
- **Related tasks:** [[tasks/LLIKI-071-wp06-local-session-import]]

## DEC-021: Source Override Semantics, `--agent` with `--source`, and the `manual/` Destination

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** `sessions.source_overrides` (DEC-014 era config) had no defined meaning; Open Question 5 on `manual/` and `--agent --source`.
- **Options considered:** Override as per-repository path; override as storage root only; uniform "vouched directory".
- **Decision:** `sessions.source_overrides.<agent>`: for Claude Code it replaces the `~/.claude/projects` root (the repository match still applies; `CLAUDE_CONFIG_DIR` is honoured otherwise); for agents without a verified match it names a directory the user vouches for as holding sessions of the current repository, and `--last` copies its newest regular file. `--source` without `--agent` goes to `wiki/raw/sessions/manual/`; with `--agent` it goes to that agent's folder. A source file keeps its name; a source directory keeps its name and structure below the destination folder.
- **Consequences:** The override is global per user, so it is only a safe "vouch" for one repository at a time; documented in [[docs/SESSION_IMPORT]].
- **Evidence:** `src/lliki/core/sessions.py`, `tests/test_wp06_session_import.py`.
- **Related tasks:** [[tasks/LLIKI-071-wp06-local-session-import]]

## DEC-022: Privacy of Imported Sessions - Local Exclude, `wiki/raw/` Skipped by Indexing and Doctor

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** Open Questions 4 and 6. Without a guard, `lliki index` would create `wiki/raw/**/<folder>-index.md` and link imported file names from the tracked wiki index; WP04 (LLIKI-072) owns the full raw-evidence model.
- **Options considered:** Tracked `.gitignore` rule (discloses the path, DEC-014 rejects it); do nothing until WP04; local exclude plus a minimal skip of `wiki/raw/`.
- **Decision:** Before the first file is written, `/wiki/raw/sessions` is added to `.git/info/exclude` (outside Git: a warning, no ignore entry). Index generation and doctor link/orphan checks skip `wiki/raw/` (`indexing.is_raw_path`); WP04 may extend this. Files already tracked are reported, never untracked. A real import prints a warning that sessions can contain secrets. "Explicitly shared" opt-in is deferred to the LLIKI-073 privacy model.
- **Consequences:** Raw sessions never appear in tracked indexes or doctor output; exclusion is per clone.
- **Evidence:** `src/lliki/core/sessions.py`, `src/lliki/core/indexing.py`, `src/lliki/core/doctor.py`, `tests/test_wp06_session_import.py`.
- **Related tasks:** [[tasks/LLIKI-071-wp06-local-session-import]], [[tasks/LLIKI-072-wp04-knowledge-discovery-governance]]

## DEC-023: Shared Session Databases Are Refused, Not Copied

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** OpenCode (`opencode.db`) and Hermes (`state.db`) keep sessions in live WAL-mode SQLite databases; a file copy of one is inconsistent and exposes every session of every project.
- **Options considered:** Copy the database; export through the agent CLI; refuse and require an exported file.
- **Decision:** A source file is treated as a shared database when its name ends in `.db`, `.sqlite`, `.sqlite3`, `.db3`, `-wal`, `-shm` or `-journal`, or when it starts with the SQLite header; a file source is refused with a message, and such files inside a directory source are skipped and reported. The 16-byte header check is the only content inspected.
- **Consequences:** Users import an exported session file instead; no agent CLI is invoked (offline, no execution of external tools).
- **Evidence:** `src/lliki/core/sessions.py`, `tests/test_wp06_session_import.py` (`DatabaseTests`).
- **Related tasks:** [[tasks/LLIKI-071-wp06-local-session-import]]
