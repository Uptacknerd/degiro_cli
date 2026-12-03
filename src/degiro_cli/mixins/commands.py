"""Execution of CLI operations through the Degiro API client."""

from __future__ import annotations

import argparse
from typing import Any, Callable

from degiro_api import DegiroClient, DegiroError


class CommandMixin:
    async def _run_command(
        self,
        args: argparse.Namespace,
        username: str,
        password_provider: Callable[[], str],
        client_factory: Callable[[], DegiroClient],
    ) -> None:
        async with client_factory() as client:
            if args.command == "login":
                await self._login(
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
                if args.command == "config":
                    return await client.get_config()
                if args.command == "account":
                    return await client.get_account_info()
                if args.command == "portfolio":
                    return await client.get_positions(
                        include_closed=args.include_closed,
                        with_product_info=True,
                    )
                if args.command == "portfolio-value":
                    return await client.get_portfolio_value(args.period)
                if args.command == "products":
                    return await client.get_product_info(args.product_ids)
                if args.command == "transactions":
                    return await client.get_transactions(
                        args.from_date,
                        args.to_date,
                        with_product_info=True,
                    )
                if args.command == "trades":
                    return await client.get_trades(
                        args.from_date,
                        args.to_date,
                        with_product_info=True,
                    )
                if args.command == "dividends":
                    return await client.get_dividends(
                        args.from_date,
                        args.to_date,
                        with_product_info=True,
                    )
                if args.command == "cash-flows":
                    return await client.get_cash_flows(
                        args.from_date,
                        args.to_date,
                    )
                if args.command == "cash":
                    return await client.get_cash()
                if args.command == "movements":
                    return await client.get_cash_movements(
                        args.from_date,
                        args.to_date,
                    )
                raise DegiroError(f"unsupported command: {args.command}")

            result = await run_query()
            self._print_result(
                args.command,
                result,
                as_json=getattr(args, "json", False),
                as_csv=args.command == "portfolio" and args.csv,
            )

    async def _run_logout(
        self,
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
