# Agent integrations

How lliki connects to coding agents, and how to build your own integration around it. Back to the [README](../../README.md).

## Supported coding agents

| Agent | How it connects |
| --- | --- |
| Claude Code | `CLAUDE.md`; with `--integrate claude` or the custom setup also `.claude/skills/lliki/` (optional hooks) |
| Gemini CLI | `GEMINI.md`, which imports `AGENTS.md` |
| Hermes | `.hermes.md` (legacy adapter) |
| Codex, Cursor, OpenCode, Pi, JetBrains Junie | `AGENTS.md`, read natively |
| GitHub Copilot | `AGENTS.md`, read on some surfaces only (partial) |

`AGENTS.md` is always created. Per-agent evidence is in [wiki/docs/AGENT_INTEGRATIONS.md](AGENT_INTEGRATIONS.md).

## Custom setup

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
`lliki update` also refreshes the managed text of an already-installed Claude skill.

Scripts keep the non-interactive flags. `--integrate claude` creates `CLAUDE.md` and the
skill; `--agent claude` creates only `CLAUDE.md` and prints the command that adds the skill:

```bash
lliki init --custom --integrate generic,claude,hermes --yes
export LLIKI_NO_INPUT=1   # any prompt now fails fast instead of waiting
```

The legacy `--runtime` and `--scratchpad` options are deprecated. New
initialization never creates `.lliki/`, `state.json`, or runtime logs.

## Agent workflow

The user does not need to run maintenance commands during normal development.
Generated instructions teach the coding agent to:

1. take over work with one call, `lliki context --no-json`, and read the task and the
   files it names (without the CLI: `wiki/tasks/scratchpad.md`, else `wiki/wiki-index.md`);
2. update durable project knowledge after meaningful events;
3. update the next action and what failed at each milestone and commit half-finished work;
4. use `lliki` internally for mechanical checks when efficient;
5. read only the `Finish a task` section of `wiki/wiki-rules.md` at the end of a task;
6. avoid whole-wiki reads and whole-file rewrites.

The managed contract also carries a concise maintenance loop: create/start a
task (`lliki task -n` / `lliki task start`), export context
(`lliki context --task ... --format json`), create docs (`lliki doc -n`),
record decisions and lessons (`lliki decisions new` / `lliki lessons new`),
append a result (`lliki task append TASK-... --heading Result --file ...`), record
a check (`lliki task verify run`), summarise a change (`lliki task summary`), complete
(`lliki task complete <id> --no-json`, which writes the evidence and clears the scratchpad), validate with `lliki status --strict --json`, and run non-interactively with
`LLIKI_NO_INPUT=1` or `--non-interactive` and compact `--json`; the
`LLIKI_AGENT=1` profile enables those defaults together. Ordinary
Markdown is edited directly under repository rules; the CLI is used for IDs,
records, locks, indexes and validation. `lliki prompt show maintenance-loop`
prints the same loop.

Manual commands remain available when a token-free structural check is useful.

## Repository-local agent integrations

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

### Generic agents (`AGENTS.md`)

`AGENTS.md` is always created for compatible coding agents. Which agents read it
natively, which need an adapter, and the documentation behind each claim are in
[wiki/docs/AGENT_INTEGRATIONS.md](AGENT_INTEGRATIONS.md).

### The lliki skill

[`skills/lliki/SKILL.md`](../../skills/lliki/SKILL.md) is one text for every agent that
supports the [Agent Skills](https://agentskills.io) format: which `lliki` command to use
when starting, checking, recording and finishing work.

```bash
npx skills add brunofbloq/lliki            # asks which agents get it (a separate Node.js tool)
lliki integration install claude           # the same text, without Node.js, for Claude Code
```

Or copy the folder to where your agent reads skills. `skills` is a third-party tool that
collects usage data unless `DISABLE_TELEMETRY=1` is set; lliki does not use it.

Keep the contract in `AGENTS.md` or `CLAUDE.md`: an agent always reads that file, and
opens a skill only when it decides to. `lliki update` refreshes the managed text of the copy in
`.claude/skills/lliki/` and keeps its front matter, so an older copy keeps its old description.
To get the new one, delete that `SKILL.md` and run `lliki integration install claude`. Update
other copies with the tool that installed them. See DEC-065.

### Managing integrations

```bash
lliki integration status
lliki integration install claude --claude-hooks
lliki integration install claude --capture-hooks    # record failed commands, see CAPTURE.md
lliki integration remove claude
```

`lliki integration` manages repository-local agent integrations
(`status`, `install`, `remove`; `hook` is an internal lifecycle hook invoked by
agent settings). `--claude-hooks` and `--capture-hooks` are opt-in and independent, and `--json` is supported.

## Build integrations around lliki

[EXTENSIONS.md](../../EXTENSIONS.md) is the versioned extension contract: the
knowledge directory layout, Markdown/front matter schemas, task and document
lifecycles, stable `--json` outputs and exit codes, safe write interfaces,
privacy boundaries and failure-isolation rules. An independent tool can
integrate using only those documented interfaces, without touching lliki's
source; there is no plugin loader and lliki never runs or downloads third-party
code. Integrations are opt-in and repository-local.

```bash
lliki version --contract --json     # {"schema_version": 1, "version": "...", "extension_contract": "1.2"}
python wiki/docs/examples/extension-integration/wiki_health_report.py --root .
```

[`wiki/docs/examples/extension-integration`](examples/extension-integration) is a
standalone, standard-library example (never run by lliki). CocoIndex/`ccc`
semantic search stays an optional external reference integration.

## Suggested LLM prompts

```bash
lliki prompt list
lliki prompt show initialize-project
lliki prompt show migrate-legacy
lliki prompt show complete-task
lliki prompt show maintenance-loop
lliki prompt show explore-impact
lliki prompt show review-wiki
```

Every prompt prints:

- approximate prompt-only tokens;
- expected total call range;
- a reminder that actual use depends on model and loaded repository context.
