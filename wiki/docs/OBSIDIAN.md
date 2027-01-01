# Obsidian and the wiki graph

Browse the wiki as a human with Obsidian or the terminal graph viewer. Back to the [README](../../README.md).

## Obsidian workflow

Open the repository's `wiki/` directory as an Obsidian vault. Start at
`wiki-index.md`; each subfolder's `<folder>-index.md` links its documents and
child indexes as graph hubs. Follow `[[wikilinks]]` and Obsidian backlinks to
navigate without loading the whole vault. No community plugins, Dataview, or
Templater are required.

Tasks, notes, and explorations created by lliki use YAML front matter for
metadata and plain Markdown for content. See `wiki/wiki-rules.md` for field
conventions. Lliki's CLI and Markdown files also work without Obsidian.

## Wiki layout and agent flow

- `wiki/wiki-index.md` is the stable knowledge map for new work or workstream
  switches. Every `wiki/` folder has a named index (`docs-index.md`,
  `tasks-index.md`, `notes-index.md`, ...) that links its children.
- `wiki/decisions.md` and `wiki/lessons_learned.md` hold durable engineering
  memory.
- `wiki/tasks/` is the local folder where the tasks and related helper files will live.
  - `wiki/tasks/scratchpad.md` is ignored local resume memory for the active task.
  - `wiki/tasks/tasks-index.md` is the generated catalog for every task plus a
    generated `Current Task` route (the task selected by the local scratchpad;
    the index never links the ignored scratchpad file); closed tasks stay reachable by compact ID-only links.
- `wiki/notes/` holds lightweight notes that are not yet tasks, decisions, or
  maintained documentation.

The new agent flow is:

```text
Start or switch work:
  wiki-index -> named folder index -> focused source files

Resume known work:
  scratchpad -> task file -> git verification -> focus source files

Complete work:
  task result -> decisions/lessons/docs -> index refresh -> `lliki task complete <id>` (clears the scratchpad)
```

## Wiki graph view

The repository wiki can be explored with the companion `lliki-graph` terminal
graph viewer (interactive 2D/text-mode 3D TUI, plus a static `--print` frame).
This is this repository's `wiki/` rendered with `lliki-graph --print`:

![lliki wiki graph rendered in the terminal with lliki-graph](../../assets/wiki-graph.png)
