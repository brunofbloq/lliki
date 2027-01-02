# Minimal Lliki example repository

A tiny, already initialized repository: one source file (`app.py`) plus the
wiki and `AGENTS.md` that `lliki init` creates, with the project documents
filled in. Use it to try the validation commands, or as a reference layout.

```bash
cp -r wiki/docs/examples/minimal-repo /tmp/minimal-repo && cd /tmp/minimal-repo
lliki init --non-interactive      # no prompts; safe to repeat, preserves content
lliki status --strict             # exit 0 = healthy, 2 = errors or warnings, also stale indexes
lliki context --no-json           # where an agent should start reading
```

`lliki init --non-interactive` (like `--yes`) never prompts or reads stdin. It
exits `0` on success and `2` for invalid arguments or an operation Lliki
refuses as unsafe.

To start from scratch instead, copy only `app.py` into an empty directory and
run `lliki init --non-interactive`. A fresh wiki reports `needs-context`
warnings from `lliki status --strict` until its project documents
(`wiki/docs/*.md`) are filled in; this example already has them filled in.

To see how a task passes from one agent to the next, follow
[First use in five minutes](https://github.com/brunofbloq/lliki/blob/main/wiki/docs/FIRST_USE.md).

`wiki/tasks/scratchpad.md` is local, ignored handover state, so it is not part
of the example. `lliki init` (or the CI example) creates it when missing.

To validate a wiki in CI without modifying the repository, copy
[`../github-actions/lliki-validate.yml`](../github-actions/lliki-validate.yml)
to `.github/workflows/` in your own repository.
