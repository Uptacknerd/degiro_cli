# degiro_cli

`degiro_cli` is a command-line interface for working with a Degiro account,
built on the async Python client in the sibling `degiro_api` project. Its
purpose is to make account and portfolio information accessible from a
terminal without duplicating the broker's HTTP/API logic.

This is an unofficial project and is not affiliated with or endorsed by
Degiro. Use it only with your own account and at your own risk.

## Current scope

The CLI should expose operations supported by `degiro_api`, including:

- Logging in to Degiro.
- Logging out of Degiro and removing the stored session.
- Viewing account information and service configuration.
- Viewing portfolio positions and portfolio value history.
- Looking up product metadata.
- Viewing transactions, buy/sell trades, dividends, cash balances, cash
  movements, and deposits/withdrawals.

The current `degiro_api` client does not expose order placement. Therefore,
this CLI must not claim to execute trades or provide buy/sell commands unless
that capability is later implemented and verified in `degiro_api`.

The CLI should use the API client rather than calling Degiro endpoints
directly. Keep requests sequential and conservative; avoid polling, retries,
or other behavior that could generate unnecessary traffic.

## Project structure

```text
degiro_cli/
└── src/
    ├── degiro_cli/
    └── tests/
```

## Installation

From the repository root, install the project and its command:

```bash
python -m pip install -e .
```

Python 3.10+ is required. The `degiro` executable is installed as a console
script.

## Commands

```text
degiro login [--username USERNAME] [--save-device]
degiro config [--username USERNAME]
degiro account [--username USERNAME] [--json]
degiro portfolio [--username USERNAME] [--include-closed] [--json | --csv]
degiro portfolio-value [--username USERNAME] [--period PERIOD] [--json]
degiro products --product-ids ID[,ID...] [--username USERNAME] [--json]
degiro cash [--username USERNAME] [--json]
degiro movements [--username USERNAME] [--from-date YYYY-MM-DD] [--to-date YYYY-MM-DD] [--json]
degiro cash-flows [--username USERNAME] [--from-date YYYY-MM-DD] [--to-date YYYY-MM-DD] [--json]
degiro transactions [--username USERNAME] [--from-date YYYY-MM-DD] [--to-date YYYY-MM-DD] [--json]
degiro trades [--username USERNAME] [--from-date YYYY-MM-DD] [--to-date YYYY-MM-DD] [--json]
degiro dividends [--username USERNAME] [--from-date YYYY-MM-DD] [--to-date YYYY-MM-DD] [--json]
degiro logout [--username USERNAME]
```

`degiro login` authenticates and stores the session in the OS keyring.
All query commands reuse that stored session, so they do not ask for a
password when one is available. If no session is stored for the username,
they report an error telling you to run `degiro login` first and exit with a
nonzero status. If the stored session has expired, the command fails with a
"Session expired. Log in again." message and a nonzero status — it never
prompts for input. Only `degiro login` asks for credentials, so query
commands stay non-blocking and safe to run from scripts or cron.

Set `DEGIRO_USERNAME` in the environment, or supply the username with
`--username`/the username prompt. The password is never accepted as a
command-line argument. Query commands support JSON output with `--json`
(except `config`, which always prints the raw configuration as JSON); errors
return a nonzero status.

For portfolio positions, use `--json` for JSON output or `--csv` for CSV
output. These options cannot be used together. CSV includes position fields
and flattened `product_*` metadata columns; per-currency P/L maps are encoded
as JSON strings in their CSV cells.

`portfolio-value` supports `ONE_MONTH`, `THREE_MONTHS`, `SIX_MONTHS`,
`ONE_YEAR` (default), `TWO_YEARS`, and `THREE_YEARS`. `products` accepts
comma-separated Degiro product IDs. `transactions`, `trades`, `dividends`,
`cash-flows`, and `movements` accept optional ISO date bounds and default to
the API's one-year range when omitted. Transactions include product metadata
in CLI output; cash flows contain deposits and withdrawals, while movements
include all reported cash movements.

`degiro logout` does not ask for a password. It restores the session stored
in the OS keyring by a previous login, sends Degiro's logout request, and
removes the stored session. If no session is stored for the username, it
reports an error and exits with a nonzero status.

Note: the underlying `degiro_api` client saves the session in the
operating-system keyring on every successful login (see
[`../degiro_api/README.md`](../degiro_api/README.md)). The CLI does not
manage that store itself; it simply benefits from it.

If Degiro requires 2FA, the CLI completes the supported interactive flow:

- Authenticator app: enter the displayed 6-digit TOTP code.
- SMS: a code is requested, then enter the received 6-digit code.
- Degiro app: approve the prompt in the mobile app while the CLI polls.
- Device pass-code: enter the 6-digit pass-code shown by a trusted device.

Use `--save-device` to ask Degiro to remember the device after TOTP or SMS
login. This option is not stored between invocations.

Portfolio output includes product names and symbols and therefore resolves
product metadata with an additional API request. `--include-closed` also
requests inactive position rows. Cash movements accept ISO date boundaries;
the API defaults to a one-year range ending today when omitted.

The CLI is read-only and does not place orders or store plaintext
credentials. The `degiro_api` client persists the session and device tokens
in the OS keyring on login; the CLI does not manage that store directly.

## Requirements and installation

The CLI supports Python 3.10 or later, matching `degiro_api`. For development:

```bash
python -m pip install -e ".[dev]"
```

Credentials must be obtained securely (for example, through a hidden prompt
or an explicitly configured environment variable). Do not save plaintext
passwords in project files, command history, logs, or test fixtures. Session
persistence is handled by `degiro_api` through the OS keyring, which keeps
the data in the platform's secure credential store rather than in plaintext.

## Development

Use test-driven development. See [AGENTS.md](AGENTS.md) for the required
red-green-refactor workflow, testing boundaries, and project conventions.

The CLI tests live in [`tests/`](tests/). Run them (or the whole
repository suite, which also covers `degiro_api`) from the repository root
with:

```bash
python -m pytest degiro_cli/src/tests
```

Tests must use mocked API responses or a fake `DegiroClient`; they must not
log in to or make requests against a live Degiro account.

## Related project documentation

- [`../degiro_api/README.md`](../degiro_api/README.md) describes the API
  client and its usage.
- [`../degiro_api/API.md`](../degiro_api/API.md) documents the observed
  endpoints and their known behavior.
