# Handover and Shared-Learning Trial Evidence

Recorded 2026-12-22 for the WP-04 handover work and the WP-06 AC-04
receiving-agent exercise.

The trials used only existing tools on one Linux machine with Python 3.14.10
and this checkout. `LLIKI_HOME` and `XDG_CACHE_HOME` were isolated and the work
happened in a temporary directory outside the repository. Receiving agents were
fresh Claude Code subagent sessions started through Orchestrator, with no prior
conversation history and only the stated files available. No real user skills
or global agent instructions were touched.

These are two representative exercises, not a multi-vendor matrix and not
hardware or build validation.

## WP-04 raw-session handover

The earlier WP-04 trial used a per-file verbatim selection option that has
since been removed. The current handover interface links one raw session file
into the context export, optionally starting at a prompt or line selected with
`-b`:

```bash
lliki context --root "$PROJECT" --task TASK-001 \
  --session "$PRIVATE/session.jsonl" --format markdown
lliki context --root "$PROJECT" --task TASK-001 \
  --session "$PRIVATE/session.jsonl" -b <prompt-id-or-text> \
  --format markdown
```

Behavior now verified by focused regression tests
(`tests/test_wp04_sessions.py`) on synthetic session fixtures:

- the whole file is included verbatim as one `session` item labeled by basename
  only, without echoing its directory or absolute path;
- `-b` with a unique prompt id/UUID or distinctive text includes from the
  matching line through EOF; a numeric pointer is used only when no line
  contains it as literal text; ambiguous text fails listing the 1-based
  candidate line numbers, and a missing or out-of-range pointer fails clearly;
- `--session` works without `--include-private` while private wiki documents
  stay excluded; `--include-private` keeps its existing meaning for wiki
  content;
- session exports stay offline (the interactive update notice is skipped),
  write nothing to the wiki, home cache or shared learning, and reject
  directories, traversal, symlinks, non-UTF-8, binary, empty and oversized
  files;
- with session content, optional ranked items yield first and mandatory
  context over the default budget exits 2 with no export; `--max-tokens` stays
  optional (default 6000; 0 disables the budget) and session content is never
  truncated or summarized.

The original receiving-agent handover exercise (a fresh Claude Code subagent
asked to continue a pending change from an export plus the trial project) was
not repeated for the new interface. Current evidence for `--session`/`-b` is
the automated regression suite above, not a fresh multi-agent handover trial;
see the limitations below.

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

The receiver task concerned dropped battery ADC readings and `adc.c` (trial repository), where
`ADC_IRQHandler` called `expensive_filter()` inline in interrupt context.

A fresh receiving agent (Claude Code) was given the receiver project, the user
config path and the authorized shared folder. Using ordinary local tools (`rg`
and direct reads), it:

- found shared lesson `sentry:LL-001` (`project_id: sentry`, `LL-001`,
  "Avoid blocking DMA callbacks");
- checked applicability against `adc.c` (trial repository) and the receiver's `bms` mapping,
  matching the inline processing in `ADC_IRQHandler` to the lesson root cause;
- applied the lesson locally: the interrupt handler now stores raw readings in
  a 256-entry ring buffer and `ADC_ProcessPending()` filters them outside
  interrupt context; it reported a `gcc -fsyntax-only` check with stubs (not a
  build or hardware run);
- added a concise local lesson `LL-002` in the receiver's
  `wiki/lessons_learned.md` citing shared provenance `project_id: sentry`,
  `LL-001` and the applicability check;
- left only `adc.c` (trial repository) and `wiki/lessons_learned.md` modified (`git status`);
  the shared snapshot and receiver `AGENTS.md` were unchanged, and no skill or
  global agent instruction was modified.

Thus the receiving agent found and applied a relevant lesson with its
project/record provenance using existing tools, with no automatic full-library
context injection and no skill modification.

## Offline update-check regression (M1)

`context --session` exports (whole file or with `-b`) skip the interactive
update notice, so no launch-cache write or PyPI request can occur. Focused
tests in `tests/test_wp04_sessions.py` cover the mocked-terminal guarantee
(`test_session_export_skips_interactive_update_notice`) and a positive control
for context exports without `--session`
(`test_context_export_without_session_still_checks_for_updates`). The same test
module covers verbatim session preservation, read-only exports, path safety and
budget refusal.

## Limitations

- The WP-06 retrieval/application exercise is one representative exercise; no
  other harnesses, models or projects were exercised.
- The receiving agent ran on the same machine through Orchestrator subagents.
- The new `--session`/`-b` handover is covered by automated regression tests on
  Python 3.14.10; no fresh multi-agent receiving exercise was run for this
  interface, and real Python 3.9, Linux and macOS runs are left to the CI
  matrix.
- The trial edits were syntax-checked only; no build, hardware test or release
  validation is claimed.
