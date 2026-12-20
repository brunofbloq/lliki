# Development Workflow and Commands

This is the authoritative location for project-specific commands and environment
assumptions. Keep every recorded command executable and verified.

## Prerequisites

- Python 3.9 or newer.

## Build

No build step.

## Test and Static Analysis

```bash
python -m compileall -q app.py
```

## Flash, Run, and Debug

```bash
python app.py
```

## Validation Evidence

Wiki health: `lliki doctor --strict` and `lliki index --check`. Record other
results in the active task file.
