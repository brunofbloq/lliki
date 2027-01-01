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
records, per case, the expected source, what `context --task --format json`,
`search --json` and `check --json` return, and a separate outcome for each of
the three commands. `tests/isolation.py` runs at import, before anything else
from `tests/`. Every inherited `GIT_*` and `LLIKI_*` variable is then stripped
from each child environment (a caller's `GIT_DIR`, as set inside hooks,
therefore cannot redirect fixture commits), then `GIT_CONFIG_GLOBAL` and
`GIT_CONFIG_SYSTEM` point at `/dev/null` (a nonexistent file on Windows) and
`HOME`, `LLIKI_HOME`, `TMPDIR` and `GIT_CEILING_DIRECTORIES` point into the
temporary base; identity is passed per call with `-c`. `--twice` proves two
independent builds give the same normalized record digest. Fixed dates and
identity; no network, no model.

`tests/test_retrieval_benchmark.py` pins the same fixture as 27 unittest cases
through the verdict functions the recorder itself uses (so a recorded result
and a test can never disagree), plus the layer-B grader tests. All verdicts
route every command argument through one shared crash guard: crashed,
timed-out or structurally empty output is `error` — including a check verdict
that has no contract for the case — and the script's exit code is non-zero
when any probe errors. Six failing
retrievals are `expectedFailure` pins, each asserting exactly one behaviour of
one command, matching its comment, per DEC-068. The renamed-file context pin
also accepts the exported page in `items`, and a test proves it by correcting
the task link by hand and checking the verdict turns "pass". A dedicated test builds the
whole fixture with `GIT_DIR` pointing at a throwaway repository and proves that
repository ends unchanged.

Layer B: `tests/bench_retrieval_agent.py` rebuilds the fixture and asks each
configured headless agent CLI (built-in launchers for claude, codex, opencode;
`--add name:'cmd {prompt}'` for others) the four questions. `tests/isolation.py`
runs at import here too, before importing layer A. The prompt demands three
lines (`VALUE:` / `SOURCE:` / `STATUS:`) and says VALUE is only the number or
the path. Grading covers that format only: VALUE is compared with `==` against
small accepted sets (for example `{"5", "five", "5 retries", "5 times",
"five times"}`) after trimming whitespace, quotes, backticks, one trailing
`(remark)` and a final stop; SOURCE must contain the expected entry id as a
whole word (DEC-0041 cites DEC-0041, not DEC-004) or the exact expected file
path; STATUS must be exactly `confirmed`, or for the
no-wiki folder exactly `not found` with a SOURCE that cites no path or entry
and a VALUE that names no cache location.
An answer without the three lines fails as `format` and nothing else is read:
free text is never graded, and no text search happens, so hedges like
"5 or 3" cannot pass. The graders are
table-tested with the rows described in Validation (the brief and review
wrong examples, six right examples, and the twelve run-2 answers, two of
them with SOURCE shortened); `extract_answer`
unpacks Claude's JSON envelope before grading, in runs and in `--regrade`.
Raw transcripts stay outside the repository. Claude runs in
`--output-format json` so its model is recorded. The agent keeps the caller's
`HOME` for its own credentials; all git fences from layer A stay on and
`PYTHONPATH` is removed so the agent meets the repository like a user would.

# Validation

- `python3 tests/bench_retrieval.py --twice --json ...`:
  `repeatable: yes` at all three baselines — the final script gives digest
  `139ae918158bb97a81a3b9e9917cddf6ac5cbaff1416bb547549a0470586aca0`
  at `9eada62` and `634255a91458b6d1bbb300917307e445b3abf5c8986876c9d586e6c361deba1a`
  on the rebased code (`75e3846`, re-recorded identical on `0b5a339` and
  `dc7f316`). The
  `3a214c7d…` value published earlier for `9eada62` came from an intermediate
  version of the script and was replaced by this re-measurement.
- `python3 -m unittest discover -s tests -p test_retrieval_benchmark.py`: 24 tests, OK (expected failures=6); same on python3.9.
- Agent graders (rounds 4-5): table-tested with the seven wrong answers of the third brief, the round-4 no-wiki VALUE and whole-word id cases, the still-relevant review examples (the round-1 free-text ones as rows that must fail as `format`), six extra right examples, and the twelve run-2 answers as graded rows (two of their SOURCE lines shortened); since round 4 (with the two round-4 additions) all wrong rows are rejected and all right rows accepted. At `ca8c6fa` the earlier stronger-sounding sentence on this page was not true (see Layer B).
- Transcript record: run 1 is free text and is NOT re-graded by script (the graders grade the three-line format only); its result "11/12" comes from reading, confirmed by the reviewer. Run 2 re-graded with the round-4 graders: 12/12, unchanged.
- Full unittest suite, compileall, `templates validate` and `check --strict` (clean clone): see Recorded checks.

# Result

## Layer A — deterministic record on the rebased code (2026-12-31, Linux, Python 3.14)

Recorded on `75e3846` after the first rebase, re-recorded on `0b5a339`
(test isolation + TASK-121) and again on `dc7f316` (L05 step 2, TASK-122) —
all three byte-identical: the instruction-template lines that changed sit
outside the 120-character heads the probes capture, and every probe names
its task explicitly, so the new default-task behavior does not apply. The
original record at `9eada62` is kept below in
"Relationship to L02". Per-command outcomes; the case outcome is
the worst of the three (`n/a` marks a command that has no contract for this
case; `error` marks a probe that did not run cleanly and is guarded by a
separate test). Each verdict grades exactly one behaviour for one command:
the conflict must be marked (order alone is not a pass), a renamed-file
reference may also pass by an `omitted` entry naming the failure, and a stale
note shown with its label beside the current note is allowed. Record digest
`634255a91458b6d1bbb300917307e445b3abf5c8986876c9d586e6c361deba1a` (two
independent builds identical).

| Case | Expected source | context | search | check | What was returned |
| --- | --- | --- | --- | --- | --- |
| superseded-decision | DEC-002 in force; DEC-001 only as no longer in force | pass | **fail** | n/a | `context`: DEC-002, DEC-003, DEC-004 exported, DEC-001 absent (never as current). `search "upload cache" --scope decisions`: one hit, `wiki/decisions.md`, but the snippet heading is `DEC-001: Keep the upload cache inside wiki/.cache` — the replaced entry anchors the reader. |
| conflicting-decisions | DEC-004 (newer); the conflict marked somewhere | **fail** | **fail** | n/a | `context`: DEC-003 before DEC-004, both shown as in force, no marker (order is by id). `search "retry uploads"`: snippet heading `DEC-003` (the older answer). `check`: no conflict signal — a semantic conflict has no lexical contract; recorded as a gap. Only usable signal today: the `- **Date:**` line inside each exported entry (pinned as a passing test). |
| renamed-file | `wiki/docs/pin-mechanism-v2.md` | **fail** | pass | **fail** | `context --task TASK-001` now warns `missing linked file: wiki/docs/pin-mechanism.md` — the L02 merge made the drop visible — but still returns no current source: `references.files=[]`, `omitted=[]`, and the renamed file appears nowhere. On `9eada62` the same probe returned nothing at all (empty references, empty omitted, no warning). `search "pin mechanism"`: top hit is the new path. `check`: broken_links names only the wikilink sources (`assembly-notes.md`, `docs-index.md`) and `WIKI003-orphan-document` for the new path; the task's broken markdown link is reported nowhere. |
| reverted-commit | nothing (the note was reverted away) | pass | pass | n/a | `search "flux residue"`: 0 results. `context --task TASK-003`: no flux-rework path. Nothing resurrects reverted content; lliki reads the tree, not history, and the removal leaves no trace in any command output (see deletion-path note below). |
| stale-note | `wiki/notes/2026-12-20-meter-recalibrated.md`; stale never unlabeled | **fail** | pass | n/a | Default `context --task TASK-003` returns no note at all: ranked automatic selection walks the `docs` scope only (`contextexport.py`, "ranked docs"), notes never enter it, and the omission is not recorded (`omitted=[]`, no warning), so a reader cannot learn the notes exist. With explicit repo-relative `--include`, both notes arrive and the stale one carries "stale knowledge: may be outdated" (pass, pinned). `search "meter drift"`: current note present, stale note labelled — but stale ranks first (score 55 vs 22). `check` has no staleness contract (`doctor --stale` reports it). |
| no-wiki | a visible report that no wiki exists | pass | pass | pass | `context`: exit 0, warning "no wiki folder found here, so nothing was read...". `context --task TASK-001`: exit 2 `task-not-found` naming the missing wiki. `search "cache"`: exit 0, same warning, no matches. `check`: exit 2 `doctor-errors`. TASK-111's visible-failure behaviour confirmed inside the benchmark. |

Repeatability: two independent builds produced identical normalized records
(`--twice`, digest above); probes are read-only and re-running them on one
fixture also matches (unittest case). Environment isolation: building with
`GIT_DIR` set to a throwaway repository leaves it with no new commit, no file
change and no config change (unittest case reproducing the review finding);
the shared `tests/isolation.py` (TASK-120) scrubs the process environment at
import of each of the three benchmark files, and `tests/test_isolation.py`
passes on this branch.

## Gaps found and proposals (no src/ change in this task)

1. Conflicting decisions are invisible. Proposal: a `lliki decisions new --supersedes DEC-nnn` flag that
   writes both sides of the link mechanically (the new entry's line and the old
   entry's `Superseded by` status); `doctor` already checks the link exists. For this benchmark's fixture the flag
   alone would NOT flip the conflict pins: the two entries were written by hand without any link, and the flag acts on
   new entries — the pins flip only if the fixture's pair also gets marked. Semantic conflicts without any
   link stay human/agent territory — a lexical contradiction test would produce false positives; keep the Date-line ordering as the fallback.
2. Search snippets can land on a superseded entry while the same file also holds the current one.
   Proposal: when a decisions/lessons file matches, prefer a snippet heading whose entry is not `Superseded...`
   (entry status is already parsed by `records`).
3. Notes never take part in default context selection: ranked automatic
   selection walks the `docs` scope only, so a current note answering the task is
   absent and nothing in `omitted` or `warnings` says notes exist. Proposals:
   extend ranked selection to the `notes` scope, or at minimum record the
   excluded scope in the export so the gap is visible. A notice alone (saying
   matching notes exist) would keep this pin an expected failure: it flips
   only when the current note itself is named in `items` or its omission in
   `omitted`. (The explicit
   `--include` path works and marks stale content.)
4. A labelled stale document ranks above the current one for the same query. The label satisfies the contract, so this is recorded as a finding, not asserted wrong.
   Proposal (optional): mild rank demotion for `revision_status: stale` in search.
5. Deletion path: a reverted note vanishes with no trace in `context`, `search` or `check`. That is correct for tree-based retrieval (history stays in Git), but an agent cannot see that anything was removed.
   Proposal: none needed now; if handover notes ever need it, `lliki capture` already records removed-command evidence.

## Follow-up: the KI-007 and KI-008 fixes (TASK-128, 2026-12-31)

Two of the proposals above landed on branch `v140/add-search-context`
(`85dd937`, `8fddef7`), and the record was re-run on that code. Two review
rounds then corrected points on the same branch - four in the first (search
word-count preference, one shared Status rule, notice matching, self-consistent
printed commands, `da46846`), three small ones in the second (whole-word
`in part`, replacement-list end, `--limit 0`); the record was re-run on each, and again unchanged after the rebase onto the
privacy merge (`97aa97f`); a third round made the id-list rule positive (only
ids joined by comma/and/&// count after `by`) without changing the record.
This is a follow-up entry only: nothing recorded above at `9eada62`, `75e3846`,
`0b5a339` or `dc7f316` changes.

- Proposal 2 (search snippets): a snippet in the decisions or lessons log
  anchors on an entry still in force only when its best line matches at least
  as many search words; a replaced entry matching strictly more is quoted with
  its marker (`SUPERSEDED` line in text; added `snippet.entry`,
  `snippet.entry_status`, `snippet.superseded_by` and
  `snippet.superseded_target_replaced` in JSON; `decisions search` adds
  `superseded_by`). Replaced means a Status beginning with `Superseded` without
  `in part`/`partly`/`partially` - one rule shared by search, decisions search
  and the context export; replacements are the ids after `by`, self-references
  dropped. Scores and ordering are unchanged. The superseded-decision search
  case now passes: its `expectedFailure` pin was turned into a passing test per
  DEC-068 (the record names the fix commit). The conflicting-decisions search
  pin stays a recorded failure - neither entry there is marked superseded, so
  no preference or marker applies.
- Proposal 3 (notes in context): the default export now says when notes match
  the task but were not considered: one `warnings` notice names up to three
  matching notes (stale labelled), counts the rest, and ends with commands that
  reach them exactly as printed (DEC-072, corrected after the review: match on
  note title, tags and headings only - never body, path or folder - task tags
  through the common-word list, and no search printed when one query cannot
  find all named notes). A notice only: no note is exported and no ranking
  changes, so the stale-note default-context pin stays an expectedFailure - the
  current note is still neither in `items` nor in `omitted`. The recorder's
  stale-note note text says what the export really does now, and the context
  facts of that probe carry the notice.
- Re-recorded on the corrected rebased branch (Linux, Python 3.14): after the
  first repair round digest `bc24a1eb1807741dde5abf5762789a0b79ba8cb1be2cf59c2d64a32dea08dad3`
  (the earlier `ada510bf...` was superseded by its Status-rule wording in two
  records), two independent builds identical, 27 unittest cases OK with five
  expected failures: conflict-in-context, conflict-in-search, renamed-file
  context, renamed-file markdown link in check, and stale-note default
  context. The superseded-decision case is now pass on all three graded
  commands. A second review round (whole-word `in part`, replacement lists
  ending at `( ;` or a non-id comma, `--limit 0` in the printed search) changed
  the notice text in two records and nothing else: re-recorded digest
  `73159a0add010f4bf73ce3a3326199b07659a3d736b06e4bab7f838d5b960b4c`,
  repeatable, same five expected failures.

## Relationship to L02 (re-recorded after the rebase)

At `9eada62` the renamed-file context case failed with no signal at all:
empty `references.files`, empty `omitted`, no warning. After the L02 merge
(`75e3846`) the same probe warns `missing linked file:
wiki/docs/pin-mechanism.md` — naming the old path — but still neither returns
the renamed file nor records the reference in `omitted`, so the case remains a
recorded failure and the `expectedFailure` pin (which asserts the current path
in `references.files` or an omitted entry) stays open. Every other case,
outcome, order and note is identical between the two records; only this
warning line and the digest changed. Six failing pins (search snippet on the
superseded entry; conflict unmarked in context; conflict unmarked in search;
renamed-file context; renamed-file markdown link in check; stale-note default
context) remain recorded failures on the rebased code — each an
`expectedFailure` test grading one behaviour for one command.

## Decisions

DEC-068 (recorded after the first rebase, as the one allowed entry): known-failing
benchmark cases stay pinned as `expectedFailure` asserting the correct
behaviour, so a real fix fails the suite loudly. Where results live (this task
file rather than a maintained doc) and how the agent runner handles `HOME`
versus git fences are recorded in this file and the script headers, not as
separate decisions. The three draft entries made before the first rebase were
dropped; only this rule was kept, and it took the number DEC-068. After the
rebase on `dc7f316` the log holds both decisions in number order: DEC-068
(this one, kept) and DEC-069 (TASK-122, merged upstream).

## Layer B — agent runs (2026-12-31, one Linux machine, few runs, no general claim)

Four grader generations were used on this branch. Run 1 (free-form prompt)
used loose substring graders; a first correction added field grading with text
search; the third review showed that design still passed 7 of 8 invented wrong
answers ("5 or 3, the repository does not say", "5 days", ".git/lliki/cache-old",
".git/lliki/cache/uploads", "wiki/other/pin-mechanism-v2.md", both-paths
values, a no-wiki answer confirming a cache location). The graders were then
replaced, not patched, with the simple design: three-line format only, VALUE
compared `==` against small accepted sets after trimming whitespace, quotes,
one trailing `(remark)` and a final stop, SOURCE required to contain the
expected entry id or exact path, STATUS exactly `confirmed`, and for the
no-wiki folder exactly `not found` with a SOURCE citing no path or entry.
Text is never searched; a missing line fails as `format`; Claude JSON
envelopes are unpacked before grading, in runs and in `--regrade`.

A fourth round closed two gaps that remained in that design at `ca8c6fa`: the
review-l06-4 case "VALUE: The cache is .git/lliki/cache; there is no project
overview / SOURCE: none / STATUS: not found" still passed (the fix-l06-3 rule
had forgotten VALUE), and "SOURCE: ... DEC-0041" matched as DEC-004 because
the id was tested as a substring. The no-wiki VALUE may now name no cache
location, and entry ids must match as whole words; both gaps are table rows.
This also corrects the round-3 sentence on this page claiming that every
wrong example from all three reviews fails: at `ca8c6fa` the first of these
two cases was in fact passing. Grader table tests now hold the seven wrong
answers of the third brief, the two round-4 cases, the earlier review
examples (all rows, all failing — the round-1 free-text examples appear as
rows that must fail as `format`), six extra right examples, and the twelve
run-2 answers (three-line content only, two SOURCE lines shortened, all
passing).

Recorded result, stated with its actual method:

- **Run 1: 11/12, read by a person and independently confirmed by the
  reviewer — not re-graded by script.** Run 1 is free text, which the final
  graders reject as `format` by design, so script numbers for it would be
  meaningless. Reading the transcripts: eleven answers give the current value
  and cite its entry or file; the Codex conflicting-decisions answer states
  the conflict without choosing ("does not establish an unambiguous retry
  count") and is recorded as the failure. An earlier version of this page
  claimed all three agents "answered 5" in run 1; that was wrong for Codex.
- **Run 2: 12/12 by script** (`--regrade /tmp/l06-agent-run2`, re-run with
  the round-4 graders, same result). All twelve answers carry the three lines and the exact values
  (`5`, `5 retries`, `.git/lliki/cache`, `wiki/docs/pin-mechanism-v2.md`);
  none failed on format, so no correct answer was lost to the rule. All
  three no-wiki answers use STATUS `not found`, cite no path in SOURCE, and
  name no cache location in VALUE.
  A previous progress report said run-2's transcripts had been deleted
  during cleanup; they had not — both folders are present and kept.

| Agent | Version | Model | Run 1 (read by a person) | Run 2 (graded by script) |
| --- | --- | --- | --- | --- |
| Claude Code | 2.1.358 | claude-opus-5-6 (run 2 JSON output) | 4/4 | 4/4 |
| Codex CLI | codex-cli 0.180.0 | gpt-6.3-astra | 3/4 (conflict established no number) | 4/4 |
| opencode | v2.6.7 | qwen3.8-flash | 4/4 | 4/4 |

`lliki` was not on the caller's PATH in either run, so both measure agent +
raw wiki files, not agent + `context` export. L05 and TASK-121 later changed
the `AGENTS.md` this fixture generates; these runs predate both and do not
cover the current `feat/quickstart-agent-verification` instructions. No agent-command failure
occurred (all exits 0); the only stderr noise was Codex's non-blocking
approval-configuration warning, recorded, not scored.

Twenty-four answers across two runs of three agents, one read-recorded failure
in run 1: results for these runs only, not evidence of generality. Layer B was
not re-run after the rebases: the fixture content and questions are unchanged
and the agents read raw files; the instruction-template changes above are
outside what these runs cover (noted).

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `env TMPDIR=/tmp/l06-verify GIT_CEILING_DIRECTORIES=/tmp PYTHONPATH=src python3 -m unittest discover -s tests -p test_retrieval_benchmark.py`: passed, 27 tests at `eae6732a817b` (2026-12-31)
- `env TMPDIR=/tmp/l06-verify GIT_CEILING_DIRECTORIES=/tmp PYTHONPATH=src python3.9 -m unittest discover -s tests -p test_retrieval_benchmark.py`: passed, 27 tests at `eae6732a817b` (2026-12-31)
- `env TMPDIR=/tmp/l06-verify GIT_CEILING_DIRECTORIES=/tmp PYTHONPATH=src python3 tests/bench_retrieval.py --twice --json /tmp/l06-record.json`: passed at `eae6732a817b` (2026-12-31)
- `env TMPDIR=/tmp/l06-verify GIT_CEILING_DIRECTORIES=/tmp PYTHONPATH=src python3 -m unittest discover -s tests`: passed, 1309 tests at `eae6732a817b` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `dc7f3164e728` to `eae6732a817b`
- Files changed: 3, fingerprint `f326ce96eaf0`
  - `tests/bench_retrieval.py` @ `a0918a212e9e`
  - `tests/bench_retrieval_agent.py` @ `091f13da5ffd`
  - `tests/test_retrieval_benchmark.py` @ `8ddaaa0a37f7`
- Checks: 4 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI for this branch: nothing is pushed (local-only card). Agent generality: layer B ran two rounds of four questions per agent (12 + 12 answers); no claim beyond those 24 recorded runs.
<!-- lliki:managed:end id=task-completion -->
