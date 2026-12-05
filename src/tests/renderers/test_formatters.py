"""Unit tests for degiro_cli.renderers.formatters."""

from __future__ import annotations

import pytest

from degiro_api.exceptions import DegiroError
from degiro_api.models import (
    AccountInfo,
    CashBalance,
    CashMovement,
    CashOverview,
    PortfolioValuePoint,
    Position,
    ProductInfo,
    Transaction,
)

from degiro_cli.renderers.formatters import format_movement_date, format_number




def make_account(base_currency: str = "EUR") -> AccountInfo:
    return AccountInfo(
        client_id=123,
        base_currency=base_currency,
        margin_type="MARGIN",
        currency_pairs={"EURUSD": {"id": 1, "price": "2"}},
    )


def make_product(currency: str = "EUR") -> ProductInfo:
    return ProductInfo(
        id="42",
        name="Example Fund",
        isin="EXAMPLE",
        symbol="EXM",
        currency=currency,
        category="E",
        product_type_id=1,
        contract_size=1,
        active=True,
    )


def make_position(
    position_type: str = "PRODUCT",
    product: ProductInfo | None = None,
    size: float = 2,
    price: float = 12.5,
    value: float = 25,
    pl_base: dict[str, float] | None = None,
) -> Position:
    return Position(
        id="42",
        position_type=position_type,
        size=size,
        price=price,
        value=value,
        accrued_interest=None,
        pl_base=pl_base if pl_base is not None else {"EUR": 3.5},
        today_pl_base={},
        portfolio_value_correction=0,
        break_even_price=10,
        average_fx_rate=1,
        realized_product_pl=0,
        realized_fx_pl=0,
        today_realized_product_pl=0,
        today_realized_fx_pl=0,
        product=product,
    )


_DEFAULT_PRODUCT = object()


def make_transaction(
    product: ProductInfo | None | object = _DEFAULT_PRODUCT,
    fx_rate: float = 1,
    price: float = 12.5,
    total: float = 25,
    total_in_base_currency: float = 25,
) -> Transaction:
    if product is _DEFAULT_PRODUCT:
        product = make_product()
    return Transaction(
        id=1,
        date="2026-01-02T14:11:35+01:00",
        transaction_type_id=0,
        buy_sell="B",
        product_id=42,
        quantity=2,
        price=price,
        total=total,
        total_in_base_currency=total_in_base_currency,
        fee_in_base_currency=1,
        auto_fx_fee_in_base_currency=0,
        total_fees_in_base_currency=1,
        total_plus_fee_in_base_currency=26,
        total_plus_all_fees_in_base_currency=26,
        fx_rate=fx_rate,
        product=product,  # type: ignore[arg-type]
    )


def make_cash_overview() -> CashOverview:
    return CashOverview(
        balances={
            "EUR": CashBalance(total=100, flatex_cash=90, unsettled_cash=10),
            "USD": CashBalance(total=50, flatex_cash=50, unsettled_cash=0),
        },
        total_in_base=150,
        base_currency="EUR",
    )


def make_movement(change: float | None = 100) -> CashMovement:
    return CashMovement(
        id=1,
        type="CASH_TRANSACTION",
        currency="EUR",
        date="2026-01-02T14:11:35+01:00",
        value_date="2026-01-02",
        description="Deposit",
        change=change,
        balance=CashBalance(total=100, flatex_cash=100, unsettled_cash=0),
    )





class TestFormatNumber:
    def test_rounds_half_up(self):
        assert format_number(2.345, 2) == "2.35"
        assert format_number(2.344, 2) == "2.34"

    def test_negative_zero_normalized(self):
        assert format_number(-0.001, 2) == "0.00"
        assert not format_number(-0.001, 2).startswith("-")

    def test_integer_value_gets_decimals(self):
        assert format_number(5, 2) == "5.00"

    def test_negative_value_keeps_sign(self):
        assert format_number(-1.5, 1) == "-1.5"


class TestFormatMovementDate:
    def test_valid_iso_datetime(self):
        assert format_movement_date("2026-01-02T14:11:35+01:00") == (
            "2026-01-02 14:11:35"
        )

    def test_invalid_date_returned_unchanged(self):
        assert format_movement_date("not-a-date") == "not-a-date"


