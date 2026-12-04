# Agent instructions

## Project purpose

Build a Python CLI that uses the sibling `../degiro_api` package to access a
user's Degiro account. Keep broker HTTP behavior in `degiro_api`; this project
owns session persistence, command parsing, input handling, output formatting,
and CLI-level error reporting.

The API currently supports authentication and read-only account, portfolio,
and cash queries. Do not invent unsupported API operations or present the CLI
as capable of placing orders. If order functionality is requested, first
confirm that `degiro_api` has a verified implementation to call.

## Required TDD workflow

For each behavior change, follow this sequence:

1. **Red:** Add or update a focused test that describes the user-visible
   behavior, including relevant failure cases. Run it and confirm that it
   fails for the expected reason.
2. **Green:** Implement the smallest change that makes the test pass. Keep
   command behavior and API-client interaction explicit.
3. **Refactor:** Improve names or structure without changing behavior, then
   rerun the focused test.
4. Run the narrowest relevant test selection, followed by the full test suite
   when practical. Report what was run and any remaining failures.

Do not implement first and add tests afterward. Do not weaken or remove a
meaningful test to get a passing result.

## Testing boundaries

- Unit tests must not use a real Degiro account or contact Degiro endpoints.
- Inject or substitute a fake `DegiroClient` for command tests. Test the API
  package separately using its existing mocked-HTTP testing patterns.
- Cover successful output and important errors, including invalid input,
  authentication/API failures, and non-zero command exit status where
  applicable.
- Avoid placing credentials, session IDs, or device tokens in fixtures,
  snapshots, captured output, or logs.
- Never test against production as part of routine validation. Any explicit
  request for live-account testing requires user direction and careful
  confirmation before making requests.

## Implementation conventions

- Reuse public methods and models from `degiro_api`; do not duplicate its
  endpoint URLs, authentication, cookies, or response parsing.
- The API client is asynchronous. Keep async handling contained at the CLI
  boundary and avoid creating nested event loops.
- Surface failures clearly to the user and return an appropriate non-zero exit
  status. Do not silently substitute empty or success-shaped data for errors.
- Do not expose passwords, session identifiers, or device tokens in terminal
  output. Read passwords without echo and avoid persisting them.
- Be conservative with network activity: no unnecessary polling, parallel
  requests, or automatic retry loops.
- Follow the repository's existing formatting, typing, and dependency
  conventions. Keep implementation and documentation aligned.

## Documentation

Update `README.md` whenever user-facing setup, commands, options, output
formats, or limitations change. Keep claims about trading and other API
capabilities consistent with what `degiro_api` actually implements.
