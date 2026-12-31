# CLI Benchmarks and Regression Guard (P2)

Recorded 2026-12-23 for P2 items 12–15 on one Linux machine with Python 3.14.10
and Git 2.56.1. Numbers are medians of repeated subprocess runs, measured with
`tests/bench_cli.py`; they are machine- and cache-dependent and are not
hardware, build or target-device validation.

## Method

`tests/bench_cli.py` builds a deterministic seeded temporary repository (three
tasks, a note, a doc with a resolved link, an exploratory document, a decision,
a shared lesson and a configured isolated shared-learning folder). Child
commands run with isolated `LLIKI_HOME`, `TMPDIR` and `GIT_CEILING_DIRECTORIES`,
`PYTHONPYCACHEPREFIX` under the temporary base, and `PYTHONPATH` pointing at the
source tree under test. `--baseline-ref`/`--current-ref` extract each ref with
`git archive` into isolated copies and alternate baseline/current paired runs.

Reported columns:

- **wall ms**: median wall time of one CLI subprocess invocation (includes
  Python startup), over the stated repeat count;
- **bytes**: raw UTF-8 stdout bytes of one timed run (not path-normalized:
  outputs such as `doctor --json` and `learning sync --json` include the
  absolute fixture base path, so these values vary with the temporary base);
- **tokens (~)**: `characters / 4` estimate (characters, not bytes; not a
  tokenizer);
- **same**: every timed paired run of baseline and current produced identical
  exit code, stdout and stderr, and both sides were repeat-stable (identical
  stdout, stderr and exit code across their timed runs). The script compares
  every timed pair, not only the last pair; the untimed warmup runs are not
  part of the comparison.

These measurements do not assert timing in the test suite. The deterministic
guard is `tests/test_benchmark_guard.py`: repeated outputs must match, JSON
shapes must be present, normalized output bytes must stay inside broad bounds,
and `LLIKI_AGENT=1` default output must equal the explicit JSON output. The
guard normalizes the fixture base path to `<BASE>` in its raw, forward-slash
and JSON-escaped forms before counting bytes, so JSON payloads with Windows
backslash escaping are bounded the same way on every platform.

Reproduce (from the repository root):

```bash
PYTHONPATH=src python tests/bench_cli.py --repeat 15
PYTHONPATH=src python tests/bench_cli.py --baseline-ref 6aa604f --current-ref ceb6759 --repeat 15
```

## Consolidated P2 before/after (6aa604f → ceb6759)

Pre-P2 baseline `6aa604f` vs the pre-P2-15 tip `ceb6759`; 15 alternating paired
runs per command on the seeded fixture. Every output was identical.

| Command | Before ms | After ms | Delta ms | Bytes | Tokens (~) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `tasks list --brief` | 140.0 | 111.3 | -28.7 | 239 | 59.8 |
| `tasks list --json` | 146.6 | 111.5 | -35.1 | 776 | 194.0 |
| `context --task TASK-001 --format json` | 155.9 | 121.0 | -34.9 | 3661 | 915.2 |
| `doctor --json` | 166.6 | 133.8 | -32.9 | 832 | 208.0 |
| `index --check --json` | 154.3 | 118.5 | -35.8 | 306 | 76.5 |
| `search budget --json` | 145.0 | 121.6 | -23.4 | 2861 | 715.2 |
| `learning sync --json` | 155.2 | 118.1 | -37.1 | 172 | 43.0 |
| `version` | 135.0 | 119.8 | -15.2 | 12 | 3.0 |
| `--help` | 139.8 | 115.0 | -24.9 | 1558 | 389.5 |

Median wall time fell by 15.2–37.1 ms across the nine commands with unchanged
output bytes and exit codes. Output bytes did not change for any explicit
command between these refs.

## Per-item measurements (repeat 9)

Each range compares the item's parent commit to the item tip, same fixture and
method; every output matched and output bytes were unchanged for explicit
commands. Those recordings checked the last paired run plus repeat stability
(identical stdout hash and exit code); reverified output identity with the
current script's all-paired-run stdout/stderr/exit-code comparison (repeat 5
per ref) held for all four item pairs and the consolidated comparison, without
rewriting the recorded wall-time values.

| Item | Refs | Median wall-time delta (9 commands) | Notes |
| --- | --- | --- | --- |
| P2-12 | `6aa604f` → `599483b` | -14.2 to +10.3 ms | `context --task ... --format json` -14.2 ms and `doctor --json` -13.3 ms; the rest are small/noise. `tests/test_gitinfo_overhead.py` asserts one combined `git rev-parse` for `git_info`, in-scope cache reuse, and one combined `rev-parse` per CLI invocation for `task show`; it does not assert the Git invocation count of every command in the benchmark table. |
| P2-13 | `599483b` → `45f6dec` | -21.5 to -31.9 ms | Every one of the nine commands improved in this run. |
| P2-14 | `45f6dec` → `ceb6759` | -8.9 to +5.8 ms | No positive wall-time claim: deltas are within noise and explicit outputs are unchanged. |
| P2-15 | `ceb6759` → working tree | -8.4 to +4.5 ms (repeat 7) | Fixture, guard tests and docs only; no `src/` change, outputs identical, no runtime gain claimed. |

## P2-14 `LLIKI_AGENT=1` profile effect

Commands that accept `--json` but were run without it, profile off vs profile
on (current ref `ceb6759`; repeat 15 in the consolidated run):

| Command | Off bytes | On bytes | Byte delta | Off ms | On ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| `tasks list --brief` | 239 | 422 | +183 | 114.4 | 117.3 |
| `context --task TASK-001` | 2940 | 3661 | +721 | 126.3 | 124.4 |
| `search budget` | 720 | 2861 | +2141 | 117.0 | 120.2 |

The profile changes those defaults to compact JSON (equal to the explicit
`--json` output); it is not a token-reduction claim. On this fixture the JSON
form is larger than the human text form and wall times are within noise.

## Limitations

- One Linux machine, Python 3.14.10, Git 2.56.1, warm filesystem caches, one
  deterministic fixture size; absolute timings will differ elsewhere.
- Wall time includes interpreter startup; run-to-run noise is several
  milliseconds, so small per-item deltas (including the P2-12 low end and P2-14)
  are not significant on their own. The full 15-repeat consolidated table is
  the more stable comparison.
- `characters / 4` is an estimate, not any model's tokenizer.
- Some outputs include the absolute fixture path (for example `doctor --json`
  and `learning sync --json`), which affects the raw byte counts in the tables;
  the deterministic guard normalizes the path to `<BASE>` (raw, forward-slash
  and JSON-escaped forms) before checking bounds.
- The deterministic guard tests output determinism, JSON shapes, normalized
  byte bounds and `LLIKI_AGENT=1` equivalence; they do not assert timings or
  Git invocation counts. `tests/test_gitinfo_overhead.py` covers the combined
  `git_info` lookup, in-scope caching and per-invocation reset for `task show`,
  not the Git call count of each benchmarked command.

## Optimization Phase 4: traversal pruning (75bd69d → f315a07)

Recorded 2026-12-24 on the same Linux machine and Python 3.14.10. Phase 4
replaces the `Path.rglob` walk in `indexing.iter_wiki_dirs` and the two doctor
document loops with pruned `os.walk(..., followlinks=False)` walks. Only the
pruning is in scope; read-reuse is not implemented.

### Method

- **Traversal counts and timings**: `tests/bench_traversal.py` builds a
  deterministic synthetic repository with 190 included wiki documents (plus
  generated indexes and tasks) and four excluded trees: `wiki/tasks/.backup`
  (150 folders × 4 `.md`), `wiki/raw/sessions` (120 × 4), `wiki/templates`
  (80 × 3) and `wiki/.obsidian` (40 × 2) — 390 excluded folders and 1400
  excluded Markdown files. It counts `scandir`, `listdir` and `open` calls
  below `wiki/` with `sys.addaudithook` and times in-process calls with a warm
  cache. The baseline ref was extracted with `git archive` and the same script
  ran against both sources.
- **CLI impact**: `tests/bench_cli.py --baseline-ref 75bd69d --current-ref
  f315a07 --repeat 11`, alternating paired runs; every timed pair produced
  identical stdout, stderr and exit code (`same` = yes for all nine commands).
- **Document-count scaling**: `tests/bench_wp04.py 100 300 1000` against the
  extracted baseline and the current source.

Reproduce (from the repository root):

```bash
PYTHONPATH=src python tests/bench_traversal.py --repeat 5
git archive 75bd69d | tar -x -C /tmp/lliki-base
PYTHONPATH=/tmp/lliki-base/src python tests/bench_traversal.py --repeat 5
PYTHONPATH=src python tests/bench_cli.py --baseline-ref 75bd69d --current-ref f315a07 --repeat 11
PYTHONPATH=src python tests/bench_wp04.py 100 300 1000
```

### Counts (synthetic excluded-tree repository)

| Operation | Metric | Before | After |
| --- | --- | ---: | ---: |
| `iter_wiki_dirs(wiki)` | `scandir` calls under `wiki/` | 800 | 5 |
| | folders returned | 45 | 5 |
| | median ms (200 runs) | 22.4 | 0.19 |
| doctor main-loop document listing | `scandir` calls | 800 | 127 |
| | `*.md` files listed | 1602 | 522 |
| | median ms (50 runs) | 14.4 | 5.7 |
| doctor orphan-check document listing | `scandir` calls | 800 | 46 |
| | `*.md` files listed | 1602 | 282 |
| | median ms (50 runs) | 14.4 | 2.6 |
| `refresh_indexes(root, dry_run=True)` | `scandir` calls | 890 | 15 |
| | `open` calls under `wiki/` | 337 | 217 |
| | median ms | 42.9 | 10.4 |
| `run_doctor(root)` | `scandir` calls | 3617 | 600 |
| | `open` calls under `wiki/` | 1056 | 1056 |
| | median ms (5 runs) | 221.0 | 123.5 |
| | issues reported | 318 | 278 |

The orphan-check listing after pruning is the main-loop listing minus the 240
`wiki/templates` files (522 − 240 = 282). `run_doctor` opened exactly the same
set of wiki files before and after (identical sorted opened-path digest) and
reported the same issues except 40 fewer `WIKI001-missing-folder-index`: the
hidden `wiki/.obsidian/chunk-*` folders that the old `iter_wiki_dirs` listed
(it dropped a hidden folder entry but kept its non-hidden descendants) are no
longer treated as wiki folders. `templates`, `.obsidian` documents and nested
`notes/templates`/`notes/raw` stay covered by the loops, as the unchanged
`open` count shows.

### CLI impact

`tests/bench_cli.py` (seeded fixture without large excluded trees, repeat 11):
deltas range from -3.2 to +3.4 ms across the nine commands, all within
run-to-run noise; outputs were identical. `tests/bench_wp04.py` (100/300/1000
documents, no excluded trees): before/after values differ by at most 4 ms
(for 1000 documents: `search` 181→182 ms, `index --check` 183→179 ms, index
refresh 60→57 ms). Neither fixture contains an excluded tree of significant
size, so no CLI-level gain is claimed from them; the gain above is on an
excluded-tree repository, where the same traversals run on every `index` and
`doctor` invocation.

### Limitations

- One Linux machine, Python 3.14.10, warm filesystem cache, one synthetic
  tree; absolute numbers differ elsewhere and are not a hardware claim.
- The synthetic tree is deliberately dominated by excluded trees to isolate
  traversal cost; real repositories have a different included/excluded mix.
- `run_doctor` in-process time includes Git subprocess calls and other
  non-traversal work; the `scandir`/`open` counts isolate traversal.

## Handover cost baseline (TASK-135, 1.4.0 head `8c7993e`)

Recorded 2026-12-31 on one Linux machine with Python 3.14.10 and Git 2.56.1.
**No agent ran**: `tests/bench_handover.py` builds six fixed repositories in a
temporary folder and runs, for each one, the calls that the 1.4.0 agent
instructions ask for in that situation. Calls are file reads or commands; a
command counts UTF-8 stdout and stderr. Bytes and characters are counted after
replacing machine data (`<BASE>` for the temporary path, `<DATE>` for dates,
`<SECONDS>` for command durations), so two runs on the same commit produce the
same result, byte for byte, apart from the named `machine_data` fields (Python
version and platform) in `--json`. **Tokens (~) are `characters / 4`, an
estimate and not a tokenizer.** `--json` records `chars` and `bytes` for every
call, and `--calls` prints the characters of each call, so a later comparison
shows which call holds the difference.

The six repositories are a normal handover in this worktree; the same handover
at real-project sizes; work stopped before the scratchpad note was written; the
same work active in another linked worktree of the clone; a fresh clone on
another machine; and the review of a finished task. The list of calls for each
repository, and the sentence of `CLAUDE.md` that asks for each one, is data in
`CALLS_BY_SCENARIO` in the script, so it can be changed when the instructions
change. A fact counts as present only when its fixed marker value appears in the
collected call outputs. Each fact text occurs only in its own source; a test
removes each source in turn and checks that the fact becomes missing while the
others stay present.

`large-handover` is generated, not copied, with sizes read once from this
repository at `8c7993e` and kept as constants in the script: a task file at the
75th percentile (5353 bytes), `wiki/decisions.md` with 75 entries and 143062
bytes (three named by the task), 20 other tasks and 23 docs (`wiki/docs`,
197648 bytes, median 5427). The calls are the same as `normal-handover`; a call
the instructions do not ask for (such as reading the whole decisions file) is
not added.

| Repository | Calls | Bytes | Tokens (~) | goal | open criteria | next action | blocker | commits | uncommitted files | failed checks | outdated checks | last failed command |
| --- | ---: | ---: | ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `normal-handover` | 7 | 8364 | 2091.0 | present | present | present | present | present | present | present | present | missing |
| `large-handover` | 7 | 18437 | 4609.2 | present | present | present | present | present | present | present | present | missing |
| `stopped-before-note` | 7 | 8321 | 2080.2 | present | present | missing | missing | present | present | present | present | missing |
| `linked-worktree` | 9 | 8745 | 2186.2 | present | present | missing | missing | present | missing | present | present | missing |
| `clone-other-machine` | 9 | 8460 | 2115.0 | present | present | missing | missing | present | missing | missing | missing | missing |
| `review-finished-task` | 6 | 8891 | 2222.8 | present | present | missing | missing | present | missing | present | present | missing |

The 1.4.0 instructions do not name a command that lists captured failures, so
`last failed command` is missing in every repository; the linked worktree does
not have the other worktree's unsaved scratchpad or uncommitted files, and the
clone has neither local check records nor captures. The baseline is a
measurement of the instructions and calls, not a timing claim.

Reproduce (from the repository root):

```bash
PYTHONPATH=src python3 tests/bench_handover.py
PYTHONPATH=src python3 tests/bench_handover.py --calls
PYTHONPATH=src python3 tests/bench_handover.py --ref 8c7993e --json /tmp/handover.json
```

`--ref` extracts another commit of lliki with `git archive` and measures it with
the same fixtures and calls, so TASK-142 can repeat the baseline on the 1.5.0
result. The script writes only under a temporary folder, sets `HOME`,
`LLIKI_HOME`, `GIT_CONFIG_GLOBAL` and `GIT_CONFIG_SYSTEM` away from the user's
values, and passes Git identity per call with `-c`.

### Limitations

- One Linux machine, fixed synthetic repositories and fixed fact markers; real
  repositories vary. Not verified here: Windows, macOS and hosted CI.
- The call list is the 1.4.0 agent contract (`CLAUDE.md`); when the instructions
  or the plain `lliki context` view change (TASK-136 to TASK-138), update
  `CALLS_BY_SCENARIO` and measure again.
- "Present" means the fixed value appears in a call output, not that the agent
  understood it or that the work is correct. No agent ran.
- `characters / 4` is an estimate, not any model's tokenizer.
- `large-handover` is generated with fixed sizes from one snapshot of this
  repository; it is a size class, not a copy of its content.
