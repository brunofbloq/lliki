# Command reference

Every `lliki` command, grouped as in `lliki --help --all`, with the forms and flags used most. Back to the [README](../../README.md).

- Use `lliki doc new "API"`, `lliki doc list`, `lliki doc show api`, `lliki doc append api-overview` and `lliki explore show experiment`.
- `task append` takes a task ID or full file name. Like `explore append` and `doc append`,
  it uses the same write path as `lliki append`, preserving Markdown, refusing empty
  input and always adding a requested heading, even when repeated. Use TEXT,
  `--file PATH` or `--stdin`, with optional `--heading`, `--level`, `--dry-run` and `--json`.
- Search with `lliki search --scope docs TERM`. Group searches still work.
- `lliki status --fix` refreshes folder indexes before validation. Plain `status` stays read-only.
- `lliki lessons sync` and `lliki task evidence refresh TASK-001` also work as
  `lliki learning sync` and `lliki task evidence capture TASK-001`.

## Command groups

Run `lliki` for the logo and the short status of the current work, `lliki --help` for the
everyday commands, `lliki --help --all` for every command, and
`lliki <command> --help` for options. Many commands accept
`--root ROOT` and support `--json` (compact single-line JSON; add `--pretty`
to indent it). Output flags `--json`, `--no-json` and `--pretty` work either
before or after a subcommand with the same precedence (for example
`lliki tasks --json list` and `lliki tasks list --json`). Spell long options in
full. Documented short flags such as `-n` still work.

From a subdirectory, project commands use the current initialized Git worktree root.
Outside Git they use the nearest ancestor (including the current directory)
with `wiki/wiki-index.md` or legacy `wiki/index.md`. Discovery stops at nested
Git boundaries. An explicit `--root` always wins, including `--root .`.
`init` targets the current worktree root or, outside Git, the current directory.
Use `init --root PATH` to choose another target. Global commands such as
`version` and `config show` work without a project.

The Git repository is always the one that contains the project root. Inherited
variables such as `GIT_DIR`, which Git sets in hooks, do not change it. In a hook,
lliki reads the index of the commit in progress when it belongs to the project's own
worktree, and otherwise the worktree's normal index. When there is no repository at or
above the root, lliki uses the one in `GIT_DIR` if its work tree (`GIT_WORK_TREE` or
`core.worktree`) contains the root, as with a bare "dotfiles" repository; `GIT_DIR`
alone is not enough. Commands you run through `task verify run`, `rerun` and `capture`
keep your environment. `task verify contrast` runs the check in a temporary checkout of
the old code, without these variables, so its Git commands use that checkout.

### Setup

| Command | Description |
| --- | --- |
| `lliki init` | Create or repair the wiki (`--default`, `--custom`, `--integrate`, `--agent`, `--readme`, `--dry-run`, `--yes` / `--non-interactive`, `--json`) |
| `lliki update` | Safely update an existing wiki to the installed lliki model |
| `lliki doctor` | Structural wiki health checks (`--strict`, `--stale`, `--json`) |
| `lliki status` | The short status of plain `lliki`, then validation: runs `doctor` and `index --check`; read-only unless `--fix` refreshes folder indexes first (`--strict`, `--json`) |
| `lliki cleanup` | Remove expired lliki-owned backups and abandoned temporary files (`--dry-run`, `--backups`, `--temporary`, `--retention-days`, `--json`) |

### Knowledge

| Command | Subcommands / forms | Description |
| --- | --- | --- |
| `lliki tasks` (`task`) | `new` / `-n` capture, `counter [rebuild]`, `list`, `show`, `start`, `standby`, `block`, `resume`, `complete`, `reopen`, `cancel`, `append`, `verify run\|status\|rerun\|contrast\|forget`, `summary`, `evidence add\|list\|remove\|capture\|refresh` | Task lifecycle and index management |
| `lliki notes` (`note`) | `new` / `-n` capture, `list`, `show`, `append`, `search` | Capture and list notes in `wiki/notes/` |
| `lliki explore` (`exploratory`) | `new` / `-n` capture, `list`, `show`, `append` | Manage exploratory documents |
| `lliki sessions` | `import` | Copy a local agent session into private `wiki/raw/sessions/` |
| `lliki decisions` (`decision`) | `list`, `search`, `show`, `new` | Record and list architecture decisions |
| `lliki lessons` (`lesson`) | `list`, `search`, `show`, `new`, `sync` | Record and list lessons learned |
| `lliki issues` (`issue`) | `list`, `show`, `new`, `resolve` | Record known issues and remove them when fixed |
| `lliki capture` | `-- COMMAND`, `list`, `show`, `record`, `drop` | Keep commands that failed until they pass or become a known issue |
| `lliki learning` | `sync [--dry-run] [--json]` | Reconcile this project’s approved lessons |

### Maintain

| Command | Subcommands / forms | Description |
| --- | --- | --- |
| `lliki search` | `[QUERY]` with `--scope`, `--tag`, `--status`, `--revision-status`, `--include-private`, `--limit`, `--json` | Deterministic lexical search over repository knowledge |
| `lliki doc` | `new` / `-n` capture, `list`, `show`, `append`, `stale`, `revision-needed`, `reviewed` | Create and read maintained docs, append text to any wiki document, or mark an existing wiki document's validity in front matter |
| `lliki context` | `--task ID`, `--format markdown\|json`, `--max-tokens N`, `--include`, `--include-stale`, `--include-private`, `--evidence-content`, `--include-instructions`, `--include-decision-text`, `--include-history`, `--session FILE`, `-b POINTER` | Show what is needed to continue the active task, or export task context |

The older names `lliki index` (`lliki status`, and `lliki status --fix` to refresh) and `lliki append`
(`lliki doc append`) still work with the same options, output, JSON and exit codes, and are not
listed by `lliki --help --all`; their own `--help` names the new form.

### Config

| Command | Subcommands / forms | Description |
| --- | --- | --- |
| `lliki config` | `path`, `init`, `show`, `validate`, `set` (all with `--json`) | Manage and validate user `config.json` |
| `lliki templates` | `export`, `validate`, `path`, `list`, `new`, `import`, `set-default`, `diff`, `sync` (all with `--json`) | Manage user and repository templates |
| `lliki integration` | `status`, `install`, `remove`, `hook` (internal) | Manage repository-local agent integrations |
| `lliki readme` | `update`, `remove` | Maintain the opt-in managed lliki section in `README.md` |
| `lliki prompt` | `list`, `show` | Show recommended LLM prompts and token estimates (`--json`) |
| `lliki version` | `--check`, `--contract`, `--json` | Show installed version (`--json`: version document), check PyPI, or print the extension contract version |

## Default setup

Running plain `lliki` answers "what now?". In a terminal it prints the logo, large from 78
columns and compact below that, then a short status that names no task: the recorded checks
that failed or are outdated and the next command. The task named in the scratchpad can be out
of date at that moment, so its id and title are not shown:

```text
lliki 1.5.0
Checks: 2 recorded, 1 failed or outdated
  2  outdated  python -m unittest tests.test_parser
Next: lliki task verify rerun
  It asks before it runs the stored commands. Without a terminal or in agent mode, read them with `lliki task verify status`, then add --yes.
```

When the output is not a terminal, as in a pipe or an agent, the same status is printed
without the logo. `LLIKI_NO_BANNER=1` turns the logo off in a terminal too. Of a private task
only the number and state of its checks are shown, without their commands; a `private` value
that is not clearly false counts as private.

The command after `Next:` runs as printed; words in capitals are placeholders. `Next:` is
`lliki context` when all checks are valid, when they cannot be read, and for a planned,
standby or blocked task; it never holds a task id and never names `lliki task complete`.
Below the status, in every case, come exactly four commands, one per line:

```text
lliki context      pick up the work
lliki search TEXT  find something in the wiki
lliki task         list, start and finish tasks
lliki notes        capture and list notes

Run `lliki --help` for the everyday commands.
```

`TEXT` stands for a word to look for: `lliki search` without one exits 2. The other three run
without an argument.

It writes nothing, runs no check, stays offline and always exits 0, also without a wiki,
without Git or before the first commit. It has no JSON form, so `LLIKI_AGENT=1` prints the
same text; scripts use `lliki task verify status --json`. See DEC-078, which replaces this
part of DEC-069.

At any question Ctrl+D cancels like Ctrl+C: `Cancelled.` on standard error, exit 130, and no
file is written and no stored command run. Text without Enter followed by Ctrl+D is a cancel
too, never the default answer; a piped answer without a final line break still works. A
question about an existing managed file (`lliki init`, `lliki templates sync`) comes before
the first write. Where lliki reads free text to its end on purpose, Ctrl+D ends the text and
does not cancel: `lliki notes new` and the other creation commands without content or
`--template`, `lliki doc append` and the task, exploratory and notes append commands on a terminal,
and `lliki templates new --paste`; an empty text is refused with exit 2. The `Title:` and
section questions of `task new --template` and its siblings are questions: an empty one is
blank and Ctrl+D cancels.

`lliki --help` lists the eight everyday commands: `init`, `update`, `integration`,
`tasks`, `context`, `capture`, `search` and `status`. `lliki --help --all` lists every
command in groups (Setup, Knowledge, Maintain, Config) with its aliases inline, and
`lliki <command> --help` shows the details of one command.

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
an operation lliki refuses as unsafe; repeating it changes nothing.

For agents and scripts, `LLIKI_NO_INPUT=1` (and `--non-interactive` on the
prompt-capable commands) is a guard: any command that would prompt exits `2`
with a concise message naming the input to pass, writes nothing and never reads
the terminal. Explicit input (inline text, `--file`, `--stdin`) still works: a
pipe or redirect is read, while an explicit `--stdin` (or `--file -` on
`notes append`) whose stdin is a terminal exits `2` like a prompt instead of
waiting for end-of-input. On a terminal, `lliki init` without
`--yes`/`--non-interactive` fails fast under the guard; pass one of those flags
explicitly. The managed agent guidance sets out the same rule. `LLIKI_AGENT=1`
enables this guard together with the compact JSON default for commands that
accept `--json`; see
[CONFIGURATION.md](CONFIGURATION.md#agent-output-profile-lliki_agent1).

## Examples and CI

- [`wiki/docs/examples/minimal-repo`](examples/minimal-repo): a tiny initialized
  repository to try `lliki init --non-interactive` and `lliki status --strict`.
- [`wiki/docs/examples/github-actions/lliki-validate.yml`](examples/github-actions/lliki-validate.yml):
  a copyable GitHub Actions workflow that validates a wiki read-only with
  `lliki status --strict`.

## Token-free commands

```bash
lliki doctor
lliki context
lliki status
lliki tasks          # the task list (read-only; `lliki status --fix` refreshes the index)
lliki update
lliki templates diff
```

Content creation needs no LLM either:

```bash
lliki task new "Implement API"
lliki notes new "Toradex modem experiment"
lliki explore new "Authentication alternatives"
lliki notes list
lliki search --scope notes modem
lliki doc new "API overview" --tag api
lliki doc list --public --tag api --limit 5 --json
lliki doc show api-overview
lliki explore show experiment
lliki doc append api-overview --heading Changes --file changes.md
lliki explore append experiment --file results.md
lliki task append TASK-001 --file results.md
```

`new` and `-n` are the same creation command for notes, tasks and exploratory
documents, with the same input sources, options and configured privacy, prefix,
template and index defaults. Maintained docs accept both `lliki doc -n` and
`lliki doc new`. There is no separate legacy `new` behavior: `new` allocates ids
from the configured task prefix (default `TASK`), follows
`documents.<type>` configuration, and `note new` is private by default like
`note -n`.

Use `lliki task new "Title" --start` or `lliki task -n "Title" --start` to create
a task and make it active. If another task owns the scratchpad, run
`lliki task standby` first. A failed start check leaves no new task. If the
start fails after creation, retry with `lliki task start <id>`.
`--json` adds the lifecycle result under `start`. With `--dry-run` both
operations are previews.

## LLIKI maintenance loop

Edit ordinary wiki Markdown directly under repository rules; use the `lliki`
CLI for IDs, records, locks, indexes and validation:

```bash
lliki task -n "Title" --start                    # create and activate a task
lliki context --task <id> --format json          # deterministic context export
lliki doc -n "Title"                             # maintained doc in wiki/docs
lliki decisions new --title "..."                # decision; also: lliki lessons new --title "..."
lliki doc append TASK-... --heading Result --file result.md   # concise task result
lliki task complete --json                       # complete, and write the completion evidence
lliki task complete --result "Fixed the parser." --validation "Ran the unit tests." --json
lliki status --strict --json                     # short status, structural, index and link validation
```

`task complete` can record the concise `Result` and `Validation` summaries in
the same command with `--result TEXT`/`--result-file FILE` and
`--validation TEXT`/`--validation-file FILE`; without those options it
records the status and the completion evidence. Empty or missing sections are filled or
appended as `## Result` / `## Validation`; a section that already has different
content is refused (exit 1, `summary-conflict`) instead of being overwritten,
and missing or invalid files exit 2. `--dry-run` previews the same actions
without writing, and `--json` adds a `summary` object only when a summary
option is supplied.

Run with `LLIKI_NO_INPUT=1` (or `--non-interactive`) in scripts and
non-interactive agents; `--json` output is compact. `LLIKI_AGENT=1` turns on
both defaults for a whole shell: the non-interactive guard plus compact JSON on
every command that accepts `--json` (pass `--no-json` for human output or
`--pretty` to indent). The same loop is available
as `lliki prompt show maintenance-loop` and is included in the managed agent
contract templates (`AGENTS.md`, `CLAUDE.md`, `.hermes.md`).

## Bare categories show the list

`lliki notes`, `lliki tasks`, `lliki explore`, `lliki decisions` and `lliki lessons`
(and their aliases `note`, `task`, `exploratory`, `decision`, `lesson`) with no
subcommand and no `-n`/`--file`/`--stdin` print the same list as `list`.
Use `lliki <command> --help` for usage. Bare categories are read-only,
`--json` returns the existing list format, and `--limit`/`--brief` work as on
`list` (see [Brief and limited list output](#brief-and-limited-list-output)).
A missing wiki folder is an error (`run lliki init/update first`, exit 2).

> **Changed:** a bare `lliki tasks` no longer refreshes `wiki/tasks/tasks-index.md`.
> Refresh it explicitly with `lliki status --fix`; creating a task with `-n` still
> refreshes the index.

`lliki explore list` lists `wiki/exploratory/` with the same conventions as
`lliki notes list`: file name, creation date and title per line, `[private]`
marking, a count footer, `--tag`, `--private`/`--public` and `--json`; it reads
the folder, so non-indexed documents are listed too, and generated indexes,
backups and temporary files are skipped.

## List notes

`lliki notes list` (also `lliki notes` or `lliki note`) lists every note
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
lliki notes list --limit 10 --brief           # compact fields, at most 10 notes after filters
lliki notes list --json                       # schema_version 1: count, notes[], filter, location
lliki notes show battery-analysis.md          # the listed file name works as the note name
```

```text
battery-analysis.md  2026-12-18  Battery analysis
meeting-notes.md     2026-12-20  Meeting notes [private]
2 note(s) in wiki/notes/
```

## Brief and limited list output

`--limit N` and `--brief` are additive options on the list commands for
`tasks`, `notes`, `explore`, `decisions` and `lessons`, with or without the
`list` subcommand (the bare category commands accept them too). They never
change existing filters, ordering or the default output unless one of them is
used.

- `--limit N` keeps at most `N` items **after** the existing filters and
  deterministic order. `N` must be a non-negative integer; `0` means all
  items. A negative value exits 2 with `--limit must be 0 (all) or positive`
  and a non-integer is a usage error (exit 2). When items are left out, the
  text footer appends `(showing N; use --limit 0 for all)`. In `--json` output
  `tasks`, `notes` and `explore` add `returned` and `truncated` to the existing
  envelope when `--limit` is supplied, keeping `count` as the filtered total;
  `decisions` and `lessons` already report those keys.
- `--brief` reduces every item to stable compact fields in both text and JSON,
  keeping the same envelope, array keys and count footer:

  | command | brief item fields |
  | --- | --- |
  | `tasks` | `id`, `status`, `title`, `path` |
  | `notes`, `explore` | `path`, `created`, `title` |
  | `decisions` | `id`, `date`, `status`, `title` |
  | `lessons` | `id`, `date`, `title` |

  Text output prints those fields on one line per item without the default
  column padding, flags or reasons. `--brief` does not add or rename any JSON
  envelope key. Without `--brief` the default text and `--json` item shapes
  are unchanged.

```bash
lliki tasks list --status active --limit 5
lliki notes list --brief --limit 10
lliki explore list --brief --json
lliki decisions list --status accepted --brief --json
lliki lessons --brief --limit 3
```

## Capture notes, tasks, explorations and maintained docs

`-n` (and `new` for notes, tasks and exploratory documents) creates a complete
Markdown document in one command, with no title or file name needed:

```bash
lliki note -n "Investigate memory allocation"
lliki note new "# Battery Research ... multiline Markdown"
lliki note -n --file research.md          # or: cat research.md | lliki note -n --stdin
lliki note -n "# Meeting" --template meeting
lliki task -n "# Fix parser" --template bug --priority high
lliki task new --template bug             # interactive: title, then one prompt per section
lliki task -n "# Implement API" --prefix FEAT --filename custom-task.md
lliki exploratory -n "# Investigate semantic search"
lliki doc -n "# CAN architecture"
lliki doc -n --file design.md
lliki search architecture --scope docs
lliki doc append wiki/docs/can-architecture.md "Bus topology"
```

- `new` (notes, tasks and exploratory documents) and `-n` use the same creation
  engine, options and defaults (inline positional text, `--title`,
  `--template`, `--tag`, `--filename`,
  `--index`/`--no-index`, `--private`/`--public`, `--dry-run`, `--json`, and
  for tasks `--priority`/`--prefix`). Content comes from inline positional
  text, `--file`, `--stdin`, or multiline terminal input when no content is
  supplied on a TTY. Piped stdin is used only with an explicit `--stdin`; a
  non-TTY without content is refused. Under the non-interactive guard an
  explicit `--stdin` whose stdin is a terminal is refused too (pipe the content
  or pass inline text/`--file`). Content is stored as UTF-8 with its
  Markdown intact (BOM dropped, CRLF normalized).
- Title: `--title`, else the first `# H1` outside fenced code, else the
  front-matter title of supplied content, else the `--filename` stem (or the
  `--file` name), else the first text line, else a generated name. When the
  title is inferred from the first content line (an H1 or a plain first line),
  that line is removed from the body consistently whether or not it began with
  `#`; the template or front matter renders the title. If the line would be
  truncated or rewritten for the title (for example a long first line cut at a
  word), the full original line stays in the body instead. An explicit
  `--title` keeps the supplied content as written.
- With an explicit `--template NAME` and no content in a terminal, lliki asks
  for the title first (unless `--title` was given), then uses one plain-text
  line prompt per template section heading (front matter and the `{title}`
  heading are skipped); an empty answer leaves that section blank. Content
  supplied via text, `--file` or `--stdin` never prompts and renders the
  template as usual. A template with no usable section headings, and any
  configured or built-in default template used without `--template`, keep the
  single multiline raw-Markdown terminal prompt; section prompts require an
  explicit `--template`. Without content on a non-TTY such a run is refused
  like any other no-content creation and never reads piped stdin.
- Non-interactive guard: with `LLIKI_NO_INPUT=1`, `LLIKI_AGENT=1` or
  `--non-interactive`, a creation command that would prompt (a bare
  `-n`/`new`, or an explicit `--template` without content) exits `2` with an
  actionable message instead of reading the terminal. Supplying text, `--file`
  or piped `--stdin` always works and never prompts; an explicit `--stdin` on a
  terminal is refused instead of blocking until end-of-input.
- File names follow `documents.<type>.filename_pattern` (`{date}-{slug}.md`
  for notes, `{id}-{slug}.md` for tasks, `{slug}.md` for exploratory and docs) or
  `--filename`. An existing file is never overwritten; the conflict is
  reported. `--dry-run` shows the result and writes nothing; `--json` is
  machine-readable.
- Notes are private by default: front matter `private: true`, a local
  `.git/info/exclude` entry (no tracked file is touched), and they never appear
  in generated indexes. `--index` shares and lists the note (not private).
  `lliki doctor` warns about private documents Git already tracks; it never
  untracks them.
- Only notes and `wiki/raw/` can be private. Tasks, exploratory documents and
  maintained docs are shared and indexed automatically (`--no-index` skips the
  refresh). For them, `--private`, `private: true` in the configuration, and a
  private front matter in the text or template are refused before
  anything is written; `--public` overrides the configuration and the text.
  Files that an older version made private stay protected: lliki writes at most
  the id of such a task in shared files. `lliki doctor` says how to share the
  file or move its text to a note.
- A `private` key means shared only with the value `false`, `no`, `off` or `0`, in any
  case, with or without quotes or a comment. Every other value, also an empty one, is
  private. All commands read it in this way.
- Text whose front matter is private is appended only to a private file that Git
  ignores. For a shared, tracked or not ignored file, every append command exits 2 and
  writes nothing. It does the same when Git cannot answer. Only without
  any `.git` at or above the file does its front matter decide. Remove that front matter to share the text on
  purpose. A note created from such text stays private, whatever the configuration says.
- Maintained docs go in `wiki/docs/`. Configure `documents.docs` or add
  templates in `wiki/templates/docs/`. The default template leaves review
  status unspecified. `--private --index` is refused for notes too.
- Task ids are `PREFIX-NNN` (default `TASK-001`). One counter is shared by all
  prefixes, allocated under a lock from `.git/lliki/task-counter.json`; outside
  a Git repository root the next number is derived from existing tasks.
  Existing ids such as `LLIKI-054` stay valid and are never renamed (the next
  new task is `TASK-055`). `lliki tasks counter` shows the counter and reports
  duplicate ids; `lliki tasks counter rebuild` recomputes it (it may lower it).

## Decisions and lessons

`lliki decisions` and `lliki lessons` (aliases `decision`, `lesson`) read and
extend `wiki/decisions.md` and `wiki/lessons_learned.md`:

```bash
lliki decisions                                  # the list (id, date, status, title)
lliki decisions list --status accepted --limit 10 [--brief] [--json]
lliki decisions search "file lock"                       # individual matching entries
lliki search --scope decisions "file lock" [--limit N] [--json]   # one hit for the decisions file
lliki decisions show DEC-012                     # print one entry (also: 12)
lliki decisions new --title "Use a file lock" --context "Two writers" \
    --options "No lock" --options "File lock" --decision "File lock" \
    --consequences "Slightly slower" --evidence "tests/test_records.py" --task LLIKI-095
lliki lessons new --title "Windows pipes need UTF-8" --observed "..." --root-cause "..." \
    --resolution "..." --prevention "..." --evidence "..." --task LLIKI-095
lliki lessons new --title "Pipes drop UTF-8" --type pitfall --observed "..."
lliki lessons list --type "confirmed behaviour" [--json]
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
- Lessons take an optional `--type`: `pitfall`, `failed approach` or `confirmed
  behaviour` (hyphens, underscores and US spelling are accepted). It is written
  as a `- **Type:**` bullet after the standard fields. Untyped lessons stay valid;
  `lessons list --type` keeps one type and leaves untyped entries out, and the
  JSON gives each typed lesson a `type` key (untyped lessons have no key). An unknown type is
  refused with exit 2 and nothing is written.
- The id is the highest existing number plus one (three digits minimum), found
  under the file lock together with the write, so concurrent calls get distinct
  ids. Gaps and out-of-order entries are fine, ids are never reused, text inside
  HTML comments (the commented template) and fenced code is ignored, existing
  entries are never rewritten and no index is refreshed. `--dry-run` shows the
  exact entry and the id that would be assigned.
- `list`, `search` and `show` are read-only. `list` is sorted by numeric id.
- In `search`, an entry whose Status begins with `Superseded` without `in part`,
  `partly` or `partially` (as whole words) is marked: the text adds
  `[superseded by DEC-nnn]` to its heading, and the JSON keeps `status` and
  adds `superseded_by` with the run of ids after `by` — plain, `[[wiki link]]`
  or `[text](target)`, joined by a comma, `and`, `&` or `/`, self-references
  dropped; empty when none survive, e.g. a Status that names no id after `by`.
  The same rule decides ranking in `context`.
- `lliki doctor` warns about repeated numeric IDs within each log and lists
  the file and heading lines. It ignores commented and fenced examples. Empty
  logs are valid. Unclosed comments or code fences make the scan incomplete.
  Warnings cause `doctor --strict` to exit 2. Doctor never edits the logs.
- `decision-supersession-unmarked` warns when an entry says it `supersedes` or
  `replaces` another decision whose Status does not say "superseded", including
  a partial replacement such as `Partly supersedes DEC-001`. It is a heuristic
  over the text and stays silent when in doubt: only the statement forms count
  (not `supersede`, `replacing` or `replace`), and a claim needs an allowed
  subject in a main clause: the clause begins with the verb (with optional
  adverbs), or its subject is `it`, `this`/`the` plus at most two words, a
  rejected/proposed/old subject being silent, or one decision id, with no
  negation or limiting word belonging to the verb. Conditions, questions, option
  labels, a subordinate clause and an ambiguous subject are silent; the
  `Options considered` field is not read. `replaces` needs the decision id as
  its direct object (`replaces DEC-001`, `replaces parts (...) of DEC-001`). A
  target must be in the same paragraph or list item; fenced code and HTML
  comments are not read, an id in inline code counts, and a verb inside inline
  code does not. `nowhere` directly after the target is silent, as are an option
  label (`Alternative:`) and an inverted condition (`Should this decision pass,
  ...`). An id before the verb is credited to that decision (`DEC-003 supersedes
  DEC-001` is credited to DEC-003); otherwise to the entry that holds the
  sentence. A Status that `lliki search` shows as replaced is never reported,
  and a partial mark such as `Accepted; partly superseded by DEC-002` stays
  accepted. This is a hint from the wording, made for statements such as `this
  decision replaces DEC-001` and `supersedes DEC-001`; a sentence it misses or
  marks wrongly is possible: this is not a language model.
- Prefer `decisions new` / `lessons new` over `lliki doc append decision|lesson`
  (`lliki append decision|lesson` is the older name), which still works (see below).

### Sharing lessons

Lessons remain local by default. After [configuring the authorized folder
and project](CONFIGURATION.md#optional-shared-learning), review and generalize
the title, observation, cause, resolution and prevention. Obtain owner
approval for that scope. Remove paths, credentials, private information and
raw evidence. Reference checks cannot detect all secrets.

```bash
lliki lesson new --title "Avoid blocking DMA callbacks" --share-learning \
  --observed "Samples were missed" --root-cause "Blocking in the callback" \
  --resolution "Queue work for a worker" --prevention "Measure callback latency"
lliki learning sync
lliki learning sync --json   # ok, dry_run, changed, changed_paths, path, warnings
```

`--share-learning` persists the optional bullet `- **Share learning:** true`
even if sharing is currently disabled. Unmarked entries remain local.
Every successful lesson write, including `append lesson` and append to the
lesson log, refreshes the configured project's complete Markdown snapshot.
A projection failure leaves the local lesson saved and reports a warning
on stderr or in JSON `warnings`. Correct the problem and run `lliki learning
sync` instead of recording the lesson again. Explicit sync exits 2 on
failure or absent configuration. Dry runs skip projection entirely.

For a reviewed manual edit, add or remove the marker and run `lliki learning
sync`. Withdraw a lesson by removing its marker while keeping its local ID.
Withdrawal cannot erase external copies. Empty or damaged source files,
private logs, conflicting IDs, unclosed examples and invalid destinations
require owner review. Keep marked entries in the standard bullet format.
Use generalized prose without fenced examples, slash characters, wiki links,
or credential assignments. Evidence and related tasks remain local.

An authorized reader can search the folder directly, for example with
`rg -n DMA ~/lliki-learning`. Cite the project and lesson ID from the
[shared snapshot](../../EXTENSIONS.md#47-shared-learning-snapshot-v1), check
applicability locally and treat historical text as evidence only. Use existing
review workflows for skill proposals with their scope and supporting IDs.
Global changes require explicit approval. Lliki never modifies skills to
apply a lesson or automatically commits or pushes the snapshot. See the
recorded [receiving-agent exercise](TRIAL_EVIDENCE.md).

## Append to a wiki document

```bash
lliki doc append wiki/notes/idea.md "One more thought"   # a path below wiki/
lliki doc append battery-analysis --file more.md         # a note name, like `notes show`
lliki doc append LLIKI-070 --stdin --heading "Result"    # a task id; adds '## Result' first
lliki doc append auth-alternatives "text" --heading "Update" --level 3   # '### Update'
lliki doc append wiki/docs/architecture.md "text" --dry-run [--json]
```

`lliki doc append <target> [TEXT] [--file F | --stdin] [--heading H [--level N]]`
adds text to the end of an **existing** Markdown file below `wiki/`. It accepts every target
of `lliki append` (the older name of the same operation, kept with the same options, output,
JSON and exit codes): a repository-relative path or a short name (a task id such as
`TASK-001`, a note, exploratory or document name, a document in `wiki/docs`, or `decision` /
`lesson` for a record entry). A task ID requires an exact match, and the path of any file
always works.

A short name is resolved by the doc rule, which is stricter than the rule of `lliki append`
(that command keeps its own):

- an exact name in `wiki/docs/` wins over matches elsewhere that are only a part of a name;
- it is refused, naming the candidates and writing nothing (exit 2), when two matches are
  exact (for example in `wiki/docs/` and in `wiki/notes/`), when all matches are partial and
  lie in different folders (also when two are in `wiki/docs/`), and when `wiki/docs/` has only
  a partial match while the exact match lies elsewhere;
- one partial match in `wiki/docs/` counts when nothing else matches;
- the words `decision` and `lesson` (and their aliases) count as exact names of the record
  logs: with any document that matches the word, `doc append` refuses it and names the
  document and the log; with none, it writes the record entry. `decision.md` and `lesson.md` are
  treated like those words, so loose text is refused; `decisions.md` is the log's own name and
  keeps the behaviour of `lliki append decisions.md`;
- an ID-like name (`TASK-001`, `DEC-004`) only matches inside `wiki/docs/` by part of a name, so
  a document `DEC-004-storage` in `wiki/docs/` answers `doc append DEC-004`, while the task
  `TASK-001` with a document `TASK-001-design` in `wiki/docs/` is refused, naming both;
- a symlink in `wiki/docs/` whose name matches is refused and named; a task file that cannot be
  read blocks only an ID-like name and is named with its relative path;
- a refusal does not name a private note: it says `and 1 private note (give its path to write
  there)` (two or more: `and 2 private notes (give their paths to write there)`).

An unambiguous name that matches only in `wiki/docs/` (whole or in part) writes to the same
file as before. The existing content is preserved byte for
byte and exactly one blank line separates it from the new text; `updated:` in the
front matter is refreshed only if the file already has it. TEXT may be omitted only
with `--file`/`--stdin` (or typed in an interactive terminal). With
`LLIKI_NO_INPUT=1` or `--non-interactive`, omitted TEXT without
`--file`/`--stdin` fails fast instead of reading the terminal, and an explicit
`--stdin` whose stdin is a terminal fails fast too (a pipe still works).

Refused, with nothing changed (exit 2): paths outside `wiki/`, symlinks and
junctions, files that are not Markdown, binary or not UTF-8, generated indexes
(`*-index.md`), `wiki/raw/`, private text against a shared or tracked target, files that end
inside a `lliki:managed` / `lliki:generated` region, and files that do not exist (append
never creates one).

`lliki doc append decision|lesson` (and the older `lliki append decision|lesson`): the entry
(beginning with `## `) arrives on stdin or `--file`; a heading without an id receives the next
`DEC-nnn` / `LL-nnn`, an id that already exists in the file is refused, any other
id is accepted as written. `lliki notes append` shares the same write path; its
`--file -` reads the note text from stdin, and under the non-interactive guard
a terminal stdin is refused instead of waiting.

## Import a local agent session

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

## Search knowledge and mark it stale

```bash
lliki search "authentication" [--scope tasks] [--tag firmware] [--status active] [--json]
lliki search --revision-status stale
lliki doc stale wiki/docs/architecture.md --reason "Architecture changed"
lliki doc revision-needed wiki/docs/api.md
lliki doc reviewed wiki/docs/architecture.md
lliki status [--json]             # read-only: exit 1 if an index is stale or a link is broken
lliki doctor --stale
```

Search is deterministic and lexical (no AI, no index files): title, id and tag
matches outrank body matches, and every result shows its snippet and revision
state. A snippet in the decisions or lessons log anchors on an entry still in
force; a quote that can only come from a replaced entry is marked `SUPERSEDED`
and names its replacement (also in `--json`). Private documents are hidden
unless `--include-private`. `lliki doc`
records `revision_status`, `revision_reason` and `last_reviewed` in front
matter without touching content or other metadata; documents without those
fields are "unspecified", never "reviewed". Details, exit codes and JSON shapes:
`wiki/docs/KNOWLEDGE_SEARCH.md`.

Without a wiki, `lliki search`, `context`, `task list` and `task counter` still
exit 0 but warn that nothing was read: on stderr, and in `warnings` with
`--json`. For the plain `lliki context` view this notice is always on
stderr; its `warnings` key is about the state of the task only. `task list` and `task counter` also warn when only
`wiki/tasks` is missing.

### Validation hints

`lliki doctor --json` adds an actionable `hint` to every reported issue and,
where one command repairs it, `fix_command` (for example `lliki index docs`,
`git rm --cached wiki/notes/secret.md`, `lliki update` or
`lliki doc reviewed wiki/docs/architecture.md`); manual issues keep the `hint`
only. The `hint` text names the new form where it repairs the same thing: `lliki status --fix`
for a folder index, and `lliki doc append` for an append entry. `fix_command` keeps its value,
so existing scripts and integrations run unchanged, and `lliki index docs` still repairs its
finding. `lliki index --check --json` (older name; `lliki status --json` nests the same report)
adds a top-level `hints` array with one object per missing or stale index and per broken link
(`code`, `path`, `hint` and, for index fixes, `fix_command`). Hints are additive: existing
report keys, issue codes, read-only behavior and exit codes are unchanged
(`doctor --strict` still exits `2` on warnings), and the non-JSON output
appends the hint after the existing line.

### Short status and combined validation

`lliki status` shows the current state in one call: the short status of plain `lliki` (the
recorded checks that failed or are outdated with their number, state and command, a passed
check that says it was skipped, and `Next:`; never the task id or title), then the validation
of the wiki and its indexes as `lliki doctor` and `lliki index --check` do it. Without `--fix`
it is strictly read-only: no file, index, cache or state write and no lock. `lliki check` is the
older name of the same command, without a warning, and `lliki index` is the older name of
`lliki status` (`--check`) and `lliki status --fix` (refresh).

The three `status` commands have one job each: `lliki status` validates the wiki and its
indexes; `lliki task verify status` lists the recorded checks of one task and whether each still
holds; `lliki integration status` shows the installed agent contract files of this repository.

```bash
lliki status --fix          # refresh folder indexes, then report remaining problems
lliki status                # short status, then doctor plus index --check
lliki status --strict       # doctor warnings fail too
lliki status --json         # one combined structured result
```

`lliki status --fix` refreshes every folder index first and then validates, so it exits `1`
or `2` while other problems remain; `lliki index` (the older name) exits `0` after a good
refresh, whatever the doctor report says. The exit code of `status` speaks about the wiki only:
`0` when the doctor report and the index check pass
(doctor warnings alone pass without `--strict`), `1` when only the index check
fails (missing/stale index or broken knowledge link), `2` when the doctor
report fails (errors, or warnings under `--strict`; doctor takes precedence)
or on a usage/environment error. A recorded check that failed, is outdated or passed with a
"skipped" mark is listed and does not change the exit code; the text then says that the exit
code covers only the wiki, because `--strict` in CI is about the wiki and recorded checks exist
on one machine only. A wiki where both pass takes one line (`Wiki: 0 errors, 0 warnings;
indexes are current; no broken knowledge links.`), with the number of doctor warnings and
`lliki doctor` to list them; when a list is cut, a line gives the number left out and the
command that shows all (`lliki doctor`, `lliki index --check`). In a folder without a wiki folder
the text gives one instruction, `lliki init` (not the doctor's `lliki update` hints); the exit
code (2) and the JSON stay. A wiki folder without its index keeps the issue list, which names the
missing file, and the short status says `wiki/wiki-index.md is missing.` and `Next: lliki update`:
the doctor hint says the same, and `lliki update` restores the managed file without a question,
while `lliki init` asks on a terminal (a folder without a `wiki/` folder still says
`No lliki wiki in this folder.` and `Next: lliki init`). A generated region with damaged markers
stops `status`, `status --fix` and `index` with an error that names the index file in it to repair
first (for example `wiki/notes/notes-index.md`); nothing is changed. The same holds for every command and every Markdown file:
a damaged marker of lliki stops the command before its first write, and the message names the lines and the repair. `--json` returns one compact
document with `schema_version`, `root`, `ok`, `doctor`, `index` and `short_status` (the text
lines of the short status). The nested `index` is the standalone `index --check --json` report
without its `schema_version`; the nested `doctor` carries only `ok`, `issues` and `summary`
(plus `strict` with `--strict`), so the standalone `root`, `schema_version` and `inspection`
fields are omitted. On failure stderr carries the existing structured error object
(`doctor-errors`, `doctor-strict-warnings` or `index-stale`), and the hints described above are
included. The standalone `lliki doctor` and `lliki index --check` commands and their exit
codes/schemas are unchanged; `lliki index` keeps its output, JSON and exit codes as the older
name of `lliki status`.

## Continue interrupted work: context, lifecycle and evidence

```bash
lliki context --task TASK-042 --format markdown > context.md   # portable, deterministic export
lliki context --task TASK-042 --max-tokens 4000 --format json
lliki task list --status active
lliki task list --limit 10 --brief                              # bounded compact list
lliki task start TASK-042
lliki task standby --reason "Agent stopped unexpectedly"        # id optional: the active task
lliki task resume TASK-042                                      # restores the saved handover
lliki task resume TASK-042 --from-worktree ../lliki-b           # explicit takeover of another worktree's unsaved scratchpad
lliki task complete                                             # records the status and the completion evidence
lliki task complete --result "Fixed the parser." --validation "Ran 865 tests."  # decision + concise summaries
lliki task evidence add TASK-042 wiki/raw/tests/results.log --type validation --shared
lliki task evidence list TASK-042
lliki task complete --not-verified "Windows"                    # says what was not checked
lliki task evidence capture TASK-042 --base main --commit HEAD  # writes the evidence again, for these commits
lliki task verify run TASK-042 -- python -m unittest tests.test_auth   # record a check
lliki task verify status TASK-042                                      # does the result still hold? runs nothing
lliki task verify rerun TASK-042 --yes                                 # repeat the checks that are not valid
```

Recorded checks are described in [VERIFY.md](VERIFY.md). Give `verify run` the test command
itself: a pipe or `|| true` can hide a failure. `task verify run`, `status`,
`rerun` and `contrast`, and `task summary`, take the id as optional:

```bash
lliki task verify run -- python -m unittest tests.test_auth   # the active task
lliki task verify run --for 2 -- python -m unittest tests.test_auth   # linked by you to acceptance criterion 2
lliki task verify rerun                                       # its checks that are not valid
lliki task summary
```

Without an id they use the task that this worktree's scratchpad names, and print its
name on stderr (with `--json` it is in `task`). When the scratchpad names no task, or
more than one, they stop with exit 2 and list the tasks marked active; the status alone
never selects one. They also stop when that task is completed or cancelled, and print the
form with its id, which still works. A check number needs the id: `lliki task verify rerun TASK-042 1`.
`task verify forget` always needs it.

```bash
lliki task summary TASK-042                         # Markdown for the reviewer: only the work of the task; runs nothing
lliki task summary TASK-042 --since 3b1c0de84a55    # only what changed after this commit
lliki task verify contrast TASK-042 --yes           # do the new tests fail on the old code?
```

See [CHANGE_SUMMARY.md](CHANGE_SUMMARY.md).

### Known issues

```bash
lliki issues                                        # list
lliki issues new --title "Login fails with accents" --reproduce "log in as Zoë" --found-in TASK-042
lliki task new --from-issue KI-003                  # the task that fixes it; each links to the other
lliki issues resolve KI-003 --task TASK-050         # records the fix in the task, removes the entry
```

The list is `wiki/tasks/known-issues.md`, which Git tracks: never put a security
hole or a secret in it. `new` needs `--reproduce`, so the list holds only confirmed
problems. An issue stays listed while a task works on it; `lliki task complete`
reminds you to resolve it. `resolve` warns when the task has no valid recorded
check, and does not decide whether the fix works. Two branches can still pick the
same number: `lliki doctor` reports it after the merge. Linked worktrees on the
same machine do not.

### Captured failures

```bash
lliki capture -- npm test                           # keep it if it fails; returns its exit code
lliki capture                                       # failing, or passed later, in every worktree of the clone
lliki issues new --title "Tests need a lockfile" --from-capture 3
```

See [CAPTURE.md](CAPTURE.md).

`lliki context --task` prints the task, the documents it links to, ranked
decisions, lessons and docs, evidence references and provenance paths in
Markdown or JSON, within an estimated token budget (`chars / 4`). The budget
resolves as `--max-tokens`, then `LLIKI_CONTEXT_MAX_TOKENS`, then
`context.max_tokens` in config, then the built-in 6000 (`0` = unlimited).
`LLIKI_AGENT=1` keeps this precedence and default budget, and only defaults the
export format to compact JSON (`--format markdown` overrides). Stale
documents are left out unless requested, revision-needed ones carry a warning,
and private content is excluded by default. The export is deterministic, so
any coding agent gets the same selection from the same repository.

Task context reports missing local file links in Markdown and JSON `warnings`.
It skips ambiguous targets, code examples and external links.

The default export is short and names what it leaves out (DEC-079):
`AGENTS.md` and `CLAUDE.md` are named, not copied (`--include-instructions`
copies their text); each current decision is its id, status, date, title and
decision sentence with the `lliki decisions show` command for the full text
(`--include-decision-text` exports the whole entry; a replaced decision keeps
its one-line mark); a history-only section of the task is skipped and named in
one line and in `skipped_sections` (`--include-history` keeps it). The rule for
a history heading is in [TASK_CONTINUITY.md](TASK_CONTINUITY.md). Every printed
command runs as copied in the folder where the export was made.

When notes in `wiki/notes` match the task but the ranked selection (which walks
the `docs` scope) never considered them, one `warnings` notice says so: it names
up to three matching notes (a `stale` one carries that label), counts the rest,
and ends with the commands that
reach them. A note
matches only on its own title, tags and headings — never its body, path or
folder, so nothing about the folder name can match every note — and task tags
go through the same common-word list as the title, so everyday words alone
never trigger it. Notes already linked or included do not count. The commands
work when copied exactly as printed: one `lliki search` with `--limit 0` that
finds every named note and
the export with their real `--include` paths; when no single search can find
them all, only the export command is printed, and with `--include-private` both
commands carry the flag. No note is exported by the notice and no ranking
changes. Without `--include-private` a private note is never revealed: not by
title, path or a count that includes it.

For resuming a task, `--include-private` adds a JSON `resume` object for the
selected task: `source` is `scratchpad` when the active scratchpad names that
task (with `path` and `active_task`), else `handover` when a saved local
snapshot exists (with `saved_status` and `reason` where recorded); `summary`
is the `## Current State` section and `next_action` the `## Next Action`
section of that source, each present only when non-empty and not `None.`. The
key is absent without `--include-private`, for an inactive scratchpad, or for
another task's scratchpad. In Markdown, `lliki context --task TASK-001 --include-private`
shows the same fields under Resume (private). Resume text is outside the item
budget. Markdown reports its estimated size separately, as does JSON in
`budget.resume_tokens_outside_budget`. Scratchpad and
handover text are local content and must not be shared.

`lliki task complete --result/--result-file` and
`--validation/--validation-file` record the concise summary text in the task's
Result and Validation sections in one command. Empty or missing sections are
filled/appended; existing different content is refused (exit 1,
`summary-conflict`) with nothing changed, identical content is a no-op, and
missing or invalid files exit 2. `--dry-run` previews the actions; without
summary options the lifecycle behavior and JSON output are unchanged.

### Raw-session handover

Link one raw session file into the context export. `--session FILE` includes the
whole file verbatim; `-b POINTER` starts at the selected line and includes
through the end of the file. Write the output to a fresh file outside the
tracked project and check the exit status before using it: the shell creates or
overwrites the output even when the command fails. Keep it local, since session
text may itself contain sensitive paths or other private data.

```bash
lliki context --root /path/to/project --task TASK-042 \
  --session /path/to/private/session.jsonl \
  --format markdown > handover.md
lliki context --root /path/to/project --task TASK-042 \
  --session /path/to/private/session.jsonl -b 11111111-2222-3333-4444-555555555555 \
  --format markdown > handover-tail.md
```

`--session` accepts a single existing regular local UTF-8 file up to 64 MiB and
is its own consent: it works without `--include-private` and does not itself
enable private wiki documents or evidence (those still need `--include-private`).
The Markdown export's privacy note reflects this: when a session is included it
says private wiki content is excluded unless `--include-private` was given and
the explicitly selected session file is included verbatim; without a session
the note is unchanged.
Use a direct absolute path or a path relative to the working directory. Avoid `..`,
network paths, and symlinks or junctions. Only ordinary OS alias ancestors on
the path to your home or temporary directory, and well-known OS alias roots (for
example macOS `/var` -> `/private/var`, `/tmp` -> `/private/tmp` and `/etc` ->
`/private/etc`), are resolved; any other link, including a sibling alias, a link
inside the repository, or the selected file itself, is refused. Directories,
missing or empty files, non-UTF-8 files and binary controls are rejected. The
file is not parsed as an agent-specific schema, and its text is preserved
verbatim (BOM, whitespace and line endings).

`-b POINTER` is only valid with `--session`. It first searches lines for the
literal prompt id, UUID or distinctive text (a case-sensitive substring). One
matching line wins; several matching lines fail with an ambiguity error listing
the 1-based candidate line numbers (the first 50 plus the total when there are
more). Only when no line contains the pointer is a valid 1-based line number
within the file used as the fallback. The selected
line through EOF is included verbatim; no match or an out-of-range line number
is an error. The item is labeled by basename only, never by directory or
absolute path, and the export saves nothing to the wiki or shared learning.
The JSON export also carries a top-level `session` object when `--session` is
used: `basename` (never a directory), `start_line`, `pointer` (the `-b` value,
or `null`) and `whole_file` (`true` when the export starts at line 1, so a
pointer resolving to line 1 counts as whole file).
Session exports stay offline: the interactive update check is skipped, so no
launch cache is written and no PyPI request is made.

Recorded trial evidence: [handover and shared-learning trials](TRIAL_EVIDENCE.md).

With `--session`, the session and every non-ranked item are mandatory and 400
estimated tokens are reserved for export overhead. Optional ranked items are
included only while they fit (others are reported under `omitted` with reason
`token-budget`), and no item is truncated or summarized. If mandatory context
exceeds the estimate, the command exits 2 with no export and reports the
estimated requirement. `--max-tokens` stays optional: the budget resolves as
`--max-tokens`, then `LLIKI_CONTEXT_MAX_TOKENS`, then `context.max_tokens` in
config, then the built-in 6000 (0 disables the budget); raise it or pass 0 when
session content is large.
Without `--session` the usual truncation policy applies.

`lliki task` changes a task's status and keeps the single active scratchpad in
step: `standby` and `block` save the handover locally and clear the active
task, `resume` restores it, and starting another task is refused unless you
pass `--standby-current`. Completing a task does not mean its acceptance
criteria passed; record validation in the task. Evidence references never copy,
parse or delete the file and are private unless `--shared`. A shared reference to a
file below `wiki/raw/` puts its path in the task file, where others can read it; the
file itself stays on this computer, because Git ignores that folder. Local handover and
private references live under `.git/lliki/` (never tracked). Contract, JSON
shapes and exit codes: `wiki/docs/TASK_CONTINUITY.md`.

Use `--json` on any command that lists its options (including `learning sync`,
`config set|validate`, `templates ...`, `notes show|append`, `prompt list|show`
and `init`) when an agent or script needs machine-readable output. JSON is
compact single-line by default; add `--pretty` for indented output. With
`LLIKI_AGENT=1`, commands that accept `--json` print compact JSON by default;
`--no-json` restores their human-readable output (either flag position wins
over the profile). When a
`--json` command exits non-zero, stderr carries a compact structured error
object with `code`, `message` and (when known) `hint`; a documented JSON
result printed on stdout stays unchanged. `lliki version --check` queries PyPI
explicitly; background update notices fire at most once per 24 h after the
first two launches and never transmit repository data
(`LLIKI_NO_UPDATE_CHECK=1` disables them). They run only for an interactive
terminal and are skipped for `--json`, `LLIKI_NO_INPUT=1` and piped output.
