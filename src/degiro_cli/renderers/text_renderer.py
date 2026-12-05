"""Text table rendering for CLI commands."""

from __future__ import annotations

from degiro_api import DegiroError
from degiro_api.models import (
    AccountInfo,
    CashOverview,
    CashMovement,
    PortfolioValuePoint,
    Position,
    ProductInfo,
    Transaction,
)

from .currency import CurrencyConverter
from .formatters import format_movement_date, format_number


def render_text_account(account_info: AccountInfo) -> str:
    return (
        f"Base currency: {account_info.base_currency}\n"
        f"Margin type:   {account_info.margin_type}"
    )


def render_text_portfolio(
    positions: list[Position],
    account_info: AccountInfo,
    currency_mode: str,
) -> str:
    base_currency = CurrencyConverter.require_base_currency(account_info)
    if currency_mode == "market":
        rendered = []
        for position in positions:
            currency = CurrencyConverter.position_market_currency(
                position, base_currency
            )
            price = (
                CurrencyConverter.position_price_in_base(position, account_info)
                if position.position_type == "CASH"
                else position.price
            )
            value = CurrencyConverter.position_amount_in_market_currency(
                position, position.value, currency, account_info
            )
            profit_loss = CurrencyConverter.position_amount_in_market_currency(
                position,
                position.unrealized_pl_base,
                currency,
                account_info,
            )
            rendered.append((position, currency, price, value, profit_loss))
    else:
        rendered = [
            (
                position,
                base_currency,
                CurrencyConverter.position_price_in_base(position, account_info),
                position.value,
                position.unrealized_pl_base,
            )
            for position in positions
        ]
    lines = [
        f"{'NAME':32} {'SYMBOL':10} {'CURRENCY':10} {'SIZE':>12} "
        f"{'PRICE':>12} {'VALUE':>12} {'LATENT P/L':>12}"
    ]
    for position, currency, price, value, profit_loss in rendered:
        product = position.product
        name = product.name if product and product.name else position.id
        symbol = product.symbol if product else ""
        lines.append(
            f"{name[:32]:32} {symbol[:10]:10} {currency[:10]:10} "
            f"{format_number(position.size, 4):>12} "
            f"{format_number(price, 2):>12} "
            f"{format_number(value, 2):>12} "
            f"{format_number(profit_loss, 2):>12}"
        )
    return "\n".join(lines)


def render_text_portfolio_value(points: list[PortfolioValuePoint]) -> str:
    lines = [f"{'DATE':10} {'VALUE':>14}"]
    for point in points:
        lines.append(
            f"{point.date:10} {format_number(point.value, 2):>14}"
        )
    return "\n".join(lines)


def render_text_products(products: dict[str, ProductInfo]) -> str:
    lines = [f"{'ID':12} {'SYMBOL':10} {'ISIN':16} NAME"]
    for product in products.values():
        lines.append(
            f"{product.id[:12]:12} {product.symbol[:10]:10} "
            f"{product.isin[:16]:16} {product.name}"
        )
    return "\n".join(lines)


def render_text_transactions(
    transactions: list[Transaction],
    account_info: AccountInfo | None = None,
    currency_mode: str = "base",
) -> str:
    if currency_mode == "market":
        base_currency = CurrencyConverter.require_base_currency(account_info)
        rendered = [
            (
                transaction,
                CurrencyConverter.trade_market_currency(transaction),
                transaction.price,
                transaction.total,
                CurrencyConverter.trade_amount_in_market_currency(
                    transaction,
                    transaction.total_fees_in_base_currency,
                    base_currency,
                ),
            )
            for transaction in transactions
        ]
    elif account_info is not None:
        base_currency = CurrencyConverter.require_base_currency(account_info)
        rendered = [
            (
                transaction,
                base_currency,
                CurrencyConverter.trade_price_in_base(transaction, base_currency),
                transaction.total_in_base_currency,
                transaction.total_fees_in_base_currency,
            )
            for transaction in transactions
        ]
    else:
        rendered = [
            (
                transaction,
                transaction.product.currency if transaction.product else "",
                transaction.price,
                transaction.total,
                transaction.total_fees_in_base_currency,
            )
            for transaction in transactions
        ]
    lines = [
        f"{'DATE':25} {'SIDE':4} {'PRODUCT':24} {'CURRENCY':10} "
        f"{'QUANTITY':>12} {'PRICE':>12} {'TOTAL':>12} {'FEES':>12}"
    ]
    for transaction, currency, price, total, fees in rendered:
        product = transaction.product
        name = (
            product.name
            if product and product.name
            else str(transaction.product_id)
        )
        lines.append(
            f"{transaction.date[:25]:25} {transaction.buy_sell:4} "
            f"{name[:24]:24} {currency[:10]:10} "
            f"{format_number(transaction.quantity, 4):>12} "
            f"{format_number(price, 2):>12} "
            f"{format_number(total, 2):>12} "
            f"{format_number(fees, 2):>12}"
        )
    return "\n".join(lines)


def render_text_cash(cash: CashOverview) -> str:
    lines = [f"Cash balances (total in {cash.base_currency}):"]
    for currency, balance in sorted(cash.balances.items()):
        lines.append(
            f"  {currency}: {format_number(balance.total, 2)}"
        )
    lines.append(
        f"Total: {format_number(cash.total_in_base, 2)} {cash.base_currency}"
    )
    return "\n".join(lines)


def render_text_movements(movements: list[CashMovement]) -> str:
    lines = [
        f"{'DATE':19} {'CURRENCY':10} {'CHANGE':>12} "
        f"{'BALANCE':>12}  DESCRIPTION"
    ]
    for movement in movements:
        change = (
            ""
            if movement.change is None
            else format_number(movement.change, 2)
        )
        lines.append(
            f"{format_movement_date(movement.date):19} "
            f"{movement.currency:10} {change:>12} "
            f"{format_number(movement.balance.total, 2):>12}  "
            f"{movement.description}"
        )
    return "\n".join(lines)


def render_text(
    command: str,
    result: object,
    *,
    account_info: AccountInfo | None = None,
    currency_mode: str = "base",
) -> str:
    """Dispatch text rendering by command name."""
    if command == "account":
        assert isinstance(result, AccountInfo)
        return render_text_account(result)
    if command == "portfolio":
        assert isinstance(result, list)
        return render_text_portfolio(result, account_info, currency_mode)  # type: ignore[arg-type]
    if command == "portfolio-value":
        assert isinstance(result, list)
        return render_text_portfolio_value(result)  # type: ignore[arg-type]
    if command == "products":
        assert isinstance(result, dict)
        return render_text_products(result)  # type: ignore[arg-type]
    if command in ("transactions", "trades", "dividends"):
        assert isinstance(result, list)
        return render_text_transactions(
            result,  # type: ignore[arg-type]
            account_info=account_info if command == "trades" else None,
            currency_mode=currency_mode if command == "trades" else "base",
        )
    if command == "cash":
        assert isinstance(result, CashOverview)
        return render_text_cash(result)
    if command in ("movements", "cash-flows"):
        assert isinstance(result, list)
        return render_text_movements(result)  # type: ignore[arg-type]
    raise DegiroError(f"unsupported command for text rendering: {command}")
