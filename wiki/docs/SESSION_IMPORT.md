# Local Agent Session Import

`lliki sessions import` copies an existing local agent session into
`wiki/raw/sessions/` as private evidence (LLIKI-071, roadmap feature F02). It
copies bytes only: nothing is parsed, normalized, summarized or indexed.

## Support Matrix

| Agent | `--source` (file or directory) | `--last` | Note |
| --- | --- | --- | --- |
| Claude Code | yes | **yes** | repository matched by project folder name |
| Codex | yes | no, source-only | no repository marker in the stored path |
| OpenCode | yes (exported file) | no, source-only | shared SQLite database is refused, never copied |
| Pi | yes | no, source-only | repository match not machine-verified |
| Hermes | yes (exported file) | no, source-only | shared SQLite database is refused, never copied |

Source-only is a deliberate decision (DEC-039, LLIKI-090): `--last` is
supported for Claude Code only. For Codex, OpenCode, Pi and Hermes pass
`--source <file-or-dir>` or set `sessions.source_overrides.<agent>` to a
directory you vouch for. `--agent <codex|opencode|pi|hermes> --last` without an
override is refused with exit code 2 and changes nothing. Enabling `--last` for
another agent later needs per-agent validation first (see below).

## Command

```text
lliki sessions import --agent claude --last [--dry-run] [--json]     # Claude Code only
lliki sessions import --agent <claude|codex|opencode|pi|hermes> --source <file-or-dir>
lliki sessions import --source <file-or-dir>           # destination: manual/
```

- Destination: `wiki/raw/sessions/<agent>/` (`manual/` when `--source` has no
  `--agent`). A session file keeps its name; a source directory keeps its
  name and structure below `<dest>/<dirname>/`. `--last` for Claude Code copies
  `<session>.jsonl` plus the sibling `<session>/` directory (subagent
  transcripts, tool results) when present.
- Identical destination files are skipped; a differing destination file is a
  conflict: reported, never overwritten (exit code 1). Re-running is idempotent.
- Symbolic links (and junctions) in the source tree or destination are never
  followed; a symlink source is refused, symlinks inside a source directory are
  skipped and reported.
- Shared session databases (SQLite files: `*.db`, `*.sqlite*`, `-wal`, `-shm`,
  or the SQLite file header) are not copied individually: reported as
  unsupported. Export a session to a file and import that with `--source`.
- Private by default: `lliki init`/`update` create `wiki/raw/` and exclude it
  locally (DEC-040); the import also adds `wiki/raw/sessions` to the local
  `.git/info/exclude` (never the tracked `.gitignore`, DEC-014) before any file
  is written, so repositories set up before DEC-040 are covered; outside Git a
  warning is printed. `wiki/raw/` is skipped by index
  generation and doctor link checks, so session names never reach a tracked
  index. Session files already tracked by Git are reported, never untracked.
- `--dry-run` reports what would happen and creates nothing (no directories,
  no exclude entry).
- Session files can contain secrets (tool output, pasted text, tokens). A
  warning is printed after a real import; review before sharing anything.
- Configured overrides: `sessions.source_overrides.<agent>` in the user config
  (see `lliki config`). For Claude Code it replaces the `~/.claude/projects`
  root (the repository match still applies). For agents without a verified
  repository match it names a directory you vouch for as holding sessions of
  the current repository; `--last` then picks the newest file in it.

## Verification of Storage Locations and Repository Matching

Review date: **2026-12-19**. Method: (a) vendor documentation fetched on that
date; (b) read-only inspection of directory and file *names, sizes and
modification times* on the development machine (Windows 11). No session
content was read, printed or copied. Third-party descriptions (blogs, mirrors,
parsers) were used only as leads, never as evidence. `--last` is enabled for an
agent only when both the location and a path-based repository match are
verified; every other agent requires `--source` or a configured override.

| Agent | Storage (per OS) | Repository association | `--last` | Confidence | Source |
| --- | --- | --- | --- | --- | --- |
| Claude Code | `~/.claude/projects/<project>/<session-id>.jsonl` (+ `<session-id>/subagents/`, `tool-results/`) on Linux/macOS; `%USERPROFILE%\.claude\projects\...` on Windows; `CLAUDE_CONFIG_DIR` relocates `~/.claude` | Directory name is the launch working directory with every character outside `[A-Za-z0-9]` replaced by `-` (observed, with the user name replaced: `C:\Users\Ana Silva\.ao\data\worktrees\lliki\lliki-9` is `C--Users-Ana-Silva--ao-data-worktrees-lliki-lliki-9`; `...\lliki-v2.1-final\lliki` is `...lliki-v2-1-final-lliki`). Lossy: two different paths can collide. Docs also mention `<project>.<hash>` variants, treated as no match. | **enabled** | high for location (docs + machine); medium-high for the name rule (machine-observed on Windows, not documented, not observed on Linux/macOS) | https://code.claude.com/docs/en/claude-directory (paths, `subagents/`, 30-day default `cleanupPeriodDays`); structure inspection 2026-12-19 |
| Codex | `~/.codex/sessions/<YYYY>/<MM>/<DD>/rollout-<timestamp>-<id>.jsonl` (older files `.jsonl.zst` on the inspected machine); `~/.codex/sqlite/` holds a database | Not in the path: dated folders only. Association is inside the session data or the database, which this task does not parse. | **refused** (`--source` or override) | location medium (machine-observed, no official page found); repository match **Needs validation** | machine structure 2026-12-19; no vendor page found (developers.openai.com CLI pages fetched, no storage description) |
| OpenCode | `~/.local/share/opencode/opencode.db` (SQLite, WAL, ~0.6 GB here) on Linux/macOS and, as observed, Windows `%USERPROFILE%\.local\share\opencode\`; `OPENCODE_DB` overrides | Shared database: sessions are rows, not files | **refused**: unsupported individual copy | high (docs + machine) | https://opencode.ai/docs/troubleshooting/ ; machine structure 2026-12-19 (`storage/` holds only plugin folders) |
| Pi | `~/.pi/agent/sessions/--<path>--/<timestamp>_<session-id>.jsonl`; relocatable with `PI_CODING_AGENT_SESSION_DIR`/`sessionDir` | `<path>` = working directory without leading separator, `/`, `\` and `:` replaced by `-` (lossy; Windows drive-letter form not spelled out); header line also records `cwd` | **refused**: not installed here, rule not machine-verified (**Needs validation**) | location medium-high (docs); repository match medium | https://pi.dev/docs/latest/session-format (and `/sessions`) |
| Hermes | `$HERMES_HOME/state.db` (default `~/.hermes/state.db`), SQLite WAL | Shared database | **refused**: unsupported individual copy | location high (docs); not present on this machine (`~/.hermes` holds only `kanban.db` and `cache`) | https://hermes-agent.nousresearch.com/docs/developer-guide/session-storage |

### Needs Validation

Prerequisite for enabling `--last` for any further agent (not planned; see
DEC-039): a verified storage location, a repository match that needs no content
parsing, and synthetic-fixture tests for selection, byte identity, conflict,
dry-run, privacy and symlink refusal.

- Claude Code name rule on Linux/macOS and for non-ASCII or very long paths
  (such a path may be hashed or truncated, which lliki treats as no match and
  refuses). Re-check after Claude Code upgrades; formats are not a stable
  public contract.
- Codex: official storage documentation and a repository-match method that
  needs no content parsing.
- Pi: run on a machine with Pi installed to confirm the folder naming
  (especially Windows drive paths) before enabling `--last`.
- Hermes and OpenCode: whether the vendors offer a per-session export format
  worth supporting beyond `--source`.
- "Most recent" is decided by file modification time (DEC-020).

## Evidence

- Source: `src/lliki/core/sessions.py`, `src/lliki/cli.py`
- Tests: `tests/test_wp06_session_import.py`
- Requirement: [[tasks/LLIKI-071-wp06-local-session-import]]
- Decisions: [[decisions]] DEC-019 to DEC-023
- Last reviewed: 2026-12-19
