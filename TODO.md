# TODO

## Complete

- [x] Split the 457-line CLI `OutputMixin` into focused modules/renderers for
  JSON, CSV, text tables, currency conversion, and number/date formatting.

## In progress

- None.

## To do
- [ ] Replace the CLI's mixin composition in `DegiroCLI` with explicit
  collaborators or services that expose clear responsibilities.
- [ ] Replace nested command dispatch in `CommandMixin` with command handlers
  or a command registry.
- [ ] Split CLI parser construction in `ParserMixin` into small helpers for
  command groups and keep command-specific options aligned with each command.
- [ ] Extract CLI application orchestration from `main()` for username/password
  prompting, async execution, shared error handling, and exit-status handling.
- [ ] Split the 1172-line CLI test module into focused authentication, query,
  output-format, and error-handling modules, with shared fixtures/fakes.
- [ ] Review `SessionStore` abstraction boundaries and extract keyring
  serialization or operational helpers only if session-store growth requires
  them, preserving the module's clear persistence role.
