---
id: "TASK-108"
type: task
title: "Recorded checks notice files opened by compiled code"
status: active
priority: normal
created: "2026-12-28"
updated: "2026-12-28"
tags: []
base_commit: "c09b8b6324ce"
---

# Goal

A recorded check never stays `valid` after a file it depends on changed, also when compiled code opened that file.

# Context

Issue #8: Python's audit hook reports `open`, not files opened by machine code. A check that read a SQLite database, or a board file through KiCad's `pcbnew`, stayed `valid` after the file changed. `VERIFY.md` listed the limit, but `run` gave no warning and `status` said that the files were unchanged. DEC-063 records the design.

# Acceptance Criteria

- The steps of issue #8 end with `outdated`.
- A check that loads a compiled module which can open files unseen watches every file, and says which module it was; `--watch` narrows it.
- Common compiled packages that open no files, and the standard library, do not widen a check.

# Implementation

- `src/lliki/core/verifyhook.py`: `import`, `sqlite3.connect` and `ctypes.dlopen` audit events, `DATA_ONLY`.
- `src/lliki/core/verify.py`: reasons, databases a check writes, status text.
- `wiki/docs/VERIFY.md`, CHANGELOG, `tests/test_verify.py`.

# Validation

- `tests/test_verify.py` on Linux, Python 3.13 and 3.9.
- With the real packages on Linux, Python 3.13: `lxml` widens; `numpy`, `pandas`, `yaml`, `markupsafe`, `coverage`, `pydantic`, `orjson`, `charset_normalizer` and `pytest` do not. The imported symbols of the listed packages were read with `nm`; reads by `numpy` and `pandas` were seen as Python `open` events.
