---
id: "TASK-124"
type: task
title: "Five-minute demo and release check"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "ad563d5aff09"
completed: "2026-12-31"
---

# Goal

Turn the onboarding example into a walkthrough that people can trust and copy, and check that the package is ready for a release.

# Scope

README first use, the minimal-repo example, `assets/demo.tape`, a first-use guide, command tables, known issues and the PyPI classifier. No change to `src/`, no version bump, no upload.

# Acceptance Criteria

- Install, setup, task, context and the next action for a second agent run as written in clean Bash, with the task ID that was created.
- A test runs the documented commands and compares the shown output.
- The demo script is tested; a missing recording is named.
- The mismatches listed in TASK-112 are fixed, or the reason is given.
- Wheel and sdist build, pass `twine check`, and the wheel works in a fresh environment.
- `tests/bench_cli.py` against `c9f7f4c` with at least 15 repeats, raw values kept here.
- A first-use guide that a newcomer agent can follow alone.

# Result

- `wiki/docs/FIRST_USE.md`: one guide that a newcomer agent can follow alone, with prerequisites, output, success rule and a list of what to report.
- The README "Get started" and the demo use the ID that `task -n --json` returns. The second agent needs no ID: `lliki context --format markdown --include-private` uses the active task.
- The 90-second script is in `wiki/docs/lliki-demo-cheatsheet.md`; `assets/demo.tape` types the same commands; its typing speed and pauses add up to about 77 seconds. **Missing: the recording `assets/demo.gif`, because VHS is not installed here.** The tape was never run in VHS; its commands were.
- `tests/test_first_use_guide.py` runs the commands of all three texts in Bash and compares the output they show. It runs the guide in one shell and again with a new shell for each block, with the line the guide gives for that. The install line is checked as text only. The two PowerShell tests run only where PowerShell is installed, so they have never run.
- `tests/bench_cli.py` keeps the single timings of a comparison in its JSON output.

## Mismatches from TASK-112

| Mismatch | Now |
| --- | --- |
| Fixed `TASK-001` in Get started | fixed |
| `task start` never mentioned | fixed, also in the sequence diagram |
| v1.0.0 called the first stable release | fixed: stable since 1.0.0 |
| Demo TODO; tape without `task start` | TODO removed, tape corrected; the cheat sheet names the missing recording |
| README list without `check`, `issues`, `capture`, `learning` | already fixed by TASK-122 |
| COMMANDS.md tables | `issues` added; `tasks`, `explore`, `lessons` and `doc` rows completed |
| Claude skill with `--agent claude` | README and INTEGRATIONS.md say which option installs it; KI-003 stays open for the behavior |
| Strict check fails on a new setup | intended; the guide says so |

KI-009 is a test that can wait forever, found during validation. KI-006, KI-007 and KI-008 record three problems found by TASK-120 and TASK-114. Each was reproduced again here.

## Release check

Built from commit `fdeefb0` in a new virtual environment outside the repository (build 1.6.1, twine 7.0.0, Python 3.14.10, Linux). Nothing was uploaded.

| Check | Observed |
| --- | --- |
| wheel and sdist | built; `twine check` passed for both |
| `lliki version`, `--version`, `version --json`, import, `pip show` | all 1.3.0 |
| metadata | `Development Status :: 5 - Production/Stable`, Python >= 3.9, no dependencies |
| installed package | same files as `src/lliki`, with 25 template files; `templates validate` passed |
| help | 840 bytes, the same as from the source |
| public 1.3.0 from PyPI | version aliases and import 1.3.0, `templates validate` passed, still `3 - Alpha`, help 1626 bytes |

The guide was followed in a new folder for each package, in Bash with an empty environment, by a script that ran every block. This is computer time, not the time a reader or an agent needs.

After the review the guide was followed once more from the same wheel, with a new shell for each block: every step exited 0, 5.23 s in total with two test suites running beside it.

| Package | Install | Steps 2 to 5 | Total | Next action shown |
| --- | --- | --- | --- | --- |
| wheel | 2.67 s | 0.57 s | 3.24 s | yes |
| public 1.3.0 | 2.77 s | 0.51 s | 3.28 s | no, as the guide says |

The version text is 1.3.0 for both, so it cannot tell the candidate from the public release.

The build warns that setuptools ends its support for `project.license` as a table and for license classifiers on 2027-02-18. Not changed here.

## Benchmark

`python3 tests/bench_cli.py --baseline-ref c9f7f4c --repeat 15`, alternating pairs, Linux, AMD Ryzen 7 4800H (16 threads), Python 3.14.10, Git 2.56.1. Load average 0.53 before and 0.86 after; a desktop and idle agent programs were open, nothing else of this task ran.

| Command | Before ms | After ms | Before bytes | After bytes | Same output |
| --- | --- | --- | --- | --- | --- |
| `tasks list --brief` | 130.1 | 131.2 | 239 | 239 | yes |
| `tasks list --json` | 130.5 | 131.9 | 776 | 776 | yes |
| `context --task TASK-001 --format json` | 136.6 | 138.5 | 4142 | 4142 | yes |
| `doctor --json` | 142.8 | 145.9 | 799 | 799 | yes |
| `index --check --json` | 133.2 | 136.6 | 306 | 306 | yes |
| `search budget --json` | 132.6 | 135.5 | 2861 | 2861 | yes |
| `learning sync --json` | 138.6 | 136.7 | 139 | 139 | yes |
| `version` | 130.2 | 132.6 | 12 | 12 | yes |
| `--help` | 123.8 | 126.7 | 1707 | 840 | no |

The medians differ by -1.9 to +3.4 ms; no saving in time is claimed. Raw milliseconds:

```text
tasks list --brief
  before 146.26 147.75 137.59 120.86 130.62 120.27 120.39 119.8 119.33 121.61 119.94 145.82 144.99 130.06 130.49
  after  149.08 131.21 123.34 133.13 132.97 151.27 121.72 121.85 125.15 123.69 122.91 120.29 148.38 147.25 147.06
tasks list --json
  before 130.47 128.38 143.05 147.35 147.9 129.89 149.48 148.58 145.13 128.17 130.1 116.63 144.22 129.84 120.26
  after  132.04 131.86 121.99 133.11 150.28 131.67 132.44 121.74 132.68 153.12 120.83 121.3 121.68 127.83 147.94
context --task TASK-001 --format json
  before 124.75 125.19 122.76 153.83 136.57 151.49 157.75 125.28 126.39 136.32 152.55 148.33 148.78 136.61 128.48
  after  127.97 128.26 157.04 155.68 139.45 139.62 137.62 155.49 129.09 129.1 138.64 138.48 142.5 129.48 131.09
doctor --json
  before 141.47 143.75 141.93 149.9 142.26 143.51 140.28 143.26 143.81 143.07 138.6 138.77 142.41 143.39 142.75
  after  145.94 170.24 146.8 146.12 146.54 173.4 146.1 145.04 144.4 145.07 143.36 145.51 145.5 144.7 148.17
index --check --json
  before 122.94 132.82 151.72 133.18 145.29 133.88 133.33 133.0 134.45 133.25 122.66 122.34 123.57 132.43 136.12
  after  125.83 124.83 152.63 149.81 156.44 137.63 135.42 135.88 136.61 137.69 126.56 124.56 125.15 154.73 153.22
search budget --json
  before 132.57 132.62 149.71 153.18 148.01 124.6 120.87 122.99 127.73 133.33 149.67 121.5 121.95 133.99 150.34
  after  134.41 134.31 125.69 161.25 160.74 126.03 123.0 135.5 155.06 147.89 147.44 125.16 125.21 149.16 136.6
learning sync --json
  before 135.15 120.96 152.67 138.57 134.74 122.67 148.38 146.26 150.68 150.58 134.63 132.31 129.85 149.61 152.98
  after  123.7 125.25 126.88 127.46 155.93 151.16 152.51 155.29 135.69 135.51 155.92 124.43 136.7 148.18 155.98
version
  before 119.96 130.71 133.35 120.08 131.88 119.29 132.54 129.91 131.83 130.22 131.02 119.37 130.5 119.81 129.79
  after  122.29 132.6 135.03 129.84 141.63 133.09 121.87 133.02 122.44 133.84 122.49 132.78 122.13 133.65 122.73
--help
  before 124.69 113.58 125.49 115.03 112.88 123.74 113.93 123.75 123.89 124.51 127.64 112.99 124.95 114.91 126.26
  after  127.66 126.8 116.45 126.66 128.09 115.86 127.01 117.64 116.88 126.69 116.4 126.73 116.41 127.67 116.04
```

# Validation

- Every test module as its own process with no `LLIKI_*` variable set: 66 modules, 1328 tests, 4 skipped, no failure on Python 3.14.10 and on 3.9. In one process with discovery, as hosted CI does it, on 3.14.10: no failure in 169 s, before the review added three tests.
- Review corrections: the guide failed with a new shell per command, because the advised line entered a folder that did not exist yet and the task ID was lost; the KI-006 workaround missed `GIT_COMMON_DIR` (now checked for `init` and `update`, with one and with both variables set); the demo said that nothing leaves the computer, although a command on a terminal can ask PyPI for a newer version; and the demo test compared no output, because it cut the expected text at a heading inside it.
- The guide test fails on the earlier guide, and on a lost ID, a wrong folder, missing or wrong expected output and a changed install line.
- A first run was invalid. Its shell exported `LLIKI_NO_INPUT`, `LLIKI_HOME` and `LLIKI_NO_UPDATE_CHECK`, which makes tests of those settings fail (reproduced: 40 failures, 4 errors), and kept standard input open, which stops one test forever (KI-009, also on the base commit).
- Not run: VHS and the recording, PowerShell, `pipx`, Windows, macOS and hosted CI.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_first_use_guide.py`: passed, 9 tests at `02c12e28c84e` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_onboarding_examples.py`: passed, 11 tests at `02c12e28c84e` (2026-12-31)
- `python3 -m lliki templates validate`: passed at `02c12e28c84e` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `ad563d5aff09` to `02c12e28c84e`
- Files changed: 13, fingerprint `c3971f2eb6e6`
  - `CHANGELOG.md` @ `e9da41467912`
  - `README.md` @ `12902cdb4534`
  - `assets/demo.tape` @ `2fd18418587b`
  - `pyproject.toml` @ `ae56c3ab90fc`
  - `tests/bench_cli.py` @ `d504cad001a5`
  - `tests/test_first_use_guide.py` @ `51e9e308d284`
  - `wiki/docs/COMMANDS.md` @ `0ebd15ec1818`
  - `wiki/docs/FIRST_USE.md` @ `8619d57bcc18`
  - `wiki/docs/INTEGRATIONS.md` @ `aac60ba33421`
  - `wiki/docs/development-workflow.md` @ `e554e67ce583`
  - `wiki/docs/docs-index.md` @ `66d2c6b6817a`
  - `wiki/docs/examples/minimal-repo/README.md` @ `df1d411610b5`
  - `wiki/docs/lliki-demo-cheatsheet.md` @ `3e9c40add9eb`
- Checks: 3 valid (see Recorded checks)
- Not verified: The demo recording (VHS is not installed), PowerShell, pipx, Windows, macOS and hosted CI: nothing is pushed.
<!-- lliki:managed:end id=task-completion -->
