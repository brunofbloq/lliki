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

## KI-003: `lliki init --agent claude` does not install the Claude skill

- **Found in:** [[tasks/TASK-112-baseline-of-the-first-use-experience]] (2026-12-31)
- **Impact:** Claude Code can connect through `CLAUDE.md` and `.claude/skills/lliki/`. The setup wizard and `--integrate claude` create both; `--agent claude` creates only `CLAUDE.md`, and nothing says that the skill is missing.
- **Reproduce:** In an empty Git repository: `lliki init --yes --agent claude`, then `ls .claude` fails.
- **Workaround:** Use `lliki init --yes --integrate claude`.

## KI-004: A FIFO in place of the scratchpad or a task file blocks several commands

- **Found in:** [[tasks/TASK-115-handover-snapshots-and-doctor-checks-from-the-overdue-review]] (2026-12-31)
- **Impact:** The command waits forever instead of reporting the file. A FIFO scratchpad blocks doctor, check, context, task list, task show and index --check; a FIFO task file blocks doctor, index --check, search and context --task. Takeover and activation are not affected.
- **Reproduce:** In a repository with a wiki: `rm -f wiki/tasks/scratchpad.md; mkfifo wiki/tasks/scratchpad.md; timeout 5 lliki doctor` exits 124.
- **Workaround:** Remove the FIFO.

## KI-005: Some supersession sentences are missed or credited to the wrong decision

- **Found in:** [[tasks/TASK-115-handover-snapshots-and-doctor-checks-from-the-overdue-review]] (2026-12-31)
- **Impact:** `decision-supersession-unmarked` is a text heuristic. It misses a target after `e.g.`, on the next line, or in a sentence that holds an unrelated "no" or "not", and it credits "DEC-003 supersedes DEC-001" to the entry that contains the sentence.
- **Reproduce:** Give DEC-002 the decision text "Supersedes parts (e.g. the limit) of DEC-001." while DEC-001 is Accepted: `lliki doctor` does not warn. With "Supersedes parts of DEC-001." it does.
- **Workaround:** Write "Supersedes DEC-nnn" as its own sentence in the superseding entry.


## KI-009: One recorded-check test waits forever when standard input stays open

- **Found in:** [[tasks/TASK-124-five-minute-demo-and-release-check]] (2026-12-31)
- **Impact:** `tests/test_verify.py` calls `lliki integration hook` in the test process, and the hook reads standard input to its end. Started from a tool or CI runner that keeps standard input open without sending anything, the test suite never ends. The installed hooks are not affected: their caller closes the input.
- **Reproduce:** `sleep 60 | PYTHONPATH=src python3 -m unittest tests.test_verify.SafetyTests.test_nothing_but_run_and_rerun_starts_a_command` ends only when `sleep` does.
- **Workaround:** Run the tests with `</dev/null`.
