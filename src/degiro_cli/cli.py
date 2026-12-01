"""Command-line interface for read-only Degiro account queries."""

from __future__ import annotations

import argparse
import asyncio
import csv
import getpass
import json
import os
import sys
from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from typing import Any, Callable, Sequence

import httpx

from degiro_api import DegiroClient, DegiroError
from degiro_api.exceptions import (
    AccountBlockedError,
    InAppTotpRequiredError,
    SmsRequiredError,
    TotpRequiredError,
)
from degiro_api.models import Position


def _iso_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "date must use YYYY-MM-DD format"
        ) from exc


def _format_movement_date(value: str) -> str:
    """Render an ISO 8601 movement timestamp as ``YYYY-MM-DD HH:MM:SS``."""
    try:
        return datetime.fromisoformat(value).strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return value


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="degiro",
        description="Read account information from Degiro.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    login = commands.add_parser("login", help="check Degiro login")
    account = commands.add_parser("account", help="show account information")
    portfolio = commands.add_parser("portfolio", help="show portfolio positions")
    portfolio.add_argument(
        "--include-closed",
        action="store_true",
        help="include positions that are no longer held",
    )
    cash = commands.add_parser("cash", help="show current cash balances")
    movements = commands.add_parser("movements", help="show cash movements")
    movements.add_argument("--from-date", type=_iso_date, metavar="YYYY-MM-DD")
    movements.add_argument("--to-date", type=_iso_date, metavar="YYYY-MM-DD")

    logout = commands.add_parser(
        "logout",
        help="log out and remove the stored session",
    )
    logout.add_argument(
        "--username",
        help="Degiro username (or set DEGIRO_USERNAME)",
    )

    for command in (login, account, portfolio, cash, movements):
        command.add_argument(
            "--username",
            help="Degiro username (or set DEGIRO_USERNAME)",
        )
        command.add_argument(
            "--save-device",
            action="store_true",
            help="remember this device and skip future 2FA where supported",
        )
        if command is portfolio:
            output_format = command.add_mutually_exclusive_group()
            output_format.add_argument(
                "--json",
                action="store_true",
                help="print results as JSON",
            )
            output_format.add_argument(
                "--csv",
                action="store_true",
                help="print portfolio positions as CSV",
            )
        elif command is not login:
            command.add_argument(
                "--json",
                action="store_true",
                help="print results as JSON",
            )
    return parser


def _to_json_data(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    if isinstance(value, list):
        return [_to_json_data(item) for item in value]
    return value


def _print_portfolio_csv(positions: list[Position]) -> None:
    position_fields = (
        "id",
        "position_type",
        "size",
        "price",
        "value",
        "accrued_interest",
        "pl_base",
        "today_pl_base",
        "portfolio_value_correction",
        "break_even_price",
        "average_fx_rate",
        "realized_product_pl",
        "realized_fx_pl",
        "today_realized_product_pl",
        "today_realized_fx_pl",
    )
    product_fields = (
        "id",
        "name",
        "isin",
        "symbol",
        "currency",
        "category",
        "product_type_id",
        "contract_size",
        "active",
    )
    fieldnames = [
        *position_fields,
        *(f"product_{field}" for field in product_fields),
    ]
    writer = csv.DictWriter(sys.stdout, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    for position in positions:
        row = asdict(position)
        product = row.pop("product")
        for field in ("pl_base", "today_pl_base"):
            row[field] = json.dumps(row[field], sort_keys=True)
        row.update(
            {
                f"product_{field}": value
                for field, value in (product or {}).items()
            }
        )
        writer.writerow(row)


def _print_result(
    command: str,
    result: Any,
    *,
    as_json: bool,
    as_csv: bool = False,
) -> None:
    if as_csv:
        _print_portfolio_csv(result)
        return
    if as_json:
        print(json.dumps(_to_json_data(result), indent=2))
        return

    if command == "account":
        print(f"Base currency: {result.base_currency}")
        print(f"Margin type:   {result.margin_type}")
    elif command == "portfolio":
        print(f"{'NAME':32} {'SYMBOL':10} {'SIZE':>12} {'PRICE':>12} {'VALUE':>12} {'P/L':>12}")
        for position in result:
            product = position.product
            name = product.name if product and product.name else position.id
            symbol = product.symbol if product else ""
            profit_loss = sum(position.pl_base.values())
            print(
                f"{name[:32]:32} {symbol[:10]:10} {position.size:12.4f} "
                f"{position.price:12.2f} {position.value:12.2f} "
                f"{profit_loss:12.2f}"
            )
    elif command == "cash":
        print(f"Cash balances (total in {result.base_currency}):")
        for currency, balance in sorted(result.balances.items()):
            print(f"  {currency}: {balance.total:.2f}")
        print(f"Total: {result.total_in_base:.2f} {result.base_currency}")
    elif command == "movements":
        print(f"{'DATE':19} {'CURRENCY':10} {'CHANGE':>12} {'BALANCE':>12}  DESCRIPTION")
        for movement in result:
            change = "" if movement.change is None else f"{movement.change:.2f}"
            print(
                f"{_format_movement_date(movement.date):19} {movement.currency:10} "
                f"{change:>12} {movement.balance.total:12.2f}  "
                f"{movement.description}"
            )


def _prompt_six_digit_code(prompt: str) -> str:
    while True:
        code = input(prompt).strip()
        if len(code) == 6 and code.isdigit():
            return code
        print("Enter exactly 6 digits.", file=sys.stderr)


async def _complete_login_2fa(
    client: DegiroClient,
    exc: DegiroError,
    *,
    save_device: bool,
) -> None:
    if isinstance(exc, TotpRequiredError):
        code = _prompt_six_digit_code(
            "Authenticator app 6-digit code: "
        )
        await client.login_totp(code, save_device=save_device)
        return

    if isinstance(exc, SmsRequiredError):
        await client.request_sms_code()
        print("SMS verification code sent.")
        code = _prompt_six_digit_code("SMS 6-digit code: ")
        await client.login_sms(code, save_device=save_device)
        return

    if isinstance(exc, InAppTotpRequiredError):
        await client.request_in_app_token()
        print(
            "Approve the login in the Degiro app "
            "(polling every 5 seconds)."
        )
        await client.login_in_app()
        return

    if (
        isinstance(exc, AccountBlockedError)
        and exc.status_text == "accountBlockedPassCode"
    ):
        code = _prompt_six_digit_code("Device pass-code (6 digits): ")
        await client.login_device(code)
        return

    raise exc


async def _login(
    client: DegiroClient,
    username: str,
    password: str,
    *,
    save_device: bool,
) -> None:
    try:
        await client.login(
            username,
            password,
            save_device=save_device,
        )
    except DegiroError as exc:
        await _complete_login_2fa(
            client,
            exc,
            save_device=save_device,
        )


async def _run_command(
    args: argparse.Namespace,
    username: str,
    password_provider: Callable[[], str],
    client_factory: Callable[[], DegiroClient],
) -> None:
    async with client_factory() as client:
        if args.command == "login":
            await _login(
                client,
                username,
                password_provider(),
                save_device=args.save_device,
            )
            print(f"Login successful for {username}.")
            return

        if client.restore_session(username) is None:
            raise DegiroError(
                f"not logged in as {username}; run 'degiro login' first"
            )

        async def run_query() -> Any:
            if args.command == "account":
                return await client.get_account_info()
            if args.command == "portfolio":
                return await client.get_positions(
                    include_closed=args.include_closed,
                    with_product_info=True,
                )
            if args.command == "cash":
                return await client.get_cash()
            return await client.get_cash_movements(
                args.from_date,
                args.to_date,
            )

        # Query commands never prompt: if the stored session has expired,
        # SessionExpiredError propagates and the user must run 'degiro login'.
        result = await run_query()
        _print_result(
            args.command,
            result,
            as_json=args.json,
            as_csv=args.command == "portfolio" and args.csv,
        )


async def _run_logout(
    username: str,
    client_factory: Callable[[], DegiroClient],
) -> None:
    async with client_factory() as client:
        if client.restore_session(username) is None:
            raise DegiroError(
                f"not logged in as {username}; run 'degiro login' first"
            )
        await client.logout()
        print(f"Logged out {username}.")


def main(
    argv: Sequence[str] | None = None,
    *,
    client_factory: Callable[[], DegiroClient] | None = None,
) -> int:
    """Run the CLI, returning an exit status suitable for ``sys.exit``."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    username = args.username or os.environ.get("DEGIRO_USERNAME")
    if not username:
        username = input("Degiro username: ").strip()
    if not username:
        print("degiro: username must not be empty.", file=sys.stderr)
        return 2

    factory = client_factory or DegiroClient
    if args.command == "logout":
        try:
            asyncio.run(_run_logout(username, factory))
        except DegiroError as exc:
            print(f"degiro: {exc}", file=sys.stderr)
            return 1
        except httpx.HTTPError:
            print(
                "degiro: network or HTTP transport error while contacting Degiro.",
                file=sys.stderr,
            )
            return 1
        return 0

    def password_provider() -> str:
        password = os.environ.get("DEGIRO_PASSWORD")
        if password is None:
            password = getpass.getpass("Degiro password: ")
        if not password:
            raise DegiroError("password must not be empty.")
        return password

    try:
        asyncio.run(
            _run_command(
                args,
                username,
                password_provider,
                factory,
            )
        )
    except DegiroError as exc:
        print(f"degiro: {exc}", file=sys.stderr)
        return 1
    except httpx.HTTPError:
        print(
            "degiro: network or HTTP transport error while contacting Degiro.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
