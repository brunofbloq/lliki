# Lliki

[![PyPI version](https://img.shields.io/pypi/v/lliki.svg?style=flat-square)](https://pypi.org/project/lliki/)
[![Python versions](https://img.shields.io/pypi/pyversions/lliki.svg?style=flat-square)](https://pypi.org/project/lliki/)
[![CI](https://github.com/brunofbloq/lliki/actions/workflows/ci.yml/badge.svg)](https://github.com/brunofbloq/lliki/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg?style=flat-square)](LICENSE)
[![PyPI downloads](https://img.shields.io/pypi/dm/lliki.svg?style=flat-square)](https://pypi.org/project/lliki/)
[![GitHub stars](https://img.shields.io/github/stars/brunofbloq/lliki.svg?style=flat-square)](https://github.com/brunofbloq/lliki/stargazers)
[![GitHub forks](https://img.shields.io/github/forks/brunofbloq/lliki.svg?style=flat-square)](https://github.com/brunofbloq/lliki/forks)
[![GitHub last commit](https://img.shields.io/github/last-commit/brunofbloq/lliki.svg?style=flat-square)](https://github.com/brunofbloq/lliki/commits/main)

`lliki` is local continuity infrastructure for LLM-assisted software
development. It helps coding agents recover after context loss, load only the
context they need, avoid repeated investigation, and preserve engineering
knowledge as a repository evolves.

The implementation is a small repository wiki plus deterministic CLI commands.
The product is not "another docs generator"; it is a way to keep humans and
coding LLMs oriented during real development on non-trivial codebases.

Lliki does not call an LLM, require API credentials, or transmit repository
content by default. It performs local file mechanics; the human or coding agent
still owns semantic engineering decisions.


```text
 __         __         __     __  __     __    
/\ \       /\ \       /\ \   /\ \/ /    /\ \   
\ \ \____  \ \ \____  \ \ \  \ \  _"-.  \ \ \  
 \ \_____\  \ \_____\  \ \_\  \ \_\ \_\  \ \_\ 
  \/_____/   \/_____/   \/_/   \/_/\/_/   \/_/ 

```

## Works With

| Tool | Integration |
| --- | --- |
| <a href="https://obsidian.md/"><img src="assets/logos/obsidian.svg" alt="Obsidian logo" height="36"></a> **Obsidian** | Open `wiki/` as an Obsidian vault for graph navigation and backlinks; no community plugins are required. |
| <a href="https://cocoindex.io/"><img src="assets/logos/cocoindex.svg" alt="CocoIndex logo" height="36"></a> **CocoIndex** | Optional external semantic search through CocoIndex / `ccc` (Lliki core never depends on it). |

## What Lliki Solves

- Recover after LLM compaction, session resets, or agent switches.
- Minimize whole-repo and whole-wiki context loading.
- Prevent repeated debugging and rediscovery.
- Preserve durable engineering decisions and lessons.
- Keep agent behavior consistent as code, tasks, and docs change.

## How Lliki Works

- `wiki/wiki-index.md` is the stable knowledge map for new work or workstream
  switches. Every `wiki/` folder has a named index (`docs-index.md`,
  `tasks-index.md`, `notes-index.md`, ...) that links its children.
- `wiki/decisions.md` and `wiki/lessons_learned.md` hold durable engineering
  memory.
- `wiki/tasks/` is the local folder where the tasks and related helper files will live.
  - `wiki/tasks/scratchpad.md` is ignored local resume memory for the active task.
  - `wiki/tasks/tasks-index.md` is the generated catalog for every task plus a
    generated `Current Task` route (the task selected by the local scratchpad;
    the index never links the ignored scratchpad file); closed tasks stay reachable by compact ID-only links.
- `wiki/notes/` holds lightweight notes that are not yet tasks, decisions, or
  maintained documentation.

The new agent flow is:

```text
Start or switch work:
  wiki-index -> named folder index -> focused source files

Resume known work:
  scratchpad -> task file -> git verification -> focus source files

Complete work:
  task result -> decisions/lessons/docs -> index refresh -> scratchpad reset
```

## Wiki Graph View

The repository wiki can be explored with the companion `lliki-graph` terminal
graph viewer (interactive 2D/text-mode 3D TUI, plus a static `--print` frame).
This is this repository's `wiki/` rendered with `lliki-graph --print`:

![Lliki wiki graph rendered in the terminal with lliki-graph](assets/wiki-graph.png)

## What's New in 1.0.0

Lliki 1.0.0 is the first stable release and defines extension contract 1.0
(`EXTENSIONS.md`). Highlights:

- **Safe filesystem and backups** — atomic writes, owner-aware locks,
  path/symlink guards, metadata-backed backups, and `lliki cleanup`.
- **Agent setup** — `AGENTS.md` is always created and managed; Claude Code,
  Gemini CLI, and Hermes get adapters; native `AGENTS.md` readers and partial
  GitHub Copilot support are documented; `lliki integration` manages
  repository-local integrations.
- **One-command capture** — `lliki note -n`, `task -n`, and `exploratory -n`;
  user `config.json`; repository/user document templates; configurable task ids;
  private-by-default notes.
- **Session import** — `lliki sessions import` copies local agent sessions into
  private `wiki/raw/sessions/`.
- **Search and revisions** — deterministic lexical `lliki search`,
  `lliki doc stale|revision-needed|reviewed`, `doctor --stale`, and stricter
  read-only `index --check` with broken-link detection.
- **Continuity and evidence** — `lliki context --task`, task lifecycle
  (`start`, `standby`, `block`, `resume`, `complete`, `reopen`, `cancel`), and
  `lliki task evidence add|list|remove`.
- **Bare commands are read-only** — bare `notes`, `tasks`, `explore`,
  `decisions`, and `lessons` show help plus the list; refresh indexes explicitly
  with `lliki index` or `lliki index <folder>`.
- **Managed README** — opt-in managed section via `lliki init --readme` and
  `lliki readme update|remove`.

## Default Setup

Running bare `lliki` shows a read-only overview: welcome plus the common
commands (`init`, `update`, `doctor`, `index`, `tasks`, `context`, `prompt`).
It writes nothing. `lliki --help` lists every command in groups (Setup,
Knowledge, Maintain, Config) with its aliases inline; `lliki <command> --help`
shows the details of one command.

Setup runs via:

```bash
lliki init
```

The TUI offers:

```text
[1] Default - create or repair the wiki; AGENTS.md (always created)
[2] Custom  - also set up agents (Claude Code, Gemini CLI, Hermes) and options
```

Before anything is written, `init` prints a **setup summary** (mode, wiki
directory, every agent file it will create or refresh, README and hook options)
and asks `Proceed with this setup? [Y/n]`. Answering `n` leaves the repository
unchanged. The same summary is printed by `init --dry-run`, which writes nothing.

Default setup creates:

```text
AGENTS.md
wiki/
|-- wiki-index.md
|-- wiki-rules.md
|-- tasks/
|   |-- tasks-index.md
|   `-- scratchpad.md
|-- decisions.md
|-- lessons_learned.md
|-- exploratory/
|   `-- exploratory-index.md
|-- notes/
|   `-- notes-index.md
|-- docs/
|   |-- docs-index.md
|   |-- project-overview.md
|   |-- development-workflow.md
|   `-- repository-rules.md
`-- raw/                 (empty, private: excluded from Git locally)
```

It also adds `/wiki/tasks/scratchpad.md` to `.gitignore`, then prints the LLM
initialization prompt and its estimated token usage.

`wiki/raw/` holds unprocessed local evidence such as imported agent sessions
(`wiki/raw/sessions/`, created by `lliki sessions import`). `init` and `update`
create it when missing and add `/wiki/raw` to `.git/info/exclude` (a local ignore
file, so the path is never disclosed in a tracked `.gitignore`); no placeholder
file is written. Because Git does not track empty directories, a fresh clone has
no `wiki/raw/` and `doctor` does not require one; `lliki update` recreates it.
Index generation, search and context export never read it. To share a raw file
deliberately, use `git add -f`.

Non-interactive equivalents (never prompt, never read stdin; safe in CI):

```bash
lliki init --default --yes
lliki init --non-interactive
```

`init --non-interactive` exits `0` on success and `2` for invalid arguments or
an operation Lliki refuses as unsafe; repeating it changes nothing.

## Examples and CI

- [`examples/minimal-repo`](examples/minimal-repo): a tiny initialized
  repository to try `lliki init --non-interactive`, `lliki doctor --strict`
  and `lliki index --check`.
- [`examples/github-actions/lliki-validate.yml`](examples/github-actions/lliki-validate.yml):
  a copyable GitHub Actions workflow that validates a wiki read-only with
  `lliki doctor --strict` and `lliki index --check`.

## Obsidian Workflow

Open the repository's `wiki/` directory as an Obsidian vault. Start at
`wiki-index.md`; each subfolder's `<folder>-index.md` links its documents and
child indexes as graph hubs. Follow `[[wikilinks]]` and Obsidian backlinks to
navigate without loading the whole vault. No community plugins, Dataview, or
Templater are required.

Tasks, notes, and explorations created by Lliki use YAML front matter for
metadata and plain Markdown for content. See `wiki/wiki-rules.md` for field
conventions. Lliki's CLI and Markdown files also work without Obsidian.

## Installation

### pipx

```bash
pipx install lliki
```

### pip

```bash
python -m pip install lliki
```

### GitHub development version

```bash
pipx install "git+https://github.com/brunofbloq/lliki.git"
```

### Local development

```bash
python -m pip install -e .
lliki --version
```

The same installed `lliki` command works in Bash, PowerShell, CMD, macOS,
Linux, and Windows.

## Custom Setup

Custom setup uses the same `wiki/` root and `wiki/tasks/scratchpad.md`
handover file. `AGENTS.md` is always created and maintained. One numbered menu
selects the additional agents; type numbers separated by commas (`1,3`), or press
Enter for `AGENTS.md` only (typed names such as `claude` also work):

```text
[1] Claude Code   CLAUDE.md + .claude/skills/lliki/ (optional hooks)
[2] Gemini CLI    GEMINI.md (imports AGENTS.md)
[3] Hermes Agent  .hermes.md (legacy adapter)
```

Choosing an agent installs both its contract file and its repository-local
integration; existing integrations are never removed when an agent is not
selected, and user-written content in `CLAUDE.md`, `GEMINI.md` and `AGENTS.md` is
preserved (only the managed section is edited, with a backup). Codex, Cursor,
OpenCode, Pi, JetBrains Junie and GitHub Copilot (partially) read `AGENTS.md`
natively and need no extra files, so they are not menu entries.
`lliki update` also refreshes an already-installed Claude skill.

Scripts keep the non-interactive flags:

```bash
lliki init --custom --integrate generic,claude,hermes --yes
```

The legacy `--runtime` and `--scratchpad` options are deprecated. New
initialization never creates `.lliki/`, `state.json`, or runtime logs.

## Agent Workflow

The user does not need to run maintenance commands during normal development.
Generated instructions teach the coding agent to:

1. resume active local work from `wiki/tasks/scratchpad.md` and `wiki/tasks/tasks-index.md`;
2. begin new work from `wiki/wiki-index.md`;
3. load only relevant context;
4. update durable project knowledge after meaningful events;
5. use `lliki` internally for mechanical checks when efficient;
6. avoid whole-wiki reads and whole-file rewrites.

Manual commands remain available when a token-free structural check is useful.

## Token-Free Commands

```bash
lliki doctor
lliki context
lliki index
lliki tasks          # help + the task list (read-only; `lliki index tasks` refreshes the index)
lliki update
lliki templates diff
```

Content creation needs no LLM either:

```bash
lliki task new "Implement API"
lliki notes new "Toradex modem experiment"
lliki explore new "Authentication alternatives"
lliki notes list
lliki notes search modem
```

### Bare Commands Show Help and the List

`lliki notes`, `lliki tasks`, `lliki explore`, `lliki decisions` and `lliki lessons`
(and their aliases `note`, `task`, `exploratory`, `decision`, `lesson`) with no
subcommand and no `-n`/`--file`/`--stdin` print the command's help (the same text
as `lliki <command> --help`), a blank line and the category's list (the output of
its `list` command). They never write: no index is refreshed and no counter is
touched. `--json` prints only the list as JSON, without the help. A missing wiki
folder is an error (`run lliki init/update first`, exit 2).

> **Changed:** a bare `lliki tasks` no longer refreshes `wiki/tasks/tasks-index.md`.
> Refresh it explicitly with `lliki index tasks` (or `lliki index` for every
> folder); creating a task with `-n` still refreshes the index.

`lliki explore list` lists `wiki/exploratory/` with the same conventions as
`lliki notes list`: file name, creation date and title per line, `[private]`
marking, a count footer, `--tag`, `--private`/`--public` and `--json`; it reads
the folder, so non-indexed documents are listed too, and generated indexes,
backups and temporary files are skipped.

### List Notes

`lliki notes list` (a bare `lliki notes` prints the help first, then this list; `note` is an alias) lists every note
in `wiki/notes/`, in the same style as `lliki tasks list`: one line per note
with file name, creation date and title, `[private]` marking Git-excluded notes,
and a count footer. Notes are found by reading the folder, so notes that were
never added to `notes-index.md` are listed too; generated indexes, temporary
files and backups are not. The title is the first `# H1`, else the front-matter
title, else the file name; the date is the `created` front-matter value (or a
date-prefixed file name). Nothing is written.

```bash
lliki notes list
lliki notes list --tag hardware --public      # filters: --tag (repeatable), --private, --public
lliki notes list --json                       # schema_version 1: count, notes[], filter, location
lliki notes show battery-analysis.md          # the listed file name works as the note name
```

```text
battery-analysis.md  2026-12-18  Battery analysis
meeting-notes.md     2026-12-20  Meeting notes [private]
2 note(s) in wiki/notes/
```

### Capture Notes, Tasks and Explorations

`-n` creates a complete Markdown document in one command, with no title or
file name needed:

```bash
lliki note -n "Investigate memory allocation"
lliki note -n "# Battery Research ... multiline Markdown"
lliki note -n --file research.md          # or: cat research.md | lliki note -n --stdin
lliki note -n "# Meeting" --template meeting
lliki task -n "# Fix parser" --template bug --priority high
lliki task -n "# Implement API" --prefix FEAT --filename custom-task.md
lliki exploratory -n "# Investigate semantic search"
```

- Content comes from inline text, `--file`, `--stdin` (these two imply `-n`), or multiline terminal
  input for a bare `-n` (a bare `-n` without a terminal is refused). It is
  stored as UTF-8 with its Markdown intact.
- Title: `--title`, else the first `# H1` outside fenced code, else the `--filename`
  stem (or the `--file` name), else the first text line, else a generated name. An H1 that
  became the title is not repeated when the template prints `# {title}`.
- File names follow `documents.<type>.filename_pattern` (`{date}-{slug}.md`
  for notes, `{id}-{slug}.md` for tasks, `{slug}.md` for exploratory) or
  `--filename`. An existing file is never overwritten; the conflict is
  reported. `--dry-run` shows the result and writes nothing; `--json` is
  machine-readable.
- Notes are private by default: front matter `private: true`, a local
  `.git/info/exclude` entry (no tracked file is touched), and they never appear
  in generated indexes. `--index` shares and lists the note (not private).
  Tasks and exploratory documents are shared and indexed automatically
  (`--no-index` skips the refresh, `--private` keeps one out of the indexes).
  `lliki doctor` warns about private documents Git already tracks; it never
  untracks them.
- Task ids are `PREFIX-NNN` (default `TASK-001`). One counter is shared by all
  prefixes, allocated under a lock from `.git/lliki/task-counter.json`; outside
  a Git repository root the next number is derived from existing tasks.
  Existing ids such as `LLIKI-054` stay valid and are never renamed (the next
  new task is `TASK-055`). `lliki tasks counter` shows the counter and reports
  duplicate ids; `lliki tasks counter rebuild` recomputes it (it may lower it).

### Decisions and Lessons

`lliki decisions` and `lliki lessons` (aliases `decision`, `lesson`) read and
extend `wiki/decisions.md` and `wiki/lessons_learned.md`:

```bash
lliki decisions                                  # help + the list (id, date, status, title)
lliki decisions list --status accepted --limit 10 [--json]
lliki decisions search "file lock" [--limit N] [--json]   # lexical, only this file's entries
lliki decisions show DEC-012                     # print one entry (also: 12)
lliki decisions new --title "Use a file lock" --context "Two writers" \
    --options "No lock" --options "File lock" --decision "File lock" \
    --consequences "Slightly slower" --evidence "tests/test_records.py" --task LLIKI-095
lliki lessons new --title "Windows pipes need UTF-8" --observed "..." --root-cause "..." \
    --resolution "..." --prevention "..." --evidence "..." --task LLIKI-095
lliki decisions new --title "From a file" --file fields.md [--dry-run] [--json]
```

- `new` appends `## DEC-<nnn>: <title>` / `## LL-<nnn>: <title>` followed by the
  file's bullet fields (Decision: Date, Status, Context, Options considered,
  Decision, Consequences, Evidence, Related tasks; Lesson: Date, Observed
  behavior, Root cause, Resolution, Prevention, Evidence, Related tasks). The
  date defaults to today (`--date`), the decision status to `Accepted`
  (`--status`); `--options` and `--task` repeat; a `--task` that names an
  existing task is written as a `[[tasks/...]]` link. `--file`/`--stdin` supply
  the field bullets (`- **Context:** ...`) as Markdown; the per-field flags
  override them. A field that is not supplied is written as `TBD`, never invented.
  `--title` is required (exit 2 without it).
- The id is the highest existing number plus one (three digits minimum), found
  under the file lock together with the write, so concurrent calls get distinct
  ids. Gaps and out-of-order entries are fine, ids are never reused, text inside
  HTML comments (the commented template) and fenced code is ignored, existing
  entries are never rewritten and no index is refreshed. `--dry-run` shows the
  exact entry and the id that would be assigned.
- `list`, `search` and `show` are read-only. `list` is sorted by numeric id.
- Prefer `decisions new` / `lessons new` over `lliki append decision|lesson`,
  which still works (see below).

### Append to a Wiki Document

```bash
lliki append notes/idea.md "One more thought"       # a path below wiki/
lliki append battery-analysis --file more.md         # a note name, like `notes show`
lliki append LLIKI-070 --stdin --heading "Result"    # a task id; adds '## Result' first
lliki append auth-alternatives "text" --heading "Update" --level 3   # '### Update'
lliki append wiki/docs/architecture.md "text" --dry-run [--json]
```

`lliki append <target> [TEXT] [--file F | --stdin] [--heading H [--level N]]`
adds text to the end of an **existing** Markdown file below `wiki/`. The target is
a repository-relative path or a short name (note name, task id such as
`TASK-001`, exploratory name, a document name in `wiki/docs`); an ambiguous name
is refused with the list of candidates. The existing content is preserved byte for
byte and exactly one blank line separates it from the new text; `updated:` in the
front matter is refreshed only if the file already has it. TEXT may be omitted only
with `--file`/`--stdin` (or typed in an interactive terminal).

Refused, with nothing changed (exit 2): paths outside `wiki/`, symlinks and
junctions, files that are not Markdown, binary or not UTF-8, generated indexes
(`*-index.md`), `wiki/raw/`, files that end inside a `lliki:managed` /
`lliki:generated` region, and files that do not exist (append never creates one).

`lliki append decision|lesson` keeps working: the entry (beginning with `## `)
arrives on stdin or `--file`; a heading without an id receives the next
`DEC-nnn` / `LL-nnn`, an id that already exists in the file is refused, any other
id is accepted as written. `lliki notes append` shares the same write path.

### Configuration and Templates

One user-level `config.json` holds personal defaults. It lives outside the
installed package, so it survives `lliki update` and upgrades:
`~/.config/lliki/` (Linux, honours `XDG_CONFIG_HOME`),
`~/Library/Application Support/lliki/` (macOS), `%APPDATA%\lliki\` (Windows);
`LLIKI_HOME` overrides the directory. Command-line options override the file,
which overrides built-in defaults.

```bash
lliki config path | show | validate | init
lliki config set tasks.prefix BUG
lliki config set documents.notes.private false
```

```json
{
  "schema_version": 1,
  "documents": {
    "notes":       {"filename_pattern": "{date}-{slug}.md", "default_template": null, "private": true,  "auto_index": false},
    "tasks":       {"filename_pattern": "{id}-{slug}.md",   "default_template": null, "private": false, "auto_index": true},
    "exploratory": {"filename_pattern": "{slug}.md",        "default_template": null, "private": false, "auto_index": true}
  },
  "tasks": {"prefix": "TASK", "index_width": 3},
  "sessions": {"source_overrides": {}},
  "backups": {"retention_days": 7}
}
```

Filename placeholders: `{date} {time} {slug} {id} {prefix} {number}`.
`backups.retention_days` is the default for `lliki cleanup`;
`sessions.source_overrides` is reserved for session import.

Document templates are Markdown files with `{placeholder}` fields
(`{id} {kind} {title} {slug} {created} {updated} {date} {tags} {priority}
{status} {private} {body}`); nothing in them is executed. Repository
templates live in `wiki/templates/{notes,tasks,exploratory}/` (shared through
Git, never indexed), user templates in `<user dir>/templates/...`.

```bash
lliki templates list [note|task|exploratory]
lliki templates new note meeting [--file F | --stdin | --paste] [--repo]
lliki templates import task bug ./bug.md [--repo]
lliki templates set-default note meeting
lliki templates path [type] [--repo]
lliki templates validate        # pack, user/repository templates and config
```

Template choice: `--template NAME` (repository > user > built-in) beats
`wiki/templates/<type>/default.md`, which beats the configured
`default_template`, which beats the `LLIKI_TEMPLATE_DIR` pack, which beats the
built-in templates (`meeting` for notes, `bug` and `feature` for tasks). A
template without `{body}` receives the supplied content after its front matter
and `# {title}` line; sections that are only empty headings are then omitted.

### Managed README Section

`lliki init --readme` opts in to a managed section in `README.md` (use
`--readme-path` to choose among several candidate READMEs). `lliki readme
update` refreshes that section and `lliki readme remove` removes only the
managed section; both support `--path`, `--dry-run`, and `--json`.

### Import a Local Agent Session

Copy an existing agent session into `wiki/raw/sessions/<agent>/` as private
evidence. Copy only: bytes are preserved, nothing is parsed, summarized or
indexed, and the original is never touched.

```bash
lliki sessions import --agent claude --last          # newest Claude Code session for this repo
lliki sessions import --agent codex --source ./rollout.jsonl
lliki sessions import --source ./session.jsonl [--dry-run] [--json]   # -> wiki/raw/sessions/manual/
```

`--last` works only for Claude Code (the one agent whose repository match is
verified). Codex, OpenCode, Pi and Hermes are **source-only**: pass `--source`
(or set `sessions.source_overrides.<agent>` in the config); OpenCode and Hermes
shared SQLite databases are refused. Identical files are skipped,
conflicting ones are reported and never overwritten, symlinks are not followed,
shared SQLite databases are refused, and `--dry-run` writes nothing. The folder
is added to `.git/info/exclude` and skipped by indexes; sessions can contain
secrets, so review before sharing. Details and verification:
`wiki/docs/SESSION_IMPORT.md`.

### Search Knowledge and Mark It Stale

```bash
lliki search "authentication" [--scope tasks] [--tag firmware] [--status active] [--json]
lliki search --revision-status stale
lliki doc stale wiki/docs/architecture.md --reason "Architecture changed"
lliki doc revision-needed wiki/docs/api.md
lliki doc reviewed wiki/docs/architecture.md
lliki index --check [--json]     # read-only: exit 1 if an index is stale or a link is broken
lliki doctor --stale
```

Search is deterministic and lexical (no AI, no index files): title, id and tag
matches outrank body matches, and every result shows its snippet and revision
state. Private documents are hidden unless `--include-private`. `lliki doc`
records `revision_status`, `revision_reason` and `last_reviewed` in front
matter without touching content or other metadata; documents without those
fields are "unspecified", never "reviewed". Details, exit codes and JSON shapes:
`wiki/docs/KNOWLEDGE_SEARCH.md`.

### Continue Interrupted Work: Context, Lifecycle and Evidence

```bash
lliki context --task TASK-042 --format markdown > context.md   # portable, deterministic export
lliki context --task TASK-042 --max-tokens 4000 --format json
lliki task list --status active
lliki task start TASK-042
lliki task standby --reason "Agent stopped unexpectedly"        # id optional: the active task
lliki task resume TASK-042                                      # restores the saved handover
lliki task complete                                             # records the decision only
lliki task evidence add TASK-042 wiki/raw/tests/results.log --type validation --shared
lliki task evidence list TASK-042
```

`lliki context --task` prints the task, the documents it links to, ranked
decisions, lessons and docs, evidence references and provenance paths in
Markdown or JSON, within an estimated token budget (`chars / 4`). Stale
documents are left out unless requested, revision-needed ones carry a warning,
and private content is excluded by default. The export is deterministic, so
any coding agent gets the same selection from the same repository.

`lliki task` changes a task's status and keeps the single active scratchpad in
step: `standby` and `block` save the handover locally and clear the active
task, `resume` restores it, and starting another task is refused unless you
pass `--standby-current`. Completing a task does not mean its acceptance
criteria passed; record validation in the task. Evidence references never copy,
parse or delete the file and are private unless `--shared`. Local handover and
private references live under `.git/lliki/` (never tracked). Contract, JSON
shapes and exit codes: `wiki/docs/TASK_CONTINUITY.md`.

Use `--json` with `doctor`, `context`, `index`,
`tasks`, or `update` when an agent or script needs machine-readable
output. `lliki version --check` queries PyPI explicitly; background update
notices fire at most once per 24 h after the first two launches and never
transmit repository data (`LLIKI_NO_UPDATE_CHECK=1` disables them).

## Build Integrations Around Lliki

[EXTENSIONS.md](EXTENSIONS.md) is the versioned extension contract: the
knowledge directory layout, Markdown/front matter schemas, task and document
lifecycles, stable `--json` outputs and exit codes, safe write interfaces,
privacy boundaries and failure-isolation rules. An independent tool can
integrate using only those documented interfaces, without touching Lliki's
source; there is no plugin loader and Lliki never runs or downloads third-party
code. Integrations are opt-in and repository-local.

```bash
lliki version --contract --json     # {"schema_version": 1, "version": "...", "extension_contract": "1.0"}
python examples/extension-integration/wiki_health_report.py --root .
```

[`examples/extension-integration`](examples/extension-integration) is a
standalone, standard-library example (never run by Lliki). CocoIndex/`ccc`
semantic search stays an optional external reference integration.

## Updating an Existing Wiki

After upgrading Lliki, run:

```bash
lliki update
```

The command applies deterministic safe updates, migrates the 0.3 layout
(`wiki/index.md` -> `wiki/wiki-index.md`, `wiki/tasks/dashboard.md` and the
former `resume.md` -> `tasks-index.md`, docs/exploratory named indexes) without
losing manually maintained content, creates missing helper files, fixes the
scratchpad `.gitignore` rule, refreshes indexes, and runs structural
checks. It reports legacy `.lliki/` state and mutable wiki-index sections
without deleting or rewriting them.

## Suggested LLM Prompts

```bash
lliki prompt list
lliki prompt show initialize-project
lliki prompt show migrate-legacy
lliki prompt show complete-task
lliki prompt show explore-impact
lliki prompt show review-wiki
```

Every prompt prints:

- approximate prompt-only tokens;
- expected total call range;
- a reminder that actual use depends on model and loaded repository context.

## Editing Templates

Export the built-in template pack:

```bash
lliki templates export ./my-lliki-templates
```

Edit the Markdown files directly, including `CLAUDE.md`, wiki pages,
integration instructions, and prompts. Validate them:

```bash
lliki templates validate --template-dir ./my-lliki-templates
```

Preview repository changes:

```bash
lliki templates diff \
  --template-dir ./my-lliki-templates \
  --root .
```

Apply only missing files and managed-section changes:

```bash
lliki templates sync \
  --template-dir ./my-lliki-templates \
  --root .
```

The environment variable form is also supported:

```bash
export LLIKI_TEMPLATE_DIR="$PWD/my-lliki-templates"
lliki init
```

PowerShell:

```powershell
$env:LLIKI_TEMPLATE_DIR = "$PWD\my-lliki-templates"
lliki init
```

## Task Metadata and Index Generation

Task files can use YAML front matter:

```markdown
---
id: HWRD-115
title: Sensor bring-up
status: active
priority: high
updated: 2026-07-31
---
```

`lliki index` regenerates every `<folder>-index.md` generated region
deterministically; manual content outside the generated markers is preserved.
The tasks index lists active, blocked, planned, and closed tasks; closed links
show only task IDs. Its generated `Current Task` region renders only the
scratchpad-selected current task and never auto-selects a next task.
`wiki/wiki-index.md` stays a stable knowledge map. The legacy `--update-index`
option is accepted as a deprecated no-op. Generated-file backups are stored
under `wiki/tasks/.backup/`, which is ignored by Git.

Task files should keep stable intent, constraints, and final outcomes. Use
`wiki/tasks/scratchpad.md` for temporary progress and checkpoints; use
`wiki/decisions.md` and `wiki/lessons_learned.md` for durable history.

## Safe Update Behavior

- Existing content is never blindly replaced.
- Managed sections are identified by HTML comment markers.
- Existing `CLAUDE.md` content is preserved; the stable managed contract is
  appended when no marker exists.
- Backups are created before managed updates; dashboard backups are kept in
  `wiki/tasks/.backup/`.
- `lliki cleanup` removes lliki's own backups once they are older than the
  retention period (`backups.retention_days`, default 7; `--retention-days`
  overrides it). That includes older backups made before ownership metadata
  existed, recognised by lliki's exact name
  `<name>.bak.<YYYYMMDD>-<HHMMSS>-<6 digits or 6 hex>` (`.BAK` too) in a lliki
  backup folder (`wiki/tasks/.backup/`, `.git/lliki/backups/`) or next to the
  existing `<name>` file. Other `.bak` / `.BAK` files (`x.BAK`, `x.bak.1`) are
  listed for manual review and never deleted. `lliki cleanup --dry-run` shows the
  plan and changes nothing.
- Decisions and lessons use append-only files.
- Context-sensitive wiki files are created with explicit `Needs validation`
  markers for LLM or human initialization.

## Repository-Local Agent Integrations

### Claude Code

Custom setup can create:

```text
.claude/skills/lliki/SKILL.md
.claude/settings.json
```

Hooks are optional. When enabled, they perform only mechanical index and
structural maintenance and do not invent semantic documentation or scratchpad
content.

### Hermes

Custom setup can create `.hermes.md`, which instructs Hermes to begin from the
same wiki entry point and use the CLI internally when efficient.

### Generic agents

`AGENTS.md` is always created for compatible coding agents. Which agents read it
natively, which need an adapter, and the documentation behind each claim are in
[wiki/docs/AGENT_INTEGRATIONS.md](wiki/docs/AGENT_INTEGRATIONS.md).

### Managing Integrations

```bash
lliki integration status
lliki integration install claude --claude-hooks
lliki integration remove claude
```

`lliki integration` manages repository-local agent integrations
(`status`, `install`, `remove`; `hook` is an internal lifecycle hook invoked by
agent settings). `--claude-hooks` is opt-in, and `--json` is supported.

## All Commands

Run `lliki` for a read-only overview, `lliki --help` for the grouped command
list, and `lliki <command> --help` for options. Many commands accept
`--root ROOT` and support `--json`.

### Setup

| Command | Description |
| --- | --- |
| `lliki init` | Create or repair the wiki (`--default`, `--custom`, `--integrate`, `--agent`, `--readme`, `--dry-run`, `--yes` / `--non-interactive`) |
| `lliki update` | Safely update an existing wiki to the installed Lliki model |
| `lliki doctor` | Structural wiki health checks (`--strict`, `--stale`, `--json`) |
| `lliki cleanup` | Remove expired lliki-owned backups and abandoned temporary files (`--dry-run`, `--backups`, `--temporary`, `--retention-days`, `--json`) |

### Knowledge

| Command | Subcommands / forms | Description |
| --- | --- | --- |
| `lliki tasks` (`task`) | `new`, `counter [rebuild]`, `list`, `show`, `start`, `standby`, `block`, `resume`, `complete`, `reopen`, `cancel`, `evidence add\|list\|remove`; `-n` capture | Task lifecycle and index management |
| `lliki notes` (`note`) | `new`, `list`, `show`, `append`, `search`; `-n` capture | Capture and list notes in `wiki/notes/` |
| `lliki explore` (`exploratory`) | `new`, `list`; `-n` capture | Manage exploratory documents |
| `lliki sessions` | `import` | Copy a local agent session into private `wiki/raw/sessions/` |
| `lliki decisions` (`decision`) | `list`, `search`, `show`, `new` | Record and list architecture decisions |
| `lliki lessons` (`lesson`) | `list`, `search`, `show`, `new` | Record and list lessons learned |

### Maintain

| Command | Subcommands / forms | Description |
| --- | --- | --- |
| `lliki search` | `[QUERY]` with `--scope`, `--tag`, `--status`, `--revision-status`, `--include-private`, `--limit`, `--json` | Deterministic lexical search over repository knowledge |
| `lliki doc` | `stale`, `revision-needed`, `reviewed` | Mark an existing wiki document's validity in front matter |
| `lliki index` | `[folder]`, `--all`, `--check`, `--json` | Refresh generated folder indexes; `--check` is read-only |
| `lliki context` | `--task ID`, `--format markdown\|json`, `--max-tokens N`, `--include`, `--include-stale`, `--include-private`, `--evidence-content` | Show routing state or export task context |
| `lliki append` | `TARGET [TEXT] [--file F \| --stdin] [--heading H] [--level N]` | Append to an existing Markdown document below `wiki/` |

### Config

| Command | Subcommands / forms | Description |
| --- | --- | --- |
| `lliki config` | `path`, `init`, `show`, `validate`, `set` | Manage and validate user `config.json` |
| `lliki templates` | `export`, `validate`, `path`, `list`, `new`, `import`, `set-default`, `diff`, `sync` | Manage user and repository templates |
| `lliki integration` | `status`, `install`, `remove`, `hook` (internal) | Manage repository-local agent integrations |
| `lliki readme` | `update`, `remove` | Maintain the opt-in managed lliki section in `README.md` |
| `lliki prompt` | `list`, `show` | Show recommended LLM prompts and token estimates |
| `lliki version` | `--check`, `--contract`, `--json` | Show installed version, check PyPI, or print the extension contract version |

## Star History

[![Star History Chart](https://api.star-history.com/svg?repos=brunofbloq/lliki&type=Date)](https://star-history.com/#brunofbloq/lliki&Date)

## Development and Release

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
python -m compileall -q src
python -m pip wheel . --no-deps --wheel-dir dist
```

See [wiki/docs/DESIGN.md](wiki/docs/DESIGN.md) for architecture and update ownership.
See [wiki/docs/RELEASE_PROCESS.md](wiki/docs/RELEASE_PROCESS.md) for TestPyPI, Twine,
tagging, and PyPI release steps.

## Interactive Welcome

Running `lliki` or `lliki init` in an interactive terminal displays the Lliki
ASCII welcome; bare `lliki` additionally shows the common-command overview
panel. The banner is intentionally omitted from non-interactive runs, JSON
output, hooks, and CI. Set `LLIKI_NO_BANNER=1` to suppress it locally.

## Credits

Lliki was built as an optimization and production-oriented take on ideas from
these projects:

<p>
  <a href="https://llm-wiki.net/"><img src="assets/logos/llm-wiki.svg" alt="LLM Wiki logo" height="40"></a>
  &nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://github.com/othmanadi/planning-with-files"><img src="assets/logos/planning-with-files.png" alt="Planning with Files logo" height="40"></a>
</p>

- **[LLM Wiki](https://llm-wiki.net/)** — LLM-compiled, Markdown-native knowledge
  bases with provenance, agent workflows, and Obsidian compatibility.
- **[Planning with Files](https://github.com/othmanadi/planning-with-files)** —
  Markdown planning files that let AI coding agents resume work after context
  resets.
