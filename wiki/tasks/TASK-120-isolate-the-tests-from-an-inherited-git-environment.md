---
id: "TASK-120"
type: task
title: "Isolate the tests from an inherited Git environment"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "75e38462a2d3"
completed: "2026-12-31"
---

# Goal

Running the tests never changes a repository or Git configuration of the person or hook that started them.

# Context

The tests start `git` and `lliki` with the caller's environment. Inside a Git hook, `GIT_DIR` and related variables are set, so a fixture command such as `git -C <temp> commit` acts on the caller's repository instead, and `git config user.email` writes to its configuration. The user's global Git configuration also reaches the fixtures.

# Scope

`tests/` only. No change to `src/`; a fault of lliki itself with `GIT_DIR` set is reported, not fixed here.

# Acceptance Criteria

- With `GIT_DIR` set to a throwaway repository, every test file run alone and the whole suite leave its HEAD, index and configuration unchanged, and pass.
- The tests do not read or write the user's global or system Git configuration.
- It works with the command CI runs, for one test file alone, and does not depend on a POSIX path.
- A regression test fails without the change.

# Implementation

- `tests/isolation.py` cleans the environment of the test process when it is imported: it drops every `GIT_*` variable except `GIT_EXEC_PATH` and `GIT_CEILING_DIRECTORIES`, sets `GIT_CONFIG_GLOBAL` and `GIT_CONFIG_SYSTEM` to `os.devnull`, and uses a temporary home folder. Dropping all of them, instead of a list of harmful names, also covers names that Git adds later.
- `tests/wp03_support.py`, the three benchmark scripts and the 22 test files that do not load one of these import it. One import per file is needed because `unittest` has no shared start-up that also covers one file run alone.
- `tests/test_isolation.py` runs six samples with `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE` at a throwaway repository, and fails when a new test file does not load the module.
- `wiki/docs/development-workflow.md` states the rule.

# Validation

- Before: with `GIT_DIR` at a throwaway repository and each test file run alone, 58 of 61 files changed that repository and 24 failed. The changes included commits, the index, `HEAD`, `user.email` in its configuration, `info/exclude` and the task counter.
- After: 0 of 62 files change it and all pass, on Python 3.14.
- `test_isolation.py` fails on the old test files.

# Result

The tests no longer touch the repository or the Git configuration of their caller.

Found and not fixed here, because it is in `src/`: lliki itself follows an inherited `GIT_DIR`, also with `--root` at another repository. `GIT_DIR=<a>/.git lliki init --yes --root <b>` writes the `/wiki/raw` exclusion to `<a>/.git/info/exclude` and leaves it out of `<b>`, so private files there are not excluded from Git; `lliki task -n` puts the task counter in `<a>`.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_isolation.py`: passed, 3 tests at `254cb59e1f7f` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `75e38462a2d3` to `254cb59e1f7f`
- Files changed: 29, fingerprint `c160532680ca`
  - `tests/bench_cli.py` @ `0983ae9ef8fe`
  - `tests/bench_traversal.py` @ `0d635cb0cdff`
  - `tests/bench_wp04.py` @ `7af1088a3757`
  - `tests/isolation.py` @ `cf8d62fd32b6`
  - `tests/test_agent_compatibility_evidence.py` @ `f4d7087bbab3`
  - `tests/test_agent_detection.py` @ `1e2f6eadebb7`
  - `tests/test_agent_independence.py` @ `ce26183e55cb`
  - `tests/test_agent_matrix.py` @ `ee4b290f6660`
  - `tests/test_append.py` @ `b47b09b804b4`
  - `tests/test_bare_lists.py` @ `00f1ca133804`
  - `tests/test_capture.py` @ `8ba251bd9891`
  - `tests/test_clean_clone_scratchpad.py` @ `c4284e9d1438`
  - `tests/test_cleanup_legacy_backups.py` @ `d57a3ec5fb09`
  - `tests/test_cli_subprocess.py` @ `b52b48fa76de`
  - `tests/test_filesystem_reliability.py` @ `35cdd3648c98`
  - `tests/test_frontmatter_compat.py` @ `3a74d38ea8d4`
  - `tests/test_isolation.py` @ `0c91f5625e26`
  - `tests/test_lliki.py` @ `f34cfdada422`
  - `tests/test_maintenance_loop.py` @ `0d3e64ad2ccf`
  - `tests/test_missing_wiki_warning.py` @ `f8616465b937`
  - `tests/test_onboarding_examples.py` @ `f5020a655715`
  - `tests/test_records.py` @ `ba21e14b557c`
  - `tests/test_ux1_help.py` @ `ea0d24495f07`
  - `tests/test_ux1_notes.py` @ `a7b7e20c4f1b`
  - `tests/test_ux1_setup.py` @ `605b10ddde30`
  - `tests/test_ux1_version.py` @ `0606f0ec13ac`
  - `tests/test_wp02_safety.py` @ `b896c1a4bbc8`
  - `tests/wp03_support.py` @ `720954fa6ad0`
  - `wiki/docs/development-workflow.md` @ `366a65118ffe`
- Checks: 1 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI: nothing is pushed.
<!-- lliki:managed:end id=task-completion -->
