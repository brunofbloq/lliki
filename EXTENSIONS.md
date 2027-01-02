# Lliki Extension Contract

**Contract version: 1.2** (document revision 2026-12-31, describes lliki 1.4.0)

This is the public, versioned specification for building tools **around**
Lliki without changing its source. An integration is an ordinary program (a
script, an editor plugin, a CI job, an agent skill) that talks to a repository
through four surfaces only:

1. the **filesystem** layout and Markdown conventions of the knowledge base;
2. the **front matter metadata** of its documents;
3. the **`lliki` command line**: `--json` output and exit codes;
4. the **safe write interfaces** (`lliki` commands, never hand edits of managed
   regions).

There is **no plugin loader**. Lliki never imports, executes, downloads or
updates third-party code, has no extension registry, no background service and
no built-in MCP server. The core needs no network, LLM or third-party package
(the only network access is the optional, cached update notice that lliki may
print when its output is an interactive terminal, see section 6.1).

The details of individual commands live in the per-feature contract documents
and are **linked, not repeated**, here:

| Surface | Authoritative document |
| --- | --- |
| Search, `index --check`, revision management | [wiki/docs/KNOWLEDGE_SEARCH.md](wiki/docs/KNOWLEDGE_SEARCH.md) |
| Context export, task lifecycle, task evidence | [wiki/docs/TASK_CONTINUITY.md](wiki/docs/TASK_CONTINUITY.md) |
| Session import | [wiki/docs/SESSION_IMPORT.md](wiki/docs/SESSION_IMPORT.md) |
| Agent adapter files (`AGENTS.md`, `CLAUDE.md`, ...) | [wiki/docs/AGENT_INTEGRATIONS.md](wiki/docs/AGENT_INTEGRATIONS.md) |
| Protected paths and local state | [wiki/docs/repository-rules.md](wiki/docs/repository-rules.md) |
| Accepted design decisions | [wiki/decisions.md](wiki/decisions.md) (DEC-010 to DEC-036) |

## 1. Versioning, stability and compatibility

### 1.1 Two version numbers

- **Contract version** `MAJOR.MINOR` (this document). Independent of the
  package version. Read it from the installed tool:

  ```text
  lliki version --contract            # extension contract 1.2 (lliki 1.4.0)
  lliki version --json                # {"schema_version": 1, "version": "...", "extension_contract": "1.2"}
  lliki version --contract --json     # the same JSON document
  ```

- **`schema_version`**: an integer in every stable `--json` document except
  the `context` routing view (section 6.2); the current value is `1` everywhere. It is the machine-checkable version of one
  output shape.

### 1.2 Stability tiers

| Tier | Meaning |
| --- | --- |
| **Stable** | Documented here and in the linked documents, carries `schema_version`, locked by `tests/test_wp07_contract.py` (and the per-feature tests). |
| **Provisional** | Works and is documented in section 6.3, but has no `schema_version` or may be revised in a minor contract release (announced in `CHANGELOG.md`). |
| **Internal** | Everything else: the Python modules (`lliki.core.*`, `lliki.cli` functions), the text (non-JSON) output of every command, template text, hook payloads, and the bytes of local state files. **Not** part of the contract; do not import or parse them. |

### 1.3 Compatibility rules

- **Additive changes do not bump anything** that is a `schema_version`: a new
  JSON key, a new command, a new option, a new `doctor` issue code, a new enum
  value (revision status, document scope, task status alias, evidence type).
  Consumers MUST ignore unknown JSON keys and MUST tolerate unknown codes and
  enum values.
- **Breaking changes** (a removed or renamed key, a changed type or meaning, a
  changed exit code, a changed file location or front matter key) bump the
  `schema_version` of the affected output (or the contract MAJOR for
  filesystem and metadata rules) and are listed under *Changed* in
  `CHANGELOG.md`. Where practical the previous shape is kept for one minor
  release.
- **Stable (`1.x`)**: contract `1.0` ships with the stabilization release
  (lliki 1.0.0). From `1.0` a breaking change requires a new contract MAJOR,
  with the bump and the changelog entry described above. (The earlier `0.x`
  numbering was a release candidate that was never published.)
- **Check before you rely**: an integration should read
  `lliki version --contract --json` and the `schema_version` of each document
  it consumes, accept the versions it was written for, and degrade to "feature
  unavailable" (section 10) for anything else.
- **Migration**: existing repositories are brought to the current layout with
  `lliki update` (deterministic, idempotent, backs up what it changes; use
  `--dry-run` first). Nothing else migrates data. A newer lliki never rewrites
  your metadata unless one of its write commands is called for that document.

## 2. Integration rules

1. **Opt-in and repository-local.** Lliki does not discover, enable, run or
   configure integrations. A person installs and invokes yours. Do not write
   global agent or editor settings on a user's behalf unless they asked.
2. **Use documented interfaces only.** CLI + JSON, files and front matter as
   described here. No imports of lliki's Python code, no reading of
   `.git/lliki/` or `.lliki-state/` files, no parsing of human-readable output.
3. **Read freely, write through lliki.** Reading Markdown directly is fine.
   Modify knowledge through the commands in section 7.
4. **Fail closed, fail alone.** See section 10.
5. **Honour privacy flags.** See section 9.
6. **Pin by capability, not by version string.** Compare contract and
   `schema_version`, never `lliki --version` text.

## 3. Knowledge directory structure

Paths are relative to the project root. Explicit `--root` (including `.`)
takes precedence. Otherwise project commands use the current initialized Git worktree
root or the nearest initialized non-Git wiki root. Outside Git, `init` defaults
to the current directory. Paths in JSON always use `/`.

```text
AGENTS.md                      generic agent contract (managed section, always)
CLAUDE.md, GEMINI.md, .hermes.md   optional agent adapters (managed sections)
wiki/
  wiki-index.md                routing page; generated region lists folder indexes
  wiki-rules.md                managed rules for maintaining the wiki
  decisions.md                 accepted decisions: "## DEC-nnn: Title" entries
  lessons_learned.md           confirmed lessons: "## LL-nnn: Title" entries
  docs/        docs-index.md   maintained project documentation
  tasks/       tasks-index.md  task documents (TASK-nnn-slug.md ...)
               scratchpad.md   local, git-ignored handover for ONE active task
  notes/       notes-index.md  working notes (private by default)
  exploratory/ exploratory-index.md   unresolved research
  templates/{notes,tasks,exploratory,docs}/   repository document templates
  raw/                         unprocessed evidence, e.g. raw/sessions/<agent>/
```

Rules an integration can depend on:

- Every directory in `wiki/` has one index named `<folder>-index.md`
  (`wiki-index.md` for the root). Folder indexes are navigation only.
- Documents are Markdown, UTF-8, with `\n` or `\r\n` line ends (both are
  preserved by lliki); a leading BOM may exist and is preserved. Do not assume
  one or the other.
- Links between wiki documents are Obsidian-style wikilinks relative to
  `wiki/`: `[[tasks/TASK-001-x]]`, `[[decisions|label]]`. Plain Markdown links
  and backticked repository paths also occur.
- Searched/indexed: `docs`, `notes`, `tasks`, `exploratory`, `decisions`,
  `lessons`, other `wiki` pages. **Never** searched, indexed or exported by
  default: `wiki/raw/`, `wiki/templates/`, recovery backups, the scratchpad and
  private documents.
- Do not expect `.lliki/`: new lliki versions neither create nor read it.

### 3.1 Who owns which bytes

| Region | Marker | Rule |
| --- | --- | --- |
| Managed section | `<!-- lliki:managed:start id=ID -->` ... `<!-- lliki:managed:end id=ID -->` | Owned by lliki (ids include `generic-agent-contract`, `wiki-rules`, `docs-index`, `task-evidence`, `task-checks`, `task-completion`). **Never edit inside.** `lliki update` / the owning command rewrites it. |
| Generated region | `<!-- lliki:generated:start id=folder-index -->` ... `:end` | Rebuilt deterministically by `lliki status --fix` and by commands that create, change or complete documents. Never edit inside. |
| Everything else | none | User content. Lliki preserves it byte-for-byte. Edit it freely, atomically (section 7.3). |

### 3.2 Local state outside the tracked tree (not an interface)

Lliki keeps only: the task counter `<git-common-dir>/lliki/task-counter.json`
and `locks/`, handover snapshots `<git-common-dir>/lliki/handover/`, private
evidence references `<git-common-dir>/lliki/evidence/`, recorded checks
`<git-common-dir>/lliki/verify/`, failed commands
`<git-common-dir>/lliki/capture/` (DEC-011, DEC-031, DEC-058, DEC-064;
fallback outside Git: the self-ignoring `.lliki-state/`), temporary files
`.NAME.lliki-*.tmp`, lock files `.NAME.lliki.lock`, recovery backups and the
user configuration file (`lliki config path`). These files are **Internal**:
integrations must not read, write or delete them. Use `lliki task show`,
`task evidence list`, `tasks counter` and `config show --json` to see their
effect.

## 4. Metadata schemas

Documents created by lliki start with YAML front matter between `---` lines.
Lliki reads a deliberately small subset: `key: scalar` lines and a `tags` list
(inline `[a, b]` or block `- a`); it edits front matter line by line with no
YAML library. Unknown keys are preserved. Reading tolerates a leading UTF-8
BOM and LF or CRLF line endings. Write only that subset when you create files
yourself, and never rely on advanced YAML (anchors, multi-line scalars) being
understood.

### 4.1 Common fields

| Key | Type | Notes |
| --- | --- | --- |
| `type` | string | `task`, `note`, `exploratory`; documents under `wiki/docs/` may omit it. |
| `title` | string | Display title. |
| `created`, `updated` | `YYYY-MM-DD` | `updated` changes with content edits only, never with revision management. |
| `tags` | list of strings | `[]` when empty. Used by `search --tag` and context ranking. |
| `private` | boolean | `true` marks a private document (section 9). Absent, or `false`, `no`, `off` or `0` (any case, optional quotes or comment) = shared. Read every other value as private. lliki sets it only for notes; read it in every document. |

### 4.2 Task documents (`wiki/tasks/ID-slug.md`)

| Key | Notes |
| --- | --- |
| `id` | Unique task id (`TASK-001` by default; prefix and width are configurable, `lliki config show`). Duplicates are reported as ambiguous. |
| `status` | `planned`, `active`, `standby`, `blocked`, `completed`, `cancelled`. Aliases `todo`, `backlog`, `in-progress`, `in_progress`, `done`, `canceled` are readable (JSON reports the canonical value in `status` and the original in `status_raw`). Unknown values are refused by lifecycle commands until corrected. |
| `priority` | `low`, `normal`, `high`, or other free text. |
| `status_reason` | optional, written with a reason for standby, blocked, cancelled. |
| `completed` | optional date, written by `task complete`. |
| `base_commit` | optional, the current commit when `task start` ran; the default start of the completion evidence. |
| `private` | optional boolean, only in files from lliki before 1.4; a private task cannot have shared evidence. |

Body headings used by templates: Goal, Context, Acceptance Criteria,
Implementation, Validation, Result. Task bodies may also contain the managed
`Evidence` section (section 4.5).

### 4.3 Notes and exploratory documents

`type: note` / `type: exploratory`, plus the common fields. Notes are private
by default for `-n` and `new` (`documents.notes.private`); the two forms share
one creation engine and the same defaults. Tasks, exploratory
documents and maintained docs are always shared; creating a private one exits `2`. File names follow
`documents.<kind>.filename_pattern`.

### 4.4 Document revision fields (any document under `wiki/`)

| Key | Values |
| --- | --- |
| `revision_status` | `current`, `stale`, `revision-needed`. Missing or unrecognised = `unspecified` (eligible, never treated as reviewed). |
| `revision_reason` | One line; only with `stale` / `revision-needed`. |
| `last_reviewed` | `YYYY-MM-DD`. |

Written only by `lliki doc stale|revision-needed|reviewed` (section 7).
Selection policy used by context export: current and unspecified eligible,
revision-needed eligible with a warning, stale excluded unless explicitly
requested. Details: [KNOWLEDGE_SEARCH.md](wiki/docs/KNOWLEDGE_SEARCH.md).

### 4.5 Evidence

Two visibilities (details and JSON: [TASK_CONTINUITY.md](wiki/docs/TASK_CONTINUITY.md)):

- **private** (default): local metadata only, never in a tracked file;
- **shared**: one Markdown link per line in the task's managed `Evidence`
  section, relative to the task file, with ` — type: description`.

Types: `validation`, `implementation`, `research`, `session`, `investigation`,
`general`. Evidence is a pointer: lliki never evaluates a file's contents and
availability is not validation.

### 4.6 Decisions and lessons

Entries are level-2 sections `## DEC-nnn: Title` in `wiki/decisions.md` and
`## LL-nnn: Title` in `wiki/lessons_learned.md`, each a bullet list of bold
labels (Date, Status, Context, Decision, Consequences, Evidence, Related
tasks). Context export extracts `DEC-nnn` / `LL-nnn` ids mentioned in a task.
Use the record writers in section 7. A lesson can carry the optional
`- **Share learning:** true` bullet and the optional `- **Type:**` bullet
(`pitfall`, `failed approach`, `confirmed behaviour`); untyped lessons stay valid
and `lessons list --json` gives a typed lesson a `type` key (untyped lessons have none). The source log remains
authoritative.

### 4.7 Shared learning snapshot v1

The optional [user mapping](wiki/docs/CONFIGURATION.md#optional-shared-learning)
assigns one stable `project_id` per project. The local file
`<project_id>.md` is one complete snapshot. Its independent `schema_version`
starts at 1. Example with two lines in the observation value:

```markdown
<!-- lliki:shared-learning:start -->
schema_version: 1
project_id: sentry

## LL-008
- title: "Avoid blocking DMA callbacks"
- observed_behavior: "Samples missed\nThe callback ran late"
- root_cause: "Processing in the callback"
- resolution: "Queue work"
- prevention: "Measure latency"

<!-- lliki:shared-learning:end -->
```

**Grammar.** UTF-8 without BOM, LF line endings, one final LF. The first
three lines are exactly the start marker, version and project ID shown
above, substituting the configured slug. Each record starts with one blank
line then `## LL-` and a positive decimal number padded to at least three
digits. IDs are unique in the file and sorted by ascending numeric value.
One blank line and the exact end marker terminate the file. Zero records
between the header and that blank line is a valid empty snapshot.
Readers validate the whole file strictly against this grammar; any deviation
rejects the entire snapshot instead of being trimmed, normalized or partially
read. That includes a BOM or CRLF endings, missing or extra blank lines, an
altered marker, version or project line, invalid, duplicate or unsorted IDs,
and noncanonical field lines.

Each record inherits the header and is otherwise independently readable.
Map the heading ID to `lesson_id` and derive `key` as
`project_id:lesson_id`, for example `sentry:LL-008`. In order, the field
lines are `- name: value`, with exactly one space after the colon. `title`
(required) comes first, followed by the optional fields present in the table
order below; each field appears at most once, and repeated or out-of-order
known fields violate the grammar.

| Name | Local source |
| --- | --- |
| `title` (required) | Lesson heading title |
| `observed_behavior` | Observed behavior |
| `root_cause` | Root cause |
| `resolution` | Resolution |
| `prevention` | Prevention |

Values are nonempty JSON-quoted strings on a single Markdown line. Decode
each scalar separately. An empty string, a non-string value or an incorrectly
quoted scalar is a grammar error. Quotes, backslashes and newlines use `\"`, `\\`
and `\n` respectively. Unicode is written directly. The local bullet's
two-space continuation prefix is removed, retaining multiline text and
interior blank lines. Absent, blank and placeholder `TBD` optional fields
are omitted. There is no separate JSON export. Only approved generalized
fields may be shared. Never include machine paths, credentials, private
content, raw sessions, evidence, task links or backend identifiers.

**Reconciliation.** Validate the entire file before replacing the project's
current view. Upsert by the combined key and remove withdrawn keys only for
that project. A valid empty snapshot clears that project's view. On missing,
unreadable, malformed, conflicting or truncated data, retain the previous
view and report the problem. Skip unsupported versions with an explicit
version error. Compatible extensions are additive: a new optional field may
be added after the known fields. Readers MUST ignore unknown optional fields
(a well-formed `- name: value` line with a nonempty JSON string value) and
MUST NOT reject a snapshot solely for containing them; known fields must still
satisfy the grammar above. Writers refuse to overwrite an existing file that is
not exactly the canonical v1 representation they would write for that project
and those records, including unknown optional fields, out-of-order or
duplicate fields, empty values, noncanonical IDs or different formatting. They
leave it untouched and report the problem rather than normalizing it.

Edits, repeated exports and checkout moves preserve keys when the slug
and local IDs are retained. Withdraw eligibility by removing the marker,
then run `lliki learning sync`. Never reuse IDs. Destructive edits to the
authoritative log are outside this guarantee. No tombstones or history
are maintained. External copies may persist. Writers serialize locally
and publish atomically. Owners coordinate multi-machine writes and Git
merges. Derived consumers must enforce authorization, handle historical
text as untrusted evidence and obtain separate approval for write-back.

## 5. Lifecycle conventions

### 5.1 Task lifecycle

Statuses and the transition table are defined in
[TASK_CONTINUITY.md](wiki/docs/TASK_CONTINUITY.md): `start` (planned),
`resume` (standby, blocked), `standby` (active, blocked), `block` (planned,
active, standby), `complete` (active, standby, blocked), `cancel` (any open
status), `reopen` (completed, cancelled). Equivalent repeats are successful
no-ops; refusals change nothing (exit `1`). A symlinked or non-regular file
among the targets a command would write refuses it before any change
(`unsafe-target`, exit `1`). `complete` records a human decision
only; it never validates acceptance criteria. It can optionally record the
supplied `Result`/`Validation` summary text in the same command
(`--result`/`--result-file` and `--validation`/`--validation-file`): empty
sections are filled, missing ones are appended, identical content is a no-op,
different existing content is refused (`summary-conflict`, exit `1`, nothing
changed), and missing/invalid files exit `2`; the text is never verified.
`resume --from-worktree PATH` (DEC-055) copies another linked worktree's unsaved scratchpad
labelled as unsaved and possibly outdated; the JSON gains a `takeover` object (`from`,
`uncommitted` names listed but not copied, `local_snapshot_kept`, `unsaved`, and
`uncommitted_private`, the number of private wiki files left out of `uncommitted`, only when it is
not `0`) only for that
call. Refusals: `takeover-not-linked`, `takeover-unsafe-source`, `takeover-not-active` and
`takeover-owned` (exit `1`, nothing changed); the flag on another command is a usage error
(exit `2`).

The scratchpad names at most one task. It is local, git-ignored and
**Internal** to the owning agent: integrations read the active task through
`lliki context --json` (`active_task`) or `task list --json` (`active`), and
change it only with `task start|resume|reopen|standby|block|complete|cancel`.

### 5.2 Document lifecycle

Documents are *current* unless flagged: `lliki doc stale PATH --reason ...`,
`doc revision-needed PATH`, `doc reviewed PATH` move a document between
revision states and refresh its folder index. Lliki never infers staleness; the
state is explicit metadata set by a person or by a tool acting for them.

## 6. Machine-readable CLI interface

### 6.1 General conventions (Stable)

- Use `--json` for machine output. Run with `PYTHONUTF8=1` /
  `PYTHONIOENCODING=utf-8`; JSON is UTF-8 and may contain non-ASCII text.
- JSON output is compact by default: one single-line document with no
  indentation. Add `--pretty` (accepted by every command that accepts
  `--json`) to indent the same document for readability. `--pretty` does not
  change non-JSON output.
- `LLIKI_AGENT=1` is an additive, opt-in client profile: it implies the
  non-interactive guard (as `LLIKI_NO_INPUT=1`) and makes every command that
  accepts `--json` print compact JSON unless `--no-json` is passed. Explicit
  `--json`/`--no-json` and `--pretty` override it; JSON schemas, exit codes and
  documented command behavior are unchanged. The profile writes no state and
  makes no network request.
- JSON goes to **stdout**, once, as a single document. Diagnostics and warnings
  that are not part of the document go to **stderr**.
- When a `--json` command exits non-zero, stderr also carries one structured
  error JSON object: `{"code": "...", "message": "...", "hint": "..."?}` (the
  object is compact by default, or indented with `--pretty`). `code` is a
  stable kebab-case string (examples: `usage`, `invalid-input`,
  `task-not-found`, `no-active-task`, `learning-not-configured`), `message` explains the
  failure, and `hint` is included when a corrective action is known. If a
  failure occurs before a result is produced (bad usage, unknown task, unsafe
  path), **stdout stays empty** and no `ERROR:` text is printed in JSON mode.
  Human non-JSON errors remain `ERROR: <message>` on stderr.
- Exit codes (a command may use a subset):

| Code | Meaning |
| --- | --- |
| `0` | Success. Also "no matches" and idempotent repeats. |
| `1` | A definite, non-error negative result with nothing damaged: transition refused, import conflicts, `index --check` or `status` stale/missing index or broken link, `task evidence list --check` missing file, `task verify` check that did not pass (`status --check`: not valid). |
| `2` | Usage or environment error, unsafe path, invalid input, or (for `doctor` and `status`) errors found / warnings under `--strict`. |
| `130` | Interrupted. |

- A command that still prints its documented document on stdout on a non-zero
  exit (`doctor --json`, `index --check --json`, `status --json`, a refused task
  lifecycle transition with `"ok": false` and an `error` code, and the other
  structured results below) keeps that document unchanged; the stderr error
  object describes the same outcome for machine consumers.
- `--dry-run` (where offered) writes nothing and reports what would change.
- Read-only commands (`search`, `index --check`, `doctor`, `status` without `--fix`, `doc list|show`, `explore show`, `context`,
  `task list|show`, `task evidence list`, `config show`, `version`) never
  modify the repository. In an interactive terminal (stdout is a TTY) some
  commands may print a cached PyPI update notice on stderr, which can trigger
  one short network check; with piped output (scripts, CI, integrations),
  `--json`, or an agent run (`LLIKI_NO_INPUT=1` or `LLIKI_AGENT=1`) lliki makes
  no network call and writes no launch cache, and `--dry-run` / `--check` runs
  never do. `context`
  exports with `--session` also never perform the update check, so they write
  no launch cache and make no network request. `LLIKI_NO_UPDATE_CHECK=1`
  disables the notice entirely.

### 6.2 Stable commands

Every document below has `schema_version` (integer, `1`) except the `context`
routing view: it is Stable by key set and covered by the contract version only.
Its keys of contract 1.1 keep their values; 1.2 adds the optional `work` (DEC-076). Keys listed are the
guaranteed ones; additional keys may appear (section 1.3).

| Command | Exit codes | Top-level keys | Detail |
| --- | --- | --- | --- |
| `lliki version [--contract] --json` | 0 | `schema_version`, `version`, `extension_contract` | section 1.1 |
| `lliki search QUERY --json` | 0, 2 | `schema_version`, `query`, `filters`, `total`, `returned`, `truncated`, `results`, `warnings` | [KNOWLEDGE_SEARCH.md](wiki/docs/KNOWLEDGE_SEARCH.md) |
| `lliki index --check --json` | 0, 1, 2 | `schema_version`, `ok`, `created`, `refreshed`, `unchanged`, `stale`, `broken_links`, `skipped`, `warnings`, `hints` | same |
| `lliki doctor --json` | 0, 2 | `schema_version`, `root`, `ok`, `issues[{severity, code, path, detail?, hint?, fix_command?}]`, `summary{errors, warnings}`, `inspection`; with `--stale` also `stale{count, documents}`; with `--strict` also `strict` | section 6.4 |
| `lliki status --json` (`check` is the older name of the same command) | 0, 1, 2 | `schema_version`, `root`, `ok`, `doctor{ok, strict?, issues[{severity, code, path, detail?, hint?, fix_command?}], summary{errors, warnings}}`, `index{ok, created, refreshed, unchanged, stale, broken_links, skipped, warnings, hints}`, `short_status` (the lines of the short status: recorded checks that need attention and `Next:`) | section 6.4 |
| `lliki context --json` (routing view, **unversioned**, DEC-076) | 0 | `mode`, `entry`, `scratchpad`, `active_task`, `decisions`, `lessons`, `collections`, `tasks`, `docs`, `exploratory`, `notes`; `active_task` is a path, or only the id for a private task; with a task to continue also `work{task, source, worktree, goal, criteria, next_action{written}, note_may_be_older, blocker{written}, private_notes_command, commits{since, checkpoint, note, count, latest, other, unsure, files}, uncommitted, checks{counts, attention_count, attention, skipped?}, last_failed{source, number, exit_code, reason, time, worktree} or null, failures{more, readable, recorded_here}, decisions, decision_count, files, file_count}`, where `worktree` is the folder name (not the path) of the other worktree that holds the task, or null, and `checks.skipped` is present only when a check carries the skip hint, and `criteria.linked{counts, items, hidden}` only when the author linked a check to a criterion, and `unread{goal?, criteria?, next_action?, blocker?}` (the reason, without private text) only when a code block hides one of them, and then `written` of that note is null, because nobody can tell; `warnings` (list) only when the state of the task is unclear or cannot be read | [TASK_CONTINUITY.md](wiki/docs/TASK_CONTINUITY.md) |
| `lliki context --task ID --format json` | 0, 2 | `schema_version`, `task`, `options`, `budget`, `items`, `references`, `omitted`, `warnings` (+ optional `checks` when the task has recorded checks, + optional `resume` with `--include-private`, + optional `session` with `--session`, each only when relevant) | [TASK_CONTINUITY.md](wiki/docs/TASK_CONTINUITY.md) |
| `lliki task list --json` | 0, 2 | `schema_version`, `filter`, `count`, `tasks[{id, title, status, status_raw, priority, path, private, updated, reason, active}]` | same |
| `lliki task show TASK --json` | 0, 2 | the task fields above plus `schema_version`, `allowed`, `handover_available`, `active_in_other_worktrees`, `evidence`, `checks` (one line, with the skip hint when present, or null) | same |
| `lliki task start\|standby\|block\|resume\|complete\|reopen\|cancel ... --json` | 0, 1, 2 | `schema_version`, `ok`, `command`, `task`, `from`, `to`, `changed`, `idempotent`, `reason`, `scratchpad`, `handover`, `index`, `dry_run`, `warnings`, `advisories`, `validation_checked` (+ `summary` on `complete` when a summary option is supplied, + `completion{start, end, uncommitted, files}` when it wrote the completion evidence, with it `review{task, title, range, commits, files (of the range), uncommitted, uncommitted_files, commits_text, open_points, command}`, or null for a private task, + `error`, `error_message` when `ok` is false) | same |
| `lliki task evidence add\|list\|remove ... --json` | 0, 1, 2 | `schema_version`, `ok`, `command`, `task`, ... | same |
| `lliki task evidence capture TASK --json` | 0, 2 | `schema_version`, `ok`, `command`, `task`, `start`, `end`, `uncommitted`, `files`, `block`, `changed`, `dry_run`, `warnings` | same |
| `lliki task verify run\|status\|rerun\|contrast\|forget ... --json` | 0, 1, 2 | `schema_version`, `ok`, `command`, `task`, `warnings` + `check`, `shared`, `output_tail`, `linked` (run: `number` and `text` of each criterion that `--for` linked, read after the command; empty for a private task), `counts`, `checks` (each with `tests`, `shared`: whether the task file has the line of this result, `share`: whether `--shared` was asked for, which `rerun` repeats, `reason`, `skip_hint` or null, `criteria`: the numbers of the acceptance criteria that the author linked, `criteria_lost`: the count of links whose criterion changed), `criteria` (status: for each criterion `number`, `open`, `checks`, `state`: `failed`, `outdated`, `skipped`, `valid` or null without a linked check), `unrecorded`, `evidence{files, listed, changed}` or null, `note` (status), `results` (rerun), `base`, `per_test`, `counts`, `not_run`, `tests`, `reason` (contrast), `number` (forget). Without a task id (all but `forget`) the scratchpad's task is used; without exactly one unfinished task, exit 2 and error code `no-active-task` | [VERIFY.md](wiki/docs/VERIFY.md) |
| `lliki task summary [TASK] [--base REF\|--since COMMIT] --json` | 0, 2 | `schema_version`, `ok`, `command`, `task`, `base`, `goal`, `decisions`, `open_issues`, `checks`, `missing`, `files`, `allowed_paths`, `outside`, `warnings` + `scope{mode, start, range, range_files, end, commits, other, between, unsure, minimum, uncommitted, uncommitted_files, mixed_files, mixed_tasks, not_in_evidence, later, later_uncommitted, finished, notes}`, `changed_files`, `unwatched` and `unwatched_private` (null when the checks cannot be read), `shared_checks` (null when they cannot be read), `repeat{numbers, command, command_all}` or null, `failures{never_passed, without_task, unreadable}` or null, `full_command`, `criteria` (as in `verify status`, with `text`; null when the checks cannot be read). Without `--base`, `base.commit` is the commit before the first one of the task, or the empty tree when that is the first commit of the repository | [CHANGE_SUMMARY.md](wiki/docs/CHANGE_SUMMARY.md) |
| `lliki issues [list] --json` | 0, 2 | the record list of `lliki decisions list`, with `task` per entry; `new` and `resolve` also carry `ok` and `warnings` | [COMMANDS.md](wiki/docs/COMMANDS.md) |
| `lliki capture [list] --json` | 0, 2 | `schema_version`, `ok`, `command`, `warnings` + `counts{failing, passed_later, pass_reported}` (the last ones are failing too), `captures` (each with `pass_reported`, the time or null) and `counts` of this worktree, `other_worktrees` (list of `worktree`, `known`, `counts`, `captures`; `worktree` is a label, not a path), `capture` or null (show, record), `dropped` (drop), `exit_code`, `capture` or null (`-- COMMAND`; exits with the code of COMMAND) | [CAPTURE.md](wiki/docs/CAPTURE.md) |
| `lliki doc stale\|revision-needed\|reviewed PATH --json` | 0, 2 | `schema_version`, `ok`, `path`, `state`, `changed`, `dry_run`, `had_front_matter`, `previous`, `revision`, `index` | [KNOWLEDGE_SEARCH.md](wiki/docs/KNOWLEDGE_SEARCH.md) |
| `lliki sessions import ... --json` | 0, 1, 2 | `schema_version`, `ok`, `agent`, `destination`, `dry_run`, `exclude`, `summary`, `files`, `skipped`, `warnings` | [SESSION_IMPORT.md](wiki/docs/SESSION_IMPORT.md) |
| `lliki config show --json` | 0 | `schema_version`, `path`, `exists`, `config` (the effective configuration, itself versioned) | `lliki config` |

`lliki context` without an export option is the **routing view** (where an
agent should start reading); with `--task`, `--format`, `--max-tokens`,
`--include*`, `--session` or `--evidence-content` it is the **export**. Both are stable; only the export carries `schema_version`.
The export's text is shortened (DEC-079): `AGENTS.md` and `CLAUDE.md` are named
instead of copied (`--include-instructions`), a current decision entry is id,
status, date, title and decision sentence (`--include-decision-text`), and a
history-only section of the task is skipped and named (`--include-history`).
Every key keeps its meaning; the export gains the option keys and the additive
item keys listed in [TASK_CONTINUITY.md](wiki/docs/TASK_CONTINUITY.md), and the
routing view is unchanged.
`lliki task` and `lliki tasks` are the same command.

### 6.3 Provisional outputs

`note -n|note new|task -n|task new|exploratory -n|exploratory new|doc -n --json`
(creation result: `ok`, `kind`, `title`, `path`, `id`, `private`, `indexed`,
`index_refreshed`, `dry_run`, `warnings`, ...),
`integration status --json`, `update --json` (`ok`, `changed_paths`, ...),
`tasks counter`, `readme update|remove --json` (`ok`, `changed_paths`, ...),
`templates ... --json`, `version --check --json`, `index --json`,
`config path|init|validate|set --json`, `learning sync --json`
(`ok`, `dry_run`, `changed`, `changed_paths`, `path`, `warnings`),
`notes show|append --json`,
`init --json` (`ok`, `dry_run`, `changed`, `changed_paths`, created/updated/
preserved/backups, `warnings`) and `prompt list|show --json`.
They exit `0`/`2` (and `1` where noted in `--help`) but carry no
`schema_version` yet. Fields are not uniform across these commands: `ok` is
present on creation results and on `init`, `update`, `readme update|remove`,
`learning sync`, `config path|init|validate|set`, `notes show|append`,
`templates export|validate|path|new|import|set-default|sync`,
`tasks counter`, `version --check` and `prompt list|show`, but not on
`integration status`, `templates list|diff` or `index --json`. A changed-path
field (`changed_paths`, or `path`/`changed`) appears only on commands that
write (`init`, `update`, `readme update|remove`, `learning sync`,
`config init|set`, `notes append`,
`templates export|new|import|set-default|sync`); `dry_run` appears only where a
`--dry-run` option exists, and `warnings` only where the command reports them.
Creation results also carry `id`, `indexed` and `index_refreshed` when
available. Prefer the exit code and the single key you need (`path`, `id`);
expect shape changes in a minor release. They are promoted to Stable (with
`schema_version`) in a later contract version.

### 6.4 `doctor --json`

`issues[].severity` is `error`, `warning` or `info` (never counted, also not with `--strict`); `code` is a stable kebab-case
string (examples: `needs-context`, `document-stale`, `revision-status-invalid`,
`task-evidence-missing`); new codes may be added, so branch on `severity` and
treat unknown codes generically. `ok` is `false` when any error exists, or
when any warning exists under `--strict`; the exit code is `2` exactly then.
A fresh `lliki init` repository exits `0` with `needs-context` warnings.

Every issue also carries a stable, actionable `hint`. When one command repairs
the issue, `fix_command` holds that command (for example `lliki index docs`,
`git rm --cached <path>`, `lliki update` or `lliki doc reviewed <path>`);
issues whose fix is manual have `hint` only. The `hint` text names the new form where one
does the same (`lliki status --fix` for a folder index, `lliki doc append` for an append
entry); `fix_command` keeps its value, so a caller can run it as printed. Hints are additive:
existing fields, issue codes, `ok`, exit codes and read-only behavior are unchanged.
`lliki index --check --json` adds a top-level `hints` array with the same
convention: one `{code, path, hint, fix_command?}` object per missing
(`missing-index`) or stale (`stale-index`) index and per broken link
(`broken-link`, manual); `lliki status --json` nests the same report.

The additive `doc list --json` uses the notes list fields with `docs` replacing `notes`.
Private items are included and marked by default. Use `--public` to omit them.
`doc show` and `explore show` return the same JSON as `notes show` (including the requested text).
`doc new` uses the `doc -n` contract. The writing commands `task append`, `doc append` and
`explore append` use the general `append` text options and JSON fields within their respective folders.

`status --fix` refreshes generated folder indexes first and returns the same report for the resulting tree; unlike `lliki index` it exits `1` or `2` while other problems remain.
`lliki index` and `lliki append` stay as the older names of `lliki status` (with `--fix`) and `lliki doc append`: same options, output, JSON and exit codes, out of `lliki --help --all`.
`lessons sync` and `task evidence refresh` share the contracts of `learning sync` and `task evidence capture`.

`lliki status --json` composes both reports read-only: top-level
`schema_version`, `root`, `ok` and `short_status`, nested `doctor` (`ok`, `issues`, `summary`,
plus `strict` with `--strict`) and nested `index` (the `index --check` keys
above without their own `schema_version`). `short_status` is the list of text lines of the
short status that plain `lliki` prints (the recorded checks that failed or are outdated, with
number, state and command, or the passed check that says it was skipped, and `Next:`; never a
task id, title or the command of a private task). Exit codes speak about the wiki only: `0` when
both pass, `1` when only the index check fails, `2` when the doctor report fails (errors, or
warnings under `--strict`; doctor failure takes precedence). A failed or outdated recorded
check does not change the exit code. Its stderr error object keeps the existing
`doctor-errors`, `doctor-strict-warnings` or `index-stale` codes, and `lliki status` writes
nothing and takes no locks. `lliki check` is the older name of the same command, with the same
options, output and exit codes.

For decision and lesson logs and the known-issues list, `duplicate-record-id` identifies the log in
`path` and the normalized ID and heading lines in `detail`.
`incomplete-record-log` warns that the log ends inside an HTML comment or
code fence. Empty logs are valid. Existing `missing-file`, `non-utf8` and
`inaccessible-location` issues distinguish missing or unreadable logs.

## 7. Safe file-modification interfaces

### 7.1 Use a lliki command whenever one exists

| Goal | Interface |
| --- | --- |
| Create a note, task, exploratory or maintained document | `lliki note -n ...` / `note new ...`, `lliki task -n ...` / `task new ...` (allocates the id from the shared counter), `lliki exploratory -n ...` / `exploratory new ...`, `lliki doc -n ...` (a maintained document under `wiki/docs/`); `--private` (notes only), `--public`, `--index/--no-index`, `--dry-run`, `--json` |
| Change a task's status or scratchpad ownership | `lliki task start|standby|block|resume|complete|reopen|cancel` |
| Link evidence to a task | `lliki task evidence add|remove` |
| Mark a document stale / needing revision / reviewed | `lliki doc stale|revision-needed|reviewed` |
| Record a decision or lesson | `lliki decision new --title ...`, `lliki lesson new --title ... [--share-learning]` or `lliki doc append decision\|lesson` (`lliki append` is the older name) with an entry starting with `## ` |
| Record, take up or resolve a known issue | `lliki issues new --title ... --reproduce ...`, `lliki task new --from-issue KI-nnn`, `lliki issues resolve KI-nnn --task TASK` |
| Report a command that failed, or passed (that does not close the failure) | `lliki capture record --command TEXT --exit-code N [--cwd DIR] [--stdin]` |
| Refresh navigation | `lliki status --fix` (idempotent; commands above already refresh the affected index) |
| Copy an agent session as evidence | `lliki sessions import` |
| Bring a repository to the current layout | `lliki update [--dry-run]` |
| Install/remove agent adapter files | `lliki integration install|remove ...` (managed sections only) |

These commands are atomic per file, idempotent where documented, preserve
unrelated content, line endings and comments, take a bounded lock where
concurrent writers are possible, and refuse unsafe paths (outside the
repository, symlinks, `.git`) with exit `2`.

### 7.2 Never

- Never edit inside a `lliki:managed` or `lliki:generated` region, and never
  remove its markers.
- Never write to `wiki/raw/` files lliki imported, to the scratchpad of a task
  you do not own, or to anything in section 3.2.
- Never run `git add`/commit on private documents or force-add ignored paths.
- Never delete lliki lock files; a stale lock is broken by lliki after a
  timeout.

### 7.3 When you must write a file yourself

Free-form content outside managed regions (for example your own document under
`wiki/docs/`) is yours to write, so follow the same rules lliki follows:

1. Write the complete new content to a temporary file **in the same
   directory** (`.NAME.<yourtool>-<pid>.tmp`), flush and `fsync`, then
   `os.replace()` it over the target (atomic on POSIX and Windows). Never
   truncate-then-write in place.
2. Preserve the existing line ending style and BOM; do not reformat the file.
3. Write UTF-8 **without BOM** for new files (readers tolerate a leading BOM in
   front matter, but writing none avoids BOM-sensitive tools; lessons LL-003 and
   LL-007 in `wiki/lessons_learned.md`).
4. Use only the front matter subset of section 4 and `/` in paths.
5. Treat writes as non-transactional across files and take no locks you cannot
   release; lliki locks only coordinate lliki processes.
6. Afterwards run `lliki status --fix` (or `lliki doctor`) so navigation stays
   consistent. Use `lliki status --strict` (or the older `lliki index --check --json`) in CI
   to detect drift.

## 8. Indexing and context retrieval

- **Navigation:** the generated folder indexes
  (`wiki/wiki-index.md`, `wiki/<folder>/<folder>-index.md`) are plain Markdown
  and safe to read. Refresh with `lliki status --fix`; verify without writing with
  `lliki status [--json]` (the older name of the same check is `lliki index --check [--json]`).
- **Search:** `lliki search` is deterministic, lexical and stateless: no index
  file, no embeddings, no network. Scopes, filters, ranking and snippets are in
  [KNOWLEDGE_SEARCH.md](wiki/docs/KNOWLEDGE_SEARCH.md). An external semantic
  index (section 12) is a complement, never a replacement.
- **Context:** `lliki context --json` tells an agent where to start;
  `lliki context --task ID --format json|markdown` exports a bounded,
  deterministic bundle. The token budget is an estimate (`ceil(chars / 4)`).
  `--session FILE` adds one local raw session file verbatim as a `session` item,
  represented by its basename only (optional `-b POINTER` starts at the line
  matching a literal prompt id/UUID/text, or at a valid 1-based line number
  when no line contains it, through EOF; ambiguous text matches are an error
  listing candidate lines). With a session, every non-ranked item is mandatory
  within a 400-token overhead reserve; overflow is an error rather than a
  truncation. A single session file is read up to 64 MiB and must be a regular
  UTF-8 file. See [TASK_CONTINUITY.md](wiki/docs/TASK_CONTINUITY.md). The same
  repository and session-file snapshot and options give byte-identical output.
  The JSON export adds two optional objects only when relevant: `session`
  with `--session` (`basename`, `start_line`, `pointer`, `whole_file`) and
  `resume` with `--include-private` for the selected task's active scratchpad
  or saved local handover (`source`, `summary`, `next_action`, plus source
  fields). Existing keys and the Markdown export are unchanged.
- **Your own index:** if you build one (search, embeddings, a graph), keep it
  outside the tracked tree or git-ignored, derive it from the files, rebuild it
  when files change, and obey section 9.

## 9. Privacy and security boundaries

- **Private documents** (`private: true`, recorded in the local
  `.git/info/exclude`, never the tracked `.gitignore`) are excluded from
  generated indexes, search, doctor stale listing, link checks and context
  export unless `--include-private`. An integration MUST treat `private: true`
  as "do not copy, publish, summarize remotely or index into a shared store".
  Notes are private by default. Appending text with private front matter to a
  document that is shared, or that Git tracks or is not confirmed to ignore, exits `2`.
- **`wiki/raw/`** holds unprocessed evidence (imported sessions) that may
  contain secrets. It is excluded from indexes, search, doctor and exports.
  Integrations must not read it unless the user pointed them at a file, and
  must not publish it.
- **Evidence** marked private lives only in local metadata; do not infer it.
- **Local handover:** the scratchpad (`wiki/tasks/scratchpad.md`, ignored and
  never tracked) and local handover snapshots are local content. Their summary
  and next action appear in `context --format json` only with
  `--include-private` (local use; do not share) and never in the default
  export or in the Markdown output.
- **`--include-private`, `--evidence-content`, `--session`** are local-use
  flags: output produced with them must not be shared. `--session` is its own
  consent for that one selected file (no `--include-private` needed; its
  top-level `session` metadata is basename-only) and does not include private
  wiki documents, evidence or local handover context; it rejects unsafe paths,
  non-regular files, non-text input and files over 64 MiB.
- **No execution, no download.** Lliki never runs or fetches third-party code.
  Your integration should likewise avoid running code it finds in the
  repository and must not download executables at the user's expense.
- **Paths:** treat every path from JSON as repository-relative, validate it
  stays inside the repository, and never follow symlinks out of it.
- **Network:** the core is offline. If your integration uses the network (for
  example an embedding service), make that explicit to the user and keep it
  off by default.
- **Secrets:** never put credentials into front matter, task or evidence
  descriptions, or commit messages produced by your tool.

## 10. Failure isolation

- Lliki depends on no integration: removing an integration cannot change
  lliki's behavior, and lliki's commands never invoke one. Agent hooks
  installed by `lliki integration install claude --claude-hooks` call only
  `lliki`, are optional and never write semantic content; those of
  `--capture-hooks` write only local state.
- Your integration must treat every `lliki` call as fallible: check the exit
  code, tolerate empty or non-JSON stdout, set a timeout, and verify
  `schema_version`. On an unsupported or failed call it must **skip that
  feature and continue**, report why, and exit with its own code. It must not
  retry in a loop, kill lliki processes or delete lock/temp files.
- An integration failure must leave the repository consistent: use the atomic
  write rules (section 7.3); never leave partial managed regions.
- CI usage: gate on documented exit codes (`index --check` exit `1`,
  `doctor --strict` exit `2`), not on text.

## 11. Example: a standalone integration

[`wiki/docs/examples/extension-integration/`](wiki/docs/examples/extension-integration/README.md)
contains `wiki_health_report.py`, about 200 lines of Python 3.9 standard
library. It is **not** part of the `lliki` package and **lliki never runs
it**. It reads only the stable surfaces:

1. `lliki version --contract --json` (contract gate);
2. `lliki doctor --stale --json`, `lliki index --check --json`,
   `lliki task list --json`, `lliki search --revision-status ... --json`;
3. prints a Markdown report; optionally, with `--write-note`, stores the report
   as a private note through `lliki note -n --private --stdin` (a documented
   safe write) and, with `--mark-stale PATH`, flags a document through
   `lliki doc stale`;
4. isolates failures: every call is wrapped, an unavailable feature is listed
   as such, exit code `0` (healthy), `1` (findings) or `3` (lliki unavailable
   or contract unsupported).

`tests/test_wp07_contract.py` executes it against a scratch repository.

## 12. External reference integration: CocoIndex / ccc (optional)

[CocoIndex Code](https://github.com/cocoindex-io/cocoindex-code) (`ccc`)
provides local semantic code and Markdown search. It is the reference example
of an **optional external integration at the filesystem extension point**:

- Lliki has **no dependency on, knowledge of, or code path for** `ccc`. Core
  never invokes, installs, configures or downloads it. It is not a requirement
  of any lliki feature, test or CI job.
- The extension point is the filesystem contract: the wiki is plain Markdown,
  so any external indexer may read it (read-only) and answer queries on its
  own. `ccc` keeps its state in `.cocoindex_code/` (git-ignored in this
  repository) and agents call `ccc search` themselves.
- Use it only as an opt-in complement to deterministic `lliki search` /
  `lliki context`. Rules from sections 3 and 9 apply: exclude `wiki/raw/`,
  `wiki/templates/`, backups, the scratchpad and private documents from its
  index, and write nothing into the knowledge base except through section 7.
- Pilot evidence (LLIKI-051, lesson LL-006): a local embedding model must be
  chosen deliberately (the default model had unusable code recall on the
  tested version), the first index is slow and later runs are incremental.
  Setup for this repository: `wiki/docs/development-workflow.md`
  ("Optional Semantic Code Search"). Status: a pilot by the maintainers, not
  a supported dependency; multi-machine behavior is *Needs validation*.

## 13. Out of scope

A dynamic plugin loader or any automatic execution/download of integrations,
a built-in MCP server (a future integration could expose these same CLI
surfaces over MCP without a core change), a built-in LLM or mandatory semantic
search, a web dashboard, and competitor-specific migration adapters.

## 14. Verification and change history

- `tests/test_wp07_contract.py` asserts the stable `--json` keys,
  `schema_version`, exit codes and the contract version of every command in
  section 6.2, runs the example integration, and checks that this document and
  the CLI agree on the version.
- Real Python 3.9, Linux and macOS runs are left to the CI matrix.
- Contract changes are recorded in `CHANGELOG.md`; design decisions in
  `wiki/decisions.md` (DEC-033 to DEC-036 define this contract).

| Contract version | Change |
| --- | --- |
| 1.2 | Ships with lliki 1.4.0. `context --json` gains two optional keys: `work`, the state of the task to continue, and `warnings`. `work` never holds the text of the next action or the blocker. `status --json` is new and carries the keys of the former `check --json` plus `short_status`; `lliki check --json` is the same command. All existing keys and values are unchanged. |
| 1.1 | Never released alone; its changes ship with lliki 1.4.0 too. The provisional creation commands refuse a private task, exploratory or maintained document (exit `2`). The `private` front matter key and all existing JSON keys are unchanged; the `takeover` object gains the optional `uncommitted_private` (section 5). |
| 1.0 | First published version, shipped with lliki 1.0.0. Adds `schema_version` to `doctor --json`, `sessions import --json` and `config show --json`, and `lliki version --contract`. The unpublished `0.9` release candidate had the same shapes and exit codes. |
