# Repository Rules and Protected Paths

This is the authoritative location for project-specific modification boundaries.

## Protected or Sensitive Paths

- `AGENTS.md`: contains a managed Lliki contract section; edit outside the
  managed markers only.
- `wiki/tasks/scratchpad.md`: ignored local handover state.

## Modification Procedures

Keep changes small. Refresh generated indexes with `lliki status --fix` after wiki
changes and validate with `lliki status --strict`.

## Repository Structure and Ownership

- `app.py`: application code.
- `wiki/`: project knowledge.

## Prohibited Changes

Do not commit the local scratchpad.
