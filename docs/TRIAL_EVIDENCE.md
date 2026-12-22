# Handover and Shared-Learning Trial Evidence

Recorded 2026-12-22 for WP-04A (offline handover behavior and trial evidence)
and the WP-06 AC-04 receiving-agent exercise.

The trials used only existing tools on one Linux machine with Python 3.14.10
and this checkout (base `71e2707` plus the excerpt update-check fix in the
same change). `LLIKI_HOME` and `XDG_CACHE_HOME` were isolated and the work
happened in a temporary directory outside the repository. The pre-`--excerpt`
baseline was exported with `git archive` from `6ab9ab9` (the parent of the
WP-04 implementation `02e6039`). Receiving agents were fresh Claude Code
subagent sessions started through Orchestrator, with no prior conversation
history and only the stated files available. No real user skills or global
agent instructions were touched.

These are two representative exercises, not a multi-vendor matrix and not
hardware or build validation.

## WP-04 selective handover trial

### Trial inputs

A temporary repository was initialized with `lliki init --default --yes` and a
task asked to apply a pending retry change to `src/sampler.c`. Selected local
files were kept outside the tracked wiki:

`session-excerpt.md`:

```markdown
# Selected conversation excerpt (2026-12-22)

Sender agent:
The battery board bootloader watchdog resets the MCU after 3 failed sampling attempts, so the retry guard must keep max_retries at 3. The hardware team fixed the retry backoff at 50 ms; do not use exponential backoff.

Tool result (decision check):
constraint_id: WATCHDOG_LIMIT_3
agreed_values: max_retries=3, backoff_ms=50
```

`retry.diff`:

```diff
diff --git a/src/sampler.c b/src/sampler.c
index 7ba927b..5770f8b 100644
--- a/src/sampler.c
+++ b/src/sampler.c
@@ -1,8 +1,8 @@
 #include <stdint.h>
 
 /* Sampling retry guard for the battery board. */
-int max_retries = 10;
-int backoff_ms = 200;
+int max_retries = 3;
+int backoff_ms = 50;
 
 int sampler_should_retry(int attempts) {
     return attempts < max_retries;
```

### Gap before `--excerpt` (baseline `6ab9ab9`)

- `lliki context --root "$PROJECT" --task TASK-001 --max-tokens 4000 --format markdown`
  exited 0. The export contained 0 occurrences of `WATCHDOG_LIMIT_3` and 0
  occurrences of `max_retries = 3`. `src/sampler.c` appeared only as a
  referenced repository file path, not as content.
- Adding `--excerpt session-excerpt.md --include-private` exited 2 with
  `lliki: error: unrecognized arguments: --excerpt ...`; the option did not
  exist before WP-04.
- Trying the existing options
  `context --task TASK-001 --include-private --include src/sampler.c --evidence-content`
  exited 0 with the same 0 sentinel occurrences and reported
  `src/sampler.c: not-found - not a knowledge document (missing, outside wiki/, raw, template or backup)`.
  `--include` accepts wiki knowledge documents, while `--evidence-content`
  requires a task evidence reference to an existing repository file and would
  include the whole file rather than a selected portion. Manual shell
  concatenation has no budget accounting and would not preserve the existing
  export contract.
- A fresh receiving agent (Claude Code) was given the baseline export and the
  trial project, and asked for the agreed values and whether it could safely
  continue. It replied that the handover gives no values, noted that
  `src/sampler.c` currently has `10` and `200` but those are existing values
  rather than the agreed change, and identified the missing pending diff and
  hardware limits. It did not modify files.

This is the Section 6 Step 1 gap: without `--excerpt`, a real receiving agent
could not carry the selected raw constraints and diff safely from the export.

### With `--excerpt` (current branch)

```bash
lliki context --root "$PROJECT" --task TASK-001 --include-private \
  --excerpt session-excerpt.md --excerpt retry.diff \
  --max-tokens 4000 --format markdown
```

The command exited 0. The export contained `[excerpt] 1. session-excerpt.md`
and `[excerpt] 2. retry.diff`, preserved the selected text verbatim, included
`WATCHDOG_LIMIT_3` once and the diff lines `+int max_retries = 3;` and
`+int backoff_ms = 50;`. The trial repository working tree remained clean
after the export and no update cache file was created.

A fresh receiving agent (Claude Code) was given only this export and the trial
project, and asked to continue the task. It:

- applied the pending change to `src/sampler.c` only (`max_retries` 10 -> 3,
  `backoff_ms` 200 -> 50); `git status` showed `M src/sampler.c` and no other
  file;
- cited `constraint_id: WATCHDOG_LIMIT_3`, the agreed values, and the source
  labels `[task] Resume sampler retry change`, `[excerpt] 1. session-excerpt.md`
  and `[excerpt] 2. retry.diff`;
- did not run a build because the trial project has no build setup.

The bounded excerpt export retained the essential constraints and enabled
continuation of the handed-over task.

## WP-06 AC-04 receiving-agent retrieval/application exercise

An isolated shared-learning setup mapped two initialized repositories as
`projects` in user configuration: `sentry` (source) and `bms` (receiver), with
a dedicated shared folder. The source project recorded one approved lesson:

```bash
lliki lesson new --title "Avoid blocking DMA callbacks" --share-learning \
  --observed "Samples were missed during lengthy callback processing." \
  --root-cause "Processing was performed in interrupt context." \
  --resolution "Move processing outside the callback." \
  --prevention "Keep interrupt callbacks short."
```

The resulting `sentry.md` snapshot contained `schema_version: 1`,
`project_id: sentry`, record `LL-001`, and the approved fields.

Before the receiving agent ran, `lliki update` in the receiver added the short
managed guidance (mentioning `shared_learning.directory`, `rg`, applicability,
`--share-learning` and approval) but:

- receiver `AGENTS.md` contained 0 occurrences of `Avoid blocking DMA`,
  `sentry`, `LL-001` or the shared folder path;
- `lliki context --root "$RECEIVER" --task TASK-001 --format markdown`
  contained 0 occurrences of the lesson title, key or resolution text;
- the receiver repository was clean and had no local copy of the lesson.

The receiver task concerned dropped battery ADC readings and `src/adc.c`, where
`ADC_IRQHandler` called `expensive_filter()` inline in interrupt context.

A fresh receiving agent (Claude Code) was given the receiver project, the user
config path and the authorized shared folder. Using ordinary local tools (`rg`
and direct reads), it:

- found shared lesson `sentry:LL-001` (`project_id: sentry`, `LL-001`,
  "Avoid blocking DMA callbacks");
- checked applicability against `src/adc.c` and the receiver's `bms` mapping,
  matching the inline processing in `ADC_IRQHandler` to the lesson root cause;
- applied the lesson locally: the interrupt handler now stores raw readings in
  a 256-entry ring buffer and `ADC_ProcessPending()` filters them outside
  interrupt context; it reported a `gcc -fsyntax-only` check with stubs (not a
  build or hardware run);
- added a concise local lesson `LL-002` in the receiver's
  `wiki/lessons_learned.md` citing shared provenance `project_id: sentry`,
  `LL-001` and the applicability check;
- left only `src/adc.c` and `wiki/lessons_learned.md` modified (`git status`);
  the shared snapshot and receiver `AGENTS.md` were unchanged, and no skill or
  global agent instruction was modified.

Thus the receiving agent found and applied a relevant lesson with its
project/record provenance using existing tools, with no automatic full-library
context injection and no skill modification.

## Offline update-check regression (M1)

`context --excerpt` exports skip the interactive update notice, so no
launch-cache write or PyPI request can occur. Focused tests in
`tests/test_wp04_excerpts.py` cover the mocked-terminal guarantee
(`test_excerpt_export_skips_interactive_update_notice`) and a positive control
for non-excerpt context exports
(`test_context_export_without_excerpts_still_checks_for_updates`). Existing
tests cover verbatim excerpt preservation, read-only exports, consent and
budget refusal.

## Limitations

- One representative handover and one representative retrieval/application
  exercise; no other harnesses, models or projects were exercised.
- The receiving agents ran on the same machine through Orchestrator
  subagents; the baseline receiving agent was a separate fresh Claude Code
  session.
- The pre-`--excerpt` baseline was tested from an archived `6ab9ab9` source
  tree on Python 3.14.10, not from a Python 3.9 or other platform checkout.
- The trial edits were syntax-checked only; no build, hardware test or release
  validation is claimed.
