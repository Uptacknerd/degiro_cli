"""Currency conversion helpers for positions and trades."""

from __future__ import annotations

from degiro_api import DegiroError
from degiro_api.models import AccountInfo, Position, Transaction


class CurrencyConverter:
    """Stateless helpers for base-currency and market-currency conversions."""

    @staticmethod
    def require_base_currency(account_info: AccountInfo | None) -> str:
        if account_info is None or not account_info.base_currency:
            raise DegiroError("Unable to determine the account's base currency.")
        return account_info.base_currency

    @staticmethod
    def position_price_in_base(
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
    def position_market_currency(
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
    def position_amount_in_market_currency(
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
    def trade_market_currency(transaction: Transaction) -> str:
        product = transaction.product
        if product is None or not product.currency:
            raise DegiroError(
                f"Cannot determine the market currency for trade "
                f"{transaction.id}."
            )
        return product.currency

    @staticmethod
    def trade_fx_rate_to_base(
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
    def trade_price_in_base(
        transaction: Transaction, base_currency: str
    ) -> float:
        rate = CurrencyConverter.trade_fx_rate_to_base(transaction, base_currency)
        if rate is not None:
            return transaction.price * rate
        raise DegiroError(
            f"Cannot convert trade {transaction.id} to {base_currency}: "
            "no usable transaction FX rate is available."
        )

    @staticmethod
    def trade_amount_in_market_currency(
        transaction: Transaction,
        amount_in_base: float,
        base_currency: str,
    ) -> float:
        market_currency = CurrencyConverter.trade_market_currency(transaction)
        if market_currency == base_currency:
            return amount_in_base
        if amount_in_base == 0:
            return 0.0
        rate = CurrencyConverter.trade_fx_rate_to_base(transaction, base_currency)
        if rate is None:
            raise DegiroError(
                f"Cannot convert trade {transaction.id} to {market_currency}: "
                "no usable transaction FX rate is available."
            )
        return amount_in_base / rate
