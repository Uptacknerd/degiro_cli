"""Unit tests for degiro_cli.renderers.csv_renderer."""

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

import csv
import io
import json

from degiro_cli.renderers.csv_renderer import render_portfolio_csv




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





class TestRenderPortfolioCsv:
    def test_headers_pl_base_and_product_fields(self, capsys):
        position = make_position(product=make_product("EUR"), price=12.5)
        render_portfolio_csv([position], make_account())
        output = capsys.readouterr().out

        rows = list(csv.DictReader(io.StringIO(output)))
        assert len(rows) == 1
        row = rows[0]

        # pl_base serialized as JSON
        assert json.loads(row["pl_base"]) == {"EUR": 3.5}
        assert json.loads(row["today_pl_base"]) == {}

        # product fields prefixed with product_
        assert row["product_name"] == "Example Fund"
        assert row["product_isin"] == "EXAMPLE"
        assert row["product_currency"] == "EUR"

        # base-currency enrichment
        assert row["price_in_base_currency"] == "12.5"
        assert row["base_currency"] == "EUR"

    def test_header_line_lists_all_columns(self, capsys):
        render_portfolio_csv([], make_account())
        header = capsys.readouterr().out.strip()
        assert header.startswith("id,position_type,size,price,price_in_base_currency")
        assert header.endswith(",product_contract_size,product_active")


