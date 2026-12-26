# Safety and updates

How lliki protects existing content when it writes, and how to bring an older wiki up to date. Back to the [README](../../README.md).

## Safe update behavior

- Existing content is never blindly replaced.
- Managed sections are identified by HTML comment markers.
- Existing `CLAUDE.md` content is preserved; the stable managed contract is
  appended when no marker exists.
- Backups are created before managed updates; dashboard backups are kept in
  `wiki/tasks/.backup/`.
- `lliki cleanup` removes lliki's own backups once they are older than the
  retention period (`backups.retention_days`, default 7; `--retention-days`
  overrides it). That includes older backups made before ownership metadata
  existed, recognised by lliki's exact name
  `<name>.bak.<YYYYMMDD>-<HHMMSS>-<6 digits or 6 hex>` (`.BAK` too) in a lliki
  backup folder (`wiki/tasks/.backup/`, `.git/lliki/backups/`) or next to the
  existing `<name>` file. Other `.bak` / `.BAK` files (`x.BAK`, `x.bak.1`) are
  listed for manual review and never deleted. `lliki cleanup --dry-run` shows the
  plan and changes nothing.
- Decisions and lessons use append-only files.
- Context-sensitive wiki files are created with explicit `Needs validation`
  markers for LLM or human initialization.

## Updating an existing wiki

After upgrading lliki, run:

```bash
lliki update
```

The command applies deterministic safe updates and migrates the 0.3 layout (legacy names: `wiki/index.md` -> `wiki/wiki-index.md`, `wiki/tasks/dashboard.md` and the former `resume.md` -> `tasks-index.md`, docs/exploratory named indexes) without
losing manually maintained content, creates missing helper files, fixes the
scratchpad `.gitignore` rule, refreshes indexes, and runs structural
checks. It reports legacy `.lliki/` state and mutable wiki-index sections
without deleting or rewriting them.
