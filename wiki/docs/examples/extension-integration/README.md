# Example integration: wiki health report

`wiki_health_report.py` shows how an independent tool integrates with Lliki
using only the documented interfaces of [EXTENSIONS.md](../../../../EXTENSIONS.md).
It is standard-library Python 3.9, is not part of the `lliki` package and is
never executed by Lliki. Copy it anywhere.

```bash
python wiki_health_report.py --root /path/to/repo                 # report on stdout
python wiki_health_report.py --root /path/to/repo --write-note    # also a private note
python wiki_health_report.py --root /path/to/repo --mark-stale wiki/docs/old.md --reason "superseded"
LLIKI_CMD="python -m lliki" python wiki_health_report.py          # custom launcher
```

What it demonstrates:

| Surface | Used for |
| --- | --- |
| `lliki version --contract --json` | refuse an unsupported contract (exit 3) |
| `doctor --stale --json`, `index --check --json`, `task list --json`, `search --revision-status ... --json` | read-only data, each gated on `schema_version` |
| `lliki note -n --private --stdin`, `lliki doc stale` | the only writes, both through lliki commands |
| exit codes `0`/`1`/`2` | `doctor` and `index --check` are accepted with 0/2 and 0/1; any other code disables that section |

Exit codes of the script: `0` healthy, `1` findings (stale indexes, errors,
stale documents, blocked tasks, unavailable sections), `3` lliki unavailable
or contract unsupported. A failing section never stops the others.

`tests/test_wp07_contract.py` runs it against a scratch repository.
