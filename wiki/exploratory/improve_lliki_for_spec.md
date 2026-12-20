
#### Future Features
- Fix setup to not depend on claude; specific messaging and setup orinetd to CLAUDE.md, even when using OpenCode/Hermes harness; 
- Add option to copy claude/codex/OpenCode/pi-agent/hermes-agent/  local sessions to wiki/raw/
- Add LLIKI commands for  creating inline or formatted text from command line/terminal to wiki/notes; this feature should have user editable template for the note; The default template, should use the note filename as the title of note and should add automatically the date of creation. the notes are allways in markdown and should be ignored by git by default; The command should allow argument for auto-index; 
- Add LLIKI command to create a Task by inline or formatted text from terminal/command line;  An user editable template can be use
- User Templates should be stored locally in a folder where the lliki tool is installed; The user templates can be created by just pasting the template format in terminal or manually the user adds the template into the template folder
- Safer external skill/integration story; Keep the optional `ccc` / cocoindex pilot clearly external and Document a clear “extension point” contract so people can add semantic tools _around_ lliki without polluting the core.
- Add option to add prefix to the task's filename at the task creation; the default prefix for tasks will be TASK-[<INDEX>] ,  where <INDEX> is calculated based on the existing index/tasks that already exists; for optimization the tool should store the last index used and add just the increment when creating the new task filename
- Option to add the markdown section to existing repo's README file where add reference that the documentation of the repo is located at wiki/ and wiki-index.md, decisions.md and 
- Fix leftover files *.BAK




#**LLIKI — Final Implementation Roadmap**

I recommend proceeding with **15 features grouped into seven work packages**, with the remaining architectural decisions resolved below.

The objective is to evolve LLIKI from a Markdown wiki maintenance utility into a **lightweight, agent-independent engineering knowledge and development continuity system**, without introducing unnecessary AI infrastructure or competing with established project management platforms.

The proposed implementation builds on the previously reviewed LLIKI v0.4.1 codebase.

# **1. Recommended decisions on open topics**

## **1.1. Core architecture and configuration**

|Topic|Recommended decision|
|---|---|
|Agent interoperability|Use `AGENTS.md` as the primary agent entry point.|
|Canonical knowledge rules|Maintain detailed rules in `wiki/wiki-rules.md`.|
|Agent-specific files|Optional lightweight adapters, generated only when required.|
|User configuration|Single persistent `config.json` file.|
|Configuration location|Platform-appropriate user configuration directory.|
|Configuration overrides|CLI arguments override user settings and built-in defaults.|
|User templates|Store in the persistent LLIKI user configuration directory.|
|Repository templates|Support optional shared templates in `wiki/templates/`.|
|Runtime dependencies|Maintain zero mandatory third-party dependencies.|
|Minimum Python version|Preserve Python 3.9 compatibility.|
|Runtime state|Store separately from user configuration.|
|External integrations|Documented interfaces rather than a dynamic plugin engine.|

### **Why JSON instead of TOML?**

LLIKI currently supports Python 3.9. JSON can be read and written using the Python standard library without adding dependencies or increasing the minimum Python version.

TOML is more convenient for manual configuration, but Python's built-in TOML reader was introduced in Python 3.11 and does not provide a writer.

For LLIKI's requirements, JSON is the simpler implementation choice.

### **Recommended user directory**

|Operating system|Default location|
|---|---|
|Linux|`~/.config/lliki/`|
|macOS|`~/Library/Application Support/lliki/`|
|Windows|`%APPDATA%\lliki\`|

Respect an explicitly configured XDG configuration location on Linux.

```
lliki/
├── config.json
└── templates/
    ├── notes/
    ├── tasks/
    └── exploratory/
```

Do not store editable user templates directly inside the installed Python package, as upgrades could overwrite or remove them.

Support an optional `LLIKI_HOME` environment variable to override the user directory, while preserving compatibility with the existing `LLIKI_TEMPLATE_DIR` mechanism.

## **1.2. Markdown creation conventions**

|Topic|Recommended decision|
|---|---|
|Creation commands|`note -n`, `task -n`, `exploratory -n`|
|Decisions and lessons|Reuse existing append commands.|
|Input methods|Inline text, Markdown, multiline paste, file and stdin.|
|Editor integration|Excluded.|
|Explicit title|Takes precedence over extracted titles.|
|Automatic title|First valid Markdown H1.|
|Missing H1|Explicit filename stem, first non-empty text line or generated fallback.|
|Filename convention|Configurable per document type.|
|Filename collision|Refuse overwrite and report the conflict.|
|Notes indexing|Opt-in for the new creation interface.|
|Tasks indexing|Automatic by default.|
|Exploratory indexing|Automatic by default.|
|Template syntax|Preserve existing single-brace placeholders.|

### **Title resolution**

1.

**Explicit --title**

2.

**First Markdown H1**

3.

**Explicit filename stem**

4.

**First non-empty text line**

5.

**Generated fallback title**

The default note template must use the resolved title, automatically populate the creation date and preserve the original Markdown without duplicating its H1 heading.

### **Recommended configuration example**

```
{
  "schema_version": 1,
  "documents": {
    "notes": {
      "filename_pattern": "{date}-{slug}.md",
      "default_template": "default",
      "private": true,
      "auto_index": false
    },
    "tasks": {
      "filename_pattern": "{id}-{slug}.md",
      "default_template": "default",
      "private": false,
      "auto_index": true
    },
    "exploratory": {
      "filename_pattern": "{slug}.md",
      "default_template": "default",
      "private": false,
      "auto_index": true
    }
  },
  "tasks": {
    "prefix": "TASK",
    "index_width": 3
  },
  "sessions": {
    "source_overrides": {}
  },
  "backups": {
    "retention_days": 7
  }
}
```

The seven-day backup retention policy is a proposed default, not an existing project requirement.

## **1.3. Task identifier allocation**

|Topic|Recommended decision|
|---|---|
|Default prefix|`TASK`|
|Default format|`TASK-001`|
|Custom prefixes|Supported through configuration and CLI overrides.|
|Counter scope|Repository-local, shared across prefixes.|
|Counter persistence|Local runtime state, not the global user configuration.|
|Existing identifiers|Preserve without renaming.|
|Allocation|One locked allocation per task creation.|
|Counter recovery|Reconcile against existing task identifiers.|
|Deleted identifiers|Do not intentionally reuse previously allocated numbers.|
|Independent Git clones|Detect collisions; do not promise global uniqueness.|

Example:

```
TASK-001-improve-indexing.md
BUG-002-fix-parser.md
FEAT-003-implement-api.md
```

For Git repositories, I recommend storing runtime state under the repository's Git administrative directory, resolved through Git rather than assuming `.git` is always a physical directory.

```
.git/lliki/
├── task-counter.json
└── locks/
```

For non-Git repositories, use an explicitly excluded local state directory.

This avoids reintroducing a visible legacy `.lliki/` project directory.

The counter is an allocation optimization, not the authoritative record of existing tasks. Reconciliation must occur during recovery and when external changes are detected. Independent clones, manual edits and lost counter state remain edge cases that require explicit conflict detection.

## **1.4. Task lifecycle and human supervision**

I recommend preserving existing supported statuses while introducing `standby` as a first-class state.

|Canonical status|Meaning|
|---|---|
|`planned`|Not yet started.|
|`active`|Implementation in progress.|
|`standby`|Temporarily suspended or interrupted.|
|`blocked`|Cannot proceed because of a dependency or impediment.|
|`completed`|Explicitly marked complete.|
|`cancelled`|Intentionally abandoned.|

Existing aliases such as `done`, `todo` and `in-progress` must remain readable.

Primary lifecycle transitions. Additional recovery transitions may be permitted explicitly.

### **Scratchpad policy**

- Only one task is actively selected in the scratchpad at a time.
    
- Starting another task must not silently discard the previous handover state.
    
- Moving a task to standby preserves its recovery context but clears its active execution designation.
    
- Completing a task clears its active reference.
    
- Resuming a task restores available handover information.
    
- Task completion must not imply that all acceptance criteria or validation activities have passed.
    

Where multiple suspended tasks need retained recovery information, use local, task-scoped handover snapshots rather than expanding the active scratchpad indefinitely.

## **1.5. Evidence and privacy**

|Topic|Recommended decision|
|---|---|
|Evidence storage|Existing files under `wiki/raw/` or other repository directories.|
|Evidence references|Portable Markdown-relative links.|
|Evidence classification|Optional type and description.|
|Evidence ownership|Linking never transfers ownership of the original file.|
|Removing a reference|Never deletes the evidence file.|
|Imported sessions|Private by default.|
|New notes|Private by default.|
|Raw evidence|Private unless explicitly shared.|
|Private evidence references|Stored locally, outside tracked task metadata.|
|Shared evidence references|Included in the task document.|
|Existing tracked files|Never automatically untracked or deleted.|

Recommended example:

```
wiki/raw/
├── sessions/
├── tests/
├── reports/
└── references/
```

Private evidence associations should be maintained in ignored local metadata keyed by task ID. Shared associations can be stored in a managed `Evidence` section in the task Markdown file.

Gitignore is not an access-control mechanism. Explicit privacy checks must also prevent private filenames, metadata, snippets and evidence references from leaking into generated tracked indexes or exported context.

For existing LLIKI installations, migration should report already tracked private files rather than automatically removing them from Git.

## **1.6. Document validity management**

Use a dedicated document lifecycle field rather than overloading the task `status` field or relying exclusively on free-form tags.

|Field|Recommendation|
|---|---|
|`revision_status`|`current`, `stale`, `revision-needed`|
|`revision_reason`|Optional reason for marking the document.|
|`last_reviewed`|Date of the last explicit review.|
|`updated`|Date of the last document update.|

Example:

```
---
title: System Architecture
revision_status: revision-needed
revision_reason: "Communication architecture changed"
last_reviewed: "2026-12-10"
updated: "2026-12-18"
---
```

Documents without revision metadata should be treated as **unspecified**, not as automatically reviewed or validated.

|Revision status|Automatic context selection|
|---|---|
|Current|Eligible|
|Unspecified|Eligible without validity guarantee|
|Revision-needed|Eligible with warning|
|Stale|Excluded by default|
|Explicitly requested stale document|Included with warning|

Use deterministic metadata and explicit human or agent declarations. Do not automatically infer semantic correctness from file modification dates.

## **1.7. Session import**

|Topic|Recommended decision|
|---|---|
|Import modes|Last session or explicit source path.|
|Operation|Filesystem copy only.|
|Supported source|File or session directory.|
|Destination|`wiki/raw/sessions/<agent>/`|
|Last session selection|Most recent reliably identifiable session for the current repository.|
|Identical destination|Skip.|
|Modified or conflicting destination|Report conflict; do not silently overwrite.|
|Shared session database|Report unsupported individual-copy operation.|
|Source path overrides|Central user configuration.|
|Automatic indexing|Disabled.|
|Session parsing|Excluded.|
|Knowledge extraction|Excluded.|

Support the five requested agents: Claude Code, Codex, OpenCode, Pi and Hermes.

Their actual session storage mechanisms and repository association rules must be verified before implementation. If reliable project matching is unavailable, require an explicit source path.

## **1.8. Search, context and extension architecture**

|Topic|Recommended decision|
|---|---|
|Search engine|Deterministic lexical search using the Python standard library.|
|Search scope|Wiki Markdown documents, metadata and named indexes.|
|Ranking|Title and metadata matches prioritized over body matches.|
|Semantic search|Optional external tools only.|
|Context selection|Explicit links, task references, metadata and ranked lexical matches.|
|Context budget|Estimated token budget with documented approximation.|
|Context export|Markdown and JSON through stdout.|
|Evidence inclusion|References by default; raw contents only by explicit request.|
|Extension interface|Versioned CLI, filesystem and metadata contracts.|
|MCP server|Deferred.|
|Background services|None required.|
|Dynamic plugin loader|Not required.|

The core should remain deterministic. AI agents may perform semantic interpretation externally, but LLIKI should not depend on them to perform basic operations.

# **2. Final consolidated feature list**

|ID|Feature|Community value|Effort|Priority|
|---|---|---|---|---|
|**WP01**|**Core reliability**||||
|F09|Safe filesystem and backups|High|Low–Medium|P0|
|**WP02**|**Setup and interoperability**||||
|F01|Universal agent compatibility|Very high|Medium|P0|
|F13|Onboarding and CI|Very high|Low|P0–P1|
|F08|README integration|High|Very low|P1|
|**WP03**|**Markdown creation, configuration and templates**||||
|F03|Universal note capture|Very high|Low|P1|
|F04|Structured task and exploratory document creation|Very high|Low|P1|
|F05|User and repository templates and configuration|High|Medium|P1|
|F07|Configurable task identifiers|Medium|Low–Medium|P1|
|**WP04**|**Knowledge discovery and governance**||||
|F11|Universal knowledge search and indexing|Very high|Medium|P1|
|F14|Knowledge lifecycle and revision management|High|Low–Medium|P1|
|**WP05**|**Development continuity and traceability**||||
|F10|Portable context export|Very high|Low–Medium|P1|
|F12|Human-supervised task lifecycle management|Very high|Medium|P1|
|F15|Task evidence and traceability|High|Low–Medium|P1|
|**WP06**|**Local session import**||||
|F02|Local agent session copy|Medium–High|Low–Medium|P1–P2|
|**WP07**|**External integrations**||||
|F06|Open extension contract|High|Low–Medium|P2|

Individual effort estimates assume reuse of existing infrastructure. Combined work-package effort includes integration, migration and regression testing.

# **3. Detailed implementation requirements**

## **WP01 — Core reliability**

Priority: P0 · Foundation for all subsequent work packages

### **F09 — Safe filesystem and backups**

**Objective:** Make all LLIKI filesystem operations reliable, recoverable and predictable.

**Requirements:**

- Replace fixed temporary filenames with unique temporary files.
    
- Implement safe atomic file replacement.
    
- Prevent accidental overwrites during document creation.
    
- Protect concurrent filesystem operations.
    
- Validate source and destination path containment.
    
- Fix leftover `.BAK`, `.bak.*` and temporary files.
    
- Centralize LLIKI-owned backups and retention.
    
- Remove temporary files following successful operations.
    
- Preserve recovery data following interrupted or failed operations.
    
- Guarantee side-effect-free dry-run operations.
    
- Never delete unrelated user files.
    
- Provide reusable filesystem utilities for other features.
    

**CLI:**

```
lliki cleanup --dry-run
lliki cleanup --backups
lliki doctor
```

**Acceptance criteria:** Interrupted writes, concurrent operations and repeated initialization cannot silently corrupt existing repository files.

**Primary code regions:**

- `core/patching.py`
    
- `core/documents.py`
    
- `core/bootstrap.py`
    
- `core/gitignore.py`
    
- `core/update.py`
    

## **WP02 — Setup and interoperability**

Priority: P0–P1 · Adoption and compatibility

### **F01 — Universal agent compatibility**

**Objective:** Remove the architectural dependency on Claude-specific instructions.

**Requirements:**

- Use `AGENTS.md` as the primary agent interoperability entry point.
    
- Remove unconditional creation of `CLAUDE.md`.
    
- Maintain one canonical knowledge contract.
    
- Preserve existing user-authored agent instructions.
    
- Detect supported agent configurations where reliable.
    
- Support explicit agent selection and multiple simultaneous integrations.
    
- Generate thin agent-specific adapters only when needed.
    
- Remove Claude-specific messaging from generic operations.
    
- Update initialization, migration, prompts, templates and doctor checks.
    
- Support operation without any AI agent installed.
    
- Migrate existing installations without losing useful instructions.
    

**CLI:**

```
lliki init
lliki init --agent auto
lliki init --agent claude,codex
lliki init --agent none
lliki integration status
```

**Integration priorities:**

|Tier|Agents|
|---|---|
|P0|Claude Code, Codex, GitHub Copilot, Cursor|
|P1|OpenCode, Gemini CLI, JetBrains AI|
|P2|Pi, Hermes and other agents requiring specialized adapters|
|Generic|Agents supporting the common instruction contract|

The published adapter compatibility for each harness must be validated rather than assumed.

**Acceptance criteria:** LLIKI initializes and operates correctly without Claude Code or `CLAUDE.md`.

### **F13 — Onboarding and CI**

**Objective:** Reduce setup friction and provide automated repository health validation.

**Requirements:**

- Improve interactive and non-interactive initialization.
    
- Preserve existing `--yes` behaviour.
    
- Provide clear initialization and migration summaries.
    
- Improve doctor diagnostics and actionable error messages.
    
- Standardize command exit codes.
    
- Support machine-readable health reports.
    
- Detect missing and outdated managed files.
    
- Provide CI-compatible validation without modifying repository content.
    
- Publish GitHub Actions examples.
    
- Validate Windows, Linux and macOS.
    
- Provide a minimal example repository.
    

**CLI:**

```
lliki init --non-interactive
lliki doctor --strict
lliki doctor --json
lliki update --dry-run
lliki index --check
```

Index health checks requiring F11 can be completed in WP04.

**Acceptance criteria:** A new developer can install and initialize LLIKI without agent-specific configuration knowledge. CI can validate a wiki without modifying it.

### **F08 — README integration**

**Objective:** Make repository knowledge discoverable to humans and contributors.

**Requirements:**

- Provide optional README integration.
    
- Add relative links to existing wiki resources.
    
- Reuse the current managed-section marker convention.
    
- Preserve unrelated README content.
    
- Support updating and removing the managed section.
    
- Avoid duplicated sections and broken links.
    
- Never modify README files without an explicit request or enabled configuration.
    

**CLI:**

```
lliki init --readme
lliki readme update
lliki readme remove
```

Generated section:

```
## Project Knowledge Base

- [Knowledge Base](wiki/)
- [Knowledge Index](wiki/wiki-index.md)
- [Documentation](wiki/docs/)
- [Technical Decisions](wiki/decisions.md)
- [Lessons Learned](wiki/lessons_learned.md)
- [Development Tasks](wiki/tasks/)
```

**Acceptance criteria:** Repeated updates are idempotent and preserve all unrelated README content.

### **Shared code regions**

```
src/lliki/
├── cli.py
├── core/
│   ├── bootstrap.py
│   ├── resources.py
│   ├── patching.py
│   ├── update.py
│   ├── inspection.py
│   └── doctor.py
├── integrations/
│   └── install.py
└── templates/

.github/workflows/
README.md
```

## **WP03 — Markdown creation, configuration and templates**

Priority: P1 · Terminal-native developer productivity

### **F03 — Universal note capture**

**Objective:** Create Markdown notes directly from the terminal with minimal interaction.

**CLI:**

```
lliki note -n "Investigate memory allocation"

lliki note -n '# Battery Research

## Findings

- Improved energy density
- Reduced assembly cost'

lliki note -n "Initial findings" --title "Research"

lliki note -n --file research.md

cat research.md | lliki note -n --stdin

lliki note -n

lliki note -n "# Meeting" --template meeting

lliki note -n "# Research" --index
```

**Requirements:**

- Support inline plain text and formatted Markdown.
    
- Support multiline terminal input.
    
- Support file and stdin input.
    
- Automatically resolve title and filename.
    
- Automatically include creation metadata.
    
- Preserve Markdown formatting.
    
- Avoid duplicating an existing H1.
    
- Ignore headings inside fenced code blocks during title extraction.
    
- Support configurable filename patterns.
    
- Support user-defined templates.
    
- Store notes under `wiki/notes/`.
    
- Make newly created notes private by default.
    
- Make indexing opt-in for the new shorthand command.
    
- Prevent private note metadata leakage.
    
- Preserve existing `notes new`, `notes append`, `notes search` and other note commands.
    

Existing commands that automatically refresh indexes should retain compatible behaviour, subject to the new privacy policy.

**Acceptance criteria:** A developer can create a complete formatted note using a single terminal command without providing an explicit title or filename.

### **F04 — Structured task and exploratory document creation**

**Objective:** Reuse the note-creation infrastructure for structured engineering documents.

**CLI:**

```
lliki task -n "# Improve indexing"

lliki task -n '# Implement driver

## Requirements

- Support DMA
- Handle communication errors

## Acceptance Criteria

- Pass integration tests'

lliki task -n --file task-spec.md

lliki task -n "# Fix parser" --template bug

lliki task -n "# Implement API" --priority high

lliki exploratory -n "# Investigate semantic search"
```

**Requirements:**

- Reuse the common Markdown creation engine.
    
- Support the same content input methods as notes.
    
- Preserve existing task and exploratory metadata requirements.
    
- Automatically assign task identifiers.
    
- Support configurable templates and filenames.
    
- Support task-specific metadata.
    
- Automatically refresh task and exploratory indexes by default.
    
- Preserve compatibility with task routing and scratchpad functionality.
    
- Preserve existing CLI commands and aliases.
    

**Excluded:**

- `lliki doc -n`
    
- `lliki markdown -n`
    
- `lliki decision -n`
    
- Markdown editor integration
    

Decisions and lessons continue to use existing append functionality:

```
lliki append decision --file decision.md
lliki append lesson --file lesson.md
```

**Acceptance criteria:** Documents produced by the new commands remain compatible with existing indexing, task discovery and context-routing mechanisms.

### **F05 — User and repository templates and configuration**

**Objective:** Centralize user preferences and provide persistent, reusable Markdown templates.

**Requirements:**

- Introduce one central user configuration file.
    
- Support persistent user-level templates.
    
- Support repository-level shared templates.
    
- Allow users to create templates by pasting formatted content.
    
- Allow direct manual editing of template files.
    
- Support importing existing templates.
    
- Support default template selection per document type.
    
- Support configurable filename conventions.
    
- Support task prefix and identifier preferences.
    
- Support privacy and indexing defaults.
    
- Support optional session source overrides.
    
- Validate configuration and template placeholders.
    
- Preserve existing template-pack compatibility.
    
- Prevent arbitrary code execution through templates.
    
- Preserve user configuration and templates across updates.
    

**CLI:**

```
lliki config path
lliki config show
lliki config validate

lliki templates path
lliki templates list
lliki templates new note meeting
lliki templates import task bug ./bug.md
lliki templates set-default note meeting
lliki templates validate
```

Template resolution precedence:

1. **Explicit template selection**

2. **Repository-level default**

3. **User-level configured default**

4. **Existing configured template pack**

5. **Built-in template**

For explicitly selected template names that exist at multiple levels, repository templates take precedence over user templates, followed by built-in templates.

**Acceptance criteria:** A user can customize document creation once and reuse the preferences across different repositories without manually passing the same arguments.

### **F07 — Configurable task identifiers**

**Objective:** Provide configurable, efficient and reliable task identifier allocation.

**Requirements:**

- Default prefix: `TASK`.
    
- Configurable numeric index width.
    
- Support prefix overrides during task creation.
    
- Support custom filename patterns.
    
- Persist the highest locally allocated index.
    
- Allocate identifiers only once per creation.
    
- Avoid full task metadata scans during normal counter allocation.
    
- Reconcile the counter when needed.
    
- Prevent concurrent local identifier duplication.
    
- Preserve existing `LLIKI-xxx` and other identifiers.
    
- Detect conflicts originating from Git merges or manual changes.
    
- Keep task identifiers independent from explicitly overridden filenames.
    

**CLI:**

```
lliki task -n "# Improve indexing"

lliki task -n "# Fix parser" --prefix BUG

lliki task -n "# Implement API" \
  --filename custom-task.md

lliki task counter rebuild
```

**Acceptance criteria:** Task creation allocates the identifier consistently, never silently overwrites another task, and preserves existing links and identifiers.

### **Shared implementation architecture**

note -n

task -n

exploratory -n

**Common input handler**

Inline · Multiline · File · Stdin

**Configuration**

**Template library**

### **Shared document engine**

Title extraction

Filename generation

Metadata rendering

Task ID allocation

Privacy policy

Indexing policy

**Safe filesystem layer — WP01**

wiki/notes/

wiki/tasks/

wiki/exploratory/

### **Shared code regions**

```
src/lliki/
├── cli.py
├── core/
│   ├── config.py          # New
│   ├── documents.py
│   ├── resources.py
│   ├── notes.py
│   ├── tasks.py
│   ├── gitignore.py
│   └── indexing.py
└── templates/content/
```

## **WP04 — Knowledge discovery and governance**

Priority: P1 · Knowledge retrieval and validity

### **F11 — Universal knowledge search and indexing**

**Objective:** Provide deterministic discovery across the complete repository knowledge base.

**Requirements:**

- Search documentation, notes, tasks, decisions, lessons and exploratory documents.
    
- Search filenames, titles, metadata and Markdown content.
    
- Support document type, tag and status filters.
    
- Provide deterministic weighted result ranking.
    
- Display matching snippets and document paths.
    
- Support JSON output.
    
- Reuse common document discovery and metadata handling.
    
- Detect stale indexes and broken knowledge links.
    
- Support read-only index validation.
    
- Introduce incremental indexing only where benchmarks justify it.
    
- Exclude private documents from tracked index generation.
    
- Exclude raw sessions from normal indexing.
    
- Operate without mandatory embeddings or AI services.
    

**CLI:**

```
lliki search "authentication"

lliki search "memory" --scope tasks

lliki search --tag firmware

lliki search --status active --json

lliki index --check
```

**Acceptance criteria:** Relevant documents can be found through predictable local searches, and indexes can be validated without altering repository content.

### **F14 — Knowledge lifecycle and revision management**

**Objective:** Make knowledge validity explicit and controllable by humans and agents.

**Requirements:**

- Mark existing documents as stale.
    
- Mark existing documents as requiring revision.
    
- Restore reviewed documents to current status.
    
- Support optional revision reasons.
    
- Record explicit review dates.
    
- Preserve existing document content and metadata.
    
- Support existing Markdown documents without frontmatter.
    
- Refresh relevant indexes.
    
- Include revision information in search results.
    
- Report documents requiring attention through doctor.
    
- Expose validity metadata to the context-export engine.
    
- Exclude stale knowledge from automatic authoritative context selection.
    
- Allow explicit retrieval of historical or stale information.
    

**CLI:**

```
lliki doc stale wiki/docs/architecture.md

lliki doc stale wiki/docs/architecture.md \
  --reason "Architecture changed"

lliki doc revision-needed wiki/docs/api.md

lliki doc reviewed wiki/docs/architecture.md

lliki search --revision-status stale

lliki doctor --stale
```

The `doc` command manages existing documents only.

**Acceptance criteria:** Users can flag outdated knowledge with a single command, and subsequent searches and context exports correctly reflect its revision state.

### **Shared code regions**

```
src/lliki/
├── cli.py
└── core/
    ├── documents.py
    ├── indexing.py
    ├── search.py          # Proposed new module
    ├── notes.py
    ├── tasks.py
    ├── doctor.py
    └── context.py
```

## **WP05 — Development continuity and traceability**

Priority: P1 · Primary strategic differentiation

### **F10 — Portable context export**

**Objective:** Generate compact project context that can be consumed by any human, coding agent or LLM.

**Requirements:**

- Export context for the active or explicitly selected task.
    
- Include relevant repository instructions.
    
- Include applicable decisions, lessons and documentation.
    
- Include task requirements and acceptance criteria.
    
- Include relevant focus-file and evidence references.
    
- Reuse deterministic knowledge search.
    
- Deduplicate repeated context.
    
- Support estimated context-size limits.
    
- Identify stale and revision-needed knowledge.
    
- Exclude private content by default.
    
- Include provenance paths for selected documents.
    
- Support Markdown, JSON and stdout pipelines.
    
- Clearly report omitted or truncated content.
    
- Preserve the existing context-routing command behaviour.
    

**CLI:**

```
lliki context

lliki context --task TASK-042 --format markdown

lliki context --task TASK-042 --format json

lliki context --task TASK-042 --max-tokens 4000

lliki context --task TASK-042 \
  --format markdown > context.md
```

**Acceptance criteria:** The same repository snapshot and configuration produce equivalent context selections, independently of the coding agent being used.

### **F12 — Human-supervised task lifecycle management**

**Objective:** Allow developers to control and recover task execution state even when an agent unexpectedly stops.

**Requirements:**

- List and inspect tasks.
    
- Filter tasks by status.
    
- Start, pause, block, resume, complete, reopen and cancel tasks.
    
- Introduce `standby` as a supported status.
    
- Support optional transition reasons.
    
- Update task metadata and timestamps.
    
- Synchronize relevant task indexes.
    
- Synchronize the active scratchpad route.
    
- Preserve recovery context for interrupted tasks.
    
- Avoid silently losing previous task handover information.
    
- Preserve existing implementation and validation sections.
    
- Validate allowed state transitions.
    
- Make repeated equivalent transitions idempotent.
    
- Preserve backward compatibility with existing status aliases.
    
- Never fabricate implementation or validation evidence.
    
- Require no background agent monitoring.
    

**CLI:**

```
lliki task list
lliki task list --status active
lliki task show TASK-042

lliki task start TASK-042

lliki task standby TASK-042 \
  --reason "Agent stopped unexpectedly"

lliki task block TASK-042 \
  --reason "Waiting for hardware"

lliki task resume TASK-042
lliki task complete TASK-042
lliki task reopen TASK-042
lliki task cancel TASK-042
```

For convenience, lifecycle commands such as `standby` and `complete` may act on the currently selected task when the ID is omitted and the active task can be identified unambiguously.

```
lliki task standby
lliki task complete
```

Otherwise, require an explicit task ID.

**Acceptance criteria:** After an agent crashes or stops unexpectedly, the user can suspend, recover or complete the task without manually editing Markdown files.

### **F15 — Task evidence and traceability**

**Objective:** Associate engineering tasks with the evidence supporting their implementation, investigation and validation.

**Requirements:**

- Link tasks to existing repository files.
    
- Support evidence under `wiki/raw/`.
    
- Support Markdown, PDF, JSON, JSONL, logs, images and other file formats.
    
- Store portable relative references.
    
- Associate multiple evidence files with a task.
    
- Support optional classifications and descriptions.
    
- List and remove associations.
    
- Prevent duplicate associations.
    
- Detect missing evidence.
    
- Preserve the underlying evidence files.
    
- Separate local private references from shared references.
    
- Include appropriate evidence references in portable context exports.
    
- Distinguish evidence availability from validation success.
    
- Avoid parsing or evaluating evidence content.
    

**CLI:**

```
lliki task evidence add TASK-042 \
  wiki/raw/tests/results.log

lliki task evidence add TASK-042 \
  wiki/raw/reports/validation.pdf \
  --type validation \
  --description "Integration test results"

lliki task evidence add TASK-042 \
  wiki/raw/sessions/codex/session.jsonl

lliki task evidence list TASK-042

lliki task evidence remove TASK-042 \
  wiki/raw/tests/results.log
```

**Evidence classifications:**

|Type|Purpose|
|---|---|
|`validation`|Test results, reports and benchmarks|
|`implementation`|Build artifacts and development records|
|`research`|Datasheets, papers and technical references|
|`session`|Imported agent sessions|
|`investigation`|Debug logs and failure analysis|
|`general`|Other supporting evidence|

**Acceptance criteria:** A task can reference multiple supporting artifacts, and removing an association never deletes the original evidence.

### **Shared engineering workflow**

**Create task**

F04 · Requirements and acceptance criteria

**Start task**

F12 · Active task and handover

**Retrieve context**

F10 + F11 + F14 · Relevant, validity-aware knowledge

**Human or AI-agent implementation**

Interrupted

**Standby**

Preserve recovery context

**Resume**

Same or different agent

Implementation finished

**Link evidence**

F15 · Tests, logs, reports

**Complete**

Explicit human or agent action

**Maintain project knowledge**

Mark affected documentation stale or revision-needed

### **Shared code regions**

```
src/lliki/
├── cli.py
├── core/
│   ├── tasks.py
│   ├── documents.py
│   ├── context.py
│   ├── indexing.py
│   └── evidence.py        # Proposed new module
└── templates/
    ├── content/task.md
    └── wiki/tasks/scratchpad.md
```

A separate `evidence.py` module should only be introduced if evidence management becomes sufficiently complex to justify it; otherwise, extend `tasks.py`.

## **WP06 — Local session import**

Priority: P1–P2 · Minimal historical context preservation

### **F02 — Local agent session copy**

**Objective:** Copy an existing local agent session into the repository's raw knowledge directory.

**Supported agents:**

- Claude Code
    
- Codex
    
- OpenCode
    
- Pi
    
- Hermes
    

**CLI:**

```
lliki sessions import --agent claude --last
lliki sessions import --agent codex --last
lliki sessions import --agent opencode --last
lliki sessions import --agent pi --last
lliki sessions import --agent hermes --last

lliki sessions import --source /path/to/session.jsonl

lliki sessions import --agent codex --last --dry-run
```

**Requirements:**

- Resolve supported agent session locations.
    
- Identify the last session associated with the current repository where reliable.
    
- Support explicit source files and directories.
    
- Support configured source-path overrides.
    
- Copy original files without modification.
    
- Preserve filenames, extensions and directory structure.
    
- Skip identical existing files.
    
- Report conflicts without silent overwriting.
    
- Prevent unintended symbolic-link traversal.
    
- Preserve source files.
    
- Apply private storage by default.
    
- Support dry-run.
    
- Report the result and destination.
    

**Destination:**

```
wiki/raw/sessions/
├── claude/
├── codex/
├── opencode/
├── pi/
├── hermes/
└── manual/
```

**Excluded functionality:** Bulk imports, historical filtering, session parsing, normalization, summarization, automatic indexing, knowledge extraction and AI processing.

**Acceptance criteria:** Copied files are byte-for-byte identical to their source, repeated imports do not introduce duplicates, and original sessions remain untouched.

### **Shared code regions**

```
src/lliki/
├── cli.py
└── core/
    ├── sessions.py       # New
    ├── config.py
    ├── patching.py
    └── gitignore.py
```

## **WP07 — External integrations**

Priority: P2 · Ecosystem interoperability

### **F06 — Open extension contract**

**Objective:** Allow external tools to operate around LLIKI without increasing core complexity.

**Requirements:**

- Publish a versioned extension specification.
    
- Document supported knowledge directory structures.
    
- Document Markdown metadata schemas.
    
- Document task and document lifecycle conventions.
    
- Define stable machine-readable CLI outputs.
    
- Define command exit-code conventions.
    
- Document safe file modification interfaces.
    
- Document indexing and context-retrieval interfaces.
    
- Define privacy and security boundaries.
    
- Establish compatibility and migration policies.
    
- Keep integrations explicitly opt-in.
    
- Prevent automatic execution or download of third-party integrations.
    
- Maintain CocoIndex/CCC as an optional external reference integration.
    
- Provide examples of independent integration development.
    
- Ensure external integration failures do not compromise core LLIKI functionality.
    

**Potential integrations:**

|Tool or standard|Purpose|
|---|---|
|AGENTS.md|Agent interoperability|
|Git|Knowledge versioning|
|GitHub / GitLab|External repository workflows|
|Obsidian|Knowledge visualization and navigation|
|Planning with Files|Complementary agent-planning workflows|
|ripgrep|Optional accelerated lexical search|
|CocoIndex / CCC|Optional semantic retrieval|
|MCP|Potential future interoperability layer|

**Acceptance criteria:** An independent developer can implement an external integration using documented interfaces without modifying LLIKI's core source code.

### **Shared code regions**

```
src/lliki/
├── cli.py
└── core/
    ├── documents.py
    ├── indexing.py
    ├── context.py
    └── config.py

EXTENSIONS.md
```

# **4. Code-region impact matrix**

Primary change

Secondary change

Minimal / none

Code region

WP01

WP02

WP03

WP04

WP05

WP06

WP07

cli.py

●

●

●

●

●

●

○

config.py *

○

●

○

○

○

○

documents.py

○

●

●

●

○

notes.py

○

●

○

tasks.py

○

●

○

●

○

resources.py

●

●

○

bootstrap.py

●

●

○

update.py

●

●

○

patching.py

●

●

○

○

○

○

gitignore.py

●

○

●

○

○

●

○

indexing.py

○

○

○

●

●

○

context.py

○

○

●

○

doctor.py

○

●

○

●

○

search.py *

●

○

○

sessions.py *

●

evidence.py *

●

○

Agent adapters

●

○

○

Templates

●

●

○

●

CI / Tests

●

●

●

●

●

●

○

* Proposed new modules. The matrix represents estimated implementation impact against the previously reviewed v0.4.1 architecture.

The main architectural coordination points are:

1. `documents.py` — document creation and metadata handling.
    
2. `tasks.py` — identifiers, lifecycle and evidence.
    
3. `indexing.py` — discovery, indexing and privacy.
    
4. `patching.py` — safe filesystem modifications.
    
5. `cli.py` — common arguments and command registration.
    
6. `config.py` — centralized configuration.
    

I recommend completing WP03, WP04 and WP05 sequentially, because these packages have significant overlap.

# **5. Implementation sequence**

WP06 can be implemented independently once WP01 and the WP03 configuration foundation are available.

|Order|Work package|Implementation focus|Dependency|
|---|---|---|---|
|1|WP01|Filesystem reliability|None|
|2|WP02|Agent-neutral setup|WP01|
|3|WP03|Shared document engine and configuration|WP01|
|4|WP06|Local session copy|WP01, WP03 configuration|
|5|WP04|Search and knowledge governance|WP03|
|6|WP05|Task lifecycle, evidence and context|WP03, WP04|
|7|WP07|Public extension contract|Stable interfaces from previous packages|

# **6. Recommended release roadmap**

**v0.5**

**Reliable and universal foundation**

WP01 + WP02 — F09 · F01 · F13 · F08

Filesystem safety, agent interoperability, onboarding and documentation discovery.

**v0.6**

**Terminal-native productivity**

WP03 + WP06 — F03 · F04 · F05 · F07 · F02

Unified Markdown creation, configuration, templates, identifiers and session copying.

**v0.7**

**Knowledge discovery and governance**

WP04 — F11 · F14

Universal search, index validation and explicit documentation validity.

**v0.8**

**Human-supervised engineering continuity**

WP05 — F10 · F12 · F15

Portable context, recoverable task workflows and engineering evidence.

**v0.9**

**Open integration ecosystem**

WP07 — F06

Stable external interfaces and integration examples.

**v1.0**

**Stable open-source release**

Stabilization — All features

Compatibility guarantees, performance validation and production-quality documentation.

# **7. Competitive value assessment**

The approved features should not all be considered equally important to LLIKI's competitive positioning.

### **Strategic differentiation by feature**

F12 — Human-supervised tasks

F14 — Knowledge validity

F10 — Portable context

F15 — Evidence traceability

F06 — Extension contract

F13 — Onboarding and CI

F04 — Structured task creation

F11 — Knowledge search

F01 — Agent compatibility

F03 — Note capture

F05 — Configuration and templates

F02 — Session copy

F09 — Filesystem safety

F07 — Task identifiers

F08 — README integration

Qualitative strategic assessment relative to competing Markdown memory and agent-planning tools, not measured market data.

|Work package|Community utility|Differentiation|Strategic role|
|---|---|---|---|
|WP01|High|Low|Trust and reliability|
|WP02|Very high|Medium|Adoption|
|WP03|Very high|Medium|Daily usage|
|WP04|Very high|High|Knowledge governance|
|WP05|Very high|Very high|Core differentiation|
|WP06|Medium–High|Low|Supporting utility|
|WP07|High|High|Ecosystem development|

**WP04 and WP05 are the strongest reasons for the community to choose LLIKI over a simpler Markdown wiki or file-based planning solution.** WP01–WP03 make those capabilities practical and trustworthy.

# **8. Global acceptance criteria**

### **Implementation acceptance checklist**

0/26

**Architecture**

Zero mandatory third-party runtime dependencies.

No mandatory LLM, embedding model or vector database.

Markdown remains the authoritative project knowledge format.

Shared functionality is implemented once and reused.

All core operations support offline use.

**Compatibility**

Existing CLI commands remain supported.

Existing documents and identifiers remain valid.

Existing user instructions are preserved.

User configuration and templates survive updates.

Windows, Linux and macOS are covered by automated validation.

**Reliability and security**

No silent overwrites or unintended file deletion.

Dry-run operations have no filesystem side effects.

Concurrent local operations cannot silently corrupt documents.

Private metadata is excluded from shared indexes and default context exports.

Imported content is never automatically executed.

External integrations remain explicitly opt-in.

**Engineering governance**

Task completion is distinct from successful validation.

Interrupted tasks can be manually recovered.

Evidence references remain traceable.

Stale documents are identified during context selection.

Missing validity metadata is not interpreted as approval.

**Validation**

Each work package includes targeted regression tests.

Existing CI tests continue to pass.

Migration is tested against v0.4.1 repositories.

Performance claims are supported by measurements.

New commands, configuration and metadata conventions are documented.

# **9. Final scope boundaries**

To prevent excessive complexity, the following capabilities remain outside the approved implementation roadmap.

|Excluded feature|Reason|
|---|---|
|Built-in LLM inference|Violates agent independence.|
|Mandatory semantic search|Existing external tools already provide it.|
|Built-in vector database|Unnecessary infrastructure.|
|Automated session extraction|Session import is explicitly copy-only.|
|Bulk session import|Outside the approved scope.|
|Markdown editor|Existing editors provide this functionality.|
|Generic Markdown creation commands|Outside the selected document categories.|
|Web dashboard|Not necessary for the CLI-first product.|
|Full project management platform|Outside LLIKI's positioning.|
|Dynamic plugin execution|Additional security and maintenance complexity.|
|Built-in MCP server|Defer until a concrete use case justifies it.|
|Automatic semantic validity assessment|Cannot reliably guarantee technical correctness.|
|Competitor-specific migration adapters|Not yet approved as a feature.|

# **10. Final technical and product positioning**

# **LLIKI**

Persistent engineering knowledge for humans and AI agents

**Create**

Terminal-native Markdown creation

**Organize**

Templates, metadata and indexes

**Discover**

Deterministic knowledge retrieval

**Govern**

Knowledge validity and revision management

**Supervise**

Human-controlled task lifecycle

**Trace**

Engineering evidence and references

**Resume**

Portable development context

**Integrate**

Agent interoperability and external tools

Local-first

Git-native

Agent-agnostic

Deterministic

**Recommended tagline: Change your agent. Keep your knowledge.**

My recommendation is to proceed with all 15 features, but not postpone community validation until v1.0. In particular, demonstrate the human-supervised task recovery, knowledge validity and cross-agent context workflows as soon as WP04 and WP05 are available.

The proposed configuration format, runtime state location, lifecycle conventions and privacy model resolve the principal open design topics. Agent-specific session locations and integration compatibility still require implementation-time verification.

**Baseline:** [LLIKI v0.4.1 repository](https://github.com/brunofbloq/lliki?utm_source=chatgpt.com).

**Validation performed:** Consolidation against the previously inspected repository architecture and agreed requirements. No repository files were modified, no new runtime tests were executed, and the community-value and effort assessments remain qualitative estimates.