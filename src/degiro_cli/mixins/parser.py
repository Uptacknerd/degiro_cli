"""Argument parsing for the Degiro CLI."""

from __future__ import annotations

import argparse
from datetime import date


class ParserMixin:
    @staticmethod
    def _iso_date(value: str) -> date:
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(
                "date must use YYYY-MM-DD format"
            ) from exc

    @staticmethod
    def _product_ids(value: str) -> list[str]:
        product_ids = [product_id.strip() for product_id in value.split(",")]
        product_ids = [product_id for product_id in product_ids if product_id]
        if not product_ids:
            raise argparse.ArgumentTypeError("provide at least one product ID")
        return product_ids

    def _build_parser(self) -> argparse.ArgumentParser:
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
        portfolio_value = commands.add_parser(
            "portfolio-value",
            help="show portfolio value history",
        )
        portfolio_value.add_argument(
            "--period",
            choices=(
                "ONE_MONTH",
                "THREE_MONTHS",
                "SIX_MONTHS",
                "ONE_YEAR",
                "TWO_YEARS",
                "THREE_YEARS",
            ),
            default="ONE_YEAR",
        )
        commands.add_parser("config", help="show Degiro service configuration")
        products = commands.add_parser("products", help="look up product metadata")
        products.add_argument(
            "--product-ids",
            required=True,
            type=self._product_ids,
            metavar="ID[,ID...]",
        )
        transactions = commands.add_parser(
            "transactions",
            help="show account transactions",
        )
        trades = commands.add_parser(
            "trades",
            help="show buy and sell transactions",
        )
        for command in (portfolio, trades):
            command.add_argument(
                "--currency",
                choices=("base", "market"),
                default="base",
                help=(
                    "currency for monetary values in text output "
                    "(default: base)"
                ),
            )
        dividends = commands.add_parser(
            "dividends",
            help="show dividend transactions",
        )
        cash_flows = commands.add_parser(
            "cash-flows",
            help="show deposits and withdrawals",
        )
        for command in (transactions, trades, dividends, cash_flows):
            command.add_argument(
                "--from-date",
                type=self._iso_date,
                metavar="YYYY-MM-DD",
            )
            command.add_argument(
                "--to-date",
                type=self._iso_date,
                metavar="YYYY-MM-DD",
            )
        cash = commands.add_parser("cash", help="show current cash balances")
        movements = commands.add_parser("movements", help="show cash movements")
        movements.add_argument(
            "--from-date",
            type=self._iso_date,
            metavar="YYYY-MM-DD",
        )
        movements.add_argument(
            "--to-date",
            type=self._iso_date,
            metavar="YYYY-MM-DD",
        )

        logout = commands.add_parser(
            "logout",
            help="log out and remove the stored session",
        )
        logout.add_argument(
            "--username",
            help="Degiro username (or set DEGIRO_USERNAME)",
        )

        query_commands = (
            account,
            portfolio,
            portfolio_value,
            products,
            transactions,
            trades,
            dividends,
            cash_flows,
            cash,
            movements,
            commands.choices["config"],
        )
        for command in (login, *query_commands):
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
            elif command is not login and command is not commands.choices["config"]:
                command.add_argument(
                    "--json",
                    action="store_true",
                    help="print results as JSON",
                )
        return parser
