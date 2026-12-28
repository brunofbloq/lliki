# Contributing to LLIKI

Thank you for helping improve LLIKI. Contributions to the CLI, agent
integrations, documentation, tests, examples and accessibility are welcome.

Please follow our [Code of Conduct](CODE_OF_CONDUCT.md) and
[accessibility guidelines](ACCESSIBILITY.md).

## Before contributing

- Search [existing issues](https://github.com/brunofbloq/lliki/issues) and
  [pull requests](https://github.com/brunofbloq/lliki/pulls) to avoid duplicates.
- Use [issue templates](https://github.com/brunofbloq/lliki/issues/new/choose)
  for bugs, proposed features, documentation and accessibility barriers.
- Use [Discussions](https://github.com/brunofbloq/lliki/discussions) for
  questions and exploratory ideas. Discuss larger architectural or CLI
  changes before implementing them.
- Do not disclose vulnerabilities, credentials, private wiki content or
  agent sessions in public issues or pull requests. See [SECURITY.md](SECURITY.md).

## Development setup

You need Git and Python 3.9 or newer. Fork the repository, clone your fork,
and create a focused branch from an up-to-date `main`.

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it using the command for your shell:

- Bash (Linux/macOS): `source .venv/bin/activate`
- PowerShell (Windows): `.\.venv\Scripts\Activate.ps1`
- CMD (Windows): `.venv\Scripts\activate.bat`

From the repository root:

```bash
python -m pip install -e .
lliki --version
```

Read [AGENTS.md](AGENTS.md) and the [repository rules](wiki/docs/repository-rules.md)
before making changes, even when working without an agent. The
[development workflow](wiki/docs/development-workflow.md) documents additional
commands and environment assumptions.

## Design principles

- Keep core operations deterministic, local-first and agent-agnostic.
  Do not introduce mandatory LLM services, credentials or network dependencies.
- Prefer small, composable changes using the existing Python architecture.
- Preserve user-authored files, managed-section boundaries and safe
  filesystem behavior; test idempotency and failure paths where applicable.
- Maintain Python 3.9 compatibility and cross-platform behavior on Linux,
  macOS and Windows. Keep automation non-interactive when requested.
- Preserve the documented CLI and [extension contract](EXTENSIONS.md).
  Discuss breaking changes and document compatibility or migration impacts.
- Treat session imports, exported context and local handover state as
  potentially sensitive. Use synthetic fixtures rather than real project data.

## Validation

For code or template changes, run the checks used by CI from the repository
root with the editable installation active:

```bash
python -m unittest discover -s tests -v
python -m compileall -q src
lliki templates validate
```

Add or update regression tests for changed behavior. For documentation-only
changes, check the affected examples, commands and links. Review generated
template differences when modifying built-in templates.

CI exercises Python 3.9, 3.11 and 3.13 across Linux, macOS and Windows.
Report what you actually ran, the results and any checks you could not run.

## Submitting a pull request

1. Keep the diff focused and use descriptive commits.
2. Update relevant documentation, tests and compatibility notes.
3. Review the diff for secrets, unrelated changes, private sessions,
   scratchpad content and generated local state.
4. Open a pull request against `main`, complete the PR template and link
   any related issues.
5. Explain the problem, design decisions, validation and known limitations.
   Be prepared to revise your change based on maintainer review.

AI-assisted contributions are welcome. Contributors remain responsible for
understanding, reviewing and testing their changes, respecting licenses and
not sharing sensitive information with external providers. Disclose
material AI assistance in the PR and describe how the result was verified.

Contributions must be compatible with the project's [MIT license](LICENSE).
Only submit material you have the right to contribute.
