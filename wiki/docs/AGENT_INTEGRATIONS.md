# Agent Integrations

Lliki integrations are repository-local instructions that help coding agents
resume work after context loss and avoid loading unnecessary repository
context. They do not install global agent behavior. All integrations are
opt-in and repository-local.

## Contract Files

- `AGENTS.md` is always created and maintained (managed section
  `generic-agent-contract`). It is the shared, agent-neutral entry point.
- `CLAUDE.md` and `GEMINI.md` are adapters, managed only when that agent is
  selected (`--agent claude|gemini`, `--integrate ...`) or already
  lliki-managed. An unmanaged `CLAUDE.md`/`GEMINI.md` is never modified;
  `lliki integration status` reports it and proposes adoption.
- `.hermes.md` is an optional legacy adapter (`--integrate hermes`).
- Take-over flow, in every contract: `lliki context --no-json` first (the view
  names the goal, open criteria, next action, blocker, commits, files, checks and
  the files to read), then the task file and the files it names. Without the CLI,
  `wiki/tasks/scratchpad.md`, else `wiki/wiki-index.md`. Finishing a task follows
  the `Finish a task` section of `wiki/wiki-rules.md`.

## Compatibility Evidence

Review date: **2026-12-19** (all rows). Method: the vendor's public
documentation page was fetched and read on that date. **No harness was
executed**, so every row says what the documentation states, not what a given
installed version does at runtime. Behavior can change between agent releases;
re-review before relying on a row.

Tiers: **native** = documented to read `AGENTS.md`, no lliki adapter;
**partial** = documented to read `AGENTS.md` on some surfaces only;
**adapter** = lliki generates an extra file because the agent does not read
`AGENTS.md` by default; **unmanaged** = separate mechanism lliki does not touch.

| Agent | Tier | Lliki behavior | What the documentation says | Source |
| --- | --- | --- | --- | --- |
| Claude Code | adapter (native on v2.1.277+) | `--agent claude` manages `CLAUDE.md` (full contract) | Reads `CLAUDE.md`. Reads `AGENTS.md` directly only on v2.1.277+ and only when no `CLAUDE.md`/`CLAUDE.local.md` exists in the working directory or above; when one exists, `AGENTS.md` is not read (setting `Project instructions` can change this). `@AGENTS.md` imports are supported. | https://code.claude.com/docs/en/memory |
| Codex | native | `AGENTS.md` only | Reads `AGENTS.md` (and `AGENTS.override.md` per directory), root to current directory; combined size capped by `project_doc_max_bytes` (32 KiB default). | https://developers.openai.com/codex/guides/agents-md |
| GitHub Copilot | partial | `AGENTS.md` only; reported `support: partial`; `.github/copilot-instructions.md` is detected, never generated or modified | `AGENTS.md` (also `CLAUDE.md`, `GEMINI.md`) is read by Copilot cloud agent, Copilot CLI and VS Code chat. Copilot chat on github.com, Visual Studio, JetBrains, Eclipse and Xcode lists only `.github/copilot-instructions.md` (+ path-specific `.instructions.md`). | https://docs.github.com/en/copilot/reference/custom-instructions-support ; https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions |
| Cursor | native | `AGENTS.md` only | `AGENTS.md` in the project root, and nested `AGENTS.md` in subdirectories, as a plain-Markdown alternative to `.cursor/rules/*.mdc`. The fetched page also refers to the product by a different name in places (Needs validation of naming/version). | https://cursor.com/docs/rules ; https://cursor.com/help/customization/rules |
| OpenCode | native | `AGENTS.md` only | Loads the global file plus every `AGENTS.md` from the workspace directory toward the project root; `CLAUDE.md` is only a fallback in a directory without `AGENTS.md`. Docs page is the `v1` documentation set (Needs validation against the latest release). | https://opencode.ai/v1/docs/rules |
| Gemini CLI | adapter | `--agent gemini` manages `GEMINI.md` containing an `@./AGENTS.md` import; the global `context.fileName` setting is never changed | Default context file is `GEMINI.md`; `AGENTS.md` is read only if `context.fileName` lists it. `@file.md` imports in `GEMINI.md` are supported. | https://geminicli.com/docs/cli/gemini-md |
| JetBrains Junie | native | `AGENTS.md` only (`--agent junie` or alias `jetbrains`) | Junie CLI looks for `.junie/AGENTS.md`, then root `AGENTS.md`, then legacy `.junie/guidelines.md`. AI Assistant's agent table lists Junie with project instructions in `AGENTS.md`. The standalone IDE plugin page could not be fetched (404/JS shell): Needs validation for the plugin specifically. | https://junie.jetbrains.com/docs/guidelines-and-memory.html ; https://www.jetbrains.com/help/ai-assistant/agents.html |
| JetBrains AI Assistant (chat) | unmanaged | Detects `.aiassistant/rules`; never generates or modifies it | Project rules for chat mode are a separate mechanism from agent instructions and from Junie. | https://www.jetbrains.com/help/ai-assistant/configure-project-rules.html |
| Pi | native | `AGENTS.md` only | Loads `AGENTS.md` (or `CLAUDE.md`) from `~/.pi/agent`, parent directories and the current directory; all matches are concatenated. Source is the package README of `@earendil-works/pi-coding-agent` 0.83.0, not a hosted docs page (Needs validation against pi.dev). | https://unpkg.com/@earendil-works/pi-coding-agent@0.83.0/README.md |
| Hermes | native (legacy adapter optional) | `AGENTS.md` only by default; `--integrate hermes` writes `.hermes.md` (full contract) | Loads only one project context type, first match wins: `.hermes.md`/`HERMES.md`, then `AGENTS.override.md`, `AGENTS.md`, `CLAUDE.md`, `.cursorrules`. A `.hermes.md` therefore hides `AGENTS.md`. | https://hermes-agent.nousresearch.com/docs/user-guide/features/context-files |

### Consequences Encoded in Lliki

- Claude Code and Hermes stop reading `AGENTS.md` when their own file exists, so
  the `CLAUDE.md` and `.hermes.md` adapters carry the full stable contract
  instead of only pointing at `AGENTS.md`. Gemini's adapter is an import
  because Gemini documents `@file.md` imports.
- A repository with an unmanaged `CLAUDE.md` is not served by `AGENTS.md` for
  Claude Code; `lliki integration status` proposes
  `lliki init --agent claude` (existing content preserved).
- GitHub Copilot is no longer described as a universal native reader; it is
  reported as partial (`integration status --json`: `support: partial`) and a
  detected `.github/copilot-instructions.md` yields a manual-copy proposal.
- Adapter removal (`lliki integration remove`) removes only the lliki managed
  section. If a file with user content remains, the agent keeps reading that
  file and ignores `AGENTS.md` (Claude Code, Hermes) as documented above.

### Unknown / Needs Validation

- Runtime behavior of any listed version: no harness was run.
- Junie IDE plugin (as opposed to Junie CLI / AI Assistant), Pi (hosted docs),
  OpenCode (latest docs set) and Cursor (product naming on the fetched page).
- Whether Copilot will extend `AGENTS.md` to the remaining chat surfaces.
- Whether lliki should generate `.github/copilot-instructions.md` (a product
  decision, not made here).

## Claude

`lliki integration install claude` creates a project skill at
`.claude/skills/lliki/SKILL.md`, the same text as `skills/lliki/SKILL.md`, which names no
agent and can be imported by others ([INTEGRATIONS.md](INTEGRATIONS.md)). Optional project hooks call `lliki` for
mechanical index refresh and lightweight scratchpad resume context. Hooks never
invent semantic decisions, documentation, or scratchpad content.

## Hermes

`lliki integration install hermes` creates `.hermes.md`, a legacy adapter that
repeats the stable contract (Hermes reads `AGENTS.md` natively; see the
evidence above for the precedence trade-off).
