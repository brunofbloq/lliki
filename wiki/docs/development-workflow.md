# Development Workflow and Commands

This is the authoritative location for project-specific commands and environment
assumptions. Keep every recorded command executable and verified.

## Prerequisites

- Python 3.9 or newer.
- `pip` for editable local installation.
- PowerShell on Windows for `scripts/install.ps1`; Bash for
  `scripts/install.sh`.
- Optional: `pipx` for user-level CLI installation.

## Build

Local editable install:

```bash
python -m pip install -e .
lliki --version
```

Build distributions, when the `build` package is available:

```bash
python -m build
```

Release CI builds wheels and source distributions from tags matching `v*`,
writes `SHA256SUMS`, uploads artifacts, and publishes to PyPI through the
configured GitHub Actions environment.

## Test and Static Analysis

Primary local regression suite:

```bash
python -m unittest discover -s tests -v
```

Every Python file below `tests/` runs `tests/isolation.py` by path, before it loads
another file from there; copy the line from an existing test. It drops inherited `GIT_*` variables and uses an empty Git
configuration and a temporary home folder, so the tests are safe to start from a
Git hook. A fixture repository sets its own identity.

`tests/test_first_use_guide.py` runs the commands of the README's "Get started",
[FIRST_USE.md](FIRST_USE.md) and the 90-second demo, and compares the output they show. It uses
PowerShell only where it is installed. Change those texts and the test together.

The hosted checks run the same suite in four parts side by side on each system:
`python tests/ci_parts.py 1` runs part 1, and without a number it lists the parts.
A new test module is put in a part by itself.

Syntax/package checks used by CI:

```bash
python -m compileall -q src
lliki templates validate
```

Deterministic CLI benchmark fixture (not collected by unittest discovery;
reports median wall time, stdout bytes and a characters/4 estimate):

```bash
PYTHONPATH=src python tests/bench_cli.py --repeat 15
PYTHONPATH=src python tests/bench_cli.py --baseline-ref 6aa604f --current-ref ceb6759 --repeat 15
```

Traversal-count benchmark for the pruned wiki walks (also not collected by
unittest discovery; reports `scandir`/`open` counts and in-process timings for
`iter_wiki_dirs`, `doctor` and `index` dry-run):

```bash
PYTHONPATH=src python tests/bench_traversal.py --repeat 5
```

Handover cost benchmark for the six fixed handover situations (also not
collected by unittest discovery; reports asked and assumed calls, bytes and a
`characters / 4` token estimate with the facts each output holds; no agent runs).
`--calls` prints the characters of every call, `--sizes REF` prints the sizes
`large-handover` fixes, and `--ref` measures another commit of lliki extracted
with `git archive` using the call list for that commit's contract:

```bash
PYTHONPATH=src python tests/bench_handover.py
PYTHONPATH=src python tests/bench_handover.py --calls
PYTHONPATH=src python tests/bench_handover.py --sizes 8c7993e
PYTHONPATH=src python tests/bench_handover.py --ref 8c7993e --json /tmp/handover.json
```

Recorded results and limitations: [BENCHMARKS.md](BENCHMARKS.md).

Public evidence: one script writes the table for people and the file for the website. Never edit those two by hand.
Measure on an idle machine, because the timings run first; `measure` needs `uv`.

```bash
python benchmarks/evidence.py measure --ref COMMIT
python benchmarks/evidence.py render
python benchmarks/evidence.py check
python benchmarks/continuity/bench.py selftest
python benchmarks/continuity/bench_scenarios.py check --out DIR      # DIR outside the repository; about 30 s
python benchmarks/continuity/bench_compare.py rehearse --out DIR     # 120 sessions with a script as agent; about 6 min
```

Useful Lliki structural checks while working in this repository:

```bash
lliki doctor
lliki context
lliki context --task TASK-042 --format markdown
lliki tasks                          # task list; read-only (refresh the index: lliki status --fix)
lliki task list
lliki decisions                      # decision list (also: lliki lessons)
lliki task standby --reason "..."   # lifecycle, see wiki/docs/TASK_CONTINUITY.md
lliki update
lliki templates diff
```

Use `--json` on supported commands when an agent or script needs
machine-readable output.

## Flash, Run, and Debug

This is a local CLI project; no firmware flash or target-device debug workflow
is evidenced.

Run the CLI directly after editable install:

```bash
lliki --help
lliki init --default --yes
```

On Windows consoles that cannot encode prompt box-drawing characters, set UTF-8
output for the command:

```powershell
$env:PYTHONIOENCODING='utf-8'; .\.venv\Scripts\lliki.exe init --default --yes
```

## Optional Semantic Code Search (ccc, opt-in)

LLIKI-051 pilot: `cocoindex-code` provides local semantic search over `*.py`
and `*.md`. It is external tooling; Lliki core never depends on it.

```powershell
uv tool install 'cocoindex-code[full]'   # ccc on PATH, local embeddings
ccc index                                # incremental; state in .cocoindex_code/ (gitignored)
ccc search "stale generated index"
```

Required setup on this machine (see LL-006): set
`~/.cocoindex_code/global_settings.yml` to
`Snowflake/snowflake-arctic-embed-m` with `query_params.prompt_name: query`;
the default xs model has unusable code recall and CodeRankEmbed crashes on
the pinned stack. Set `$env:PYTHONIOENCODING='utf-8'` for non-TTY shells.
Project settings live in `.cocoindex_code/settings.yml`
(includes `**/*.py`, `**/*.md`; excludes `.backup/`, scratchpad, hidden dirs).
The `ccc` agent skill under `.agents/skills/ccc/` and its `skills-lock.json`
are local-only: they stay in this checkout and are excluded from Git through
`.git/info/exclude`, not tracked.

## Validation Evidence

Record durable validation outcomes in the active task or relevant wiki page
when they affect project truth. Keep transient command output in the terminal
or in `wiki/tasks/scratchpad.md` only when it is needed for bounded local handover.
