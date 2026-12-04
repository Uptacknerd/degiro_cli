"""Execution of CLI operations through the Degiro API client."""

from __future__ import annotations

import argparse
from typing import Any, Callable

from degiro_api import DegiroClient, DegiroError

from degiro_cli import session_store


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
                session = await self._login(
                    client,
                    username,
                    password_provider(),
                    save_device=args.save_device,
                )
                session_store.save_session(session)
                print(f"Login successful for {username}.")
                return

            session = session_store.load_session(username)
            if session is None:
                raise DegiroError(
                    f"not logged in as {username}; run 'degiro login' first"
                )
            client.set_session(session)

            async def run_query() -> Any:
                if args.command == "config":
                    return await client.get_config()
                if args.command == "account":
                    return await client.get_account_info()
                if args.command == "portfolio":
                    positions = await client.get_positions(
                        include_closed=args.include_closed,
                        with_product_info=True,
                    )
                    return sorted(
                        positions,
                        key=lambda position: (
                            position.product.name
                            if position.product and position.product.name
                            else position.id
                        ).casefold(),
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
            account_info = None
            if args.command in ("portfolio", "trades"):
                account_info = await client.get_account_info()
            self._print_result(
                args.command,
                result,
                as_json=getattr(args, "json", False),
                as_csv=args.command == "portfolio" and args.csv,
                account_info=account_info,
                currency_mode=getattr(args, "currency", "base"),
            )

    async def _run_logout(
        self,
        username: str,
        client_factory: Callable[[], DegiroClient],
    ) -> None:
        session = session_store.load_session(username)
        if session is None:
            raise DegiroError(
                f"not logged in as {username}; run 'degiro login' first"
            )
        async with client_factory() as client:
            client.set_session(session)
            await client.logout()
            session_store.delete_session(username)
            print(f"Logged out {username}.")
