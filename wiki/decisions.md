# Architecture Decision Log

This file is append-only. Supersede decisions; do not erase history. A replaced entry's Status becomes
`Superseded by DEC-nnn` (or `Accepted; partly superseded by DEC-nnn` for a narrow change), and the new entry
says `supersedes DEC-nnn`. `lliki doctor` warns when the replaced entry does not say so.

Each rejected option in `Options considered` carries its reason as `Option — why not: reason`, with options
separated by `; ` (so a reason is written without `; `). The chosen option goes in `Decision`, not in the list. Entries written before this rule keep
their text; `lliki doctor` reports options without a reason only in entries that already give reasons for some
options (advisory).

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
- **Status:** Accepted; partly superseded by DEC-007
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
- **Status:** Accepted; partly superseded by DEC-069
- **Context:** Bare `lliki` silently aliased to `init` and jumped into the setup TUI, hiding other commands and risking unintended writes.
- **Options considered:** Keep init alias; landing screen with setup still prompting; landing screen that exits.
- **Decision:** Bare `lliki` prints welcome plus a common-commands panel (init, update, doctor, index, tasks, context, prompt) and exits without writing; `lliki --help` lists all commands; setup runs only via `lliki init`. Panel help text is derived from the argparse subparsers (single source of truth).
- **Consequences:** One-time workflow change for users expecting bare-lliki setup; safer non-interactive behavior; tests guard no-write startup.
- **Evidence:** `src/lliki/cli.py`, `src/lliki/branding.py`, `tests/test_lliki.py::test_bare_lliki_shows_command_overview_without_writing`.
- **Related tasks:** [[tasks/LLIKI-052-landing-overview]]

## DEC-009: Compact Command Surface; Bare Commands Perform Their Default Action

- **Date:** 2026-09-29
- **Status:** Accepted; partly superseded by DEC-044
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
- **Status:** Accepted; partly superseded by DEC-074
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
- **Status:** Accepted; partly superseded by DEC-037
- **Context:** Open Questions 3 and 5 of LLIKI-070: behavior of a bare `-n` without a terminal and the creation metadata fields.
- **Options considered:** Reading stdin implicitly when piped; new metadata fields; using `--filename` as a title source.
- **Decision:** A bare `-n` without an interactive terminal is refused; piped input requires `--stdin` (no hang risk in CI). Metadata stays the existing front matter (`type`, `title`, `created`, `updated`, `tags`; tasks add `id`, `status`, `priority`) plus `private: true` where applicable. Front matter inside supplied content is not kept (only its `title` is used, after the first H1) and a warning names the dropped keys. The title fallback "file name stem" uses the supplied `--file` name only (amended by DEC-037: an explicit `--filename` stem also counts, ahead of the `--file` name). Input is UTF-8 (BOM dropped, CRLF normalized, 2 MiB limit); stdin is read as bytes.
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

## DEC-024: Search Ranking Weights, Tokenization and Scope Names

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** LLIKI-072 Open Questions 1 and 7: weights, tokenization and scope names were Unknown.
- **Options considered:** BM25-style statistical ranking; fuzzy matching; fixed integer weights over literal fields.
- **Decision:** Search is deterministic lexical and stdlib-only. Queries are split into `\w+` tokens, case- and accent-folded (NFKD); every token must occur somewhere in the document (AND) as a substring. A token scores once per field: title 10, id 10, tags 6, path 5, headings 4, other metadata (type, status, priority, revision fields) 3, plus 1 per body occurrence up to 5; a multi-word phrase adds 10 (title) or 3 (body). Results sort by score descending, then path. Scopes are `docs, notes, tasks, exploratory, decisions, lessons`, plus `wiki` (other wiki pages) and `index` (generated indexes, searched only on request). Singular and plural spellings are accepted. `search` returns 20 results by default (`--limit 0` for all).
- **Consequences:** Same repository and query always give the same order; weights are documented in [[docs/KNOWLEDGE_SEARCH]] and can be tuned in a later release without a format change.
- **Evidence:** `src/lliki/core/search.py`, `tests/test_wp04_search_revision.py` (`SearchTests`).
- **Related tasks:** [[tasks/LLIKI-072-wp04-knowledge-discovery-governance]]

## DEC-025: No Persisted Search Index; Incremental Indexing Skipped

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** LLIKI-072 Open Question 2 and the rule that incremental indexing needs benchmark justification.
- **Options considered:** Persisted search cache under `.git/lliki/`; incremental folder indexes keyed on modification times; read the Markdown on every run.
- **Decision:** No cache and no persisted search index: every run reads the files. Incremental indexing is not implemented. Measured on Windows, Python 3.13 (`tests/bench_wp04.py`, synthetic wiki of about 3.7 KB per document): 1000 documents / 3.7 MB give search about 0.3 s, `index --check` about 0.4 s and a full index refresh about 0.15 s; 100 documents take 30-80 ms.
- **Consequences:** No new runtime state (DEC-011 stays the only exception); revisit only if a real wiki exceeds several thousand documents.
- **Evidence:** `tests/bench_wp04.py` output recorded in [[tasks/LLIKI-072-wp04-knowledge-discovery-governance]].
- **Related tasks:** [[tasks/LLIKI-072-wp04-knowledge-discovery-governance]]

## DEC-026: `index --check` Contract - Exit Codes, Link Scope, JSON

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** LLIKI-072 Open Question 3 (WP02 established 0 success, 2 error/unsafe, and `--strict` mapped to 2; `index --check` already exited 1 for stale indexes before this work).
- **Options considered:** Exit 2 for stale indexes (aligns with `doctor --strict`); keep the existing 1.
- **Decision:** `index --check` exits 0 when every index is current and no knowledge link is broken, 1 when an index is missing or stale or a link is broken (the existing behaviour, kept so scripts do not break), and 2 for errors such as unsafe paths. It never creates, modifies or locks a file and makes no network call. Broken links are `[[...]]` targets that resolve to no wiki file in non-private documents; `wiki/raw`, templates, backups and the scratchpad are not scanned and links in code or comments are ignored. `--json` (schema_version 1) keeps the earlier keys (`created`, `refreshed`, `unchanged`, `stale`, `warnings`, `ok`) and adds `broken_links` (`source`, `target`) and `skipped`.
- **Consequences:** CI can gate on exit code 1; the JSON shape is documented in [[docs/KNOWLEDGE_SEARCH]] for WP07.
- **Evidence:** `src/lliki/core/indexcheck.py`, `tests/test_wp04_search_revision.py` (`IndexCheckTests`, read-only hash comparisons).
- **Related tasks:** [[tasks/LLIKI-072-wp04-knowledge-discovery-governance]]

## DEC-027: Revision Management Semantics

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** LLIKI-072 Open Questions 4 and 5, plus how stale documents appear in search and indexes.
- **Options considered:** `reviewed` bumps `updated`; a YAML library; hiding stale documents from search.
- **Decision:** `lliki doc` writes `revision_status` (`stale`, `revision-needed`, `current`), `revision_reason` and `last_reviewed`; it never changes `updated` (content edits only). `reviewed` sets `current`, records `last_reviewed` (today, or `--date`) and removes `revision_reason`; `--reason` applies only to `stale` and `revision-needed` and is kept when not given again. Writes are idempotent (identical result: no write, no backup). Front matter is edited line by line with no YAML library: unrelated keys, comments, order, line endings and BOM are preserved; front matter this editor cannot round-trip (unrecognised lines, duplicate keys) is refused with the file untouched. A document without front matter gets a minimal block and its content is untouched. An unrecognised `revision_status` value counts as `unspecified` and is flagged by `doctor --stale`. Search returns documents in every revision state, labelled with their revision data and a warning; the context-selection policy (stale excluded unless requested) is exposed as `knowledge.selection_policy` for LLIKI-073. Folder indexes append ` — stale` or ` — revision needed` to flagged entries.
- **Consequences:** Round trips are byte-preserving; no semantic inference; flagged documents are visible in indexes without opening them.
- **Evidence:** `src/lliki/core/frontmatter.py`, `src/lliki/core/revision.py`, `src/lliki/core/knowledge.py`, `tests/test_wp04_search_revision.py`.
- **Related tasks:** [[tasks/LLIKI-072-wp04-knowledge-discovery-governance]]

## DEC-028: Private Documents Are Hidden from Search Unless Explicitly Included

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** LLIKI-072 Open Question 6: whether private documents (DEC-014) are searchable locally.
- **Options considered:** Always searchable locally; never searchable; hidden by default with an explicit local opt-in.
- **Decision:** `search` omits documents with `private: true` unless `--include-private` is given; such hits carry `"private": true`. `doctor --stale` and the index link check never list private documents, and generated indexes keep skipping them. `wiki/raw/` (DEC-022), templates, backups and the scratchpad are never searched.
- **Consequences:** Default output is safe to paste or export; owners still reach their private notes locally; `lliki doc` can manage private documents because it takes an explicit path.
- **Evidence:** `src/lliki/core/knowledge.py`, `tests/test_wp04_search_revision.py` (`test_excluded_locations_and_private`).
- **Related tasks:** [[tasks/LLIKI-072-wp04-knowledge-discovery-governance]]

## DEC-029: Context Export - Selection Algorithm, Token Estimate and CLI Grammar

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** LLIKI-073 Open Questions 4 and 6 and the context part of the LLIKI-072 revision criterion: how `lliki context` selects "applicable" decisions, lessons and documents without semantic inference, how the budget is estimated, and how the new export coexists with the existing routing view.
- **Options considered:** Embeddings or an LLM selector (rejected: non-deterministic, external dependency); include everything linked (unbounded); fixed lexical ranking plus explicit links. Tokenizer-based counts (a dependency, differs per model) versus a character estimate.
- **Decision:** (1) Bare `lliki context [--json]` keeps the routing view unchanged; `--task`, `--format`, `--max-tokens`, `--include`, `--include-stale`, `--include-private` or `--evidence-content` select the export (Markdown by default, `--format json` or `--json`). (2) Selection is fixed and ordered: task document, explicit `--include` documents, documents/decision ids (`DEC-nnn`, `LL-nnn`)/files the task links to, evidence references, `AGENTS.md`/`CLAUDE.md`, then top 4 decision/lesson entries and top 4 `docs` ranked lexically from the task title and tags (weights title 10, tags 6, path 5, headings 4, body 1 up to 5; a candidate needs two distinct matching terms or one task tag). (3) Revision state uses `knowledge.selection_policy`: stale is excluded from automatic selection and reported under `omitted`, included with a warning when named with `--include` or when `--include-stale` is given; revision-needed is included with a warning; current and unspecified are eligible. (4) Private documents, `wiki/raw/` and private tasks are excluded by default and reported only as a count, never by name; a private task needs `--include-private`. (5) The budget is an estimate, `ceil(characters / 4)` over Unicode characters, default 6000, `0` = unlimited; items are included in priority order, one oversized item may be truncated (and is marked), the rest is listed as omitted with a reason. (6) Output is deterministic: no timestamps, `\n` line ends, sorted order.
- **Consequences:** The same repository snapshot and options give byte-identical output regardless of the agent or the platform line endings. The estimate may differ from any model tokenizer. Ranking is intentionally simple and explainable; selection quality can be tuned by linking documents from the task.
- **Evidence:** `src/lliki/core/contextexport.py`, `tests/test_wp05_context.py`.
- **Related tasks:** [[tasks/LLIKI-073-wp05-continuity-and-traceability]], [[tasks/LLIKI-072-wp04-knowledge-discovery-governance]]

## DEC-030: Task Lifecycle - Grammar, Transition Table and Scratchpad Policy

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** LLIKI-073 Open Questions 2, 3 and 5: which transitions are allowed, what `start` does when another task owns the scratchpad, and how the new `lliki task list|show|...` grammar coexists with `lliki tasks` (index refresh, `-n`, `new`, `counter`).
- **Options considered:** A separate `task` command (rejected: `task` is already an alias of `tasks`); automatic standby of the current task or an interactive prompt on a conflicting `start` (rejected: silent or non-scriptable); refusing by default with an explicit opt-in flag.
- **Decision:** (1) The lifecycle subcommands `list`, `show`, `start`, `standby`, `block`, `resume`, `complete`, `reopen`, `cancel` live under `tasks`, so `lliki task ...` and `lliki tasks ...` are the same and every existing `tasks` form is unchanged. (2) Canonical statuses are `planned`, `active`, `standby`, `blocked`, `completed`, `cancelled`; `todo`, `backlog`, `in-progress`, `in_progress`, `done`, `canceled` stay readable and are never rewritten by a no-op. (3) Allowed: `start` planned; `resume` standby or blocked; `standby` active or blocked; `block` planned, active or standby; `complete` active, standby or blocked; `cancel` any open status; `reopen` completed (to active) or cancelled (to planned); an equivalent repeat is an idempotent success (`reopen` of an already open task too). Everything else is refused with a hint. (4) A task becomes the scratchpad's task only through `start`, `resume` or `reopen`; if another task owns the scratchpad the command is refused unless `--standby-current` suspends that task first. Leaving commands (`standby`, `block`, `complete`, `cancel`) first save the scratchpad as a local handover snapshot, then clear the designation; unsaved working state that belongs to no task is saved as an `orphan-*` snapshot before being replaced. (5) `standby` and `complete` may omit the id when the scratchpad names exactly one task; every other command requires one. (6) Exit codes: 0 success or idempotent repeat, 1 transition refused (nothing changed), 2 usage or environment error. (7) Task front matter gains optional `status_reason` (standby, blocked, cancelled with a reason) and `completed` (date); other keys, body, line endings and comments are preserved. (8) The tasks index lists a `Standby` group only when such a task exists. (9) `complete` records a human decision only: it never checks acceptance criteria, writes no validation text and warns when the Validation section is empty.
- **Consequences:** A crashed or stopped agent can be recovered with `task standby`, `task resume` and `task complete` and no manual Markdown edits. A conflicting `start` needs one explicit flag. Tasks whose tracked status is `active` without a scratchpad claim remain valid (the scratchpad is local).
- **Evidence:** `src/lliki/core/lifecycle.py`, `src/lliki/core/indexing.py`, `tests/test_wp05_lifecycle.py`.
- **Related tasks:** [[tasks/LLIKI-073-wp05-continuity-and-traceability]]

## DEC-031: Local Task State Lives in Git's Private Directory (Extends DEC-011)

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** DEC-011 allows runtime state for the task counter only. LLIKI-073 needs local, never-tracked storage for suspended-task handover snapshots and private evidence references, keyed by task id (Open Question 1).
- **Options considered:** Files under `wiki/` with a local exclude (visible to Git tooling, easy to commit by accident); a `.lliki/` directory (prohibited); the Git common directory used by the counter and recovery backups.
- **Decision:** DEC-011 is extended to local task metadata, nothing else: `<git-common-dir>/lliki/handover/<task-key>.json` (task-scoped handover snapshots, `orphan-*.json` for unsaved scratchpad content) and `<git-common-dir>/lliki/evidence/<task-key>.json` (private evidence references). Without a Git repository the fallback is the self-ignoring `.lliki-state/` directory that recovery backups already use (it contains a `.gitignore` with `*`). Files are small JSON documents (`schema_version` 1) written atomically under a lock; an unreadable or unknown file is reported and never overwritten. No logs, no caches, no other runtime state.
- **Consequences:** Nothing here can reach a tracked file or a default export. The data is per clone (not shared between machines) and, in linked worktrees, shared through the common directory and keyed by task id. Removing the directory loses only local recovery context and private references.
- **Evidence:** `src/lliki/core/localstate.py`, `wiki/docs/repository-rules.md`, `tests/test_wp05_lifecycle.py` (`NonGitFallbackTests`).
- **Related tasks:** [[tasks/LLIKI-073-wp05-continuity-and-traceability]]

## DEC-032: Task Evidence - Private by Default, Shared Links in a Managed Section

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** LLIKI-073 Open Question 7 and the F15 privacy rules: where evidence references live, which visibility is the default, and how missing files are handled.
- **Options considered:** Shared by default (leaks local or session paths into tracked files); visibility inferred from the path or Git status (surprising); private by default with an explicit `--shared`.
- **Decision:** `lliki task evidence add TASK PATH` stores a **private** reference by default (local metadata, DEC-031); `--shared` writes it to a managed `Evidence` section of the task file (`<!-- lliki:managed:start id=task-evidence -->`) as a Markdown link relative to the task document plus `- type[: description]`. A private task can only hold private references. Only existing repository files and directories are accepted (no symlinks, nothing outside the repository, no `.git`); paths are stored as repository-relative `/` paths whatever the input form. A path is unique per task: repeating `add` is an idempotent success (the first type and description are kept), the same path in the other visibility is refused. `remove` drops the reference only, never touches the file, and works when the file is already gone. `list` marks missing files; `list --check` exits 1 when one is missing; `doctor` warns (`task-evidence-missing`) for shared references only. Evidence contents are never parsed or evaluated; the export lists shared references (private only with `--include-private`) and includes file text only with `--evidence-content`. Types: `validation`, `implementation`, `research`, `session`, `investigation`, `general` (default). Exit codes: 0 success, 1 refused or missing with `--check`, 2 error.
- **Consequences:** Nothing private reaches tracked files or default exports; sharing is a deliberate act and warns when the file is not tracked by Git. Having evidence says nothing about validation.
- **Evidence:** `src/lliki/core/evidence.py`, `tests/test_wp05_evidence.py`.
- **Related tasks:** [[tasks/LLIKI-073-wp05-continuity-and-traceability]]

## DEC-033: EXTENSIONS.md Lives at the Repository Root; Packaging Left Unchanged

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** LLIKI-074 Open Question 1: root versus `wiki/docs/`, and the MANIFEST.in implication.
- **Options considered:** `wiki/docs/EXTENSIONS.md` (project knowledge, but hidden from outside developers); root file (visible next to README, as the roadmap lists it); root file plus a `MANIFEST.in` change.
- **Decision:** `EXTENSIONS.md` is at the repository root. It links to, and does not duplicate, the per-feature contract documents in `wiki/docs/`. `MANIFEST.in` and `pyproject.toml` are not changed in WP07 (protected packaging paths); the sdist therefore does not include the file until a release owner adds `include EXTENSIONS.md`. The file is for people building integrations from the repository, and `lliki version --contract` exposes the version for installed copies.
- **Consequences:** One visible entry point; no packaging risk before v0.9. Follow-up for the release: add `EXTENSIONS.md` to `MANIFEST.in` if the sdist should carry it.
- **Evidence:** `EXTENSIONS.md`, `tests/test_wp07_contract.py` (`SpecDocumentTests`).
- **Related tasks:** [[tasks/LLIKI-074-wp07-open-extension-contract]]

## DEC-034: Extension Contract Versioning - MAJOR.MINOR Plus Per-Output schema_version

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** LLIKI-074 Open Question 2: the versioning scheme and compatibility window were Unknown.
- **Options considered:** Reuse the package version (couples integrations to release cadence); one global integer (too coarse for filesystem and metadata rules); a contract `MAJOR.MINOR` plus the integer `schema_version` already carried by each JSON output.
- **Decision:** The contract has its own `MAJOR.MINOR` version, independent of the package version, starting at `0.9` (a release candidate; it becomes `1.0` with the stabilization release). Each stable JSON output keeps an integer `schema_version` (currently `1` for all of them). Additive changes (new keys, commands, options, enum values, doctor codes) change no version; consumers must ignore unknown keys and tolerate unknown codes. Breaking changes bump the affected `schema_version` (or the contract MAJOR for filesystem and metadata rules) and are listed in the changelog; while the contract is `0.x` that may happen in a minor contract release, from `1.0` only with a new MAJOR. `lliki update` is the only migration path.
- **Consequences:** Integrations gate on `lliki version --contract --json` and each document's `schema_version`. The constants live in `lliki/__init__.py` (`EXTENSION_CONTRACT_VERSION`, `JSON_SCHEMA_VERSION`) and a test compares them with the document.
- **Evidence:** `src/lliki/__init__.py`, `EXTENSIONS.md` section 1, `tests/test_wp07_contract.py`.
- **Related tasks:** [[tasks/LLIKI-074-wp07-open-extension-contract]]

## DEC-035: Stable and Provisional Surfaces; Additive schema_version and `version --contract`

- **Date:** 2026-12-19
- **Status:** Accepted; partly superseded by DEC-049
- **Context:** LLIKI-074 Open Questions 3 and 4: which commands are stable at v0.9 and whether the contract version is exposed by a command. `doctor --json`, the `context --json` routing view, `sessions import --json` and `config show --json` carried no top-level `schema_version`; DEC-029 (and a WP05 test) require the routing view to stay unchanged.
- **Options considered:** Declare only the already versioned outputs stable; add `schema_version` everywhere including creation outputs; change `version --json` to print JSON (breaks a script that passes `--json` without `--check` and parses text).
- **Decision:** Stable (documented, `schema_version`, locked by tests): `version --contract`, `search`, `index --check`, `doctor`, `context` export, plus the `context` routing view (stable key set, deliberately unversioned per DEC-029), `task list|show` and every lifecycle transition, `task evidence`, `doc`, `sessions import`, `config show`. Provisional (documented, no `schema_version`, shape may change in a minor contract release): creation `-n --json` results, `integration status`, `update`, `readme`, `templates`, `tasks counter`, `version --check`, `index --json` refresh output. Added `schema_version` (value 1, as the first key) to `doctor --json`, `sessions import --json` and `config show --json` (not to the routing view); the non-JSON `config show` output is unchanged. The contract version is printed only by the new, purely additive `lliki version --contract [--json]`; plain `lliki version`, `--version` and `version --json` behave as before.
- **Consequences:** No existing consumer breaks (a new key and a new flag only). Provisional outputs can be promoted later by adding `schema_version`.
- **Evidence:** `src/lliki/cli.py`, `tests/test_wp07_contract.py`.
- **Related tasks:** [[tasks/LLIKI-074-wp07-open-extension-contract]]

## DEC-036: Local State Is Not an Integration Interface; CocoIndex/ccc Stays Documentation-Only

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** LLIKI-074 Open Questions 5 and 6: how to treat `.git/lliki/` and `.lliki-state/`, and how much of the LLIKI-051 pilot to turn into an example.
- **Options considered:** Document the JSON file formats of the local state as a contract; document the locations as internal and expose their effect through commands; ship a `ccc` example script or helper.
- **Decision:** The locations of local state (task counter, handover snapshots, private evidence references, locks, temporary files, recovery backups, user config) are listed for transparency but are **Internal**: integrations use `tasks counter`, `task show`, `task evidence list` and `config show --json`, never the files. CocoIndex/`ccc` is described in `EXTENSIONS.md` as an optional external reference integration at the filesystem extension point, with no dependency, no core code path, no example script and no support promise; setup remains in `wiki/docs/development-workflow.md`. A test asserts that core source never mentions it. The worked example is a generic, dependency-free script over the CLI/JSON surfaces.
- **Consequences:** Local state formats stay free to change under DEC-011/DEC-031; the pilot is not implied to be supported.
- **Evidence:** `EXTENSIONS.md` sections 3.2 and 12, `tests/test_wp07_contract.py` (`test_cocoindex_is_optional_and_external`).
- **Related tasks:** [[tasks/LLIKI-074-wp07-open-extension-contract]], [[tasks/LLIKI-051-cocoindex-pilot]]

## DEC-037: An Explicit `--filename` Stem Is a Title Source (Amends DEC-017)

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** The final functional test (LLIKI-076) showed `note -n 'This body differs' --filename chosen-name.md` titled the note from the body first line, while the roadmap order is `--title`, first H1, explicit filename stem, first non-empty line, generated fallback. DEC-017 had limited "filename stem" to the `--file` name and said `--filename` never changes the title, which left the roadmap term ambiguous.
- **Options considered:** Keep DEC-017 (only a `--file` name counts); treat the explicit `--filename` stem as the roadmap's "explicit filename stem", with a `--file` name as the next stem source.
- **Decision:** The "filename stem" step uses the `--filename` stem first and the `--file` source name second. Resolved order: `--title`, first H1 outside fenced code, front-matter title of supplied content (unchanged from DEC-017), filename stem, first non-empty text line, generated fallback. The stem is humanized (`chosen-name.md` -> `Chosen name`), the body stays intact (no H1 removed or duplicated), and the file name still comes from `--filename`. This supersedes only the DEC-017 sentence about `--filename`.
- **Consequences:** A user who names the file gets the matching title in front matter and the generated H1; `title_source` is `filename`. Creation date, private-by-default exclusion and `--index` behave as before.
- **Evidence:** `src/lliki/core/creation.py`, `tests/test_wp03_note_creation.py` (`FilenameTitlePrecedenceTests`).
- **Related tasks:** [[tasks/LLIKI-091-note-filename-title-precedence]], [[tasks/LLIKI-070-wp03-markdown-creation-config-templates]]

## DEC-038: The Tracked Tasks Index Never Links the Ignored Scratchpad; An Absent Ignored Scratchpad Is Not a Doctor Finding

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** LLIKI-076 found that a `git clone --no-local` has no `wiki/tasks/scratchpad.md` (gitignored, local handover state), yet the generated tasks index linked `[[tasks/scratchpad|Agent Scratchpad]]` whenever the file existed locally. In a clean clone `doctor --strict` exited 2 (missing-file, missing-scratchpad, stale-index, broken-link) and `index --check` exited 1.
- **Options considered:** Link only when the file exists (still differs per clone); link only when tracked (never true by design); drop the link; add an `info` doctor severity (breaks the documented `error`/`warning` contract, DEC-035).
- **Decision:** Index generation never emits a link to the scratchpad, so its bytes do not depend on the ignored file's presence. The `Current Task` route is unchanged and still read from the local scratchpad (`context`, `task` routing, scratchpad creation by `init`/`update` are untouched). `doctor` reports `missing-file`/`missing-scratchpad` for the scratchpad only when it is absent **and** not covered by the `.gitignore` entry; an absent, ignored scratchpad is normal local state and not a finding. Present-scratchpad checks and `scratchpad-not-ignored`/`scratchpad-tracked` are unchanged. The example CI workflow no longer needs its placeholder-scratchpad step.
- **Consequences:** A clean clone of a repository whose committed tasks index has no active `Current Task` passes `doctor --strict` and `index --check`. Residual: the `Current Task` region is still derived from the local scratchpad, so committing a refreshed index while a task is active makes a clean clone report that index as stale; completing the task resets the scratchpad and the index.
- **Evidence:** `src/lliki/core/indexing.py`, `src/lliki/core/doctor.py`, `tests/test_clean_clone_scratchpad.py` (including a real `git clone --no-local` fixture), `tests/test_onboarding_examples.py`.
- **Related tasks:** [[tasks/LLIKI-092-clean-clone-scratchpad-link]], [[tasks/LLIKI-076-final-functional-test]]

## DEC-039: Session `--last` Stays Claude-Only; Other Agents Are Documented as Source-Only

- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** The roadmap asks for local session copy for Claude, Codex, OpenCode, Pi and Hermes. LLIKI-076 confirmed that synthetic `--source` imports work for all five agents but `--last` is enabled for Claude Code only (LLIKI-090). Codex has no repository marker in the stored path, Pi's folder rule is not machine-verified, and OpenCode and Hermes keep sessions in shared SQLite databases that lliki refuses to copy individually (DEC-020 to DEC-023).
- **Options considered:** Implement `--last` per agent without a verified repository match; implement it only for agents with a verified match (none beyond Claude today); document source-only behavior.
- **Decision (user decision):** "Document source-only for now." `--last` is supported for Claude Code only. Codex, OpenCode, Pi and Hermes require `--source` or `sessions.source_overrides.<agent>`; OpenCode and Hermes SQLite databases stay refused. The CLI refusal text states this plainly and the session import docs and README carry a support matrix.
- **Consequences:** No unverified repository matching can select another repository's session. Enabling `--last` for any further agent later requires per-agent validation first: verified storage location, a repository match that needs no content parsing, and synthetic fixtures for selection, SHA-256 identity, conflict, dry-run, privacy and symlink refusal.
- **Evidence:** `src/lliki/core/sessions.py` (`resolve_last`), `tests/test_wp06_session_import.py` (`test_unverified_agents_refuse_last_and_require_source`), `wiki/docs/SESSION_IMPORT.md`.
- **Related tasks:** [[tasks/LLIKI-090-session-last-for-all-agents]], [[tasks/LLIKI-071-wp06-local-session-import]], [[tasks/LLIKI-076-final-functional-test]]

## DEC-040: One Numbered Agent Menu, a Setup Summary Before Confirmation, and a Private `wiki/raw/` Created by init/update

- **Date:** 2026-12-20
- **Status:** Accepted
- **Context:** Manual testing of the installed build (LLIKI-093, reviewed externally and accepted by the user) found that custom setup asked twice for overlapping things (typed integration names, then typed agent contract files), offered `generic` although `AGENTS.md` is mandatory, confirmed without showing what would be written, and never created `wiki/raw/` although sessions import, doctor and the privacy rules assume it.
- **Options considered:** Keep two typed prompts; one numbered multi-select; add an `info` doctor severity or a tracked `.gitkeep`/`.gitignore` entry for `wiki/raw/` (DEC-014, DEC-038); require `wiki/raw/` in `doctor`.
- **Decision (user decision):** (1) Custom setup asks one numbered multi-select (`1,3`, whitespace and duplicates tolerated, typed names still accepted, Enter = `AGENTS.md` only, invalid input re-asked). The entries come from one registry (`core.agents.MENU_AGENTS`): choosing an agent installs its contract file and its repository-local integration together through the existing `resolve_agents` + `install_selected` path. `generic` is not an entry; agents that read `AGENTS.md` natively are listed as compatible. Existing integrations are never removed, `--integrate`/`--agent` are unchanged, `integration install` keeps its narrower scope (skill and hooks for Claude), and `update` re-syncs an already-installed Claude skill through the same installer. (2) `build_setup_plan`/`render_setup_summary` derive a read-only summary from the exact `SetupConfig` that `initialize_repository` executes; it is printed in default and custom interactive mode and for `--dry-run`, before `Proceed with this setup? [Y/n]`, and cancelling writes nothing. (3) The template pack gains `private_directories: ["wiki/raw"]` (a pack without the key falls back to the built-in default). `init` and `update` create the directory (no placeholder file) and add `/wiki/raw` to `.git/info/exclude`; a tracked `.gitignore` entry is not used. `doctor` checks its structure when present and reports `missing-private-directory` only where this checkout excluded it locally, so a fresh clone (empty directories are not tracked) still passes `doctor --strict` and `index --check`; `lliki update` recreates it. `sessions import` still creates `wiki/raw/sessions` on demand.
- **Consequences:** The prompt text of custom mode changed (tests updated); shared evidence stored under `wiki/raw/` now needs `git add -f`. No new doctor severity and no JSON shape change, so the extension contract is untouched.
- **Evidence:** `src/lliki/core/agents.py`, `src/lliki/core/setupplan.py`, `src/lliki/core/bootstrap.py`, `src/lliki/core/doctor.py`, `src/lliki/integrations/install.py`, `tests/test_ux1_setup.py`.
- **Related tasks:** [[tasks/LLIKI-093-ux-feedback-1]], [[tasks/LLIKI-071-wp06-local-session-import]]

## DEC-041: One Version Source - `pyproject.toml`, Read at Runtime from Installed Metadata or the Source Checkout

- **Date:** 2026-12-20
- **Status:** Accepted
- **Context:** A user testing the installed build saw `lliki 0.4.1` in `lliki version` and the `lliki init` banner. The version was declared in `pyproject.toml` and again as `__version__` in `src/lliki/__init__.py`, a duplicate that can drift (the release checklist asked for both to be edited by hand). A development machine can also hold an old editable install whose recorded metadata (`0.4.0` here) differs from the code that is actually loaded.
- **Options considered:** Keep two hand-edited strings; setuptools dynamic version (`attr`), which needs a pyproject change beyond the version; generate a version file at build time; read `importlib.metadata` only (stale for editable installs and `PYTHONPATH=src` runs).
- **Decision (user decision):** `pyproject.toml` `version` is the only declaration (set to `0.9.0` for this change, the one authorized edit of that protected file). `src/lliki/_version.get_version()` resolves it at import time: the installed distribution metadata when that distribution lists this package's own `__init__.py` at this location; else `[project] version` of the `pyproject.toml` next to the `src/` this package was loaded from (editable installs and `PYTHONPATH=src`, never a stale copy elsewhere); else any installed `lliki` distribution; else `0+unknown`. It never raises and needs no TOML library (Python 3.9). `lliki.__version__`, `lliki version`, `lliki --version`, `lliki version --contract` and the init banner all use it. Installing or initializing never changes the version.
- **Consequences:** A release changes `pyproject.toml` and `CHANGELOG.md` only (`wiki/docs/RELEASE_PROCESS.md` updated). The release chain still dates and renames the changelog section and bumps for the real release. No packaging, workflow or script file changed.
- **Evidence:** `src/lliki/_version.py`, `tests/test_ux1_version.py`, a wheel built from a copy of the working tree and installed into a fresh virtual environment reported `0.9.0` on every interface.
- **Related tasks:** [[tasks/LLIKI-093-ux-feedback-1]]

## DEC-042: `notes list` Follows `tasks list` and Reads the Folder; Top-Level Help Is Generated and Grouped

- **Date:** 2026-12-20
- **Status:** Accepted; partly superseded by DEC-044 and DEC-069
- **Context:** `notes list` existed but printed `path  title` lines (or a bare JSON array), listed notes in reverse name order, was not discoverable (a bare `notes` was an error) and `lliki --help` was a flat, version-dependent argparse listing of 19 commands plus aliases.
- **Options considered:** Keep the bare JSON array for compatibility; list from `notes-index.md`; hide private notes by default (the first brief) versus list them marked (the accepted review); hand-write the help text versus generate it.
- **Decision (user decision):** `notes list` reads `wiki/notes/*.md` itself (indexed or not, private notes included and marked `[private]`; generated indexes, hidden/temporary files, `.bak`/`.BAK` backups, symlinks and subfolders skipped), is read-only, and prints one line per note (file name, creation date, title) with a `N note(s) in wiki/notes/` footer like `tasks list`. Order: creation date (undated first), then file name. Filters: `--tag` (repeatable, all must match), `--private`, `--public`. `--json` prints an object (`schema_version`, `filter`, `location`, `count`, `notes`, `warnings`) instead of the former bare array; each note has `path`, `name`, `filename`, `title`, `created`, `updated`, `tags`, `private`. Title: first H1, else front-matter title, else file name; date: front-matter `created`, else a date-prefixed file name. A bare `notes`/`note` shows the list plus a usage hint. The note list is not part of the extension contract (EXTENSIONS.md), so no contract field changed; `search` and `context` keep excluding private notes. The top-level `--help` is rendered by `_GroupedHelpParser` from the registered sub-commands (one-line summaries in `COMMAND_GROUPS`, aliases inline, always `options:`), a command missing from the table is listed under `Other`, and per-command help is untouched.
- **Consequences:** Scripts that parsed the old `notes list --json` array must read `notes[]`. New commands must be added to `COMMAND_GROUPS` (a test fails otherwise).
- **Evidence:** `src/lliki/core/notes.py`, `src/lliki/cli.py`, `tests/test_ux1_notes.py`, `tests/test_ux1_help.py`.
- **Related tasks:** [[tasks/LLIKI-093-ux-feedback-1]], [[tasks/LLIKI-044-notes-workflow]]

## DEC-043: Strict-Name Legacy Backups in a Lliki Backup Folder or Next to Their Base File Are Lliki-Owned

- **Date:** 2026-12-20
- **Status:** Accepted
- **Context:** WP01 (LLIKI-054, LLIKI-060) kept every backup without an ownership sidecar as manual review because "ownership cannot be proven by file-name suffix alone". Early lliki versions wrote `<name>.bak.<%Y%m%d-%H%M%S-%f>` (and later `wiki/tasks/.backup/`) with no sidecar, so after the sidecar format arrived every old backup stayed unresolved forever: a user's test repository showed 23 such files and `Removed: 0`.
- **Options considered:** Keep everything manual (the user's complaint); delete any `*.bak*` / `*.BAK` next to a same-named file (would delete user files such as `x.BAK` or `x.bak.1`); infer ownership from content (needs reading user files, ambiguous); accept lliki's exact historical name pattern as evidence, bounded by location.
- **Decision (user decision):** A file without a sidecar is a lliki-owned legacy backup when its name matches `<base>.bak.<YYYYMMDD>-<HHMMSS>-<6 digits|6 hex>` (only `bak` is case-insensitive, the date must be a real calendar date) AND either it lies in a lliki backup folder (`wiki/tasks/.backup`, the Git-private `lliki/backups` directory) or `<base>` exists as a regular file in the same directory. The pattern is lliki's own: 6 digits is the old microsecond stamp, 6 lowercase hex the current random token, so a user file is unlikely to carry it next to its base file. Such files follow the same rules as sidecar-backed backups: the age is the timestamp in the name (mtime only if that cannot be converted), the retention period is the same (`--retention-days`, `backups.retention_days`, default 7), younger files are `skipped (within retention period)`, older ones are removed with the reason `legacy lliki backup (name pattern + base file present)` or `... + lliki backup folder)`. Everything else stays manual review and is never deleted: `x.BAK`, `x.bak.1`, `x.bak.old`, near-miss names (invalid date, other tail length, upper-case hex, trailing text), a strict name whose base file is missing outside a backup folder, non-regular files and symlinks. Scanned directories, symlink/junction handling, dry-run purity, result lines, exit codes and JSON shape are unchanged. Result codes are the existing `expired-backup` and `retained-backup`, so `doctor` stops warning about proven legacy backups (the `legacy-backup` warning remains for unproven ones).
- **Consequences:** Narrowly supersedes the WP01 rule "no sidecar means manual review" (LLIKI-054, LLIKI-060) for strict-pattern files only; LLIKI-076 test case 9 (`x.BAK`, `x.bak.1` retained) still holds. A user file deliberately named exactly like a lliki backup next to its base file will be removed after retention; this is the accepted trade-off. Dry-run first to review: `lliki cleanup --dry-run`.
- **Evidence:** `src/lliki/core/cleanup.py`, `tests/test_cleanup_legacy_backups.py` (all reported shapes, symlink and junction escape, dry-run tree hash, idempotence), `git show 787f416:src/lliki/core/patching.py` (original naming).
- **Related tasks:** [[tasks/LLIKI-094-cleanup-legacy-backups]], [[tasks/LLIKI-054-core-filesystem-reliability]], [[tasks/LLIKI-060-cleanup-uppercase-backup-candidates]], [[tasks/LLIKI-076-final-functional-test]]

## DEC-044: Bare `notes`, `tasks` and `explore` Print Help and the List and Never Write; `tasks` No Longer Refreshes the Index

- **Date:** 2026-12-20
- **Status:** Accepted
- **Context:** A bare `lliki tasks` silently rewrote `wiki/tasks/tasks-index.md` and printed `created/refreshed/unchanged` (DEC-009), a bare `lliki notes` listed notes without any help (DEC-042) and a bare `lliki explore` was an error (`Use 'exploratory -n TEXT'...`). The three category commands behaved differently, none of them told the user what the command can do, and one of them wrote files from what looks like a read-only invocation.
- **Options considered:** Keep the refresh on a bare `tasks` and only add help; print the list first and the help after; print only the help; make a bare command an error that names the subcommands; print the command help, a blank line and the list and never write.
- **Decision (user decision):** A bare `notes`, `tasks`, `explore`, `decisions` or `lessons` (and the `note`, `task`, `exploratory`, `decision`, `lesson` aliases) with no subcommand and no `-n`/`--file`/`--stdin` prints the command's own help (`parser.format_help()`, the text of `<command> --help`), a blank line, and the list output of the category's `list` command. It never writes: no index refresh, no task counter, no backup. `--json` prints only the list JSON (no help). The list is loaded before anything is printed, so a missing wiki folder is `ERROR: Missing wiki/<folder> (run lliki init/update first)` with exit code 2 and an empty stdout. The explicit way to refresh the tasks index is `lliki index tasks` (or `lliki index`); creating a task with `-n` still refreshes it. `explore list` is added with the `notes list` conventions (file name, creation date, title, `[private]`, count footer, `--tag`, `--private`/`--public`, `--json`; non-indexed documents included; generated indexes, hidden/temporary files, backups and symlinks excluded). `--file` and `--stdin` without `-n` imply capture, since they can only mean creating a document.
- **Consequences:** Narrowly supersedes the part of DEC-009 that made a bare `tasks` refresh the index and the bare-`notes` usage hint of DEC-042. Scripts that relied on `lliki tasks` to refresh must call `lliki index tasks`; `lliki tasks --json` now prints the `tasks list --json` shape instead of the refresh result (not part of the extension contract, EXTENSIONS.md lists `index`, not a bare `tasks`). The `lliki tasks --dry-run` form stays valid and is still write-free.
- **Evidence:** `src/lliki/cli.py` (`_bare_help_and_list`, `_wants_creation`, `command_explore`), `src/lliki/core/exploratory.py`, `tests/test_bare_lists.py` (help + list shape, tree hash identical, stale index not refreshed, counter untouched, empty categories, aliases, `--json`, missing folder).
- **Related tasks:** [[tasks/LLIKI-095-bare-lists-and-records]]

## DEC-045: Decisions and Lessons Are Command Groups With Lock-Protected Automatic Ids

- **Date:** 2026-12-20
- **Status:** Accepted
- **Context:** Decisions and lessons could only be added with `lliki append decision|lesson`, which needs the caller to write the whole entry, including a free `DEC-nnn` id. Ids were chosen by hand (collisions and gaps), nothing could list or search the entries, and a duplicate id was accepted silently. The files contain a commented template entry (`## DEC-001: Decision title` inside an HTML comment) and lessons are out of numeric order (`LL-003`, `LL-002`, `LL-001`, `LL-004`).
- **Options considered:** Keep `append` as the only writer; add `decision new` / `lesson new` as extra subcommands of `append`; allocate ids from the entry count or from a counter file (needs new runtime state, forbidden by DEC-011); make `decisions` and `lessons` full command groups that allocate the id from the file itself under the existing file lock.
- **Decision (user decision):** `lliki decisions` and `lliki lessons` (aliases `decision`, `lesson`) are command groups like `notes`/`tasks`: bare = help + list, `list` (`--status` for decisions, `--limit`, `--json`; id, date, status for decisions, title; sorted by numeric id), `search TERMS` (deterministic lexical search limited to the file's entries, reusing `core/search.py` `_score`, `fold` and `tokenize`; `--limit`, `--json`; exit 0 also without matches, 2 on error), `show ID` and `new`. `new --title T` (required, otherwise exit 2) appends `## DEC-<nnn>: <title>` / `## LL-<nnn>: <title>` and the file's bullet fields (Date, Status default `Accepted` for decisions, Context, Options considered, Decision, Consequences, Evidence, Related tasks / Observed behavior, Root cause, Resolution, Prevention, Evidence, Related tasks), with one flag per field, repeatable `--options` and `--task` (a task that exists becomes `[[tasks/<file>]]`), `--date`, `--file`/`--stdin` for the field bullets (the flags win), `--dry-run` (exact entry and id that would be assigned) and `--json`. A field that was not supplied is written as `TBD`; content is never invented. The id is `max(existing numeric suffix of ^## DEC-(\d+) / ^## LL-(\d+) headings) + 1`, formatted with at least three digits, ignoring text inside HTML comments and fenced code; ids are never reused and gaps and out-of-order entries are fine. Reading the file, allocating the id and writing it (`atomic_write`, bytes and newline style of the existing file kept, one blank-line separator, no BOM added) happen in one critical section under `file_lock`, so concurrent callers get distinct ids. Existing entries are never rewritten and no index is refreshed (the files are not indexed pages; `doctor` and `index --check` stay as healthy as before). A file that ends inside an HTML comment or an unclosed fence is refused.
- **Consequences:** `lliki decisions new` / `lessons new` are the preferred way to record entries (README, CHANGELOG); `lliki append decision|lesson` stays for compatibility (DEC-046). Fields containing HTML comment markers or an unclosed code fence are refused because they would change how the rest of the file is read. Search results are entry-scoped; the shared file path is not part of the score. New code uses `core/records.py`; `core/search.py` only gained the alias `score_document`.
- **Evidence:** `src/lliki/core/records.py`, `src/lliki/cli.py` (`_add_records_parser`, `command_records`), `tests/test_records.py` (fresh `DEC-001..`, `DEC-044` after `DEC-043`, gaps, out-of-order, commented template, fenced sample, CRLF, BOM, threads and processes, read-only tree hashes, `doctor`/`index --check`).
- **Related tasks:** [[tasks/LLIKI-095-bare-lists-and-records]]

## DEC-046: Generic `append` With Strict Safety Rules; `append decision|lesson` Uses the Record Logic

- **Date:** 2026-12-20
- **Status:** Accepted (partly superseded by DEC-070 on command placement)
- **Context:** `lliki append` only accepted `decision` or `lesson`, appended the entry verbatim (a duplicate id was accepted) and `notes append` had its own, whitespace-normalising implementation. Users also need to add text to notes, tasks, exploratory documents and docs without opening an editor, and an agent that is told to "append" must not be able to escape `wiki/` or damage generated regions.
- **Options considered:** Keep `append` as a decision/lesson-only command and add `notes append`-style commands per folder; make `append` free-form and rely on the caller; generic `append` with strict refusals plus a record-aware path for the old `decision`/`lesson` forms; drop `append decision|lesson` (rejected by the user: it is documented in EXTENSIONS.md).
- **Decision (user decision):** `lliki append <target> [TEXT] [--file F | --stdin] [--heading H] [--level N] [--dry-run] [--json]` appends to the end of an existing `*.md` file below `wiki/`. TARGET is a repository-relative path (absolute paths, `..` and anything outside `wiki/` are refused) or a short name resolved like `notes show` / `tasks show`: an exact name or task id (notes, tasks, exploratory, `wiki/docs`, files directly in `wiki/`) first, then part of a note or exploratory name; more than one candidate is an error that lists them. Refused with exit 2 and nothing written: symlinks and Windows junctions (also through a parent), non-Markdown, binary (NUL) and non-UTF-8 files, generated indexes (`*-index.md`, including `wiki-index.md`), `wiki/raw/` evidence, hidden or backup files, a file that ends inside a `lliki:managed` / `lliki:generated` region (or has unbalanced markers) or inside an unclosed code fence, and a missing file (append never creates one). Existing bytes are preserved, exactly one blank line separates old and new text (the file's newline style is kept), `--heading H` adds `## H` (`--level 3` gives `### H`), and `updated:` is rewritten only when the front matter already has an `updated` key. TEXT may be omitted only with `--file`/`--stdin` or in an interactive terminal; otherwise it is refused (DEC-017). The folder index is refreshed only if the document's index label changed. `lliki append decision|lesson` (aliases `decisions`/`lessons` too) keeps working and is updated to the record logic: the entry must begin with `## `; a heading without a `DEC-`/`LL-` id receives the next id (`## Title` becomes `## DEC-nnn: Title` with the next free number), a heading whose id already exists in the file is refused with a clear error, any other id is accepted as written (as before); the file is read from `--file`, TEXT or stdin (stdin without `--stdin`, as documented in EXTENSIONS.md). Appending a `## ...` block to `wiki/decisions.md` or `wiki/lessons_learned.md` by path goes through the same logic. `lliki notes append` keeps its note-specific shaping (bullets, heading section) and shares the byte-preserving write.
- **Consequences:** `append` moves from the Knowledge to the Maintain group of the top-level help ("Append text to a wiki document"). A duplicate id that `append decision` used to accept is now an error, and an entry without an id gets one; both stay inside the documented `## ` contract of EXTENSIONS.md, whose text is unchanged. `notes append` no longer normalises trailing blank lines of the note (it keeps them) and refuses a note that ends inside an unclosed code fence. A README or other file outside `wiki/` can no longer be targeted.
- **Evidence:** `src/lliki/core/append.py`, `src/lliki/core/docappend.py`, `src/lliki/core/records.py` (`append_entry_text`), `tests/test_append.py`, `tests/test_wp07_contract.py` (the documented `append decision` interface), `tests/test_filesystem_reliability.py` (concurrent appends).
- **Related tasks:** [[tasks/LLIKI-095-bare-lists-and-records]]

## DEC-047: One Public 1.0.0 Release Instead of a Per-Milestone Release Chain; the v0.5-v0.9 Markers Are Deleted

- **Date:** 2026-12-20
- **Status:** Accepted; partly superseded by DEC-048
- **Context:** The roadmap planned the milestones v0.5 to v0.9 and then v1.0, each with a local planning marker, and `pyproject.toml` was set to `0.9.0` while the features were developed (DEC-041). PyPI only has `0.2.1` to `0.4.1`; the intermediate milestones were never published. Publishing five more versions that nobody installed would add release overhead and changelog sections for states no user ever ran.
- **Options considered:** Release every milestone in order (0.5.0 to 0.9.0, then 1.0.0); release one intermediate version and then 1.0.0; publish a single version, 1.0.0, that covers everything since 0.4.1.
- **Decision (user decision):** Publish one version, `1.0.0`. The v0.5 to v0.9 milestone markers were deleted and there is no per-milestone release. `pyproject.toml` `version` is `1.0.0` (the one authorized edit of that protected file for this change; nothing else in it, in packaging, `.github/`, `scripts/` or `MANIFEST.in` changed). `CHANGELOG.md` has one `1.0.0 - 2026-12-20` entry for a user upgrading from 0.4.1, with upgrade notes first, above a fresh empty `Unreleased` header. This preparation creates no tag and pushes nothing; the tag `v1.0.0` (which starts the Release workflow) is created by the orchestrator later and PyPI publication is done by the user.
- **Consequences:** Users go from 0.4.1 to 1.0.0 in one step and read one changelog entry, so every behavior change since 0.4.1 is listed under "Upgrade notes / behavior changes". The extension contract version stays `0.9` (`EXTENSION_CONTRACT_VERSION`, `tests/test_wp07_contract.py`); `EXTENSIONS.md` still says the contract becomes `1.0` with the stabilization release, which is an open owner decision (a contract revision under DEC-034) and was not changed here. RELEASE-001 stays active and LLIKI-075 stays planned: Linux, macOS and Python 3.9 CI evidence for the release commit, the PyPI publish and the tag are still outstanding.
- **Evidence:** `pyproject.toml`, `CHANGELOG.md`, `wiki/docs/RELEASE_PROCESS.md`, `tests/test_ux1_version.py`; build and install checks recorded in LLIKI-096.
- **Related tasks:** [[tasks/LLIKI-096-release-1-0-0-preparation]], [[tasks/LLIKI-075-v1-stabilization]], [[tasks/RELEASE-001-public-release]]

## DEC-048: Extension Contract 1.0 Ships With Package 1.0.0

- **Date:** 2026-12-20
- **Status:** Accepted
- **Context:** DEC-034 started the extension contract at `0.9` and said it becomes `1.0` with the stabilization release. DEC-047 publishes only package `1.0.0` (the v0.5-v0.9 milestones were never released) and left the contract at `0.9` as an open owner decision (LLIKI-096, Open Items).
- **Options considered:** Keep `0.9` in the first stable package and bump the contract in a later `1.x` package; publish contract `1.0` together with package `1.0.0`.
- **Decision (user decision):** The contract version is `1.0` and ships with package `1.0.0`. Only the version string changes: JSON shapes and key sets, `schema_version` (still `1` everywhere), exit codes, file layout, front matter rules and the stability tiers are unchanged. The compatibility wording in `EXTENSIONS.md` goes no further than it already did: from `1.0` a breaking change requires a new contract MAJOR, with the bump and a changelog entry; no new guarantee is added. The contract and package versions stay independent (DEC-034): `EXTENSION_CONTRACT_VERSION` is a plain constant and no code checks one against the other.
- **Consequences:** `lliki version --contract` prints `extension contract 1.0 (lliki 1.0.0)` and `--json` reports `"extension_contract": "1.0"`. The example integration now gates on contract major `1` (minor `0` or higher) and refuses `0.9` (never published) and `2.x`. A consumer pinned to contract major `0` could only have been written against unpublished builds and needs to accept `1.x`. This supersedes the sentence in DEC-047 that the contract version stays `0.9`; the rest of DEC-047 stands.
- **Evidence:** `src/lliki/__init__.py`, `EXTENSIONS.md` (sections 1.1, 1.3 and 14), `README.md`, `examples/extension-integration/wiki_health_report.py`, `tests/test_wp07_contract.py`.
- **Related tasks:** [[tasks/LLIKI-096-release-1-0-0-preparation]], [[tasks/LLIKI-074-wp07-open-extension-contract]]

## DEC-049: `lliki version --json` Prints the Stable Version Document

- **Date:** 2026-12-23
- **Status:** Accepted
- **Context:** Review of the post-`0dac109` chain found that `lliki version` accepted `--json` (advertised in `--help` and `docs/COMMANDS.md`) but ignored it and printed the human text, and that `LLIKI_AGENT=1` did not apply its JSON default to `version`. DEC-035 had left plain `version --json` unchanged to avoid breaking a script that passes `--json` without `--check` and parses text.
- **Options considered:** Leave the flag ignored and document that it only affects `--contract`/`--check`; or implement the version JSON document for plain `version`, superseding the DEC-035 sentence.
- **Decision:** Plain `lliki version --json` prints the same stable version document as `lliki version --contract --json`: `schema_version`, `version` and `extension_contract`. `--pretty` indents it, `LLIKI_AGENT=1` defaults `lliki version` to compact JSON, and `--no-json` restores `lliki <version>`. Plain `lliki version` without the profile and `lliki --version` keep their text output. This supersedes the `version --json` clause of DEC-035; the rest of DEC-035 stands.
- **Consequences:** A script that passed `--json` to plain `version` and parsed text now receives the documented JSON document; `version --contract --json` and `version --check --json` keep their shapes; the new stable output carries `schema_version` without bumping any existing one.
- **Evidence:** `src/lliki/cli.py` (`_version_document`, `command_version`), `EXTENSIONS.md` sections 1.1 and 6.2, `docs/COMMANDS.md`, `tests/test_ux1_version.py`, `tests/test_agent_profile.py`, `tests/test_output_flag_precedence.py`.
- **Related tasks:** [[tasks/LLIKI-074-wp07-open-extension-contract]]

## DEC-050: Task Transitions Preflight Every Write Target; Refused Symlink Targets Are Exit 1 With Recovery Steps

- **Date:** 2026-12-25
- **Status:** Accepted
- **Context:** With `wiki/tasks/scratchpad.md` symlinked (benchmark LL-003), `lliki task start` wrote the task file first and was refused only when the scratchpad write came, leaving the task `active` with a backup and no scratchpad. Every transition had the same ordering problem.
- **Options considered:** Write the scratchpad first — why not: a later failure still leaves a half-finished state; preflight only the scratchpad — why not: misses the snapshot, the index and the switched-out task; keep the generic write error — why not: exit 2 with no guidance on what to do.
- **Decision:** Before the first effect, a lifecycle command preflights each file it will write: the task file, the scratchpad and its handover snapshot when the scratchpad is written, the tasks index when the call changes something, the switched-out task and its snapshot, and the orphan snapshot when unsaved scratchpad text would be kept. A symlink (or other non-regular file) at any of them refuses the whole command (`Refused`, exit 1, JSON `error: unsafe-target`, nothing changed, `--dry-run` included). The message names the file, states that nothing changed, and gives the recovery steps (copy the content with `cp -L`, `rm` the link, rerun; use `standby`/`resume` for handover between worktrees). The rule that lliki never writes through a link is unchanged. Transitions that do not write the scratchpad are not refused because of it.
- **Consequences:** A refused command leaves no half-finished task. Exit code for this refusal moves from 2 (generic error) to 1 (refused, nothing changed), matching the other lifecycle refusals; `EXTENSIONS.md` defines these codes and is not changed by this record. Preflight is a best-effort check against the state visible at the time of the call; a file that becomes a link between preflight and write still fails, and the idempotent repeat completes the remaining effects.
- **Evidence:** `src/lliki/core/lifecycle.py` (`_preflight_writes`, `transition`), `src/lliki/core/localstate.py` (`state_path`), `tests/test_lifecycle_preflight.py` (fails on the previous code for the scratchpad, task-file and index cases, passes now).
- **Related tasks:** [[tasks/TASK-097-preflight-task-transitions-so-a-refused-start-changes]]

## DEC-051: Linked-Worktree Handover Uses Standby and Start; Unsaved Work Elsewhere Is Named, Never Copied or Refused

- **Date:** 2026-12-25
- **Status:** Accepted
- **Context:** TASK-098 reproduced two linked worktrees of one clone. `standby` in the source and `start` (or `resume`) in the target already restore the saved `## Current State` (DEC-031 snapshots live in the Git common directory). The gap: a task left `active` in one worktree without a standby is invisible from another; `start` there claims a fresh scratchpad and nothing says the other worktree holds unsaved work. Benchmark evidence (PHASE2-LOG, LL-003) shows agents working around this by linking the scratchpad between worktrees.
- **Options considered:** Share or link one scratchpad between worktrees — why not: the scratchpad is per worktree, and links are refused by design; snapshot the other worktree's scratchpad automatically on start — why not: copies unsaved content across worktrees without the owner's action; refuse activation while another worktree is active — why not: blocks legitimate continuation after an abandoned worktree, and changes the exit code of a working path.
- **Decision:** The handover path is standby in the source, then start or resume in the target. `task show --json` gains `active_in_other_worktrees` (paths of other linked worktrees whose own scratchpad names the task as active and whose task file says `active`); the text output adds one line per path. An activation (`start`, `resume`, `reopen` to active) that leaves another worktree holding the task adds a warning naming that worktree and the `standby` step. Only the path is reported: the other scratchpad is read but not followed through a symlink, and nothing is copied or changed. Snapshots are not shared automatically and nothing is refused for this reason. Across clones and machines only committed files travel.
- **Consequences:** Unsaved work in another worktree stays there until its owner runs `standby`; the warning arrives after the activation has happened, so it is information, not a guard. `task show` now reads other worktrees' scratchpads and their `worktrees/*/gitdir` records under the common directory (no extra Git process), and the JSON gains one key (additive under DEC-035). A scratchpad rewritten without its `## Task` file line is not recognised as active, so its task is not reported and `standby` does not snapshot it (recorded as a known issue).
- **Evidence:** `src/lliki/core/lifecycle.py` (`other_worktrees_active`, `show_task`, the activation warning), `src/lliki/core/gitinfo.py` (`linked_worktrees`), `tests/test_worktree_handover.py` (standby restored across worktrees; unsaved work named and not copied; standby, symlink and current-worktree cases), `wiki/docs/TASK_CONTINUITY.md`.
- **Related tasks:** [[tasks/TASK-098-handover-across-linked-worktrees-reproduce-and-close-the-gap]]

## DEC-052: Lesson Types Are an Optional Extra Field; Known Issues Are One Taskless List

- **Date:** 2026-12-25
- **Status:** Accepted; the rule that an issue leaves the list when a task owns it is superseded by DEC-059 (2026-12-27)
- **Context:** Lessons need a type (pitfall, failed approach, confirmed behaviour) so they can be filtered. Existing lessons are append-only and untyped; the knowledge set also needs one list of open items that no task owns, which must not become a second status board.
- **Options considered:** A required type with TBD defaults — why not: every old entry would become invalid or noisy; a separate lessons file per type — why not: splits one log; per-task notes for open items — why not: the benchmark shows them repeated in handovers; a list in `wiki/docs/` for open items — why not: would mix open status into maintained docs, which the rules forbid.
- **Decision:** `Type` is an optional bullet on lessons, one of `pitfall`, `failed approach` or `confirmed behaviour` (other spellings normalized, anything else refused with nothing written); `lessons list --type` filters and leaves untyped entries out. `wiki/tasks/known-issues.md` is the only list of open issues not owned by a task; an entry is removed only when resolved, and handovers link to it. The file is a create-only managed template; `known-issues.md` is in the ignored task filenames. Template pack version 0.4.0 becomes 0.5.0 (`lliki update` creates the file in existing repositories).
- **Consequences:** The lesson evidence is small (the benchmark sample is tiny and its recall gap was partly a scoring artefact), so the type is advisory and nothing is gated on it. Repositories that run `doctor` before `lliki update` see one `missing-file` error for the new file, the same as any new managed file. Lesson JSON gains `type` (additive).
- **Evidence:** `src/lliki/core/records.py` (`normalize_lesson_type`, `list_records`, `create_record`), `src/lliki/templates/template-pack.json`, `tests/test_knowledge_hygiene.py` (`LessonTypeTests`, `KnownIssuesTemplateTests`), LL-008 and LL-009 (typed examples).
- **Related tasks:** [[tasks/TASK-099-lesson-types-one-known-issues-list-stale-doc-advisories-and]]

## DEC-053: Doc Path and Supersession Checks Are Text Heuristics; Completion Advice Is Never an Edit

- **Date:** 2026-12-25
- **Status:** Accepted
- **Context:** The benchmark found stale statements that nothing flagged: a stage count after completion, a decision that was replaced but still Accepted, an unticked check already covered by a test, and a doc naming a renamed file. Some are mechanically visible; behaviour mismatches are not.
- **Options considered:** An LLM review in doctor — why not: not deterministic, and it needs a service; a full Markdown link checker — why not: large, and most of its findings would be history; auto-rewriting stale text — why not: the author decides what the text should say.
- **Decision:** `doctor` warns `doc-missing-path` for a path in `wiki/docs/` that does not exist. Only inline code spans and Markdown link targets count; link targets resolve from the document's folder, code spans from the repository root; a path is checked only when its first segment exists at the root or is a usual project folder; fenced code, lines saying example, legacy, renamed, retired, superseded, such as, does not, placeholders, globs, URLs and generated or local locations are skipped. `decision-supersession-unmarked` warns when a decision says it supersedes another whose Status does not say superseded. Completion returns advisory notes only (never edits): maintained docs that name a file this branch changed (task records and the decision and lesson logs excluded), and docs with unticked checkboxes. Progress and status wording is forbidden in maintained docs by a rule, not detected.
- **Consequences:** The checks are heuristics and say so. Recall is lower than a full check by design. Six partially superseded decisions and five repository doc statements were corrected so `doctor --strict` is clean here; `IMPLEMENTATION_CHECKPOINTS.md` is still a status log and should move its content to task files (follow-up). Advisories can be noisy on large branches; they are notes, not failures.
- **Evidence:** `src/lliki/core/docrefs.py`, `src/lliki/core/doctor.py`, `src/lliki/core/lifecycle.py` (`completion_advisories`), `tests/test_knowledge_hygiene.py` (`DocPathDoctorTests`, `SupersessionTests`, `CompletionAdvisoryTests`), `wiki/docs/TASK_CONTINUITY.md`.
- **Related tasks:** [[tasks/TASK-099-lesson-types-one-known-issues-list-stale-doc-advisories-and]]

## DEC-054: Each Rejected Option Carries Its Reason; Old Entries Are Not Rewritten

- **Date:** 2026-12-25
- **Status:** Accepted
- **Context:** Decisions record what was rejected, but nothing required the reason for each rejected option. Without it a later reader cannot tell whether the option was rejected for cost, risk or scope, and a rejected option can be proposed again without the old objection being answered.
- **Options considered:** Leave the format as free text — why not: nothing can check that a reason was given, so the rule would rely on memory alone; Nested bullets under Options considered — why not: would need a change to how field bullets are read, which this change does not need; Make a missing reason a doctor error — why not: old entries would fail strict checks, and the rule applies to new entries only, so the signal stays advisory; Check --file and --stdin text item by item — why not: free-form Markdown has no reliable item separator, so flag values are checked and file text is covered by the advisory
- **Decision:** Each rejected option in `Options considered` is written `Option — why not: reason`, options separated by `; `. The chosen option goes in `Decision`. `decisions new --options` refuses an option without a reason (exit 2, nothing written). The template and the managed rules show the format. `lliki doctor` reports an option without a reason as `info` only in an entry that already gives reasons for some options, so entries that never used the format stay quiet and `--strict` is unaffected. Existing entries keep their text; DEC-050 to DEC-053 were rewritten in this form as part of this change.
- **Consequences:** New decisions carry a reason per rejected option, enforced at creation for flag input. Free-form text supplied by `--file` or `--stdin` is not checked item by item (Markdown has no reliable separator), so a missed reason there is reported only by the advisory. Template pack 0.6.0 updates the managed rules in existing repositories through `lliki update`; the append-only `decisions.md` header of existing repositories is not rewritten, which is intended.
- **Evidence:** `src/lliki/core/docrefs.py` (`has_reason`, `options_without_reasons`), `src/lliki/core/records.py` (`check_options`), `src/lliki/core/doctor.py` (`decision-option-without-reason`), `tests/test_knowledge_hygiene.py` (`DecisionReasonTests`, `ReasonHelperTests`).
- **Related tasks:** [[tasks/TASK-099-lesson-types-one-known-issues-list-stale-doc-advisories-and]]

## DEC-055: Explicit Takeover Copies Another Worktree's Scratchpad Only on Request, Labelled Unsaved

- **Date:** 2026-12-26
- **Status:** Accepted
- **Context:** DEC-051 left unsaved work in another linked worktree visible but never copied, so a person who wants that work to continue had no supported way to move it. Standby needs the owner to act, and that is not always possible (the other worktree may be abandoned or on another machine's checkout).
- **Options considered:** Copy automatically on start — why not: copies unsaved content without the owner's action, which DEC-051 already rejected; Also copy the other worktree's uncommitted files — why not: copies work its owner has not reviewed, and may copy large or secret files; Move the source scratchpad or mark its task standby — why not: changes another worktree without its owner, and loses its current state; Add the flag to start as well — why not: start is for planned tasks, and handing over a standby task does not need a wider surface
- **Decision:** `lliki task resume TASK --from-worktree PATH` is the only takeover. It is explicit and never automatic, works only for a task on standby or blocked here, and only from a linked worktree of this repository whose scratchpad names the task as active. The copied text is labelled as unsaved, possibly outdated and not verified, with a banner. The source's uncommitted files are listed by name in the output and the JSON, and are not copied. This worktree's own saved handover is kept, and any unsaved local content is preserved as a snapshot first. The source is never changed. Symlinked or non-regular source scratchpads are refused without following them.
- **Consequences:** A takeover can carry stale text into the new worktree, which is why the banner is part of the content, and why the source still says the task is active until its owner runs standby. The JSON gains a `takeover` object only for this call. The command reads another worktree's scratchpad, which the activation warning already does for `show`, but this time the content is copied, so the refusals (not linked, symlink, not regular, not active) are the safety boundary.
- **Evidence:** `src/lliki/core/lifecycle.py` (`takeover_source`, `takeover_banner`, `transition`), `src/lliki/core/gitinfo.py` (`uncommitted_paths`, `linked_worktrees(include_main=...)`), `tests/test_worktree_handover.py` (`TakeoverTests`: copy with labels and kept snapshot, refused non-worktree paths, symlink and FIFO sources, unnamed task, no automatic copy, flag on other commands).
- **Related tasks:** [[tasks/TASK-100-explicit-takeover-from-another-linked-worktree]]

## DEC-056: Statements Name Their Backing Files; Doctor Warns When Those Files Change After Review

- **Date:** 2026-12-26
- **Status:** Accepted
- **Context:** A maintained statement such as "retries stop after three attempts" can go stale when its code changes, and nothing connects the two. A reviewer of the PR asked for a way for a statement to name what backs it, and for doctor to warn when that backing changed after the statement was last checked.
- **Options considered:** Find backing files from the prose automatically — why not: a statement names files only in free text, so links would be guessed and noisy; Record a checksum of the backing file — why not: a checksum changes on any edit and cannot say which commit was checked; Link statements to test names — why not: test names change, and resolving them needs a parser for every test language
- **Decision:** A statement names its backing files with an HTML comment reading `backed-by: path[, path]; reviewed: COMMIT` placed after it in a `wiki/docs/` document. Doctor warns `doc-backing-changed` when a named file has a committed change after COMMIT or an uncommitted change, `doc-backing-missing` when a named path is absent or outside the repository, and reports an unknown COMMIT as information. Markers are read only when written, so no statement is linked by guesswork. The marker records a person's check; it never verifies the statement.
- **Consequences:** Warnings fire only for explicit markers, which keeps false positives low, and they count toward `--strict` like other warnings, so a stale marker blocks a strict run until it is checked again. Outside Git nothing is checked. The check reads Git history for each marked file, which costs one short Git call per marker and only in repositories that use markers.
- **Evidence:** `src/lliki/core/docrefs.py` (`backing_markers`), `src/lliki/core/gitinfo.py` (`changed_since`), `src/lliki/core/doctor.py` (the `wiki/docs/` loop), `tests/test_knowledge_hygiene.py` (`BackingMarkerParserTests`, `BackingMarkerDoctorTests`, `BackingMarkerOutsideGitTests`), `wiki/docs/TASK_CONTINUITY.md` (one marker, reviewed at the takeover commit).
- **Related tasks:** [[tasks/TASK-102-advisory-check-for-documented-statements-backed-by-a-file]]

## DEC-057: Context Export Prefers Named Entries over Whole Logs, and Shows Replaced Decisions as One Line

- **Date:** 2026-12-27
- **Status:** Accepted
- **Context:** A task that linked wiki/decisions.md got the whole log as one linked document. It sorted before the entries the task named and used most of the budget, so two of five sampled exports held none of their selected decisions. A replaced decision was exported in full without a warning, omitted entries showed an id without a title, and a known issue named by a task was only listed as a file.
- **Options considered:** Raise the default budget — why not: every export would cost more tokens and a growing log would fill the new budget too; Export the whole log but after the named entries — why not: it still fills the rest of the budget with entries nobody named; Drop replaced decisions silently — why not: the task names them, so the reader must learn that they are no longer in force
- **Decision:** A link to a record log selects only the entries the task names by id; the log is reported as omitted with reason record-log, and --include still exports it. Inside the linked priority the order is current decisions, known issues, lessons, replaced decisions, then documents. A decision whose Status starts with Superseded is exported as one line with its Status and is never ranked; partly superseded decisions stay in full. A task that names KI-nnn gets that entry only. Omitted entries carry a title. Doctor reports duplicate issue ids, and issue ids named by unfinished tasks that are not listed. Entries are read with the record scanner, so template entries inside HTML comments are not entries.
- **Consequences:** This changes the DEC-029 selection for tasks that link a whole log: they now need --include to get it. The JSON changes are additive (item kind issue, optional compact, omitted title and reason record-log). A resolved issue leaves the list, so finished tasks that name it are not reported. Two branches can still pick the same issue id; doctor reports it after the merge.
- **Evidence:** `src/lliki/core/contextexport.py`, `src/lliki/core/issues.py`, `src/lliki/core/doctor.py` (`_check_issue_references`), `tests/test_context_entries.py`.
- **Related tasks:** [[tasks/TASK-103-export-only-the-entries-a-task-names-and-known-issues]]

## DEC-058: Recorded Checks Store What Was Read, Locally, and Run Only on Request

- **Date:** 2026-12-27
- **Status:** Accepted
- **Context:** A task can say that tests passed, but the next agent cannot tell whether the code changed since, so it trusts a stale claim or repeats every check. The commit alone does not answer this: work is often uncommitted, and most commits do not touch what a check reads.
- **Options considered:** Compare the commit only — why not: it ignores uncommitted edits and makes every result outdated after any commit; Require the agent to list the files — why not: a forgotten file gives a false valid result; Trace system calls with strace — why not: it works on Linux only and is a second program to install; Store records in the task file — why not: commands can hold secrets, and a stored command in a tracked file could reach another machine through a pull request; Store the output — why not: it can hold secrets, and the repository rules forbid runtime logs
- **Decision:** lliki task verify run executes one command and stores the command, exit code, commit and a hash per repository file it read, in <git-common-dir>/lliki/verify/. Python commands are watched with an audit hook loaded through a temporary sitecustomize; if a child process cannot be followed, or the command is not Python, every tracked or new file except wiki/tasks/ is watched unless --watch names files. status only compares hashes. Only run and rerun start a command, without a shell and with a timeout; rerun shows the stored commands and needs consent. --shared adds one line without output to the task file.
- **Consequences:** This adds one allowed kind of local state to DEC-031. A valid result does not cover new files, packages without a lockfile, the environment or services, and the text says so. Checks that start non-Python children save little without --watch. Another machine sees only shared lines. Before a Python run, cache files that would hide a same-second, same-size edit are deleted.
- **Evidence:** `src/lliki/core/verify.py`, `src/lliki/core/verifyhook.py`, `tests/test_verify.py`. 24 deliberate breaks against 6 test modules on Linux, Python 3.13: 23 of 144 results broke and all 23 were reported outdated; 101 were reported outdated without breaking.
- **Related tasks:** [[tasks/TASK-104-recorded-checks-and-the-known-issue-loop]]

## DEC-059: Known Issues Stay Listed Until the Fix Is Confirmed

- **Date:** 2026-12-27
- **Status:** Accepted
- **Context:** DEC-052 kept only issues that no task owns, so an issue left the list when a task started on it, and was forgotten if that task was cancelled. Entries were written by hand, and two agents could pick the same number.
- **Options considered:** Remove an issue when a task takes it up — why not: a cancelled task would lose it; Mark resolved issues instead of deleting them — why not: the list would grow, and the task and Git history already keep the fix; Merge the list with Git's union driver — why not: a test merge joined two entries into one broken entry; Resolve automatically when the task completes — why not: completing a task does not show that the issue is gone
- **Decision:** lliki issues new, task new --from-issue and issues resolve maintain wiki/tasks/known-issues.md. new requires steps to reproduce. An issue taken up by a task stays listed with a link to it. resolve writes the fix to the task's Result section, then deletes the entry, and warns when the task has no valid recorded check. A number is not used again while a task, or the list of a linked worktree, names it.
- **Consequences:** This replaces the ownership rule of DEC-052; its file and format stay. Two clones can still pick the same number, which doctor reports after the merge.
- **Evidence:** `src/lliki/core/issues.py`, `tests/test_issues.py`.
- **Related tasks:** [[tasks/TASK-104-recorded-checks-and-the-known-issue-loop]]

## DEC-060: The Change Summary Reports Facts and Gaps from Records and Git

- **Date:** 2026-12-27
- **Status:** Accepted
- **Context:** A reviewer of an agent's change has to find out what was asked, which checks ran on this code and which files were not expected to change.
- **Options considered:** Write the summary with a language model — why not: the core has no model or network dependency, and a reviewer needs facts that can be checked; Block a commit that touches a file outside the scope — why not: a wrong path list would stop good work, and lliki does not own the commit; Put the allowed paths in the front matter — why not: agents and people read the task body, and lists there are edited by hand
- **Decision:** lliki task summary prints Markdown or JSON from the task, its recorded checks and a Git comparison with the merge base, including uncommitted and new files. It runs no check, names what is missing, and caps every list. An optional Allowed Paths section makes it list the changed files outside those paths; record files are always allowed. Private tasks are refused.
- **Consequences:** The summary covers checks recorded on the machine where it runs. It shows recorded command lines, which are private by default, so the author must read it before sharing. It cannot notice an unwanted change inside an allowed file.
- **Evidence:** `src/lliki/core/changesummary.py`, `src/lliki/core/change.py`, `tests/test_change_summary.py`.
- **Related tasks:** [[tasks/TASK-105-change-summary-for-reviewers]]

## DEC-061: New Tests Are Tried on the Old Code in a Temporary Worktree

- **Date:** 2026-12-27
- **Status:** Accepted
- **Context:** A passing test shows little when it would also pass without the change. Running the new tests on the old code answers that, but the result is easy to misread: some tests protect existing behaviour on purpose, and some cannot run there at all.
- **Options considered:** Stash the change in the working tree — why not: a crash could lose uncommitted work; Report only the exit code — why not: one failing test would hide many that pass; Call a test that passes on the old code weak — why not: in a trial on 20 lliki commits most such tests checked on purpose that nothing else broke; Count a missing import or attribute as a failure — why not: it says that the name is new, not that the test checks its behaviour
- **Decision:** lliki task verify contrast runs one valid recorded check in a temporary detached worktree at the merge base, with the change's test files copied in and repository hooks off. unittest and pytest results are reported per new or changed test as fails, passes or inconclusive; other commands as a whole, only when they pass on the old code first. If the audit hook sees the command open files of the current checkout, all results are inconclusive. The stored command is shown and needs consent.
- **Consequences:** Projects whose tests need untracked files or installed dependencies inside the checkout get inconclusive results. The result is stored with the check and is marked outdated when the test files change.
- **Evidence:** `src/lliki/core/contrast.py`, `tests/test_change_summary.py`. On this change set: 13 new tests of TASK-103, 9 fail and 4 pass on the old code; 7 of TASK-104, all fail.
- **Related tasks:** [[tasks/TASK-105-change-summary-for-reviewers]]

## DEC-062: Completing a Task Writes Its Evidence from Git and the Recorded Checks

- **Date:** 2026-12-27
- **Status:** Accepted
- **Context:** A completed task said in prose what was changed and tested. Of 45 task files in this repository, 13 named a commit and none linked a recorded check, so a reader could not find the code a result belongs to.
- **Options considered:** Tell agents in the wiki rules to write the evidence — why not: it costs tokens on every task, is skipped, and can be wrong; Store only the commit hash — why not: it misses uncommitted work and is lost in a squash or rebase; Store file hashes only — why not: a reader cannot open the change they belong to; Store the test output — why not: it can hold secrets, and the repository rules forbid runtime logs; Let doctor warn when a file changed after completion — why not: later work normally changes the same files, so every old task would warn
- **Decision:** lliki task start saves the current commit in the front matter. lliki task complete writes a managed block with the commit range, up to 30 changed files with their Git hashes, a fingerprint of all of them, the state of the recorded checks and what the author says was not verified. The command of a check is written only when it was recorded with --shared. lliki task evidence capture writes the block again for a given range. verify status names the listed files that changed since, and nothing warns about them. Completing warns, and is not refused, when a validation is described without a recorded check.
- **Consequences:** Unrelated work on the same branch or in the same tree is listed too. The block is not tamper-proof: it is text in a tracked file. Outside Git no block is written.
- **Evidence:** src/lliki/core/completion.py, tests/test_completion_evidence.py
- **Related tasks:** TBD

## DEC-063: Compiled Code That Can Open Files Unseen Widens a Recorded Check

- **Date:** 2026-12-28
- **Status:** Accepted
- **Context:** DEC-058 watches the files that Python reports as opened. Code in a compiled module opens files without that report, so a check that read a SQLite database or a KiCad board stayed valid after the file changed (issue #8). DEC-058 already rejected designs in which a forgotten file gives a false valid result.
- **Options considered:** Only warn — why not: status would still say valid for a check that now fails, and agents skip valid checks; Widen for every compiled module — why not: many projects load markupsafe, yaml or numpy, so any edit would expire most of their checks; Trace system calls — why not: rejected in DEC-058, it works on Linux only; Read each module's imported symbols at run time — why not: three binary formats to parse, and a module can open files through a library it links to
- **Decision:** The recorder also listens to the import, sqlite3.connect and ctypes.dlopen audit events. A database the check connects to is watched like a file it read. A compiled module from outside the standard library, dbm, or a ctypes library makes the file list incomplete, so every tracked or new file is watched and the module is named, unless --watch names the files. A short list, DATA_ONLY, exempts packages that work on data they are given or open files through Python; code compiled with mypyc is exempt because it opens files through Python.
- **Consequences:** Checks that load other compiled packages expire on any edit until --watch is used. DATA_ONLY was checked on Linux builds only, and a package is added only with the same check. Databases attached with ATTACH are not seen. Records made by 1.3.0 keep their old file list.
- **Evidence:** `src/lliki/core/verifyhook.py`, `tests/test_verify.py`. Symbols read with nm on Linux, Python 3.13; numpy and pandas reads were seen as open events.
- **Related tasks:** [[tasks/TASK-108-recorded-checks-notice-files-opened-by-compiled-code]]

## DEC-064: Failed Commands Are Kept Locally and Never Become Issues by Themselves

- **Date:** 2026-12-28
- **Status:** Accepted
- **Context:** Agents see many errors in the terminal, and an error that nobody writes down is lost with the session. DEC-058 never stores command output; an error without its output is of little use.
- **Options considered:** Add every failure to known-issues.md — why not: the file is tracked, most failures are typing mistakes or expected, and output can hold secrets; Read the session transcript at the end — why not: the format differs for each agent and changes, and it holds far more than the errors; Ask the agent to write failures down — why not: costs tokens in every session, and it is the step that gets forgotten; Install hooks by default — why not: they start a process for every shell command and store output, so the user must choose it
- **Decision:** lliki capture keeps a failed command, its exit code and the last 30 lines of output with recognizable secrets masked, at most 50 entries per worktree, in the Git common directory. The same command text in the same folder that passes later changes the entry to passed later. A tracked file is written only by issues new --from-capture, without output unless --include-error is given. Any agent can use lliki capture -- COMMAND or capture record; hooks are offered for Claude Code only, behind --capture-hooks, because its hook input holds the exit code.
- **Consequences:** This is an exception to the rule of DEC-058 that output is never stored; recorded checks still store none. A failure fixed by changing the command stays failing until it is dropped. Masking does not find every secret.
- **Evidence:** `src/lliki/core/capture.py`, `tests/test_capture.py`; Claude Code hooks reference read 2026-12-28
- **Related tasks:** [[tasks/TASK-109-capture-commands-that-failed]]

## DEC-065: One Agent-Neutral Skill Next to the Instruction Files

- **Date:** 2026-12-28
- **Status:** Accepted
- **Context:** The only skill was written for Claude Code and did not know the commands of 1.3.0. Other agents can load skills too, and a user may want lliki's workflow without lliki editing an instruction file first.
- **Options considered:** Replace AGENTS.md and CLAUDE.md with the skill — why not: agents open a skill only when they decide to. In Vercel's published test they never opened it in 56 percent of the cases, and the always-loaded file did better; One skill per agent — why not: the texts drift apart, and nothing in the workflow depends on the agent; Let lliki install the skill for every agent — why not: each agent reads another folder, these change, and tools for this exist
- **Decision:** skills/lliki/SKILL.md is the one text. It addresses no particular agent and defers to the repository's instruction file. The built-in template for Claude Code is a byte-identical copy, checked by a test, and keeps its section id so that lliki update refreshes installed copies. The skill tells the agent to ask before installing lliki or creating a wiki.
- **Consequences:** Two copies of the file must change together. lliki update does not change the description of an installed copy, because it is outside the managed section. Copies installed by other tools are not updated by lliki.
- **Evidence:** `skills/lliki/SKILL.md`, `tests/test_maintenance_loop.py`; https://vercel.com/blog/agents-md-outperforms-skills-in-our-agent-evals
- **Related tasks:** [[tasks/TASK-110-one-importable-skill-for-every-agent]]

## DEC-066: Require a commit for an explicit completion base

- **Date:** 2026-12-31
- **Status:** Accepted
- **Context:** Without Git HEAD there is no evidence range.
- **Options considered:** Reject --not-verified alone — why not: blocks ordinary completion without Git; Ignore --base — why not: silently discards a requested range
- **Decision:** Complete with a warning for --not-verified without HEAD. Refuse an explicit --base before writing.
- **Consequences:** The unchecked items must be recorded separately when no evidence block can be written.
- **Evidence:** tests/test_first_use.py
- **Related tasks:** [[tasks/TASK-113-repair-first-use-task-and-context-blockers]]

## DEC-067: A Saved Handover Is Never Overwritten by Different Text (Extends DEC-031)

- **Date:** 2026-12-31
- **Status:** Accepted
- **Context:** Linked worktrees share one handover snapshot per task. After a takeover (DEC-055) both worktrees hold the task, and the advised standby in the source overwrote the newer text saved by the other one. DEC-031 did not say what happens when two texts meet.
- **Options considered:** Overwrite only when this worktree restored the saved text itself — why not: needs a record of who restored what, written on every resume, and a worktree path can be reused; Restore the text that was saved last — why not: the standby in the source worktree comes last and holds the older text; Refuse the second standby — why not: the task could not be handed over until someone merges two texts by hand; Trust the file time alone — why not: a restore, copy or checkout changes it, so an untouched old text would outrank newer work; Recognise old text by its content — why not: a text typed back to an earlier version on purpose would count as old; Decide by the ancestor list alone — why not: a bounded list forgets old ancestors, while the stamp keeps the order without it, so the list only selects the warning; Note the source in the scratchpad — why not: a restore gives the text back byte for byte, and an edit can replace the whole file; Find the note by the path or name of the worktree — why not: a move loses it, and a new worktree at the same path would inherit it; Keep only the last few texts — why not: deleting recovery text without a request is the loss this entry prevents
- **Decision:** When a save meets a different saved text, both stay. The newer one is `<task-key>.json`, which `resume` restores; the other goes to `kept-<task-key>-<hash>.json` in the same folder, and the command names that file. Newer is decided by a logical clock: an edited text gets the later of its file time and the stamp of its source plus one, and an unedited text keeps the stamp of its source, so no text outranks one made from it. The source of each active scratchpad is noted in `lliki/handover/base-<task-key>.json` in the Git directory of its own worktree (content hash, stamp, at most 100 ancestors, no scratchpad text), so the note survives a move, is never inherited by another worktree, and is removed when the scratchpad is cleared. Without a note, a text that equals a known ancestor of the other counts as older; otherwise the order is unknown and the warning says so. Generated text has stamp 0. If neither text was made from the other, the stamp still decides, or the content when the stamps are equal, and a warning says that both are kept. An unreadable snapshot stops the command before any write. The number of kept files has no limit.
- **Consequences:** Each save with changed text adds one file of scratchpad size; the same text is kept once. The folder is local and never tracked, and kept files can be deleted by hand. Between two separate lines of work the order depends on file times, so a wrong clock can restore the other text; the output of `resume` then names the file that holds it. The JSON `handover` object gains `kept` and `others`. DEC-055 stays valid: its advice to run standby in the source is now safe.
- **Evidence:** `src/lliki/core/lifecycle.py` (`_plan_snapshot`, `_save_handover`), `tests/test_worktree_handover.py` (`TakeoverTests`).
- **Related tasks:** [[tasks/TASK-115-handover-snapshots-and-doctor-checks-from-the-overdue-review]]

## DEC-068: Failing Retrieval Cases Stay as ExpectedFailure Pins

- **Date:** 2026-12-31
- **Status:** Accepted
- **Context:** The L06 retrieval benchmark records real failures (renamed file unreachable from context even after L02, conflicts unmarked, snippets on replaced entries) while the suite must stay green and fixes must be noticed.
- **Options considered:** Assert today's buggy output as the expectation — why not: it records the bug instead of the requirement and every fix breaks it silently. Keep failures only in prose — why not: nothing re-runs the measurement. Turn them into skipped tests — why not: skips hide findings from the suite result.
- **Decision:** Pin each failing retrieval case as unittest.expectedFailure asserting the correct behaviour, with the baseline commits and task in the comment. When a fix resolves the case, the unexpected success fails the suite so the pin is updated deliberately; a partial fix (L02's warning without the new path) keeps the pin expected and the record honest.
- **Consequences:** The suite stays green while failures stay honest. Records re-run after each rebase show exactly what a merge changed.
- **Evidence:** tests/test_retrieval_benchmark.py and TASK-114
- **Related tasks:** [[tasks/TASK-114-l06-retrieval-benchmark-for-continuity-as-retrieval]]
## DEC-069: Plain `lliki` Shows the Next Step; `--help` Lists Everyday Commands; the Active Task Is the Default

- **Date:** 2026-12-31
- **Status:** Accepted; partly superseded by DEC-078
- **Context:** Plain `lliki` printed a logo and seven commands (DEC-008), and `lliki --help` printed all 25 commands (DEC-042). Neither answers "what now?". `task verify` and `task summary` needed an id that the scratchpad already holds.
- **Options considered:** Choose the active task by status or priority — why not: several tasks can be active at once, one per worktree, so a check could be recorded for the wrong one; take the first of several tasks a scratchpad names — why not: that is a guess too; accept a bare check number for the active task (`verify rerun 1`) — why not: the same words would mean a task id or a number; make the id optional in `verify forget` — why not: it deletes a record; print JSON from plain `lliki` with `LLIKI_AGENT=1` — why not: it has no `--json`, and a new JSON document is a new contract while `verify status --json` already has the data; keep the logo in front of the status — why not: it hides the answer, and `lliki init` still shows it; show the scratchpad's Next Action text — why not: it is private handover text, and only the next command is needed; record a check for a finished task that a leftover scratchpad names — why not: it changes the evidence of closed work without anyone naming it; show the title or the check commands of a private task in plain `lliki` — why not: nobody asked for that task, and terminals and agent logs get shared; run `verify rerun` without asking in agent mode — why not: it executes stored commands; add `--all` as an option of its own — why not: `lliki --all` alone has no meaning.
- **Decision:** Plain `lliki` prints the active task, at most five failed or outdated checks and one next command. It writes nothing, runs no stored command, makes no network request (also no update notice) and exits 0; without a wiki it names `lliki init`. The active task is the one task file that this worktree's scratchpad names, never a guess. `task verify run|status|rerun|contrast` and `task summary` use it when no id is given and print its name on stderr; with `--json` the `task` field has it. Without exactly one, they exit 2 (`no-active-task`) and list the tasks marked active; a completed or cancelled task is refused in the same way, with the form that names its id. Of a private task, also when the flag is unclear, plain `lliki` prints the id, `[private]` and the number and state of its checks; explicit commands print what they did. The suggested command runs as printed, and a remark goes on its own line. `lliki --help` lists eight everyday commands (`EVERYDAY_GROUPS`) and ends with a pointer to `lliki --help --all`, which prints the generated grouped list of DEC-042. This supersedes the overview and the "`lliki --help` lists all commands" part of DEC-008, and the part of DEC-042 that `lliki --help` itself lists every command; the rest of both stays.
- **Consequences:** Scripts that read the command list from `lliki --help` need `--all`. `LLIKI_NO_BANNER` now only matters for `lliki init`. A new command goes in `COMMAND_GROUPS`; it reaches the short help only on purpose. Plain `lliki` hashes the files that recorded checks watch, so its time grows with them.
- **Evidence:** `src/lliki/core/overview.py`, `src/lliki/core/tasks.py`, `src/lliki/cli.py`, `tests/test_everyday_commands.py`, `tests/test_ux1_help.py`.
- **Related tasks:** [[tasks/TASK-122-l05-step-2-optional-task-id-plain-lliki-and-short-help]]

## DEC-070: Scoped document commands and explicit index repair

- **Date:** 2026-12-31
- **Status:** Accepted
- **Context:** Grouping edits with reads makes the target folder predictable. Validation is used by read-only integrations.
- **Options considered:** Implicit repair — why not: validation would write in CI; Separate append implementations — why not: locking and formatting could diverge
- **Decision:** Partly supersedes DEC-046 on command placement. Task, explore and doc append use generic append within their own folders to preserve Markdown, reject empty input and always add requested headings. Notes append keeps its bullet formatting. Only check --fix may refresh generated indexes before checking. Keep the validation response unchanged.
- **Consequences:** Scripts can continue using old names. Link and content repairs remain manual.
- **Evidence:** tests/test_combined_check.py and tests/test_group_documents.py
- **Related tasks:** [[tasks/TASK-123-index-repair-and-consistent-document-commands]]

## DEC-071: The Repository Is the One That Contains the Project Root, Not the One in Git Variables

- **Date:** 2026-12-31
- **Status:** Accepted
- **Context:** A Git hook sets GIT_DIR, GIT_INDEX_FILE and related variables, and every Git process that lliki started followed them. With --root at another repository, the wiki/raw exclusion, the task counter and local state went to the wrong one (KI-006).
- **Options considered:** Drop every GIT_* variable, as the tests do — why not: GIT_CONFIG_* can hold safe.directory, and without it Git refuses the repository in some containers and CI; Ignore GIT_DIR in every case — why not: a bare dotfiles repository with GIT_WORK_TREE would silently lose the exclusion of private files; Accept GIT_DIR alone for a root without Git — why not: Git then takes any current folder as the work tree, so a hook would write to an unrelated repository; Prefer GIT_DIR with GIT_WORK_TREE over a repository found at or above the root — why not: a hook of one repository would capture another one inside its work tree; Always read the normal index — why not: in `git commit -a` and `git commit FILE` it is not what will be committed, so a check would report a file that the commit removes; Pass the index of the commit to every Git command — why not: `git worktree add` overwrites it, and the commit loses its content; Clean the environment of the whole lliki process — why not: the commands of `task verify run` and `capture` would no longer run as the user started them; Let the check of `task verify contrast` keep the environment too — why not: it runs in a temporary checkout, and with the hook's GIT_INDEX_FILE a check that runs `git add` puts the old code in the commit in progress
- **Decision:** `gitinfo.run_git` is the only place that starts Git for lliki, and it removes the variables that name a repository or a part of one. Git then finds the repository from the root. Only when it finds none, the repository in GIT_DIR counts if its work tree, from GIT_WORK_TREE or core.worktree, contains the root and no .git entry of another repository, also a damaged one, is at or above the root; relative values start at the current folder. GIT_INDEX_FILE is passed only to ls-files, status, diff and check-ignore, and only when the file is in the Git directory of the worktree that is read; any other worktree is read with its own index. The commands of `task verify run`, `rerun` and `capture` keep the user's environment, because they run in the user's own folder. The check of `task verify contrast` runs in a temporary checkout and gets the environment without these variables, so its Git commands find that checkout.
- **Consequences:** A project that worked with GIT_DIR alone, from its top folder, now counts as outside Git until GIT_WORK_TREE or core.worktree is set. A repository above the root wins over a declared one. A custom GIT_INDEX_FILE elsewhere is ignored. Without these variables lliki starts the same Git processes as before; a root without Git costs one more when GIT_DIR is set. New code must use run_git or _git, and `clean_environment` for a user's command that runs in another checkout.
- **Evidence:** `src/lliki/core/gitinfo.py`, `tests/test_git_environment.py`
- **Related tasks:** [[tasks/TASK-127-use-the-repository-of-the-project-root-not-inherited-git]]

## DEC-072: Matching notes are reported as a warnings notice in context

- **Date:** 2026-12-31
- **Status:** Accepted
- **Context:** TASK-114 gap 3 and KI-008: ranked context selection walks the docs scope only, so a note answering the task vanished in silence, with no item, no omitted entry and no warning. The export is what an agent trusts, so the gap must become visible (TASK-128).
- **Options considered:** Extend the ranked selection to the notes scope — why not: it would export note text and change which items survive the token budget, a ranking change beyond the approved scope, and it would flip the TASK-114 stale-note pin silently instead of by a deliberate re-record; Record each matching note in omitted — why not: an omitted entry reads as considered and then rejected, but notes are never considered, and the budget phase that fills omitted runs before the note scan. Naming paths there also invites private notes into a tracked export; Leave the silence — why not: an agent cannot tell the knowledge exists and stops looking
- **Decision:** One notice in warnings naming up to three matching notes (a stale one labelled), counting the rest, and ending with commands that reach them exactly as printed: one lliki search --scope notes --limit 0 query that finds every named note, or no search when no single query can, and the lliki context export naming their real --include paths; both carry --include-private when it was used. A note matches only on its own title, tags and headings, never its body, path or folder; task tags go through the common-word list; notes already linked or included do not count; and no item, score or omission changes. Search prefers the in-force entry only while it matches at least as many search words; a replaced entry matching strictly more is quoted with its marker. The replacement ids are the run after the word by of ids in plain, wikilink (double square brackets, a path or alias allowed inside) or markdown-link (text in brackets, target in parentheses) form, joined only by a comma, and, & or /, the first other word or sign ending the list, one optional colon after by allowed (by: DEC-003 names DEC-003), self-references dropped; a whole-word Superseded in part, partly or partially leaves the entry in force (in particular does not), one rule shared by search, decisions search and the context export.
- **Consequences:** The meter-note pin stays an expectedFailure because the note is still neither in items nor in omitted (DEC-068). Counting method: for every task file in wiki/tasks (not the scratchpad, the issue list or an index page), `lliki context --task ID --format json` was run on the merged 1.4.0 tree and the notices counted: 48 of 68 task files carried the notice with the pre-review rule and 7 with this one — LLIKI-005, 043, 044, 071, 092, 093 and TASK-128, all on one real architecture note; three of the seven are weak (LLIKI-043 on index json, LLIKI-044 counting note and notes as two words, TASK-128 on mark inside Markdown). The notice is deterministic and cheap: at 1000 notes the export median is 0.244 s with it and 0.243 s without it; the body-wide scan it replaced measured 0.241 s. The privacy flag is read through the one shared reader (DEC-074), so a note with private: true  # note or Private: on stays unrevealed like one with private: true.
- **Evidence:** tests/test_context_notes_notice.py and TASK-128
- **Related tasks:** [[tasks/TASK-128-mark-replaced-decisions-in-search-and-notice-matching-notes]]

## DEC-074: Only Notes and Raw Material Can Be Private

- **Date:** 2026-12-31
- **Status:** Accepted
- **Context:** DEC-014 lets every kind of document be private. A task is shared state: starting a private one wrote its ID and title into the tracked tasks index, and records linked its file name. User decision: "There is no need for private tasks, the concept should ONLY apply to notes and raw."
- **Options considered:** Keep private tasks and only close the leaks — why not: every new writer of a shared file can leak again, and nobody needs them; Create a shared file and warn — why not: the user asked for a private one, and a commit cannot be taken back; Convert existing private files to notes or shared files — why not: only the user knows which of the two is right; Refuse the configuration key when the file is loaded — why not: every command would stop, also the ones that create nothing; Let `--index` override the configuration as it does for notes — why not: one override, `--public`, says what it does; Report existing files as a warning — why not: older versions made them on request and they are safe, but `check --strict` would fail until they are gone; Name the files in doctor — why not: its output is often shared, and the list commands mark them; Read the flag in each command — why not: they disagreed, and `private: true  # note` reached the tasks index; Treat an unclear value as shared — why not: a wrongly hidden file is easy to fix, a published one is not; Append private text with a warning — why not: a commit cannot be taken back; Require contract 2.0 — why not: that rule is for Stable interfaces and for the file and metadata rules, which do not change
- **Decision:** This supersedes DEC-014 in part: only notes can be `private: true`, and `wiki/raw/` stays private as before. For a task, a maintained or an exploratory document, creation refuses `--private`, a configuration with `private: true`, and a `private` key that is not clearly false in the text or the template, before anything is written. `--public` overrides the configuration and the text, not the template. Existing private files of these kinds stay readable and protected. lliki writes no title or file name of a private task in a shared file: the index shows no current task, and records and the switch reason get the id only. Text that a user types is not changed. One reader, `frontmatter.is_private`, decides everywhere: a `private` key is shared only when its value is clearly false (`false`, `no`, `off` or `0`, in any case, with optional quotes or a comment); every other value, an empty one, or a repeated key with one such value is private. Appending a file, stdin or inline text whose front matter is private to a file is refused before anything is written, unless that file is private too and Git confirms that it ignores it (only without any `.git` entry at or above it the flag decides); removing that front matter shares the text on purpose. A note whose text says private stays private, also when the configuration shares notes, and `--index` is refused for it. Default output shows only the id of a private task that the user did not name; `context --json` keeps its keys. Private wiki documents get no shared evidence and are left out of completion evidence and change summaries. `lliki doctor` reports such files as `private-not-a-note`, an info line per folder with a count. The contract becomes 1.1: creation is Provisional, and `EXTENSIONS.md` section 1.2 says that tier "may be revised in a minor contract release (announced in `CHANGELOG.md`)".
- **Consequences:** Scripts that create private tasks, docs or exploratory documents exit 2 and must use a note. A configuration with `private: true` for these kinds needs `false` or `--public`. A new writer of a shared file must use `frontmatter.is_private` and `tasks.shared_link`, `shown_id` or `shown_path`; `tests/test_private_routes.py` runs the commands and searches every file that Git would track. A leaked title in the Git history stays there.
- **Evidence:** `src/lliki/core/frontmatter.py`, `src/lliki/core/creation.py`, `src/lliki/core/docappend.py`, `src/lliki/core/tasks.py`, `src/lliki/core/indexing.py`, `src/lliki/core/doctor.py`, `tests/test_private_scope.py`, `tests/test_private_routes.py`
- **Related tasks:** [[tasks/TASK-130-only-notes-and-raw-material-can-be-private]]

## DEC-075: The Test Summary Can Overrule Exit Code 0, in One Place

- **Date:** 2026-12-31
- **Status:** Accepted
- **Context:** A recorded check was valid when its command exited with 0. A shell call such as `bash -c "python -m unittest | tail -3"` exits with the code of the last command, so failed tests were recorded and shared as passed, and Python before 3.12 exits with 0 when no test ran.
- **Options considered:** Refuse shell calls — why not: many are correct, and a repository script is a shell call too; Add pipefail or set -e to the command — why not: the record must show what ran; Add a fourth state for a doubtful result — why not: readers of the JSON contract know three states, and a check whose tests failed is a failed check; Change exit_code to 1 — why not: it is a measured value, and the reason explains the difference; Judge again when a record is read — why not: output is never stored, so older records cannot be judged, and each reader would need its own rule; Fail when any summary in the output reports a failure — why not: tests of test tools print the summaries of inner runs; Report a run with only skipped tests as failed — why not: the skip is written in the tests, and a module for another system could never be recorded. The note keeps it visible; Set PYTHONUNBUFFERED for the command — why not: child programs would inherit it, and a test for a missing flush would pass only here
- **Decision:** `testoutput.read_summary` reads the last unittest or pytest summary. `verify.execute` uses it once: with exit code 0, a summary that reports failures, errors, unexpected successes or no tests makes the result `failed`, and the optional field `reason` says why. Everything else reads that result. A run whose tests were all skipped passes with the reason `N skipped`. A shell call whose text can hide a failure gets a warning and nothing more. `capture` asks the same function before it closes an entry. For a Python command the recorder makes standard output line-buffered when it goes to the same file as standard error, so that the last summary printed is the last one in the file.
- **Consequences:** A failure that prints no summary and the output of other test tools are not noticed. A wrapper that is not a Python program can print an inner summary last and gets a false failure, with the reason. A line of another tool that looks exactly like a pytest summary counts as one. Records of older versions keep their result.
- **Evidence:** `src/lliki/core/testoutput.py`, `src/lliki/core/verify.py`, `src/lliki/core/verifyhook.py`, `tests/test_hidden_failures.py`
- **Related tasks:** [[tasks/TASK-132-recorded-checks-do-not-pass-when-the-test-summary-says]]

## DEC-076: Plain lliki context Shows What Is Needed to Continue, and JSON Only Says Whether Private Notes Exist

- **Date:** 2026-12-31
- **Status:** Accepted
- **Context:** DEC-029 keeps the routing view unchanged and EXTENSIONS.md called its JSON byte-identical. The text named files to read, so a take-over needed 6 to 8 calls after the agent instructions, and in another worktree it said new-work although the task was active in the clone (TASK-135, TASK-136).
- **Options considered:** Put the state only behind a new option — why not: the first call of an agent is the plain command, and a new option is one more thing to know; Print the next action also in --json — why not: JSON is stored and passed on by tools, and the exports need --include-private for the same text; Let --from-worktree accept the main checkout — why not: outside this change, and the standby and resume commands that the view prints work there; Give the routing JSON a schema_version — why not: it would be a second statement about a shape that the contract version covers already
- **Decision:** This replaces point (1) of DEC-029 for the call without export options. Everything about the export stays. The text view shows goal, open criteria, next action, blocker, commits since the start commit, uncommitted files, checks, the last failed command of the worktree, named decisions and suggested files with estimated tokens. The next action and the blocker are local notes, shown because the maintainer decided so and marked private. The state comes from the task this scratchpad names, else from the only active task of another worktree, else from the only task marked active. The view says which and changes nothing. The JSON keeps every 1.4.0 key and value and gains the optional key work. It holds neither the next action nor the blocker, only whether each is written, and private_notes_command names the call that shows them. The path of another worktree is in the text, where the take-over needs it, and JSON has only its folder name. When the scratchpad cannot be read or several tasks could be meant, no task is presented as the active one, and the optional key warnings says why. Of a private task the view shows only the id, its own notes and counts. Contract version 1.2.
- **Consequences:** Text is still outside the contract. With LLIKI_AGENT=1 the default is JSON, so an agent needs lliki context --no-json for the notes. The view reads Git and hashes watched files, so it is slower than the old list of paths. A list that is cut says how many entries are missing and names a command.
- **Evidence:** `src/lliki/core/takeover.py`, `tests/test_takeover_view.py`, `wiki/docs/BENCHMARKS.md`
- **Related tasks:** [[tasks/TASK-136-show-what-is-needed-to-continue-in-plain-lliki-context]]

## DEC-077: A Passed Check That Says Checks Were Skipped Keeps Passing and Says So

- **Date:** 2026-12-31
- **Status:** Accepted
- **Context:** A project's own script that prints 'SKIPPED: TEST_SERVER is not set, 0 checks ran' and exits 0 was recorded as passed without a word. DEC-075 reads only the last unittest or pytest summary, and output is never stored. The user decided on 2026-12-31: add a warning.
- **Options considered:** Fail a run whose output says SKIPPED — why not: the user decided a warning, and a script can print the word without meaning that the check did nothing; Store the output line — why not: output is never stored and the line can hold a secret; Reuse the reason key — why not: it already says why exit code 0 is no pass or that the tests were skipped, and old JSON values must keep their meaning; Parse the summary of every test tool — why not: the exit code decides for other tools, and a parser for each would add false hints and maintenance; Judge older records again — why not: output is never stored, so older records cannot be judged; Read all of a long output — why not: a hint must stay cheap and bounded; Give a hint for any line that mentions a skip — why not: ordinary runs of Cargo, Go, Jest, JUnit, make, dotnet and Node print skip counts or a skipped item among many passes. A miss is better than a wrong hint; Keep the text 'SKIPPED: check that something ran' — why not: nothing ran, `No tests found` and `Nothing to be done` do not say SKIPPED
- **Decision:** `testoutput.skip_hint` returns the fixed text 'the output says that checks were skipped or none ran' when the output of a passed command has no unittest or pytest summary and a line begins with SKIPPED, SKIP or skipped (also after a marker, emphasis, warning label or punctuation), or says 0 checks ran, 0 tests, no tests ran, no tests executed or nothing to do/check. After 0 tests or 0 checks only the end, punctuation or ran, run, executed, collected or found count. It gives no hint when the output also shows that something passed or was checked (`--- PASS`, `PASS`, `ok pkg`, N passed, N passing, N ok, N tests with 0 failures, `test result: ok`, `Passed: N`, JUnit's N tests successful, N files checked), with a negated count such as N checks not run or N not started not counting as a pass and a line that begins with the skip word never counting as proof that something ran, for counts such as `Skipped: 1`, `# skipped 1`, `Skipped 4 files` or `skipped: none`, or for 3 passed 1 skipped, 0 skipped, 0 tests aborted, a file name or the word skipped inside a sentence. It reads at most the first and last 64 KB of output one line at a time in linear time. `verify.execute` stores the optional key `skip_hint` and the result stays passed with exit code 0. `verify.result_text`, the shared line, `verify status`, `rerun`, `task summary` and completion evidence show the full text; `task show` and the checks summary of `lliki context` add the short `(1 says skipped)`, and plain `lliki context` adds `1 says skipped` (JSON only when one exists). `verify.skip_text`, `verify.skip_count_text` and `verify.result_says_skipped` hold the wording for later readers.
- **Consequences:** A miss is preferred to a wrong hint. Cargo's ignored tests, Jest counts, a verbose Go run that skips everything because it still prints ok, skip forms other than those listed, and a skip line far in the middle of a long log give no hint. Records of older versions have no hint and are not judged again. The output line itself is never stored or copied; the shared line and completion evidence carry the hint into a fresh clone.
- **Evidence:** `src/lliki/core/testoutput.py`, `src/lliki/core/verify.py`, `src/lliki/core/takeover.py`, `src/lliki/core/completion.py`, `src/lliki/core/changesummary.py`, `tests/test_skip_warning.py`
- **Related tasks:** [[tasks/TASK-151-warn-when-a-passed-check-says-that-it-was-skipped]]
## DEC-078: Plain lliki Shows the Logo and a Short Status That Names No Task

- **Date:** 2026-12-31
- **Status:** Accepted
- **Context:** DEC-069 made plain `lliki` print the active task of the scratchpad, which can be out of date at that moment, and suggested `lliki task complete` when all checks were valid. The user asked for the logo again (the 1.4.0 change dropped it) and decided that no line may name the task, and that the last part always lists four commands (TASK-147). Ctrl+D at a question printed a Python traceback and exited 1 instead of cancelling like Ctrl+C (TASK-148).
- **Options considered:** Name the scratchpad's task again — why not: the scratchpad can be out of date at that moment, so the line can be false; Suggest `lliki task complete` when all checks are valid — why not: the command needs the task ID, which plain `lliki` no longer prints; Show the logo in a pipe as well — why not: about 280 characters of logo on every agent call, and the status is the same without it; Bring the command box of DEC-008 back — why not: one fixed list of four commands is enough and costs fewer tokens; List only the commands that `Next:` does not name — why not: the user asked for exactly four lines, the same in every case; Show `lliki search` without a word — why not: it exits 2 without one, so its line must show TEXT; Handle Ctrl+D at each question separately — why not: one helper for all questions gives the result of Ctrl+C in one place; Catch EOFError in `main` — why not: it would also catch the end of input that `notes new` reads on purpose; Treat a line without Enter as the empty default answer — why not: `n` then Ctrl+D ran the setup with the default yes; Only fix the questions of `cli.py` — why not: `init` and `templates sync` ask in `core/bootstrap.py` and `task new --template` asks in `core/creation.py`, so a fifth question still crashed; Ask about an existing managed file after writing the wiki folders — why not: a cancel then leaves the wiki half written; Change the readers of free text such as `notes new` — why not: there Ctrl+D is the normal end of the text
- **Decision:** Plain `lliki` prints the logo in a terminal (large from 78 columns, compact below) and then the short status: `lliki VERSION`, the checks of the scratchpad's task that failed or are outdated (their count, number, state and command; of a private task no command), and `Next:`. No line names an active task: the `Active task:`, `No active task:` and `Marked active:` lines and the `[standby]` and `[blocked]` marks are gone. This replaces those parts of DEC-069. `Next:` is `lliki context` when all checks are valid, when the checks cannot be read and for a planned, standby or blocked task; it never holds a task ID and never names `lliki task complete`. A pipe prints the same status without the logo, and `LLIKI_NO_BANNER` turns the logo off in a terminal too. Below the status come exactly four commands, always all four, one per line with a few words: `lliki context` (pick up the work), `lliki search TEXT` (find something in the wiki), `lliki task` (list, start and finish tasks) and `lliki notes` (capture and list notes), then "Run `lliki --help` for the everyday commands." `lliki search` needs a text (without one it exits 2), so its line shows TEXT; the other three run without an argument. Every question goes through one helper in `core/interaction.py`: the questions of `cli.py`, of `core/bootstrap.py` (`init`, `templates sync`) and the template questions in `core/creation.py`. The end of input raises the same interrupt as Ctrl+C: an empty read, and in a terminal also a line that ends without its line break (text followed by Ctrl+D, not Enter), so a partial line is never the empty default answer; a pipe or redirect keeps answering without a final line break. The one handler in `cli.main` then prints "Cancelled." on standard error and exits 130, with nothing written and no stored command run: questions about existing managed files are asked before the first write. Readers of free text to its end on purpose keep Ctrl+D as the end of the text (`notes new`, the creation commands without content or `--template`, the append commands and `templates new --paste`), named in `COMMANDS.md`.
- **Consequences:** Scripts that read the task ID from plain `lliki` must use `lliki context` or `lliki task list`. The logo is printed only when standard output is a terminal and `LLIKI_NO_BANNER` is not set. The four command lines are fixed text. `interaction.prompt` and `interaction.ended_line` are the only code that reads a question line or the builtin `input`; a new question must use them, and a test scans the package for other references to `input`, calls or defaults. A directory or file that is not regular or cannot be read still becomes a line of the status.
- **Evidence:** `src/lliki/branding.py`, `src/lliki/core/overview.py`, `src/lliki/cli.py`, `src/lliki/core/interaction.py`, `tests/test_everyday_commands.py`, `tests/test_cancel_on_eof.py`
- **Related tasks:** [[tasks/TASK-147-show-the-logo-and-a-short-status-on-plain-lliki]], [[tasks/TASK-148-treat-ctrl-d-at-a-question-like-ctrl-c]]

## DEC-079: The Task Export Names What It Leaves Out: Short Instructions, Short Decisions, Skipped History

- **Date:** 2026-12-31
- **Status:** Accepted
- **Context:** DEC-029 fixes the export selection and stability rules. Measured at 8c7993e over 73 tasks, the median export was 5,924 estimated tokens; CLAUDE.md and AGENTS.md took 20% of the exported characters and decisions 24%, so the budget went to text an agent reads once (TASK-140).
- **Options considered:** Copy every instruction file and full decision as before — why not: the agent reads the same contract in every call and the budget goes to repeated text; Add only a new option with short output — why not: the default export is what an agent runs, and a shorter default is the point; Cut history sections without a fixed rule — why not: selection must stay deterministic and explainable (DEC-029), and the rule is written in wiki/docs/TASK_CONTINUITY.md; Drop the full text without naming it — why not: an omitted fact must stay visible and reachable with one command
- **Decision:** This changes the export part of DEC-029 for what the export puts in an item's text (its selection order and stability rules stay). The default export names AGENTS.md and CLAUDE.md without copying them; --include-instructions includes their text. A current decision is the short form the take-over view of DEC-076 also uses: id, status, date when the entry has one, title, the Decision field on one line cut at 200 characters, and the lliki decisions show command (the view line stays without the date); --include-decision-text keeps the whole entry, and a replaced decision keeps its one-line mark. A history-only section of the task is skipped and named in one line and in skipped_sections; --include-history keeps it. The rule keeps only headings that name something finished (after an optional ordinal or number: repair round, review round, review follow-up, review and a number, correction after, recheck after, rebase onto, rebased onto; or history, earlier), with their subsections, and a skipped part ends at the next heading of the same or a lower level and at any task section heading whatever its level, compared by the start of the heading as whole words (Result (second run) and Blocker: missing key count, Results of others and Blockers removed in 2024 do not); headings nested in a skipped part are named on the same line (the first three, then and N more); a part with an open checkbox stays, open headings such as Next correction and Rebase strategy stay, goal, acceptance criteria, criteria, blocker, validation and result are never skipped, and a task without such a heading is exported whole. Every 1.4.0 JSON key keeps its meaning: options gains the three flags and shortened items gain additive keys only. The routing JSON of DEC-076 is unchanged. The same input gives the same bytes.
- **Consequences:** Exports are smaller and spend the budget on the task and its linked pages; an agent that needs instruction or decision text runs the printed command or the option. A skipped history section is not in a default export, but its name and a command to read it are. Text stays outside the contract: values inside items[].content change, the keys and their meanings do not.
- **Evidence:** src/lliki/core/contextexport.py, src/lliki/core/takeover.py, tests/test_short_export.py, wiki/docs/TASK_CONTINUITY.md
- **Related tasks:** [[tasks/TASK-140-shorten-the-task-export-and-say-what-it-leaves-out]]

## DEC-080: `lliki status` Shows the Short Status and Validates the Wiki; `check` Is Its Older Name

- **Date:** 2026-12-31
- **Status:** Accepted
- **Context:** `lliki check` ran `doctor` and `index --check` and said nothing about the recorded checks of a task; plain `lliki` showed the recorded checks and the next command, but not the wiki. An agent needs the current state in one call. CI files and hooks call `check --strict`, and `check --json` is Stable (EXTENSIONS.md 6.2).
- **Options considered:** Make plain `lliki` validate the wiki as well — why not: the user asked for `lliki status` as the command agents call, and plain `lliki` stays short for people; Let a failed recorded check change the exit code — why not: `check --strict` in CI is about the wiki, and recorded checks exist on one machine only; Remove `lliki check` or warn on it — why not: CI files and hook settings call it, and a warning would cost tokens in every script; Print two lines for a sound wiki, as `check` did — why not: the result of one call must stay short, so a sound wiki is one line; List every issue without a limit — why not: a broken repository would fill the output, and when a list is cut a line gives the number left out and the command that shows all; Put the short status behind a new command only — why not: the same function gives it to plain `lliki` and to `status`, and a second copy would drift; Show `check` in the help lists as an alias of `status` — why not: the user asked for it to leave both lists, and COMMANDS.md names it once as the older name
- **Decision:** `lliki status` prints the short status of plain `lliki` (the function of TASK-147: the number, state and command of the recorded checks that failed or are outdated, a passed check with the skipped mark, and `Next:`), then the validation that `doctor` and `index --check` do. No logo, no list of commands, no line that names the active task. All options of `check` (`--fix`, `--strict`, `--json`, `--root`) with the same exit codes; the exit code speaks about the wiki only. A recorded check that failed or is outdated, or passed with the skipped mark, is listed and does not change the exit code; the text then says that the exit code covers only the wiki. A sound wiki takes one line (`Wiki: 0 errors, 0 warnings; indexes are current; no broken knowledge links.`), with the number of doctor warnings and `lliki doctor` to list them; when a list is cut, a line gives the number left out and the command that shows all. `--json` keeps every key of `check --json` and adds `short_status`, the list of text lines of the short status. `lliki check` stays as the older name of the same command, without a warning, leaves both help lists and is named once in COMMANDS.md; `lliki --help` lists `status` in its place, and EXTENSIONS.md 6.2 lists `status` (additive, contract 1.2). A passed run whose every counted test was skipped counts as one that says skipped in every count line; a partly skipped run does not. A folder without a `wiki/` folder gets the one `lliki init` instruction; a wiki folder without its index keeps the issue list, which names the missing file. A recorded-check file that cannot be read is never dropped silently: one validator in `verify._load`, driven by one list of fields per object, refuses a missing required field, a value of the wrong type, a missing or non-list `checks` and a file that is not readable JSON, while keys only newer versions write stay optional; every reader then says the checks cannot be read (never `none recorded`) or stops with a clean error, no command overwrites the file, and the texts of `lliki context`, the task export and `task show` carry fixed words without the path, which would carry the home folder's name.
- **Consequences:** Scripts and CI files that call `lliki check` keep working unchanged; neither help list names it. The text output of `check` changes to the status text (one line for a sound wiki, bounded lists). The plain `lliki` short status now shows the skipped mark of a passed check (`(1 says skipped)`); its other lines are unchanged. New code that shows the short status uses `overview.status_lines`, the one function for both. A damaged recorded-check file reads as unknown in every reader instead of silently as none, and no reader prints the record's absolute path.
- **Evidence:** `src/lliki/cli.py`, `src/lliki/core/overview.py`, `src/lliki/core/verify.py`, `src/lliki/core/takeover.py`, `src/lliki/core/completion.py`, `src/lliki/core/contextexport.py`, `src/lliki/core/lifecycle.py`, `tests/test_status_command.py`, `tests/test_damaged_check_records.py`, `tests/test_skip_warning.py`, `tests/test_combined_check.py`, `tests/test_ux1_help.py`, `EXTENSIONS.md`, `wiki/docs/COMMANDS.md`, `wiki/docs/VERIFY.md`
- **Related tasks:** [[tasks/TASK-150-rename-check-to-status-and-show-the-short-status-in-it]]

## DEC-081: The Older Names index and append Leave the Help and doc append Resolves a Name by the Doc Rule

- **Date:** 2027-01-01
- **Status:** Accepted
- **Context:** TASK-149: `lliki check` became `status` (DEC-080) and `lliki index` and `lliki append` are still separate commands a user has to know. `doc append` looked only in `wiki/docs/`, took no path and accepted a part of a name, so with `wiki/docs/idea-long.md` and `wiki/notes/idea.md` the same word wrote two different files while the commands looked alike. `lliki index` exits 0 after a refresh even when a broken link remains, while `status --fix` validates after the refresh and exits 1 or 2. After a refresh with a broken link left, both `index` and `status --fix` refreshed, but their exit codes differed. With only `wiki/wiki-index.md` missing, the short status of `status` and plain `lliki` said `lliki init` while the doctor hint said `lliki update`, and `lliki init` asks questions on a terminal while `lliki update` restores the file without one.
- **Options considered:** Make `lliki status` refresh the indexes every time — why not: validation is read-only and CI runs it without writing; Remove `lliki index` and `lliki append` — why not: CI files, hooks and scripts call them, and EXTENSIONS.md lists `index --check --json` as Stable; Give `doc append` the name rule of `append` (only an exact match in wiki/docs) — why not: `doc append arch` writes the document today and must keep doing so; Let `doc append` keep its docs-only lookup — why not: it refuses a path, a note name, a task id or `decision` that `append` accepts, so one word can write to two different files; Choose the closest match when an exact name lies outside wiki/docs and wiki/docs has a partial one — why not: text lands in a document the user did not mean; Leave `lliki index <folder>` in the hint texts where `status --fix` does the same — why not: the text of people would keep naming a command that the help no longer lists; Change `fix_command` to the new form — why not: scripts and integrations run it as printed, and EXTENSIONS.md keeps its value; Keep `lliki init` in the short status when only the index is missing — why not: `lliki init` asks its setup questions on a terminal while `lliki update` restores the managed file without a question
- **Decision:** `lliki status` and `lliki status --fix` are the documented names for the indexes. `lliki index` stays as the older name with the same options, output, JSON and exit codes: it exits 0 after a good refresh, while `lliki status --fix` refreshes every folder index first and exits 1 or 2 while other problems remain. `lliki doc append` is the documented form for text and accepts every target of `append`: a path below wiki/, a note, exploratory, task or document name, a task id, or `decision` / `lesson` for a record entry. Its name rule: an exact name in `wiki/docs/` wins over matches elsewhere that are only a part of a name; it is refused with the candidates (exit 2, nothing written) when two matches are exact, when all matches are partial and lie in different folders (also two in `wiki/docs/`), and when `wiki/docs/` has only a partial match while the exact one lies elsewhere; one partial match in `wiki/docs/` counts when nothing else matches; the words `decision` and `lesson` (and their aliases) count as exact names of the record logs, so any document whose name matches such a word is refused with the log. `lliki append` keeps its own rule. `index` and `append` leave `lliki --help --all`, their own `--help` names the new form in one line, and COMMANDS.md names each once as an older name. Hint texts for people name the new form where it does the same: `lliki status --fix` in the hints of `doctor.py` and `indexcheck.py`, the WIKI005 detail, the hints of `status` and `index` and the `tasks` help in `cli.py`; `lliki doc append` in `records.py`. `fix_command` keeps its value (`lliki index <folder>`, `lliki update`, `lliki doc reviewed <path>`, `git rm --cached <path>`) and still repairs its finding. With only `wiki/wiki-index.md` missing, the short status of `lliki status` and plain `lliki` says `wiki/wiki-index.md is missing.` and `Next: lliki update` (not `No lliki wiki in this folder.`), the same command as the doctor hint; a folder without a `wiki/` folder still says `lliki init`. An ID-like name (`TASK-001`, `DEC-004`) only matches inside `wiki/docs/` by part of a name; a symlinked document in `wiki/docs/` is refused and named; a task file that cannot be read blocks only an ID-like name, which then names it with its relative path; `decision.md` and `lesson.md` are treated like `decision` and `lesson`, while `decisions.md` keeps the path behaviour of `lliki append decisions.md`; a damaged generated region stops a refresh with an error that names the index file to repair first; and a refusal of `doc append` does not name a private note: it says `and 1 private note (give its path to write there)`, while `lliki append` keeps the output of 8c7993e.
- **Consequences:** `doc append` is stricter than before: a word that matches exactly in one folder and in part in `wiki/docs/`, or in part in several folders, is refused with the candidates instead of written, and `append` is unchanged. Scripts that call `index` or `append` keep working with the same output, JSON and exit codes, and neither appears in `lliki --help --all`. A JSON value of `fix_command` is unchanged, while a `hint` names a different command. `lliki index --check --json` stays Stable in EXTENSIONS.md. The cut line of `status` keeps naming `lliki index --check` as the command that shows all items of a cut list, because no text form of `status` lists every item. A folder with only `wiki-index.md` missing now says `wiki/wiki-index.md is missing.` and `lliki update` in the short status, the doctor hint and the list, so one instruction restores the file. A refusal of `doc append` hides a private note and counts it; `lliki append` is unchanged, as the criterion says.
- **Evidence:** `src/lliki/cli.py`, `src/lliki/core/append.py`, `src/lliki/core/doctor.py`, `src/lliki/core/indexcheck.py`, `src/lliki/core/records.py`, `src/lliki/core/overview.py`, `src/lliki/core/indexing.py`, `tests/test_fold_names.py`, `tests/test_validation_hints.py`, `tests/test_ux1_help.py`, `tests/test_status_command.py`, `wiki/docs/COMMANDS.md`, `EXTENSIONS.md`
- **Related tasks:** [[tasks/TASK-149-fold-index-into-status-and-append-into-doc]]

## DEC-082: The Last Checkpoint Is the Last Handover Save, and Failures Are Joined Across Worktrees

- **Date:** 2027-01-01
- **Status:** Accepted
- **Context:** Plain lliki context showed commits since the start commit, which after a rebase or merge include other work, and only the captures of its own worktree. A recorded check and a capture did not know of each other's passes (TASK-137, KI-001, KI-011).
- **Options considered:** Sort commits by author or time — why not: agents of one person share both, and a rebase changes the times; Take every commit that another branch also has as other work — why not: a worktree or a backup made from this branch would hide the task's own commits; Show the newest failure of any worktree first, whatever its task — why not: with several agents in one clone the failure of other work would hide the own one, so it is counted instead; Merge both sources only when reading — why not: a pass has whole seconds, so the order within one second is lost, and a pass without an earlier entry is not stored; Label a worktree with its path — why not: the output is made to be shared and the path holds the name of the home folder
- **Decision:** The last checkpoint of a task is the commit of its last handover save, which the snapshot now stores, else the commit of task start; core/checkpoint.py is the only definition. Without a start commit it is the first commit that has the task file, that commit included; when no commit has it, the start is unknown, the view says so and counts from the point where the branch left main or master, or shows the last commits on main or master itself, on a branch without own commits and without such a branch. Of the commits since then, those that the reflog of the branch shows as made or picked there are the task's own. Those that came by merge, fast forward or as the base of a rebase, or that are on main, are counted and not listed. The rest is listed with a line that Git cannot tell. The last failed command is the latest failure from the captures of all worktrees and the checks of the task, by command text and folder; at the same second the capture wins. A pass through either source is written into the matching failure records of the same worktree or the same task. Captures of other tasks in other worktrees are only counted. Worktrees are named by folder name, in local output and local records only: never in a tracked file, a shared check line, the completion evidence or an export. The age of a note is the time of its own last edit, which every save and take-over keeps, compared with all commits since the task started, whoever made them, not only those since the last save; without a start commit, with all commits. New keys in the records are optional when read.
- **Consequences:** A reflog is local and expires, so a clone or an old branch gets the line that Git cannot tell. Work that was fast-forwarded into main counts as on main, also when the task made it. A failed check keeps its state after a pass through lliki capture, because nothing was hashed. A pass can write into the capture file of another worktree of the clone.
- **Evidence:** `src/lliki/core/checkpoint.py`, `src/lliki/core/capture.py`, `tests/test_checkpoint.py`
- **Related tasks:** [[tasks/TASK-137-derive-the-state-of-a-task-from-git-since-its-last]]

## DEC-083: The Summary, the Completion Evidence and the Notes of a Task Use One Scope

- **Date:** 2027-01-01
- **Status:** Accepted
- **Context:** lliki task summary and the notes of task complete each compared with main, and the completion evidence with the start commit, so a reviewer saw the files of other tasks: 164 for TASK-128, 72 since its start commit, 17 of its own (KI-010).
- **Options considered:** Keep the comparison with main and only add a filter for the summary — why not: the notes and the evidence would still name other work, and two rules drift apart; Leave the completion evidence on every file since the start commit — why not: the command that completes a task would print two different file counts; Take the file list of the completion evidence as the files of a completed task — why not: it has at most 30 names and no task records, so it is used only to name files that may be other work; Show worktree names and a --root path in the page — why not: it is made to be shared (DEC-082)
- **Decision:** checkpoint.scope decides which commits and files belong to a task, with the rule of DEC-082 applied from the start of the task. The summary, the completion evidence and the notes of task complete all use it. The comparison begins before the first own commit. A completed task begins and ends where its completion evidence says; after a squash or rebase it ends at the commit that brought the evidence into the task file. When no commit is known as its own, all of its range are listed and called unsure. No commit is left out because it may belong to another task on the same branch: tasks are interleaved, and a start and an end do not say whose a commit is. A line names the other task only when it started at a commit of this range, before the end, and has a commit in it. Every count of work that is left out is a line in all three views. --since replaces the start, --base keeps the plain comparison. A check that says it was skipped does not count as watching a file. A failed or outdated check is never cut.
- **Consequences:** The evidence of a rebased task now lists fewer files than before; DEC-062 said that other work is listed too, which now holds only for commits made on the same branch, and for uncommitted files. Without a start commit the work counts from the first commit with the task file, not from the branch point. A clone has no reflog and says that Git cannot tell. verify contrast still compares with main or --base.
- **Evidence:** src/lliki/core/checkpoint.py, src/lliki/core/changesummary.py, tests/test_review_scope.py
- **Related tasks:** [[tasks/TASK-139-show-a-reviewer-only-the-work-of-the-task-and-what-no-check]]

## DEC-084: The Agent Instructions Take Over Work with One lliki context Call and Read Only a Section of the Rules

- **Date:** 2027-01-01
- **Status:** Accepted
- **Context:** TASK-135 measured a take-over at 6 to 8 calls and 2173.0 to 4717.8 estimated tokens; CLAUDE.md named focus files that the scratchpad no longer has, two routing lists and the whole 13 KB wiki-rules.md. TASK-136 and TASK-137 gave one view.
- **Options considered:** Keep the two routing lists and add the view as another option — why not: the contract would still ask for five separate reads and the measured cost stays above 1.4.0; Name plain `lliki context` — why not: with LLIKI_AGENT=1 it prints JSON, 1970 to 2499 characters against 992 to 1362 for the text view; Cut protecting rules to fit the byte caps — why not: evidence over assumptions, no invented values, private notes, failed checks, the smallest coherent change and the final report stay; Put the finish steps only in the skill — why not: the skill is optional and agent-specific, while the contract is always read; Keep the pointer to the whole wiki-rules.md — why not: 14 KB is more than a finished task needs, and the finish steps fit in one section that can be read alone
- **Decision:** The managed agent contracts, the skill, the six prompts and the minimal example name `lliki context --no-json` as the first and only call to take over work; with LLIKI_AGENT=1 plain `lliki context` prints the larger JSON, so the flag names the text view. They name what the view lists (mode, goal, open criteria, next action and blocker, commits and files, uncommitted files, failed and outdated checks, last failed command, named decisions and the files to read with their size) instead of focus files; without the CLI an agent reads the scratchpad, else wiki-index. They say to update the next action and what failed at each milestone and to commit half-finished work with a clear message. wiki-rules.md gains one Finish a task section that can be read alone, and the contracts name it instead of the whole file; they give its size. The maintenance loop names `lliki task append`, `lliki status --fix` and `lliki status --strict --json`; the contracts say to standby the current task when the user asks for other work and to leave out a command that an older lliki does not know. The Finish a task section puts documents and their commit before completing, then the record commit and `lliki task verify status`, and mentions `lliki task standby` only for work that stops. The templates stay within their 1.4.0 bytes: CLAUDE.md 6688 to 6330, AGENTS.md 2613 to 2611, HERMES.md 2576 to 2575 and SKILL.md 4362 to 4358; template pack 0.15.0. The examples name `lliki status`. The measured take-over needs 4 calls (3 reads and 1 command), 3 calls after the instructions, 2107.2 estimated tokens in the normal handover and 4700.8 in the large one, no fact lost and at or below 1.4.0 in all six situations.
- **Consequences:** The view must print every fact the contracts say it prints; without the CLI an agent reads the scratchpad. `lliki update` rewrites only the managed sections and keeps the user's own text. A repository made with 1.3.0 or 1.4.0 keeps that text.
- **Evidence:** src/lliki/templates/CLAUDE.md, src/lliki/templates/wiki/wiki-rules.md, tests/test_agent_context_contract.py, tests/test_handover_benchmark.py, wiki/docs/BENCHMARKS.md
- **Related tasks:** [[tasks/TASK-138-name-lliki-context-as-the-first-call-in-the-agent]]

## DEC-085: A Check Is Linked to a Criterion by the Hash of Its Text, on This Machine Only

- **Date:** 2027-01-01
- **Status:** Accepted
- **Context:** Recorded checks say what ran, not what it is meant to show, so three valid checks could hide a criterion that was never tested (TASK-141). Criteria have no ids, and people move, tick and reword them.
- **Options considered:** Store the number of the criterion — why not: after a move the link would name another criterion; Store the text and accept a similar one — why not: one changed word can change the meaning, and lliki cannot judge that; Tell criteria with the same text apart by their order — why not: after a move a link would name the wrong one, so they cannot be linked; Write the link into the shared line of the task file — why not: its number goes stale in a tracked file, and the line format is read by older versions; Show a second list in plain context — why not: it repeats the text of every criterion, and the view may not grow
- **Decision:** verify run --for N stores the SHA-256 of the whole text of the criterion, without its box and with each run of white space as one space, in the optional key criteria of the private record. A link holds while exactly one criterion has that text; else it is gone and a line says so. A run of the same command without --for and rerun keep the links, a new --for replaces them. A criterion shows the state of its linked check that needs attention first: failed, outdated, says skipped, valid. Plain context marks the criteria that it lists and counts all of them, only when the author linked a check. The summary adds a section, or one line when nothing is linked. Every view says linked by the author and none says more about the criterion. core/criteria.py is the only parser of the criteria: a heading ends a criterion, and lines in code blocks or in the sections that lliki writes are none.
- **Consequences:** Links do not travel: in a clone every criterion is without a linked check, and the summary says on this machine. A corrected typing error removes the link until the check runs again with --for. A list in a code block below the criteria, and a Result that lliki wrote below them, are no longer counted as criteria in plain context.
- **Evidence:** src/lliki/core/criteria.py, src/lliki/core/verify.py, tests/test_criteria_links.py
- **Related tasks:** [[tasks/TASK-141-link-acceptance-criteria-to-recorded-checks]]

## DEC-086: A Record Joins, Hides or Counts Only What Is Certain

- **Date:** 2027-01-01
- **Status:** Accepted
- **Context:** An independent read of 1.5.0 found eight faults where recorded checks, captures, the views and the summary meet. Each part was right alone. Together they lost a check, printed a secret or hid a failure.
- **Options considered:** Compare commands by their masked text — why not: a pass with one secret hides the failure with another; Never join a command with a masked part — why not: its failure would stay open after every fix; Store the whole command of a capture — why not: hooks record commands that nobody chose to store; Compare times, also with fractions of a second, or wait for the next second — why not: two processes read different clocks and a clock can be set back, so a time never says which result was first; Count the results of a store and let a pass close the failures up to the count at its start — why not: a store that is damaged or comes back from a copy gives the same numbers again; Let the pass of a hook close what is stored when it arrives — why not: two reports can arrive in another order than their runs; Mask task verify status too — why not: it is where a person reads the commands before rerun --yes runs them; Refuse every command in a shallow clone — why not: a range that is complete there is right; Mask a value up to the next space or comma — why not: a value can hold both, and the end of the word is known; Guess from the text, the worktree or the shared flag which record wrote a line — why not: two worktrees can write the same text; Put a hash of the command in the line — why not: guesses can be tested against a public hash; Compare commands when reading a line — why not: a pass here says nothing about when another clone failed; Give the masking rules an order in which the first one wins — why not: one that read a cut word, or a wrong option, left a password visible; Build the section of the check lines again from the lines that lliki knows — why not: what a person wrote or changed there is lost, also a failure; List the short options that can stand before -u in one word — why not: the next program has another letter
- **Decision:** When it is not certain that a pass is about the same check, the failure stays visible. Two checks are the same when command, folder and secret are the same. A capture keeps the masked text and a slow hash with a random salt of the clone. Each stored result has its own random id; the same check that fails again gets a new one, also when the entry before was of 1.4.0. A run remembers the ids of the failures that are there when it begins, and its pass closes only those: another or an unknown id closes nothing, and the run is told to run once more. A failure of 1.4.0 has no id and is known by its content. A pass that a hook or capture record reports closes nothing, because it does not say when its run began: the failure stays open with these words, after the surely open ones, until a run of lliki itself passes or somebody drops it. Times and the order of a store only choose what to show; nothing is closed, replaced or removed because of them, except that the times are compared for two records of 1.4.0. Shared lines carry their folder and the random id of the check that wrote them. One function, verify.belongs, says whose line it is: a line belongs to a check only when it is, with its whole text, one that this record published, and every reader shows every other line with its result. A run replaces its own lines; a pass also removes the failed lines of the same folder and command, with nothing replaced in it, that were in the file when the run began. Writing changes these lines in place and no other byte of the section, and writes nothing when the markers are damaged. A line can be read only when writing again what was read gives the same line; another one about a check is shown as one that cannot be read, and never removed. In core/masking.py each rule looks at the complete word and says what it would mask, and the union is masked: no rule switches another off, and an exception takes away only what its own rule says, and only in its exact form. In a word of short options a u or an H anywhere before the first colon is enough. A value ends with its word, or with the text when its end is not clear. Its function shown is the one function that prints a stored command, except in task verify run, status and rerun, which show what runs. Only a missing file means that nothing was recorded. A Git that is there and does not answer is an error, not a reason to use .lliki-state. The commit where a shallow clone is cut created nothing: its files are not listed, and the page says how to get the rest. fsutil.is_markdown is the one test for a Markdown name.
- **Consequences:** A pass that a failure overtook has to run once more, also when its code was newer. With hooks a fixed failure stays in the list until a run of lliki itself passes, somebody drops it or the list is full. Words such as -HUser-Agent: NAME are masked more than needed. Entries of 1.4.0 with a masked or cut part are closed by hand, and so is a failed shared line of 1.4.0, or one with a replaced part that another clone wrote. More is masked than needed when a value has no clear end. Without the git program, commands that need local records stop in a Git checkout. Who can read the Git folder can still test guesses against the hash. Each shared line is a few characters longer. A passed line of another clone stays beside the own one. Using 1.4.0 and 1.5.0 in turn on one task loses the ids.
- **Evidence:** src/lliki/core/masking.py, src/lliki/core/capture.py, src/lliki/core/verify.py, src/lliki/core/localstate.py, src/lliki/core/checkpoint.py, tests/test_meeting_points.py, tests/test_masking.py, tests/test_histories.py
- **Related tasks:** [[tasks/TASK-152-fix-the-faults-where-the-tasks-of-1-5-0-meet]]

## DEC-087: What Is Shown of a Task File Comes From One Reading, and One Scanner Decides What Is Code

- **Date:** 2027-01-01
- **Status:** Accepted
- **Context:** An independent read of TASK-141 found three faults. A run read the private mark before the command and the text after it, so an edit during the run could print private text or name another criterion. The key of a criterion left out comments in code, so a changed code literal kept its link. About a dozen places read fenced code, each in its own way, and some ended a block of four backticks at three.
- **Options considered:** Keep the text from before the command — why not: the result would name a criterion that is no longer in the file; Lock the task file while the command runs — why not: the command itself may edit it, and an editor knows no lock; Accept the old key too — why not: it cannot tell two code literals apart, and no released version wrote it; Use a Markdown library — why not: a new dependency, for three rules that fit in one module
- **Decision:** tasks.read_task reads a task file once and gives the task and its text; what a command shows of the file, and whether it may, come from that reading. verify run reads it again after the command: links are found by key only, and nothing is shown or shared when the file is private then, holds another task or cannot be read. The private mark is read once more under the lock of the writer. In the record and in JSON shared means that the line of the result was written, share that the author asked for it; readers also look for the line of this very result in the file and do not trust the flag alone: verify.belongs compares its whole text with the one that the record published last, and the flag is off as soon as a later result has no line of its own. The key is the SHA-256 of a rule name and the exact text of the criterion in the file, from its bullet to the next one. Only the kind of line end, the tick in its box and empty lines after it do not count. Everything else does, also wrapping, spaces, the kind of bullet and comments. Two rules before this one imitated what a reader sees, and each review found a visible change that kept a link. A lost link costs one check, a false link is a false statement. What an item is comes from core/fences.py too. Only a heading and the next item of the outer list end it. What lliki writes between its markers (patching.TASK_SECTIONS) is taken out before anything is read, and reading goes on after it. patching.regions alone says where the sections of lliki are, in every file and for every reader and writer. A marker stands alone on its line, outside code, quotes and list items, after at most three spaces; writing puts it back at the margin. An end after the same spaces as its start, which stands outside every list, also closes a section that ends in a list, where CommonMark counts the line to the last item: 1.4.0 accepted such an index. Any other marker outside code, one without its partner, a section that is there twice and one inside or across another make the whole file damaged: fsutil.atomic_write_bytes refuses it for every writer, also for front matter, and says how to repair it; commands that change several files ask patching.check_files for all of them before the first write, only update goes on without the README section, which is optional. A comment that can only be meant as a marker (fences.MARKER_LIKE) but is misspelled is damage too, and one that does not end on its line hides nothing below it. verify run on such a file records the check and writes no line; readers show what stands there and name the lines. To guess the place cost a second copy or the text of another section. A title says nothing about who wrote a list, with one exception: a level 2 Result or Validation below a level 1 criteria heading, which lliki writes without markers. Its list is not counted, and that is said. A section with text in which no item is found is never called empty: its line and text are named. A key of another rule is a lost link. core/fences.py alone decides what is fenced code, a code span, a comment and a heading, by the rules of CommonMark and in linear time. Block quotes are not followed. records.scan keeps its own rule for comments: in a log a commented template may begin anywhere, also in a code span. "Not written" and "cannot be read" are two answers: when a code block hides a section, each reader names the line where the block opens. Plain context and context --include-private then also show the next action and the blocker whose heading stands in the block in the first column, always after that reason, the last heading when there are several. A pasted half of an output is the usual cause, and the next agent needs the note more than a strict reading; the text is marked as uncertain because an example can hold such a heading too. Goal and criteria are only named as unreadable: the task file is one step away, and a number from a guessed list could link a check to the wrong criterion.
- **Consequences:** Checks linked by an unreleased build of 1.5.0 have to run once more with --for. Each edit of a criterion removes its link, also a new line break or a comment. A fenced block that is never closed hides every heading after it; the views and lliki doctor say so. Each run reads the task file twice.
- **Evidence:** src/lliki/core/fences.py, src/lliki/core/criteria.py, src/lliki/core/tasks.py, src/lliki/core/verify.py, tests/test_fences.py, tests/test_criteria_links.py
- **Related tasks:** [[tasks/TASK-153-keep-criteria-links-true-when-the-task-file-changes]]

## DEC-091: Public Claims Come From One Generated Evidence Table

- **Date:** 2026-12-31
- **Status:** Accepted
- **Context:** The website needs numbers that show whether lliki helps. The only with/without comparison was a near tie, and many available numbers describe size or use, not an effect.
- **Options considered:** Publish only favourable numbers — why not: the reader would be misled; Write the page by hand — why not: page, website file and data drift apart; Count every favourable difference as a benefit — why not: single runs with different procedures, such as the resumed work of the 1.1.0 comparison, would become claims; Compare lliki only with a repository without any notes — why not: teams write handover notes, so a win over nothing says little
- **Decision:** benchmarks/evidence.py measures one commit and writes evidence.json and EVIDENCE.md from cleaned data in benchmarks/data. Each metric has a sentence, sample, limits and class. A favourable difference is a benefit only when the comparison is fair and repeatable; an unfavourable one is a cost even when it is weak. The continuity comparison is judged against a handover note of equal information, and its files are frozen by hash before the first run.
- **Consequences:** The table shows more costs than benefits today. A number without its data in the repository is not public. The numbers are a draft until they are measured on the release commit with --final.
- **Evidence:** benchmarks/evidence.py, benchmarks/continuity/PROTOCOL.md, tests/test_public_evidence.py, tests/test_continuity_protocol.py
- **Related tasks:** [[tasks/TASK-131-public-evidence-and-continuity-benchmark-for-1-4-0]]

## DEC-092: The Work of 1.5.0 Is Released as 1.4.0

- **Date:** 2027-01-01
- **Status:** Accepted
- **Context:** 1.3.0 is the last public version. A first state of 1.4.0 was merged to main and never released; the work after it was planned as 1.5.0. On 2027-01-01 the user decided: everything in one 1.4.0.
- **Options considered:** Release both after each other — why not: the first would be replaced at once, and a user would read two upgrade notes; Rewrite the old tasks and decisions — why not: they are the record of what was known then
- **Decision:** There is one release 1.4.0 and no 1.5.0 now. In maintained documents, code, tests and the changelog 1.4.0 means this release, and a state before it is called a development state of 1.4.0. Tasks, decisions and recorded results written before this decision stay as they are and are read so: 1.5.0 is the release 1.4.0; 1.4.0 as something to compare with or to upgrade from is the development state at 45cb984 or 8c7993e, on main as 46a870f. The changelog compares with 1.3.0. Code that reads records of the development states stays, because people may have installed lliki from main.
- **Consequences:** A goal such as no more tokens than 1.4.0 in an old task was measured against a state that no user of a release had. Against 1.3.0 it holds for CLAUDE.md and not for AGENTS.md and HERMES.md, see wiki/docs/BENCHMARKS.md. Number 091 is used on another branch.
- **Evidence:** CHANGELOG.md, wiki/docs/BENCHMARKS.md
- **Related tasks:** [[tasks/TASK-156-release-the-work-of-1-5-0-as-1-4-0]]
