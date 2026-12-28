# Accessibility

## Commitment and scope

LLIKI aims to make local repository knowledge and task continuity usable for
developers with different abilities and working environments. Accessibility
is a design goal, not a claim of formal compliance.

This statement covers the core CLI and documentation in this repository.
Accessibility of external agents, terminals, editors, Obsidian, companion
viewers and other third-party tools depends on those projects.

## Supported environments

The CLI targets Python 3.9 or newer on Linux, macOS and Windows. CI checks
functional behavior across these operating systems; it is not an
assistive-technology test matrix.

Current features that may help users and automation:

- Keyboard-driven terminal commands and textual help (`lliki --help`).
- Human-readable Markdown knowledge files that can be opened in an editor
  chosen by the user.
- `LLIKI_NO_BANNER=1` to suppress the interactive welcome banner.
- `--non-interactive` on prompt-capable commands or `LLIKI_NO_INPUT=1` to
  fail fast if required input is missing, rather than waiting for a prompt.
- `--json` on commands that support structured output, for users or tools
  requiring machine-readable results.

See the [command reference](wiki/docs/COMMANDS.md) for available flags and
the [README](README.md) for setup.

## Known limitations and evaluation

LLIKI has not undergone a formal accessibility audit or systematic screen
reader, braille display or high-contrast testing. Compatibility with
specific assistive technologies has not been established.

The CLI uses ASCII art, Unicode borders and interactive menus. These may
be difficult to navigate with some screen readers or narrow terminals.
Documentation includes visual diagrams, animated images and tables, which
may not communicate every detail equally well in all reading environments.
Terminal encoding and third-party rendering can also affect accessibility.

## Contributor expectations

When adding or changing functionality:

- Provide clear labels, prompts, error messages and keyboard-operable paths.
- Do not rely solely on color, symbols, diagrams or animation to convey meaning.
- Prefer readable plain text and maintain non-interactive and structured
  output paths where applicable.
- Give meaningful images alternative text and provide a textual explanation
  of essential diagrams.
- Check narrow-terminal behavior and relevant output modes when changing CLI
  presentation. Record any accessibility testing performed and its limitations.

## Reporting barriers

Use the [Accessibility report](https://github.com/brunofbloq/lliki/issues/new?template=accessibility.md)
or a [blank issue](https://github.com/brunofbloq/lliki/issues/new?blank=1) if the
template itself is a barrier. Describe the affected task, expected outcome,
environment and any workaround that helped.

You may include assistive technology or terminal details if comfortable,
but do not provide medical information, credentials, private wiki content
or agent session transcripts.

The maintainers welcome accessibility feedback and will consider it during
issue triage and review. This statement should be revisited as features
change and accessibility testing produces new evidence.
