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

- `tests/isolation.py` cleans the environment of the test process: it drops every `GIT_*` variable except `GIT_EXEC_PATH` and `GIT_CEILING_DIRECTORIES`, sets `GIT_CONFIG_GLOBAL` and `GIT_CONFIG_SYSTEM` to `os.devnull`, and uses a temporary home folder. Dropping all of them, instead of a list of harmful names, also covers names that Git adds later.
- Every Python file below `tests/` runs it by path, as `runpy.run_path(str(Path(__file__).with_name("isolation.py")))`, before it loads another file of the tests. One line per file is needed because `unittest` has no shared start-up that also covers one file run alone.
- By path and not with `import`: with an unrelated `isolation.py` on `PYTHONPATH`, the first version isolated nothing and a test still committed into the caller's repository. A relative import works only in the package form, and a rare module name makes a collision unlikely but not impossible. A path has no name to look up and is the same line in every form.
- `isolation.py` then puts `tests/` first on the import path, so `wp03_support` and the other shared files are the ones of this repository, and raises `ImportError` when a module with such a name is already loaded from elsewhere.
- `tests/test_isolation.py` runs nine samples (discovery, package, module, single file and benchmark) with `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE` at a throwaway repository and with foreign `isolation.py` and `wp03_support.py` first on `PYTHONPATH`. It also fails when a file in any folder below `tests/` does not run the module first.
- `wiki/docs/development-workflow.md` states the rule.

# Validation

- Before: with `GIT_DIR` at a throwaway repository and each test file run alone, 58 of 61 files changed that repository and 24 failed. The changes included commits, the index, `HEAD`, `user.email` in its configuration, `info/exclude` and the task counter.
- After: 0 of 62 files change it and all pass, on Python 3.14.
- `test_isolation.py` fails on the old test files and on the first version, which used `import isolation`.

# Result

The tests no longer touch the repository or the Git configuration of their caller.

Found and not fixed here, because it is in `src/`: lliki itself follows an inherited `GIT_DIR`, also with `--root` at another repository. `GIT_DIR=<a>/.git lliki init --yes --root <b>` writes the `/wiki/raw` exclusion to `<a>/.git/info/exclude` and leaves it out of `<b>`, so private files there are not excluded from Git; `lliki task -n` puts the task counter in `<a>`.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_isolation.py`: passed, 5 tests at `5a72d829bee6` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `93879c5a26e5` to `5a72d829bee6`
- Files changed: 68, fingerprint `de660fad83e6`
  - `tests/bench_cli.py` @ `9ea9f1c9f8a0`
  - `tests/bench_traversal.py` @ `4e84fe3e7e68`
  - `tests/bench_wp04.py` @ `762731ef8c2d`
  - `tests/isolation.py` @ `16496113aa5c`
  - `tests/test_agent_compatibility_evidence.py` @ `e2d8023135d6`
  - `tests/test_agent_detection.py` @ `c1da58294c75`
  - `tests/test_agent_independence.py` @ `e602e1df6159`
  - `tests/test_agent_matrix.py` @ `94cc079b4c69`
  - `tests/test_agent_profile.py` @ `72706bf26a45`
  - `tests/test_append.py` @ `e000e29af0ae`
  - `tests/test_bare_lists.py` @ `945198d559b4`
  - `tests/test_benchmark_guard.py` @ `03e3a9bb5b67`
  - `tests/test_capture.py` @ `995cdc8d4076`
  - `tests/test_change_summary.py` @ `b6181551451e`
  - `tests/test_clean_clone_scratchpad.py` @ `25aea0894d1b`
  - `tests/test_cleanup_legacy_backups.py` @ `d48d2a017e3c`
  - `tests/test_cli_subprocess.py` @ `82af746115b5`
  - `tests/test_combined_check.py` @ `11db6b9c8aab`
  - `tests/test_completion_evidence.py` @ `54b1904a4c57`
  - `tests/test_context_budget_config.py` @ `e4ba68a457a2`
  - `tests/test_context_entries.py` @ `9dbe6ec5e566`
  - `tests/test_context_resume.py` @ `950e390a684a`
  - `tests/test_creation_ux.py` @ `843c235ff4e9`
  - `tests/test_filesystem_reliability.py` @ `936014dbefc1`
  - `tests/test_first_use.py` @ `64ff70c23848`
  - `tests/test_frontmatter_compat.py` @ `5270a166b9d5`
  - `tests/test_gitinfo_overhead.py` @ `10e8adcd968e`
  - `tests/test_index_consistency.py` @ `f93c460fe52d`
  - `tests/test_isolation.py` @ `3006851a1f01`
  - `tests/test_issues.py` @ `f89be7a66e2a`
  - and 38 more (`git diff --stat 93879c5a26e5 5a72d829bee6`)
- Checks: 1 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI: nothing is pushed.
<!-- lliki:managed:end id=task-completion -->
