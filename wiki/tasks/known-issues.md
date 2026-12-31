# Known Issues

Open issues. An entry stays listed, also while a task works on it, until the fix
is confirmed: `lliki issues resolve` records the fix in the task and removes it.
Handovers and task files name the entry (`KI-nnn`) instead of copying it, and
`lliki context` exports only the entries a task names. Add only problems you
confirmed. Never add a security hole: report it privately. This file has no front
matter because it is not a task.

## KI-001: A scratchpad without its `## Task` file line is not recognised as active

- **Found in:** TASK-098 (2026-12-25)
- **Impact:** `task standby` saves no handover snapshot for such a scratchpad, so its saved context does not reach another worktree, and `task show` does not report the task as active elsewhere. The scratchpad text is left in place; nothing is deleted.
- **Workaround:** Keep the `## Task` section and its `- **File:**` line when editing the scratchpad by hand.

<!--
## KI-001: Short title

- **Found in:** TASK-000 (YYYY-MM-DD)
- **Impact:** What goes wrong, and for whom
- **Reproduce:** The command or steps that show it
- **Workaround:** What to do until it is fixed, or TBD
-->

## KI-002: An ignored `.claude/` folder makes `lliki check --strict` fail in this repository

- **Found in:** [[tasks/TASK-112-baseline-of-the-first-use-experience]] (2026-12-31)
- **Impact:** With a `.claude/` folder that has no `settings.json`, as Claude Code creates in a worktree, `doc-missing-path` reports the reference in `wiki/docs/CAPTURE.md` and the strict check exits 2. A clean clone passes, so the result depends on local, untracked files.
- **Reproduce:** In a clean clone of `c9f7f4c`: `lliki check --strict` exits 0; after `mkdir .claude` it exits 2.
- **Workaround:** Run the strict check in a clean clone of the commit.

## KI-003: `lliki init --agent claude` does not install the Claude skill

- **Found in:** [[tasks/TASK-112-baseline-of-the-first-use-experience]] (2026-12-31)
- **Impact:** The README and `wiki/docs/INTEGRATIONS.md` say Claude Code connects through `CLAUDE.md` and `.claude/skills/lliki/`. The setup wizard and `--integrate claude` create both; `--agent claude` creates only `CLAUDE.md`, and nothing says that the skill is missing.
- **Reproduce:** In an empty Git repository: `lliki init --yes --agent claude`, then `ls .claude` fails.
- **Workaround:** Use `lliki init --yes --integrate claude`.
