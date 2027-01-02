# Configuration

User configuration, document templates, task metadata and local environment settings. Back to the [README](../../README.md).

## Configuration and templates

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
    "docs":        {"filename_pattern": "{slug}.md",        "default_template": null, "private": false, "auto_index": true},
    "exploratory": {"filename_pattern": "{slug}.md",        "default_template": null, "private": false, "auto_index": true}
  },
  "tasks": {"prefix": "TASK", "index_width": 3},
  "sessions": {"source_overrides": {}},
  "shared_learning": {"directory": null, "projects": {}},
  "backups": {"retention_days": 7},
  "context": {"max_tokens": 6000}
}
```

Filename placeholders: `{date} {time} {slug} {id} {prefix} {number}`.
`backups.retention_days` is the default for `lliki cleanup`;
`sessions.source_overrides` is reserved for session import.
`context.max_tokens` is the default estimated token budget for `lliki context`
task exports (`6000` by default; `0` = unlimited; must be a non-negative
integer). `LLIKI_CONTEXT_MAX_TOKENS` overrides the file and explicit
`--max-tokens` overrides both (CLI > env > config > built-in 6000).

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
and `# {title}` line; the title line inferred from the first content line is
removed when it became the title unchanged (a truncated or rewritten title
keeps the full line in the body) and sections that are only empty headings are
then omitted. With an
explicit `--template NAME` and no content in a terminal, creation prompts for
the title and each template section heading as plain-text line prompts instead
of multiline input; a template used without `--template` (configured or
repository default) never triggers those section prompts. See
[COMMANDS.md](COMMANDS.md#capture-notes-tasks-explorations-and-maintained-docs).
These configured defaults apply equally to `-n` and `new`.

## Optional shared learning

Sharing is off by default. Merge a `shared_learning` section into the user
file shown by `lliki config path`. Only enroll projects and a destination
the owner has authorized. Use the actual absolute paths on this machine.

```json
{
  "shared_learning": {
    "directory": "~/lliki-learning",
    "projects": {
      "/home/dev/projects/sentry": "sentry",
      "/home/dev/projects/bms": "bms"
    }
  }
}
```

- Use canonical local project roots. Paths must be absolute after `~`
  expansion and contain no `..` components. Only an exact root match
  contributes. Enrolling one checkout does not enroll its linked worktrees.
- Choose unique stable IDs of up to 64 lowercase ASCII letters or digits
  in groups separated by single hyphens. Windows device names are reserved.
  When moving a project, update its path and retain its ID. Never reuse
  that ID for an unrelated project.
- Choose a dedicated directory outside project wikis and Git metadata.
  It may itself be a Git working tree. Only ordinary OS alias ancestors on the
  path to your home or temporary directory, and well-known OS alias roots (for
  example macOS `/var` -> `/private/var`, `/tmp` -> `/private/tmp` and `/etc`
  -> `/private/etc`), are resolved; any other symlink or junction component -
  including a sibling alias, one at or below the configured directory, or one
  inside the repository - is refused. Lliki creates the directory on first
  synchronization and manages only `<project_id>.md` plus transient locks and
  temporary files.
- Run `lliki config validate` for configuration checks. Review the existing
  eligibility markers in the local log before enabling sharing. Run
  `lliki learning sync` to reconcile existing lessons. See
  [sharing lessons](COMMANDS.md#sharing-lessons) for the approval workflow.
- Missing directory configuration, an empty mapping or an unmapped root
  disables sharing. Remove a mapping to stop future access for that root.
  Remove the old snapshot manually if desired. Prior copies and Git history
  can persist. Use `lliki update` after enabling or disabling to refresh the
  short managed agent guidance. It contains no local folder path or lessons.

## Managed README section

`lliki init --readme` opts in to a managed section in `README.md` (use
`--readme-path` to choose among several candidate READMEs). `lliki readme
update` refreshes that section and `lliki readme remove` removes only the
managed section; both support `--path`, `--dry-run`, and `--json`.

## Editing templates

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

`templates sync` asks before updating changed managed sections; scripts pass
`--yes`. With `LLIKI_NO_INPUT=1` or `--non-interactive` it fails fast unless
`--yes` is given.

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

## Task metadata and index generation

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

Task front matter is read with or without a leading UTF-8 BOM and with LF or
CRLF line endings. Other lines and unknown keys are preserved when lliki edits
the block.

`lliki status --fix` (or the older `lliki index`) regenerates every `<folder>-index.md` generated region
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

## Interactive welcome

Running `lliki init` in an interactive terminal displays the lliki ASCII welcome, and plain
`lliki` shows the logo above its short status. The banner is intentionally omitted from
non-interactive runs, JSON output, hooks, and CI; plain `lliki` leaves the logo out when the
output is not a terminal. Set `LLIKI_NO_BANNER=1` to suppress it locally.

## Non-interactive guard (agents and scripts)

Set `LLIKI_NO_INPUT=1` for a whole shell or pass `--non-interactive` on the
prompt-capable commands (`init`, the creation commands, `append`,
`templates new`, `templates sync`, `notes append`) to make every interactive
prompt fail fast. Instead of waiting for terminal input, lliki exits `2` with a
concise message naming the input to pass; nothing is written. Explicit input
(inline text, `--file`, `--stdin`) still works: a pipe or redirect is read, but
an explicit `--stdin` (or `notes append --file -`) whose stdin is a terminal
fails fast instead of blocking until end-of-input. `init --non-interactive` and
`init --yes` keep their existing meaning and apply the default answers.

```bash
LLIKI_NO_INPUT=1 lliki task new --file bug.md --template bug
lliki task -n "# Fix parser" --non-interactive
```

## Agent output profile (`LLIKI_AGENT=1`)

Set `LLIKI_AGENT=1` for a low-token, non-interactive agent shell. One
environment switch:

- enables the non-interactive guard, exactly as `LLIKI_NO_INPUT=1` does;
- prints compact single-line JSON by default from every command that accepts
  `--json` (including `context` exports and the plain view; the JSON of the
  plain view leaves out the private next action and blocker, which
  `lliki context --no-json` shows);
- keeps the documented `lliki context` default budget and config precedence:
  `--max-tokens` > `LLIKI_CONTEXT_MAX_TOKENS` > `context.max_tokens` >
  built-in `6000` (`0` = unlimited).

Explicit CLI flags always win, whether placed before or after a subcommand:
`--no-json` restores human-readable output, `--json` and `--pretty` keep
machine output, and `--format markdown` or
`--max-tokens` still override context defaults. Commands whose `--json`
already implies non-interactive defaults (for example `init`) follow that
documented behavior; pass `--no-json` to restore the guard's fail-fast path.
Plain `lliki` has no `--json`, so it prints the same few lines with the profile on.

The profile is a pure environment switch: it writes no state, starts no daemon
and makes no network request. Truthy values are `1`, `true`, `yes` and `on`;
an unset, empty or false value leaves every human default, output, prompt and
budget unchanged.

```bash
LLIKI_AGENT=1 lliki task list                 # compact JSON
LLIKI_AGENT=1 lliki task list --no-json       # human-readable list
LLIKI_AGENT=1 lliki context --task TASK-042 --max-tokens 2500
```

## Environment variables

| Variable | Effect |
| --- | --- |
| `LLIKI_HOME` | Overrides the user configuration directory. |
| `LLIKI_TEMPLATE_DIR` | Uses an exported template pack. |
| `LLIKI_NO_UPDATE_CHECK=1` | Disables background update notices. |
| `LLIKI_NO_BANNER=1` | Suppresses the logo of plain `lliki` in a terminal and the interactive init banner. |
| `LLIKI_NO_INPUT=1` | Non-interactive guard: every prompt, and an explicit `--stdin`/`--file -` read from a terminal, fails fast instead of waiting for input (pipes still work). |
| `LLIKI_AGENT=1` | Agent output profile: enables the non-interactive guard (as `LLIKI_NO_INPUT=1`), defaults commands that accept `--json` to compact JSON, and keeps context budget precedence; explicit flags override (`--no-json` restores human output). |
| `LLIKI_CONTEXT_MAX_TOKENS` | Default `lliki context` token budget (non-negative integer, `0` = unlimited); overrides `context.max_tokens`, while `--max-tokens` overrides it. |
