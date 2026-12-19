---
id: LLIKI-066
type: task
title: WP02 - Match README integration content to roadmap
status: planned
priority: normal
created: 2026-12-19
updated: 2026-12-19
baseline_commit: e08244b30a2f2a9c1183946975d6ed95c326fd1f
tags: ["wp02", "readme"]
---
# LLIKI-066: WP02 - Match README integration content to roadmap

## Goal

Make the managed README section expose the repository knowledge links specified
by roadmap feature F08.

## Exact Gap Found

The generated section in `src/lliki/core/readme.py` uses the heading
“Project knowledge” and currently includes only Wiki index and Documentation
index links. The roadmap's generated section calls for “Project Knowledge
Base” and links to the knowledge base, knowledge index, documentation,
technical decisions, lessons learned, and development tasks. A Windows
scratch-repository run confirmed the existing user content, marker handling,
repeat update, and removal behavior, but the generated section omits those
required resources.

## Scope

- Align the managed section heading and links with the F08 generated-section
  requirements.
- Continue including only resources that exist and use paths relative to the
  README's location.
- Preserve unrelated README content and the managed marker convention.
- Add assertions for each expected link and repeat-update idempotency.

## Acceptance Criteria

- The managed README section has the specified heading and all specified
  links when the target resources exist.
- Relative links remain valid for nested README paths.
- Updating repeatedly creates no duplicate section and leaves unrelated text
  unchanged.
- Removing the managed section leaves unrelated README text unchanged.

## Expected Evidence

- Generated README content from root and nested README paths.
- Tests covering required links, idempotency, preservation, and removal.
- Full unittest, compileall, and template validation results.
