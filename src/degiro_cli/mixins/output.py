"""Formatting and rendering of CLI results."""

from __future__ import annotations

import csv
import json
import sys
from dataclasses import asdict, is_dataclass
from datetime import datetime
from typing import Any

from degiro_api import DegiroError
from degiro_api.models import AccountInfo, Position, Transaction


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
    def _require_base_currency(account_info: AccountInfo | None) -> str:
        if account_info is None or not account_info.base_currency:
            raise DegiroError("Unable to determine the account's base currency.")
        return account_info.base_currency

    @staticmethod
    def _position_price_in_base(
        position: Position, account_info: AccountInfo
    ) -> float:
        if position.position_type == "CASH":
            return position.value / position.size if position.size else 0.0
        product = position.product
        if product is None or not product.currency:
            raise DegiroError(
                f"Cannot convert position {position.id}: product currency is unavailable."
            )
        converted = account_info.convert_to_base(position.price, product.currency)
        if converted is None:
            raise DegiroError(
                f"Cannot convert position {position.id} from {product.currency} "
                f"to {account_info.base_currency}: FX rate is unavailable."
            )
        return converted

    @staticmethod
    def _position_market_currency(
        position: Position, base_currency: str
    ) -> str:
        if position.position_type == "CASH":
            return base_currency
        product = position.product
        if product is None or not product.currency:
            raise DegiroError(
                f"Cannot determine the market currency for position {position.id}."
            )
        return product.currency

    @staticmethod
    def _position_amount_in_market_currency(
        position: Position,
        amount_in_base: float,
        currency: str,
        account_info: AccountInfo,
    ) -> float:
        converted = account_info.convert_from_base(amount_in_base, currency)
        if converted is None:
            raise DegiroError(
                f"Cannot convert position {position.id} from "
                f"{account_info.base_currency} to {currency}: "
                "FX rate is unavailable."
            )
        return converted

    @staticmethod
    def _trade_market_currency(transaction: Transaction) -> str:
        product = transaction.product
        if product is None or not product.currency:
            raise DegiroError(
                f"Cannot determine the market currency for trade "
                f"{transaction.id}."
            )
        return product.currency

    @staticmethod
    def _trade_fx_rate_to_base(
        transaction: Transaction, base_currency: str
    ) -> float | None:
        if transaction.product and transaction.product.currency == base_currency:
            return 1.0
        if transaction.fx_rate > 0:
            return transaction.fx_rate
        if transaction.total != 0:
            rate = transaction.total_in_base_currency / transaction.total
            if rate > 0:
                return rate
        return None

    @staticmethod
    def _trade_price_in_base(
        transaction: Transaction, base_currency: str
    ) -> float:
        rate = OutputMixin._trade_fx_rate_to_base(transaction, base_currency)
        if rate is not None:
            return transaction.price * rate
        raise DegiroError(
            f"Cannot convert trade {transaction.id} to {base_currency}: "
            "no usable transaction FX rate is available."
        )

    @staticmethod
    def _trade_amount_in_market_currency(
        transaction: Transaction,
        amount_in_base: float,
        base_currency: str,
    ) -> float:
        market_currency = OutputMixin._trade_market_currency(transaction)
        if market_currency == base_currency:
            return amount_in_base
        if amount_in_base == 0:
            return 0.0
        rate = OutputMixin._trade_fx_rate_to_base(transaction, base_currency)
        if rate is None:
            raise DegiroError(
                f"Cannot convert trade {transaction.id} to {market_currency}: "
                "no usable transaction FX rate is available."
            )
        return amount_in_base / rate

    def _base_currency_json_data(
        self,
        command: str,
        result: Any,
        account_info: AccountInfo,
    ) -> Any:
        data = self._to_json_data(result)
        base_currency = self._require_base_currency(account_info)
        if command == "portfolio":
            for position, row in zip(result, data):
                row["price_in_base_currency"] = self._position_price_in_base(
                    position, account_info
                )
                row["base_currency"] = base_currency
        elif command == "trades":
            for transaction, row in zip(result, data):
                row["price_in_base_currency"] = self._trade_price_in_base(
                    transaction, base_currency
                )
                row["base_currency"] = base_currency
        return data

    @staticmethod
    def _print_portfolio_csv(
        positions: list[Position], account_info: AccountInfo
    ) -> None:
        prices_in_base = [
            OutputMixin._position_price_in_base(position, account_info)
            for position in positions
        ]
        position_fields = (
            "id",
            "position_type",
            "size",
            "price",
            "price_in_base_currency",
            "base_currency",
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
        for position, price_in_base in zip(positions, prices_in_base):
            row = asdict(position)
            row["price_in_base_currency"] = price_in_base
            row["base_currency"] = account_info.base_currency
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
        account_info: AccountInfo | None = None,
        currency_mode: str = "base",
    ) -> None:
        if command == "config":
            config = self._redact_session_ids(self._to_json_data(result))
            print(json.dumps(config, indent=2))
            return
        if as_csv:
            if account_info is None:
                raise DegiroError(
                    "Account information is required for base-currency output."
                )
            self._require_base_currency(account_info)
            self._print_portfolio_csv(result, account_info)
            return
        if as_json:
            if command in ("portfolio", "trades"):
                if account_info is None:
                    raise DegiroError(
                        "Account information is required for base-currency output."
                    )
                data = self._base_currency_json_data(
                    command, result, account_info
                )
            else:
                data = self._to_json_data(result)
            print(json.dumps(data, indent=2))
            return

        if command == "account":
            print(f"Base currency: {result.base_currency}")
            print(f"Margin type:   {result.margin_type}")
        elif command == "portfolio":
            if account_info is None:
                raise DegiroError(
                    "Account information is required for base-currency output."
                )
            base_currency = self._require_base_currency(account_info)
            if currency_mode == "market":
                rendered_positions = []
                for position in result:
                    currency = self._position_market_currency(
                        position, base_currency
                    )
                    price = (
                        self._position_price_in_base(position, account_info)
                        if position.position_type == "CASH"
                        else position.price
                    )
                    value = self._position_amount_in_market_currency(
                        position, position.value, currency, account_info
                    )
                    profit_loss = self._position_amount_in_market_currency(
                        position,
                        position.unrealized_pl_base,
                        currency,
                        account_info,
                    )
                    rendered_positions.append(
                        (position, currency, price, value, profit_loss)
                    )
            else:
                rendered_positions = [
                    (
                        position,
                        base_currency,
                        self._position_price_in_base(position, account_info),
                        position.value,
                        position.unrealized_pl_base,
                    )
                    for position in result
                ]
            print(
                f"{'NAME':32} {'SYMBOL':10} {'CURRENCY':10} {'SIZE':>12} "
                f"{'PRICE':>12} {'VALUE':>12} {'LATENT P/L':>12}"
            )
            for position, currency, price, value, profit_loss in rendered_positions:
                product = position.product
                name = product.name if product and product.name else position.id
                symbol = product.symbol if product else ""
                print(
                    f"{name[:32]:32} {symbol[:10]:10} {currency[:10]:10} "
                    f"{position.size:12.4f} {price:12.2f} "
                    f"{value:12.2f} {profit_loss:12.2f}"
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
            if command == "trades":
                base_currency = self._require_base_currency(account_info)
                if currency_mode == "market":
                    rendered_transactions = [
                        (
                            transaction,
                            self._trade_market_currency(transaction),
                            transaction.price,
                            transaction.total,
                            self._trade_amount_in_market_currency(
                                transaction,
                                transaction.total_fees_in_base_currency,
                                base_currency,
                            ),
                        )
                        for transaction in result
                    ]
                else:
                    rendered_transactions = [
                        (
                            transaction,
                            base_currency,
                            self._trade_price_in_base(
                                transaction, base_currency
                            ),
                            transaction.total_in_base_currency,
                            transaction.total_fees_in_base_currency,
                        )
                        for transaction in result
                    ]
            else:
                rendered_transactions = [
                    (
                        transaction,
                        transaction.product.currency
                        if transaction.product
                        else "",
                        transaction.price,
                        transaction.total,
                        transaction.total_fees_in_base_currency,
                    )
                    for transaction in result
                ]
            print(
                f"{'DATE':25} {'SIDE':4} {'PRODUCT':24} {'CURRENCY':10} "
                f"{'QUANTITY':>12} {'PRICE':>12} {'TOTAL':>12} {'FEES':>12}"
            )
            for transaction, currency, price, total, fees in rendered_transactions:
                product = transaction.product
                name = (
                    product.name
                    if product and product.name
                    else str(transaction.product_id)
                )
                print(
                    f"{transaction.date[:25]:25} {transaction.buy_sell:4} "
                    f"{name[:24]:24} {currency[:10]:10} "
                    f"{transaction.quantity:12.4f} {price:12.2f} "
                    f"{total:12.2f} {fees:12.2f}"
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
