"""Formatting and rendering of CLI results."""

from __future__ import annotations

import csv
import json
import sys
from dataclasses import asdict, is_dataclass
from datetime import datetime
from typing import Any

from degiro_api.models import Position


class OutputMixin:
    @staticmethod
    def _format_movement_date(value: str) -> str:
        """Render an ISO 8601 movement timestamp as ``YYYY-MM-DD HH:MM:SS``."""
        try:
            return datetime.fromisoformat(value).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            return value

    @staticmethod
    def _to_json_data(value: Any) -> Any:
        if is_dataclass(value) and not isinstance(value, type):
            return asdict(value)
        if isinstance(value, list):
            return [OutputMixin._to_json_data(item) for item in value]
        if isinstance(value, dict):
            return {
                key: OutputMixin._to_json_data(item)
                for key, item in value.items()
            }
        return value

    @staticmethod
    def _redact_session_ids(value: Any) -> Any:
        if isinstance(value, list):
            return [OutputMixin._redact_session_ids(item) for item in value]
        if isinstance(value, dict):
            return {
                key: (
                    "[REDACTED]"
                    if isinstance(key, str)
                    and key.replace("_", "").casefold() == "sessionid"
                    else OutputMixin._redact_session_ids(item)
                )
                for key, item in value.items()
            }
        return value

    @staticmethod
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
        writer = csv.DictWriter(
            sys.stdout,
            fieldnames=fieldnames,
            lineterminator="\n",
        )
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
        self,
        command: str,
        result: Any,
        *,
        as_json: bool,
        as_csv: bool = False,
    ) -> None:
        if command == "config":
            config = self._redact_session_ids(self._to_json_data(result))
            print(json.dumps(config, indent=2))
            return
        if as_csv:
            self._print_portfolio_csv(result)
            return
        if as_json:
            print(json.dumps(self._to_json_data(result), indent=2))
            return

        if command == "account":
            print(f"Base currency: {result.base_currency}")
            print(f"Margin type:   {result.margin_type}")
        elif command == "portfolio":
            print(
                f"{'NAME':32} {'SYMBOL':10} {'CURRENCY':10} {'SIZE':>12} "
                f"{'PRICE':>12} {'VALUE':>12} {'P/L':>12}"
            )
            for position in result:
                product = position.product
                name = product.name if product and product.name else position.id
                symbol = product.symbol if product else ""
                currency = product.currency if product else ""
                profit_loss = sum(position.pl_base.values())
                print(
                    f"{name[:32]:32} {symbol[:10]:10} {currency[:10]:10} "
                    f"{position.size:12.4f} {position.price:12.2f} "
                    f"{position.value:12.2f} {profit_loss:12.2f}"
                )
        elif command == "portfolio-value":
            print(f"{'DATE':10} {'VALUE':>14}")
            for point in result:
                print(f"{point.date:10} {point.value:14.2f}")
        elif command == "products":
            print(f"{'ID':12} {'SYMBOL':10} {'ISIN':16} NAME")
            for product in result.values():
                print(
                    f"{product.id[:12]:12} {product.symbol[:10]:10} "
                    f"{product.isin[:16]:16} {product.name}"
                )
        elif command in ("transactions", "trades", "dividends"):
            print(
                f"{'DATE':25} {'SIDE':4} {'PRODUCT':24} {'QUANTITY':>12} "
                f"{'PRICE':>12} {'TOTAL':>12} {'FEES':>12}"
            )
            for transaction in result:
                product = transaction.product
                name = (
                    product.name
                    if product and product.name
                    else str(transaction.product_id)
                )
                print(
                    f"{transaction.date[:25]:25} {transaction.buy_sell:4} "
                    f"{name[:24]:24} {transaction.quantity:12.4f} "
                    f"{transaction.price:12.2f} {transaction.total:12.2f} "
                    f"{transaction.total_fees_in_base_currency:12.2f}"
                )
        elif command == "cash":
            print(f"Cash balances (total in {result.base_currency}):")
            for currency, balance in sorted(result.balances.items()):
                print(f"  {currency}: {balance.total:.2f}")
            print(f"Total: {result.total_in_base:.2f} {result.base_currency}")
        elif command in ("movements", "cash-flows"):
            print(
                f"{'DATE':19} {'CURRENCY':10} {'CHANGE':>12} "
                f"{'BALANCE':>12}  DESCRIPTION"
            )
            for movement in result:
                change = "" if movement.change is None else f"{movement.change:.2f}"
                print(
                    f"{self._format_movement_date(movement.date):19} "
                    f"{movement.currency:10} {change:>12} "
                    f"{movement.balance.total:12.2f}  "
                    f"{movement.description}"
                )
