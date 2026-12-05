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

From the `degiro_cli` repository root, install the CLI and its
GitHub-hosted `degiro_api` dependency:

```bash
python -m pip install .
```

Python 3.10+ is required. The `degiro` executable is installed as a console
script. The API repository must be publicly accessible to install this
dependency without GitHub credentials.

### Development with sibling repositories

When `degiro_cli` and `degiro_api` are checked out side by side, install the
local API in editable mode, then install the CLI without resolving its
GitHub dependency. Install the CLI's test dependencies separately:

```bash
python -m pip install -e ../degiro_api
python -m pip install --no-deps -e .
python -m pip install "keyring>=25.0" "pytest>=8.0" "pytest-asyncio>=0.23"
```

## Commands

```text
degiro login [--username USERNAME] [--save-device]
degiro config [--username USERNAME]
degiro account [--username USERNAME] [--json]
degiro portfolio [--username USERNAME] [--include-closed] [--currency {base,market}] [--json | --csv]
degiro portfolio-value [--username USERNAME] [--period PERIOD] [--json]
degiro products --product-ids ID[,ID...] [--username USERNAME] [--json]
degiro cash [--username USERNAME] [--json]
degiro movements [--username USERNAME] [--from-date YYYY-MM-DD] [--to-date YYYY-MM-DD] [--json]
degiro cash-flows [--username USERNAME] [--from-date YYYY-MM-DD] [--to-date YYYY-MM-DD] [--json]
degiro transactions [--username USERNAME] [--from-date YYYY-MM-DD] [--to-date YYYY-MM-DD] [--json]
degiro trades [--username USERNAME] [--from-date YYYY-MM-DD] [--to-date YYYY-MM-DD] [--currency {base,market}] [--json]
degiro dividends [--username USERNAME] [--from-date YYYY-MM-DD] [--to-date YYYY-MM-DD] [--json]
degiro logout [--username USERNAME]
```

`degiro login` authenticates and stores the session in the OS keyring owned
by `degiro_cli`.
All query commands reuse that stored session, so they do not ask for a
password when one is available. If no session is stored for the username,
they report an error telling you to run `degiro login` first and exit with a
nonzero status. If the stored session has expired, the command fails with a
"Session expired. Log in again." message and a nonzero status — it never
prompts for input. Only `degiro login` asks for credentials, so query
commands stay non-blocking and safe to run from scripts or cron.
If storing or loading the session fails, the CLI reports a storage error
instead of silently treating persistence as successful.

Set `DEGIRO_USERNAME` in the environment, or supply the username with
`--username`/the username prompt. The password is never accepted as a
command-line argument. Query commands support JSON output with `--json`;
`config` prints JSON with session identifier fields redacted. Errors return a
nonzero status.

For portfolio positions, use `--json` for JSON output or `--csv` for CSV
output. These options cannot be used together. The human-readable table shows
the unit price, value, and latent P/L in the account's base currency by default.
Use `--currency market` to show these values in each product's market currency;
base-currency values are converted using the account's FX rates. JSON and CSV
are unaffected by `--currency`: they retain the API fields and explicit
base-currency price fields. CSV also includes flattened `product_*` metadata
columns; per-currency P/L maps are encoded as JSON strings in their cells.

`portfolio-value` supports `ONE_MONTH`, `THREE_MONTHS`, `SIX_MONTHS`,
`ONE_YEAR` (default), `TWO_YEARS`, and `THREE_YEARS`. `products` accepts
comma-separated Degiro product IDs. `transactions`, `trades`, `dividends`,
`cash-flows`, and `movements` accept optional ISO date bounds and default to
the API's one-year range when omitted. Transactions, trades, and dividends
include product metadata. The `trades` table displays price, total, and fees in
the account's base currency by default. Use `--currency market` to display those
values in the product's market currency; fees are converted using the
transaction FX rate. JSON is unaffected by `--currency` and includes
`price_in_base_currency` and `base_currency`. Transaction and dividend tables
retain product-currency prices. Cash flows contain deposits and withdrawals,
while movements include all reported cash movements.

`degiro logout` does not ask for a password. It restores the session stored
in the CLI's OS keyring by a previous login, sends Degiro's logout request,
and removes the stored session. If no session is stored for the username, it
reports an error and exits with a nonzero status.

The CLI owns session persistence. `degiro_api` only keeps the active session
in memory and does not depend on a keyring or persist tokens.

If Degiro requires 2FA, the CLI completes the supported interactive flow:

- Authenticator app: enter the displayed 6-digit TOTP code.
- SMS: a code is requested, then enter the received 6-digit code.
- Degiro app: approve the prompt in the mobile app while the CLI polls.
- Device pass-code: enter the 6-digit pass-code shown by a trusted device.

Use `--save-device` to ask Degiro to remember the device after TOTP or SMS
login. This option is not stored between invocations.

Portfolio output includes product names, symbols, and trading currencies, so
it resolves product metadata with an additional API request. Portfolio and
trades commands also fetch account metadata to determine the base currency and
FX rates. `--include-closed` also requests inactive position rows. Positions
are sorted alphabetically by product name, falling back to product ID when a
name is unavailable. Cash movements accept ISO date boundaries;
the API defaults to a one-year range ending today when omitted.

The CLI is read-only and does not place orders or store plaintext
credentials. It persists session data, including device tokens, in the OS
keyring.

## Requirements and installation

The CLI supports Python 3.10 or later, matching `degiro_api`. The CLI
installs `keyring` for secure session persistence. For a normal
editable installation, the API dependency is fetched from GitHub. For
development against the sibling API checkout, use the commands above.
To install the API dependency from GitHub along with the development
dependencies, run:

```bash
python -m pip install -e ".[dev]"
```

Credentials must be obtained securely (for example, through a hidden prompt
or an explicitly configured environment variable). Do not save plaintext
passwords in project files, command history, logs, or test fixtures. The CLI
stores session data in the OS keyring; the API client itself is stateless
with respect to persistence.

## Development

Use test-driven development. See [AGENTS.md](AGENTS.md) for the required
red-green-refactor workflow, testing boundaries, and project conventions.

The CLI tests live in [`src/tests/`](src/tests/). Run them from the
`degiro_cli` repository root with:

```bash
python -m pytest
```

Tests must use mocked API responses or a fake `DegiroClient`; they must not
log in to or make requests against a live Degiro account.

## Related project documentation

- [`degiro_api README`](https://github.com/Uptacknerd/degiro_api/blob/main/README.md)
  describes the API client and its usage.
- [`degiro_api API reference`](https://github.com/Uptacknerd/degiro_api/blob/main/API.md)
  documents the observed endpoints and their known behavior.
