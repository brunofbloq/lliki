---
id: "TASK-121"
type: task
title: "L05 step 1: one validation call in the agent instructions"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "fa2dfe2e9024"
completed: "2026-12-31"
---

# L05 step 1: one validation call in the agent instructions

Replace the `lliki doctor --strict` plus `lliki index --check` pair with one
`lliki check --strict` (`--json` where the pair had it) in the managed agent
templates, the shipped skill, the maintenance-loop prompt, the repository's own
managed copies, wiki/docs/INTEGRATIONS.md, the minimal-repo and github-actions
examples, and the README diagram. Keep the single-command documentation in
COMMANDS.md, EXTENSIONS.md and KNOWLEDGE_SEARCH.md. Bump the template pack
version. Verify `check --strict` verdict parity with the pair for an error, a
warning, a stale index and a broken link.

## Acceptance

- Templates, skill, prompt, examples and README carry one validation call.
- skills/lliki/SKILL.md stays byte-identical to the Claude template (DEC-065).
- Parity of verdict and exit codes with the pair for error, warning, stale
  index and broken link.
- Full test suite, compileall, templates validate, check --strict in a clean
  clone, python3.9 on affected tests.

<!-- lliki:managed:start id=task-checks -->
## Recorded checks

- `bash /tmp/opencode/lliki-parity-check.sh`: passed at `fa2dfe2e9024` (2026-12-31)
- `python3 -m unittest tests.test_maintenance_loop tests.test_onboarding_examples tests.test_combined_check`: passed, 34 tests at `fa2dfe2e9024` (2026-12-31)
- `python3 -m lliki templates validate`: passed at `fa2dfe2e9024` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

L05 step 1 done: agent instruction text now validates with one
`lliki check --strict` (`--json` where the pair had it) instead of the
`lliki doctor --strict` plus `lliki index --check` pair. Changed: the four
managed templates (`src/lliki/templates/CLAUDE.md`,
`integrations/generic/AGENTS.md`, `integrations/hermes/HERMES.md`,
`integrations/claude/SKILL.md`), `prompts/maintenance-loop.md`,
`skills/lliki/SKILL.md` (byte-identical to the Claude template, DEC-065), the
repository's own `CLAUDE.md` managed section through `lliki update`,
`wiki/docs/INTEGRATIONS.md`, the `minimal-repo` and `github-actions` examples,
the README diagram and the validation recipes in `wiki/docs/COMMANDS.md`
(Examples-and-CI bullets and the maintenance-loop block). Template pack
0.13.0 -> 0.14.0 so installed copies refresh through `lliki update`.

Kept as they were, because they document the single commands themselves rather
than instructing the pair: the command reference sections of `COMMANDS.md`,
`EXTENSIONS.md`, `KNOWLEDGE_SEARCH.md`, `wiki/docs/BENCHMARKS.md`, and the
cheatsheet's per-command demo bullets.

## Validation

- Pair parity, measured on minimal-repo fixtures, strict and plain, `--json`
  verdict-identical: clean 0/0; error: pair 2, check 2, plain and strict;
  warning: strict pair 2, check 2 (plain both 1, because the same new document
  also makes an index stale; doctor alone passes without `--strict`); missing
  or stale index: strict pair 2, check 2 (doctor reports it as a warning),
  plain pair 1, check 1; broken link: strict pair 2, check 2, plain pair 1,
  check 1. No case where the pair and `check --strict` differ.
- `python3 -m unittest tests.test_maintenance_loop tests.test_onboarding_examples
  tests.test_combined_check`: 34 tests OK (check 2).
- `python3 -m lliki templates validate`: 0 errors, 0 warnings (check 3).
- Full unittest suite on python 3.14: 1240 OK (2 skipped), isolated TMPDIR,
  HOME and LLIKI_HOME in a temporary folder, no GIT_* variable set.
- Full unittest suite on python 3.9: 1240 OK (2 skipped), same isolation.
- `python3 -m compileall src/lliki tests`: clean.
- Root `CLAUDE.md` and `wiki/docs/examples/minimal-repo/AGENTS.md` verified
  byte-identical to their templates.
- `lliki check --strict` in a clean `--no-local` clone of the final commits:
  exit 0, 0 errors, 0 warnings, indexes current.

## Not verified

- Windows and macOS: no runners here (local only, nothing pushed); left to CI.
- Hosted CI: not run (no push).

<!-- lliki:managed:start id=task-completion -->
## Completion Evidence

- Commits: `75e38462a2d3` to `fa2dfe2e9024`
- Files changed: 20, fingerprint `bfa83c60ee35`
  - `CHANGELOG.md` @ `c9793598d225`
  - `CLAUDE.md` @ `fd4d9882b556`
  - `README.md` @ `468018976eb1`
  - `skills/lliki/SKILL.md` @ `c41f236c7c02`
  - `src/lliki/templates/CLAUDE.md` @ `fd4d9882b556`
  - `src/lliki/templates/integrations/claude/SKILL.md` @ `c41f236c7c02`
  - `src/lliki/templates/integrations/generic/AGENTS.md` @ `24355bcf3e25`
  - `src/lliki/templates/integrations/hermes/HERMES.md` @ `69fb436f2bdd`
  - `src/lliki/templates/prompts/maintenance-loop.md` @ `bc2eecf19a5a`
  - `src/lliki/templates/template-pack.json` @ `190f7ad42bc6`
  - `tests/test_maintenance_loop.py` @ `6ad5fab09010`
  - `tests/test_onboarding_examples.py` @ `697cb9113a60`
  - `wiki/docs/COMMANDS.md` @ `13d01bf26420`
  - `wiki/docs/INTEGRATIONS.md` @ `d8679c24a484`
  - `wiki/docs/examples/github-actions/lliki-validate.yml` @ `463c655ab18a`
  - `wiki/docs/examples/minimal-repo/AGENTS.md` @ `24355bcf3e25`
  - `wiki/docs/examples/minimal-repo/README.md` @ `732f32eaac68`
  - `wiki/docs/examples/minimal-repo/wiki/docs/development-workflow.md` @ `e82a76faea44`
  - `wiki/docs/examples/minimal-repo/wiki/docs/project-overview.md` @ `dd6beeb568e2`
  - `wiki/docs/examples/minimal-repo/wiki/docs/repository-rules.md` @ `120b2844e52d`
- Checks: 3 valid (see Recorded checks)
- Not verified: Windows and macOS runs and hosted CI: not verified; local-only work, nothing pushed.
<!-- lliki:managed:end id=task-completion -->
