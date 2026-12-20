# Configuration

User configuration, document templates, task metadata and local environment settings. Back to the [README](../README.md).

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

## Interactive welcome

Running `lliki` or `lliki init` in an interactive terminal displays the lliki
ASCII welcome; bare `lliki` additionally shows the common-command overview
panel. The banner is intentionally omitted from non-interactive runs, JSON
output, hooks, and CI. Set `LLIKI_NO_BANNER=1` to suppress it locally.

## Environment variables

| Variable | Effect |
| --- | --- |
| `LLIKI_HOME` | Overrides the user configuration directory. |
| `LLIKI_TEMPLATE_DIR` | Uses an exported template pack. |
| `LLIKI_NO_UPDATE_CHECK=1` | Disables background update notices. |
| `LLIKI_NO_BANNER=1` | Suppresses the interactive banner. |
