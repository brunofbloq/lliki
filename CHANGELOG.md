# Changelog

## Unreleased

- **Changed:** a bare `lliki tasks` no longer refreshes `wiki/tasks/tasks-index.md`
  and no longer prints `created/refreshed/unchanged`. A bare `lliki notes`,
  `tasks`, `explore`, `decisions` or `lessons` (and the `note`, `task`,
  `exploratory`, `decision`, `lesson` aliases) now prints the command's help
  (the text of `--help`), a blank line and the category's list (the output of its
  `list`), writes nothing and touches no counter; `--json` prints only the list.
  A bare `explore` is no longer an error. Refresh the tasks index explicitly with
  `lliki index tasks` (or `lliki index`); creating a task with `-n` still
  refreshes it. A bare `lliki tasks --json` now prints the `tasks list --json`
  shape instead of the refresh result. `--file`/`--stdin` without `-n` now imply
  capture. New `lliki explore list` (same conventions as `notes list`: `--tag`,
  `--private`/`--public`, `--json`; non-indexed documents included).
- Added `lliki decisions` and `lliki lessons` (aliases `decision`, `lesson`):
  `list`, `search`, `show` (read-only) and `new`. `new` appends `## DEC-<nnn>` /
  `## LL-<nnn>` with the next id (highest number + 1, three digits minimum,
  ignoring HTML comments and fenced code; never reused), allocated and written
  under the file lock so concurrent calls get distinct ids. It follows the file's
  bullet structure, writes unsupplied fields as `TBD`, accepts `--file`/`--stdin`
  field bullets, one flag per field, repeatable `--options`/`--task` (an existing
  task becomes a `[[tasks/...]]` link), `--date`, `--status`, `--dry-run` and
  `--json`, never rewrites existing entries and refreshes no index.
- `lliki append` is now a generic command: `lliki append <target> [TEXT] [--file F |
  --stdin] [--heading H [--level N]] [--dry-run] [--json]` appends text to the end
  of an existing Markdown document below `wiki/` (a path, or a note name / task id /
  exploratory name; an ambiguous name lists its candidates). Existing bytes are
  preserved, one blank line separates the new text, `updated:` is refreshed only if
  the front matter already has it. It refuses paths outside `wiki/`, symlinks and
  junctions, non-Markdown, binary or non-UTF-8 files, generated indexes, `wiki/raw`,
  files that end inside a managed/generated region, and missing files (nothing is
  created). `lliki append decision|lesson` keeps working but now goes through the
  record logic: a heading without an id receives the next `DEC-nnn` / `LL-nnn`, an
  id that already exists in the file is refused (previously it was appended as a
  duplicate). `lliki notes append` shares the write path. The extension contract
  (`EXTENSIONS.md`) is unchanged.
- `lliki --help`: `decisions` and `lessons` are listed under Knowledge; `append`
  moved to Maintain ("Append text to a wiki document").
- Fixed `lliki cleanup` leaving lliki's own older backups unresolved: backups
  without an ownership sidecar whose name is lliki's exact historical pattern
  `<name>.bak.<YYYYMMDD>-<HHMMSS>-<6 digits or 6 hex>` (`bak` in any case) are now
  removed once older than the retention period when they sit in a lliki backup
  folder (`wiki/tasks/.backup/`, `.git/lliki/backups/`) or next to their existing
  `<name>` file (reason shown per row; younger ones are skipped within retention).
  Other `.bak` / `.BAK` files (`x.BAK`, `x.bak.1`, `x.bak.old`, a strict name
  without its base file outside a backup folder) stay listed for manual review
  and are never deleted. Dry-run, result lines, exit codes and `--json` shape are
  unchanged; symlinks and junctions are still never followed.
- Version reporting has one source: `pyproject.toml`. `lliki.__version__`,
  `lliki version`, `lliki --version` and the `lliki init` banner all read the
  installed distribution metadata (or `pyproject.toml` when running from a
  source checkout or an editable install, whose recorded metadata can be
  stale) instead of a second hardcoded string; the version is now `0.9.0`.
  Verified from a freshly built wheel installed into a clean virtual
  environment.
- `lliki notes list` (and a bare `lliki notes`) now follows the `tasks list`
  conventions: one line per note (file name, creation date, title, `[private]`),
  a count footer, `--tag`, `--private`/`--public` and `--json` (an object with
  `schema_version`, `filter`, `location`, `count`, `notes` and `warnings`, no
  longer a bare array). It reads the folder instead of the generated index, so
  non-indexed and Git-excluded notes are included; indexes, temporary files and
  backups are skipped; nothing is written. `notes show NAME.md` accepts the
  listed file name.
- `lliki --help` shows the commands in groups (Setup, Knowledge, Maintain,
  Config) with one-line summaries and aliases inline, generated from the
  registered commands and identical on every Python version; per-command
  `--help` is unchanged.
- Interactive `lliki init` custom setup: one numbered agent menu (`1,3`; Enter =
  `AGENTS.md` only; typed names still work; invalid input is re-asked) replaces
  the two typed prompts. Choosing Claude Code, Gemini CLI or Hermes installs its
  contract file and its repository-local integration together; `generic` is no
  longer a menu entry (`AGENTS.md` is always created) and native `AGENTS.md`
  readers are documented as compatible. Existing integrations are never removed,
  `lliki update` refreshes an already-installed Claude skill, and the
  `--integrate`/`--agent` flags are unchanged.
- `lliki init` prints a setup summary (agent files with create/refresh actions,
  README and hook options) before `Proceed with this setup? [Y/n]` in default
  and custom mode, and for `--dry-run`; cancelling leaves the repository
  unchanged.
- `lliki init` and `lliki update` create the private `wiki/raw/` directory (no
  placeholder file) and exclude it from Git locally. `doctor` checks its
  structure and reports a missing one only where this checkout set it up; a
  fresh clone without it still passes `doctor --strict`.

- Packaging: the source distribution now includes `EXTENSIONS.md` and the
  `examples/` tree (including `examples/extension-integration/`), which
  `README.md` and the extension contract reference.

- Fixed clean-clone validation: the generated tasks index no longer links the
  gitignored `wiki/tasks/scratchpad.md`, and `doctor` no longer reports an
  absent, ignored scratchpad, so a fresh `git clone` passes `doctor --strict`
  and `index --check`. The example CI workflow no longer creates a placeholder
  scratchpad (needs a Lliki release with this fix). Routing and scratchpad
  creation are unchanged.

- Fixed note/task title precedence: an explicit `--filename` stem now titles the
  document before the first body line (`--title` > first H1 > `--filename` stem
  > `--file` name > first line > generated). Body Markdown, creation date,
  privacy and `--index` are unchanged.

- Added `EXTENSIONS.md`, the versioned open extension contract (contract
  version 0.9): directory layout, metadata schemas, lifecycles, stable `--json`
  outputs and exit codes, safe write interfaces, privacy and failure-isolation
  rules, a standalone example integration under
  `examples/extension-integration/` and CocoIndex/`ccc` as an optional external
  reference. Additive: `schema_version` is now also present in
  `doctor --json`, `sessions import --json` and `config show --json`, and `lliki version --contract [--json]` prints the
  contract version. `tests/test_wp07_contract.py` locks the documented shapes.

- Added `lliki note -n`, `task -n` and `exploratory -n`: one-command Markdown
  capture from inline text, `--file`, `--stdin` or terminal input, with
  automatic title/file-name resolution, `--template`, `--priority`,
  `--filename`, `--index`/`--no-index`, `--private`/`--public`, `--dry-run` and
  `--json`. Existing `notes new`, `tasks new` and `explore new` are unchanged.
- Added a user `config.json` (`lliki config path|show|validate|init|set`) and
  repository/user document templates (`lliki templates path|list|new|import|
  set-default`; `templates validate` also checks them).
- Notes are private by default (front matter `private: true`, local Git
  exclude, never listed in generated indexes); `doctor` reports tracked private
  documents.
- Configurable task ids (`TASK-001` default, `--prefix`, width), a shared
  counter under `.git/lliki/` and `lliki tasks counter [rebuild]` with
  duplicate-id detection. Existing ids are preserved.

- Added `lliki sessions import` (`--agent ... --last`, `--source`, `--dry-run`,
  `--json`): byte-for-byte, private copy of a local agent session into
  `wiki/raw/sessions/<agent>/` (`manual/` without an agent). `--last` is enabled
  for Claude Code only; other agents require `--source` or a configured
  override. Identical files are skipped, conflicts are reported, symlinks and
  shared SQLite databases are refused. `wiki/raw/` is skipped by index
  generation and doctor.

- Added `lliki search` (deterministic lexical search over docs, notes, tasks,
  decisions, lessons and exploratory documents; `--scope`, `--tag`, `--status`,
  `--revision-status`, `--json`; private documents hidden unless
  `--include-private`), `lliki doc stale|revision-needed|reviewed` (explicit
  validity metadata in front matter, content preserved, indexes refreshed),
  `lliki doctor --stale`, and a stricter read-only `lliki index --check`
  (also reports broken knowledge links; `--json`). See
  `wiki/docs/KNOWLEDGE_SEARCH.md`.

- Added `lliki context --task ID [--format markdown|json] [--max-tokens N]`: a
  deterministic, agent-independent context export (task, linked and ranked
  decisions/lessons/docs, evidence references, provenance, dedupe, estimated
  token budget with truncation and omission reporting, stale and
  revision-needed handling, private content excluded by default). Plain
  `lliki context` is unchanged.
- Added the task lifecycle `lliki task list|show|start|standby|block|resume|
  complete|reopen|cancel` with a new `standby` status, validated and idempotent
  transitions, scratchpad synchronisation and local, task-scoped handover
  snapshots so an interrupted task can be suspended, recovered or completed
  without editing Markdown. Completing a task never implies validation.
- Added `lliki task evidence add|list|remove`: portable references to existing
  repository files (private by default, `--shared` in a managed `Evidence`
  section), duplicate prevention, missing-file detection; files are never
  modified or deleted. Local task metadata lives under Git's private directory
  (DEC-031). See `wiki/docs/TASK_CONTINUITY.md`.

## 0.4.1 - 2026-09-30

- Fixed `print_welcome` binding its output stream at import time; it now
  resolves `sys.stdout` at call time, so redirected streams no longer crash
  with `UnicodeEncodeError` on Windows cp1252 consoles.

## 0.4.0 - 2026-09-30

- Reorganized the wiki around named folder indexes (`wiki-index.md` plus
  `<folder>-index.md` per directory) with deterministic, LLM-free generation
  and preserved manual content outside generated regions.
- `wiki/index.md` renamed to `wiki/wiki-index.md`; project documentation and
  assets migrated under `wiki/docs/` and `assets/`.
- Task workflow rebuilt: `tasks-index.md` is the single execution entry with a
  generated scratchpad-driven `Current Task` region; the separate `resume.md`
  route was retired. Closed tasks stay reachable via compact ID-only links.
- Added content commands: `lliki tasks new`, `lliki notes`, `lliki explore`,
  `lliki append`; notes and decisions/lessons are front-matter Markdown.
- Documented the Obsidian vault format contract (wikilinks, YAML front
  matter, no Dataview/Templater dependency).
- Added lazy, cached PyPI update detection (`lliki version --check`,
  background notice, `LLIKI_NO_UPDATE_CHECK=1`); no repository data sent.
- Compacted the command surface: bare `lliki` shows a read-only common-command
  overview; bare `tasks`, `index`, and `integration` perform their default
  action; `doctor --json` carries legacy-location inspection; `hook` moved to
  `lliki integration hook` with a compatibility alias; removed `state`,
  `inspect`, `--runtime`, `--scratchpad`, and `--update-index`.
- Leaner prompt templates and agent contracts; removed embedded-specialist
  and resume-route wording.
- Optional semantic code search pilot documented via `cocoindex-code`
  (`ccc` skill), fully external to lliki core.

## 0.3.0 - 2026-08-01

- Refactored Lliki around a stable `wiki/index.md` knowledge map and default
  ignored `wiki/tasks/scratchpad.md` handover file.
- Added `lliki update` for deterministic existing-wiki migration.
- Removed new `.lliki/`, `state.json`, runtime log, and runtime scratchpad
  behavior from initialization and hooks.
- Deprecated runtime CLI options, `lliki state`, and index mutation from
  `lliki tasks refresh --update-index`.
- Expanded deterministic doctor checks and evolved `review-wiki` into the
  semantic wiki lint prompt.

## 0.2.1 - 2026-07-31

- Added a width-aware Lliki ASCII welcome banner to interactive setup.
- Added concise project-purpose, privacy, and author text.
- Kept non-interactive, JSON, hook, and CI output banner-free.
- Added `LLIKI_NO_BANNER=1` as an optional local override.

## 0.2.0 - 2026-07-31

- Rebuilt the bootstrap as an installable, model-neutral CLI.
- Moved all Markdown and prompts out of Python into editable package templates.
- Added simple default and progressive custom setup paths.
- Made runtime state and scratchpad optional.
- Added repository-local Claude, Hermes, and generic-agent integrations.
- Added managed-section patching instead of whole-file replacement.
- Added prompt token estimates, structural doctor checks, and task dashboard refresh.
- Added Homebrew and Debian packaging templates.
