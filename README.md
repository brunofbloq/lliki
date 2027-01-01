<div align="center">

<img src="https://raw.githubusercontent.com/brunofbloq/lliki/main/assets/lliki-3d.gif" alt="lliki, rotating 3D ASCII logo" width="520">

# Your coding agent forgets. Your repository shouldn't.

A local, human-readable wiki plus CLI that lets coding agents pick up where they left off, without reloading the whole repository. No LLM calls, no API keys, nothing leaves your machine.

[![PyPI](https://img.shields.io/pypi/v/lliki?style=flat-square&color=ee006c&labelColor=0c0613)](https://pypi.org/project/lliki/)
[![Python](https://img.shields.io/pypi/pyversions/lliki?style=flat-square&color=ee006c&labelColor=0c0613)](https://pypi.org/project/lliki/)
[![CI](https://img.shields.io/github/actions/workflow/status/brunofbloq/lliki/ci.yml?style=flat-square&label=CI&color=ee006c&labelColor=0c0613)](https://github.com/brunofbloq/lliki/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/brunofbloq/lliki?style=flat-square&color=ee006c&labelColor=0c0613)](https://github.com/brunofbloq/lliki/blob/main/LICENSE)
[![Website](https://img.shields.io/badge/website-lliki--website-05cdf9?style=flat-square&labelColor=0c0613)](https://brunofbloq.github.io/lliki-website/)
[![Total downloads, all time](https://static.pepy.tech/badge/lliki)](https://pepy.tech/projects/lliki)

[**Website**](https://brunofbloq.github.io/lliki-website/) · [Get started](#get-started) · [How it works](#how-it-works) · [Docs](#docs) · [Extensions](https://github.com/brunofbloq/lliki/blob/main/EXTENSIONS.md)

</div>

## Get started

```bash
pipx install lliki
cd your-project
lliki init
```

`init` shows a setup summary and asks before writing anything. Open `wiki/wiki-index.md` next: it is the entry point for you and your agent.

Create and start a task (Bash or PowerShell). `--start` needs lliki 1.4.0 or later; `pipx upgrade lliki` gets the newest version.

```bash
lliki task -n "Implement API" --start
```

While it works, your agent keeps the next action in `wiki/tasks/scratchpad.md`, a private file that Git ignores. The next agent gets the task and that next action with one command. It needs no ID, but keep the output private:

```bash
lliki context --format markdown --include-private
```

New to lliki? [First use in five minutes](https://github.com/brunofbloq/lliki/blob/main/wiki/docs/FIRST_USE.md) walks through these steps in a throwaway project and shows the output you should see.

> [!NOTE]
> lliki never calls an LLM, needs no API credentials, and transmits no repository content by default. It performs local file mechanics; you or your coding agent still own the engineering decisions.

> [!TIP]
> **lliki has been stable since version 1.0.0.** Extensions can rely on a versioned [contract](https://github.com/brunofbloq/lliki/blob/main/EXTENSIONS.md). The [changelog](https://github.com/brunofbloq/lliki/blob/main/CHANGELOG.md) lists what each release adds.

**Who is this for?** Developers using coding agents on non-trivial repositories.

## The problem

| Without lliki | With lliki |
| --- | --- |
| After a context compaction or session reset, the agent rereads the repo to find its place. | The next agent takes over with `lliki context --no-json`, which names the scratchpad state, the task and the files to read. |
| Decisions and findings stay in chat and are lost. | Decisions and lessons are appended to `wiki/decisions.md` and `wiki/lessons_learned.md`. |
| Every agent needs its own setup. | `AGENTS.md` is always created; Claude Code, Gemini CLI and Hermes get small adapters. |
| The same investigation is repeated. | Notes, explorations and a lexical `lliki search` keep earlier work findable. |

## How it works

```mermaid
sequenceDiagram
    autonumber
    actor Dev
    participant A as Claude Code (day 1)
    participant L as lliki CLI
    participant W as wiki/ in your repo
    participant B as Codex (day 2)

    Dev->>A: implement token refresh
    A->>L: lliki task -n "Token refresh"
    L->>W: TASK-042.md + tasks-index
    A->>L: lliki task start TASK-042
    L->>W: scratchpad: active task
    A->>W: scratchpad: done, next step
    A->>W: decisions.md: use a file lock
    Note over A: context compacted, session ends
    Dev->>B: continue
    B->>W: read scratchpad.md
    B->>L: lliki context --task TASK-042 --max-tokens 4000
    L-->>B: task + linked decisions + lessons (ranked, within 4k tokens)
    B->>B: verify with git, open only the focused files
    B->>W: complete task, append lessons_learned.md
    Note over L,W: CI runs lliki status --strict
```

The wiki is plain Markdown. This is this repository's own `wiki/` rendered with the companion `lliki-graph` viewer:

![lliki wiki graph rendered in the terminal with lliki-graph](https://raw.githubusercontent.com/brunofbloq/lliki/main/assets/wiki-graph.png)

## Works with

### Coding agents

These agents consume the wiki. `AGENTS.md` is always created and managed.

| Agent | How it connects |
| --- | --- |
| Claude Code | `CLAUDE.md`; with `--integrate claude` or the custom setup also `.claude/skills/lliki/` (optional hooks) |
| Gemini CLI | `GEMINI.md`, which imports `AGENTS.md` |
| Hermes | `.hermes.md` (legacy adapter) |
| Codex | `AGENTS.md`, read natively |
| Cursor | `AGENTS.md`, read natively |
| OpenCode | `AGENTS.md`, read natively |
| Pi | `AGENTS.md`, read natively |
| JetBrains Junie | `AGENTS.md`, read natively |
| GitHub Copilot | `AGENTS.md`, read on some surfaces only (partial) |

Details and documentation sources: [Agent integrations](https://github.com/brunofbloq/lliki/blob/main/wiki/docs/INTEGRATIONS.md).

**Skill:** `npx skills add brunofbloq/lliki` adds the lliki skill to any agent that supports [Agent Skills](https://agentskills.io). It adds to `AGENTS.md` and does not replace it.

### Knowledge tools

Optional, for humans. lliki never depends on them.

| Tool | How it helps |
| --- | --- |
| <a href="https://obsidian.md/"><img src="https://raw.githubusercontent.com/brunofbloq/lliki/main/assets/logos/obsidian.svg" alt="Obsidian logo" height="28"></a> **Obsidian** | Open `wiki/` as a vault for graph view and backlinks. No plugins required. |
| <a href="https://cocoindex.io/"><img src="https://raw.githubusercontent.com/brunofbloq/lliki/main/assets/logos/cocoindex.svg" alt="CocoIndex logo" height="28"></a> **CocoIndex** | Optional semantic search via `ccc`, on top of lliki's lexical search. |

## Why lliki

| Capability | What you get |
| --- | --- |
| Continuity | Resume interrupted work from a local scratchpad and a task lifecycle. |
| Focused context | Load only what a task needs; `lliki context` exports a deterministic, token-budgeted bundle. |
| Durable memory | `lliki decisions new` and `lliki lessons new` keep reasoning in append-only files. |
| Deterministic tooling | Same input, same output; no AI inside, safe for CI. |
| Agent-agnostic | One Markdown wiki that any coding agent can read. |

## Commands at a glance

Try `lliki doc new "API"`, `lliki doc list` and `lliki doc show api`.
Use `lliki search --scope docs TERM` to search documents and `lliki status --fix`
to refresh indexes before validation. See the command reference for grouped appends and aliases.

Run `lliki` to see the logo in a terminal, the checks that need attention and the next command, then four everyday commands. `lliki --help` lists the eight everyday commands and `lliki --help --all` lists every one. Full reference: [Commands](https://github.com/brunofbloq/lliki/blob/main/wiki/docs/COMMANDS.md).

**Everyday**

- `init` creates or repairs the wiki.
- `update` brings an existing wiki up to date.
- `integration` connects a coding agent to the repository.
- `tasks` manages the task lifecycle and indexes.
- `context` shows what is needed to continue the active task, or exports task context.
- `capture` keeps commands that failed until they pass or become a known issue.
- `search` runs a deterministic lexical search.
- `status` shows the short status and validates the wiki: health checks and indexes.

**Knowledge**

- `notes` captures and lists notes.
- `explore` manages exploratory documents.
- `sessions` imports local agent sessions as private evidence.
- `decisions` records architecture decisions.
- `lessons` records lessons learned.
- `issues` records known issues.
- `learning` syncs approved lessons to a local folder.

**Maintain**

- `doctor` runs structural health checks.
- `index` refreshes generated folder indexes.
- `doc` creates, lists and shows maintained documents, and marks them stale or reviewed.
- `append` adds text to an existing wiki document.
- `cleanup` removes expired lliki backups.

**Config**

- `config`, `templates`, `readme`, `prompt`, `version`.

## Advanced

<details>
<summary>Install alternatives</summary>

```bash
python -m pip install lliki                                   # pip
pipx install "git+https://github.com/brunofbloq/lliki.git"    # GitHub development version
python -m pip install -e . && lliki --version                 # local development
```

The same `lliki` command works in Bash, PowerShell, CMD, macOS, Linux and Windows.

</details>

<details>
<summary>Environment variables</summary>

| Variable | Effect |
| --- | --- |
| `LLIKI_HOME` | Overrides the user configuration directory. |
| `LLIKI_TEMPLATE_DIR` | Uses an exported template pack. |
| `LLIKI_NO_UPDATE_CHECK=1` | Disables background update notices. |
| `LLIKI_NO_BANNER=1` | Suppresses the logo of plain `lliki` in a terminal and the interactive init banner. |
| `LLIKI_NO_INPUT=1` | Non-interactive guard: prompts fail fast instead of waiting for input. |
| `LLIKI_AGENT=1` | Agent output profile: enables the guard and defaults commands that accept `--json` to compact JSON; explicit flags override (`--no-json` restores human output). |
| `LLIKI_CONTEXT_MAX_TOKENS` | Default `lliki context` token budget (non-negative integer, `0` = unlimited); overrides `context.max_tokens`, while `--max-tokens` overrides it. |

</details>

<details>
<summary>Updating an existing wiki</summary>

```bash
lliki update
```

`update` applies deterministic, safe updates and never blindly replaces existing content. See [Safety and updates](https://github.com/brunofbloq/lliki/blob/main/wiki/docs/SAFETY.md).

</details>

## Docs

- [First use in five minutes](https://github.com/brunofbloq/lliki/blob/main/wiki/docs/FIRST_USE.md): install, task and handover, step by step.
- [Commands](https://github.com/brunofbloq/lliki/blob/main/wiki/docs/COMMANDS.md): every command and flag.
- [Configuration](https://github.com/brunofbloq/lliki/blob/main/wiki/docs/CONFIGURATION.md): `config.json`, templates, task metadata.
- [Agent integrations](https://github.com/brunofbloq/lliki/blob/main/wiki/docs/INTEGRATIONS.md): setup per agent and building your own.
- [Safety and updates](https://github.com/brunofbloq/lliki/blob/main/wiki/docs/SAFETY.md): backups, managed sections, cleanup.
- [Obsidian and graph](https://github.com/brunofbloq/lliki/blob/main/wiki/docs/OBSIDIAN.md): browsing the wiki.
- [Trial evidence](https://github.com/brunofbloq/lliki/blob/main/wiki/docs/TRIAL_EVIDENCE.md): recorded handover and shared-learning exercises.
- [Benchmarks](https://github.com/brunofbloq/lliki/blob/main/wiki/docs/BENCHMARKS.md): CLI timings, output sizes and the deterministic regression fixture.
- [Extension contract](https://github.com/brunofbloq/lliki/blob/main/EXTENSIONS.md) and [changelog](https://github.com/brunofbloq/lliki/blob/main/CHANGELOG.md).

## Contributing

Read the [contributing guidelines](CONTRIBUTING.md), [Code of Conduct](CODE_OF_CONDUCT.md), and [accessibility statement](ACCESSIBILITY.md) before contributing.

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

Architecture and release process live in [wiki/docs/DESIGN.md](https://github.com/brunofbloq/lliki/blob/main/wiki/docs/DESIGN.md) and [wiki/docs/RELEASE_PROCESS.md](https://github.com/brunofbloq/lliki/blob/main/wiki/docs/RELEASE_PROCESS.md).

## Star history

[![Star History Chart](https://api.star-history.com/svg?repos=brunofbloq/lliki&type=Date)](https://star-history.com/#brunofbloq/lliki&Date)

## Credits

lliki is an optimization and production-oriented take on ideas from these projects:

<p>
  <a href="https://llm-wiki.net/"><img src="https://raw.githubusercontent.com/brunofbloq/lliki/main/assets/logos/llm-wiki.svg" alt="LLM Wiki logo" height="40"></a>
  &nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://github.com/othmanadi/planning-with-files"><img src="https://raw.githubusercontent.com/brunofbloq/lliki/main/assets/logos/planning-with-files.png" alt="Planning with Files logo" height="40"></a>
</p>

- **[LLM Wiki](https://llm-wiki.net/)**: LLM-compiled, Markdown-native knowledge bases with provenance, agent workflows and Obsidian compatibility.
- **[Planning with Files](https://github.com/othmanadi/planning-with-files)**: Markdown planning files that let AI coding agents resume work after context resets.

## License

MIT. See [LICENSE](https://github.com/brunofbloq/lliki/blob/main/LICENSE).
