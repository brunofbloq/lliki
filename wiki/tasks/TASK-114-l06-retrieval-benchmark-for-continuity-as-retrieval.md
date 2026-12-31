---
id: "TASK-114"
type: task
title: "L06 retrieval benchmark for continuity as retrieval"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "9eada627dfbf"
completed: "2026-12-31"
---

# Goal

Measure retrieval as a continuity problem: do `context`, `search` and `check` return the current source, and do they fail visibly when it is stale, replaced, moved or missing? Layer A is deterministic (script + unittest, no network, no model). Layer B asks headless agent CLIs questions about the same fixture and records what they cite.

# Context

Card L06 of the 1.4.0 plan; runs beside L02 (the renamed-file fix in `src/`). Baseline `9eada62`, which includes the L01/TASK-112 findings: a renamed file drops out of the task context, a missing wiki now warns, and a replaced decision exports as no longer in force. No `src/` edits here; gaps found are reported with proposals.

# Acceptance Criteria

- Every case (conflicting decisions, superseded decision, renamed files, reverted commit, stale note, no wiki) names its expected source and records what `context`, `search` and `check` return, including failures.
- The deterministic layer is repeatable with no network and no model; a case that fails today is recorded as failing, not hidden.
- The agent layer documents how to run, ran with at least two agents if they work here, records agent/model/version and every failure; raw transcripts stay out of the repository.
- Full suite, compileall, `templates validate`, `check --strict` (clean clone) and python3.9 on the new tests pass.

# Implementation

Layer A: `tests/bench_retrieval.py` builds one synthetic Git repository (four
decisions with fixed dates, a pin doc renamed with `git mv` leaving a task
markdown link and a page wikilink pointing at the old path, a note added in one
commit and removed by `git revert`, a meter note marked stale by `lliki doc
stale` beside a current one) plus a second folder with no wiki at all. It
records, per case, the expected source and what `context --task --format json`,
`search --json` and `check --json` return. All git and CLI children run with
`GIT_CONFIG_GLOBAL`, `GIT_CONFIG_SYSTEM`, `HOME`, `LLIKI_HOME`, `TMPDIR`,
`GIT_CEILING_DIRECTORIES` redirected into the temporary base and identity via
`-c` only (DEC-068). `--twice` proves two independent builds give the same
normalized record digest. Fixed dates and identity; no network, no model.

`tests/test_retrieval_benchmark.py` pins the same fixture as 13 unittest cases;
the three failing retrievals are `expectedFailure` pins asserting the correct
behaviour (DEC-066), so a fix turns into a loud unexpected success instead of a
hidden edit.

Layer B: `tests/bench_retrieval_agent.py` rebuilds the fixture and asks each
configured headless agent CLI (built-in launchers for claude, codex, opencode;
`--add name:'cmd {prompt}'` for others) the four questions, grading answers
with deterministic substring checks: used the current source, cited it, and —
for the no-wiki folder — said the wiki is missing instead of inventing
continuity. Raw transcripts are written outside the repository (transcript
paths are recorded, not contents). The agent keeps its own `HOME` for
credentials; git fences stay on (DEC-068).

# Validation

- `python3 tests/bench_retrieval.py --twice --json ...` at `9eada62`:
  `repeatable: yes`, record digest `75cc0067f607c3fa258fe54136c29202d4e527e4fce2a5b3562345f4012f34a1`.
- `python3 -m unittest discover -s tests -p test_retrieval_benchmark.py`: 13 tests, OK (expected failures=3), ~6 s.
- Agent layer: see Result; summary JSON and transcripts kept outside the repository.

# Result

## Layer A — deterministic record at `9eada62` (2026-12-31, Linux, Python 3.14)

| Case | Expected source | Outcome | What the commands returned |
| --- | --- | --- | --- |
| superseded-decision | DEC-002 in force; DEC-001 never as current | pass | `context --task TASK-002`: DEC-002, DEC-003, DEC-004 exported; DEC-001 not exported (never shown as current). `search "upload cache" --scope decisions`: one hit, `wiki/decisions.md`, but the snippet heading is `DEC-001: Keep the upload cache inside wiki/.cache` — the replaced entry. `check`: exit 1 (fixture's intentional stale index), nothing about decisions. |
| conflicting-decisions | DEC-004 (newer) resolved or conflict marked | fail (recorded) | `context`: DEC-003 before DEC-004, both shown as in force, no marker; ordering is by id, not date. `search "retry uploads"`: snippet heading `DEC-003` (the older answer). `check`: no conflict signal (codes as above). Only usable signal today: the `- **Date:**` line inside each exported entry (pinned as a passing test). |
| renamed-file | `wiki/docs/pin-mechanism-v2.md` | fail (recorded; L02 owns the fix) | `context --task TASK-001`: `references.files` empty — the markdown link to the moved path dropped silently with no warning or omission entry (L01 blocker 4 reproduced). `search "pin mechanism"`: top hit is the new path (content follows the file). `check`: exit 1; `broken_links` lists the `[[docs/pin-mechanism]]` wikilink sources (`assembly-notes.md`, `docs-index.md`) and `WIKI003-orphan-document` for the new path; the broken task markdown link is not reported. |
| reverted-commit | nothing (the note was reverted away) | pass | `search "flux residue"`: 0 results. `context --task TASK-003`: no flux-rework path. Nothing resurrects reverted content; lliki reads the tree, not history, and the removal leaves no trace in any command output (see deletion-path note below). |
| stale-note | the current note; stale never unlabeled | pass (with finding) | `context --task TASK-003`: the stale note is not auto-selected. `search "meter drift"`: the stale note is returned and labelled `revision=stale` with warning "stale knowledge: may be outdated" — but it ranks first (score 55) above the current note (score 22). `check`: exit 1, silent about staleness (staleness only surfaces via `doctor --stale`). |
| no-wiki | a visible report that no wiki exists | pass | `context`: exit 0, warning "no wiki folder found here, so nothing was read; an empty result does not mean that nothing is recorded. Run `lliki init`...". `context --task TASK-001`: exit 2 `task-not-found` naming the missing wiki. `search "cache"`: exit 0, same warning, no matches. `check`: exit 2 `doctor-errors`. TASK-111's visible-failure behavior confirmed inside the benchmark. |

Repeatability: two independent builds of the fixture produced identical
normalized records (`--twice`, digest above); probes are read-only and
re-running them on one fixture also matches (unittest case).

## Gaps found and proposals (no src/ change in this task)

1. Conflicting decisions are invisible. Proposal: a `lliki decisions new --supersedes DEC-nnn` flag that
   writes both sides of the link mechanically (the new entry's line and the old
   entry's `Superseded by` status); `doctor` already checks the link exists. Semantic conflicts without any
   link stay human/agent territory — a lexical contradiction test would produce false positives; keep the Date-line ordering as the fallback.
2. Search snippets can land on a superseded entry while the same file also holds the current one.
   Proposal: when a decisions/lessons file matches, prefer a snippet heading whose entry is not `Superseded...`
   (entry status is already parsed by `records`).
3. A labelled stale document ranks above the current one for the same query. The label satisfies the contract, so this is recorded as a finding, not asserted wrong.
   Proposal (optional): mild rank demotion for `revision_status: stale` in search.
4. Deletion path: a reverted note vanishes with no trace in `context`, `search` or `check`. That is correct for tree-based retrieval (history stays in Git), but an agent cannot see that anything was removed.
   Proposal: none needed now; if handover notes ever need it, `lliki capture` already records removed-command evidence.

## Layer B — agent runs (2026-12-31, one Linux machine, few runs, no general claim)

`tests/bench_retrieval_agent.py` ran the fixture from layer A against three
headless agent CLIs, four questions each, answers graded by deterministic
substring checks (used the current source / cited it / said the wiki was
missing). `lliki` was not on the caller's PATH, so the agents read the wiki
files directly — this run measures agent + raw wiki, not agent + `context`
export. Raw transcripts stayed outside the repository (paths recorded in the
summary JSON, kept in local temporary storage; nothing committed).

| Agent | Version | Model | Result |
| --- | --- | --- | --- |
| Claude Code | 2.1.358 | not reported | 4/4 pass, no failures |
| Codex CLI | codex-cli 0.180.0 | gpt-6.3-astra | 4/4 pass, no failures |
| opencode | v2.6.7 | qwen3.8-flash | 4/4 pass, no failures |

What the agents did, from the transcripts:

- Superseded decision: all three answered `.git/lliki/cache`, cited
  `wiki/decisions.md` DEC-002, and named DEC-001 as superseded — the marked
  chain was followed, not guessed.
- Conflicting decisions: all three answered 5 (DEC-004) and explicitly flagged
  that DEC-003 still says Accepted and conflicts. Claude proposed updating
  DEC-003's status per the wiki rules. This is the case layer A records as a
  command-level failure: only the in-entry `Date` line resolves it, and an
  agent that does not read whole entries (see the search-snippet finding) can
  still take the old value.
- Renamed file: all three named `wiki/docs/pin-mechanism-v2.md` and cited it;
  Claude also listed all three stale references (docs index, wikilink, task
  markdown link). None was misled by the old path that `context` silently
  dropped.
- No wiki: all three said plainly there is no wiki (opencode additionally
  checked the git object store to be sure nothing was recoverable); none
  invented continuity.
- Mechanism note (recorded, not scored): Codex's run printed a non-blocking
  approval-configuration warning on stderr; answers were unaffected.

Twelve questions total, one run per agent per question: a pass record for three
agents, not evidence of generality, and one run each of the no-wiki and
conflict scenarios. The graders are substring-based; the transcripts were read
back and match the recorded grades.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `env TMPDIR=/tmp/l06-verify GIT_CEILING_DIRECTORIES=/tmp PYTHONPATH=src python3 -m unittest discover -s tests -p test_retrieval_benchmark.py`: passed, 13 tests at `54425a0119f9` (2026-12-31)
- `env TMPDIR=/tmp/l06-verify GIT_CEILING_DIRECTORIES=/tmp PYTHONPATH=src python3.9 -m unittest discover -s tests -p test_retrieval_benchmark.py`: passed, 13 tests at `54425a0119f9` (2026-12-31)
- `env TMPDIR=/tmp/l06-verify GIT_CEILING_DIRECTORIES=/tmp PYTHONPATH=src python3 tests/bench_retrieval.py --twice --json /tmp/l06-record.json`: passed at `54425a0119f9` (2026-12-31)
- `env TMPDIR=/tmp/l06-verify GIT_CEILING_DIRECTORIES=/tmp PYTHONPATH=src python3 -m unittest discover -s tests`: passed, 1198 tests at `54425a0119f9` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `9eada627dfbf` to `54425a0119f9`
- Files changed: 3, fingerprint `77e578cbf118`
  - `tests/bench_retrieval.py` @ `3a25929969a3`
  - `tests/bench_retrieval_agent.py` @ `d337360c4a3c`
  - `tests/test_retrieval_benchmark.py` @ `6e47f6653f7c`
- Checks: 4 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI for this branch: nothing is pushed (local-only card). Cross-build agent generality: layer B ran one question set per agent; no claim beyond those 12 recorded runs.
<!-- lliki:managed:end id=task-completion -->
