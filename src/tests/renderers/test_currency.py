"""Unit tests for degiro_cli.renderers.currency."""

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

from degiro_cli.renderers.currency import CurrencyConverter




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





class TestRequireBaseCurrency:
    def test_returns_base_currency(self):
        assert CurrencyConverter.require_base_currency(make_account()) == "EUR"

    def test_none_account_raises(self):
        with pytest.raises(DegiroError):
            CurrencyConverter.require_base_currency(None)

    def test_empty_base_currency_raises(self):
        with pytest.raises(DegiroError):
            CurrencyConverter.require_base_currency(make_account(base_currency=""))


class TestPositionPriceInBase:
    def test_cash_position_divides_value_by_size(self):
        position = make_position(position_type="CASH", product=None, size=4, value=10)
        assert CurrencyConverter.position_price_in_base(position, make_account()) == 2.5

    def test_cash_position_zero_size_returns_zero(self):
        position = make_position(position_type="CASH", product=None, size=0, value=0)
        assert CurrencyConverter.position_price_in_base(position, make_account()) == 0.0

    def test_product_converts_with_fx_rate(self):
        # USD product, EUR base, EURUSD=2 -> USD price is divided by the rate.
        position = make_position(product=make_product("USD"), price=10)
        assert CurrencyConverter.position_price_in_base(position, make_account()) == 5.0

    def test_missing_product_currency_raises(self):
        position = make_position(product=None)
        with pytest.raises(DegiroError):
            CurrencyConverter.position_price_in_base(position, make_account())

    def test_missing_fx_rate_raises(self):
        position = make_position(product=make_product("GBP"))
        with pytest.raises(DegiroError):
            CurrencyConverter.position_price_in_base(position, make_account())


class TestPositionMarketCurrency:
    def test_cash_returns_base_currency(self):
        position = make_position(position_type="CASH", product=None)
        assert CurrencyConverter.position_market_currency(position, "EUR") == "EUR"

    def test_product_returns_product_currency(self):
        position = make_position(product=make_product("USD"))
        assert CurrencyConverter.position_market_currency(position, "EUR") == "USD"

    def test_missing_product_raises(self):
        position = make_position(product=None)
        with pytest.raises(DegiroError):
            CurrencyConverter.position_market_currency(position, "EUR")


class TestPositionAmountInMarketCurrency:
    def test_converts_from_base(self):
        # EUR base -> USD with EURUSD=2 multiplies by the rate.
        position = make_position(product=make_product("USD"))
        assert (
            CurrencyConverter.position_amount_in_market_currency(
                position, 10, "USD", make_account()
            )
            == 20
        )

    def test_missing_fx_rate_raises(self):
        position = make_position(product=make_product("GBP"))
        with pytest.raises(DegiroError):
            CurrencyConverter.position_amount_in_market_currency(
                position, 10, "GBP", make_account()
            )


class TestTradeMarketCurrency:
    def test_returns_product_currency(self):
        transaction = make_transaction(product=make_product("USD"))
        assert CurrencyConverter.trade_market_currency(transaction) == "USD"

    def test_missing_product_raises(self):
        transaction = make_transaction(product=None)
        with pytest.raises(DegiroError):
            CurrencyConverter.trade_market_currency(transaction)


class TestTradeFxRateToBase:
    def test_same_currency_returns_one(self):
        transaction = make_transaction(product=make_product("EUR"), fx_rate=0)
        assert CurrencyConverter.trade_fx_rate_to_base(transaction, "EUR") == 1.0

    def test_explicit_fx_rate_takes_precedence(self):
        transaction = make_transaction(
            product=make_product("USD"), fx_rate=3, total=100, total_in_base_currency=250
        )
        assert CurrencyConverter.trade_fx_rate_to_base(transaction, "EUR") == 3

    def test_falls_back_to_total_ratio(self):
        transaction = make_transaction(
            product=make_product("USD"), fx_rate=0, total=100, total_in_base_currency=110
        )
        assert CurrencyConverter.trade_fx_rate_to_base(transaction, "EUR") == pytest.approx(1.1)

    def test_returns_none_when_unavailable(self):
        transaction = make_transaction(
            product=make_product("USD"), fx_rate=0, total=0, total_in_base_currency=0
        )
        assert CurrencyConverter.trade_fx_rate_to_base(transaction, "EUR") is None


class TestTradePriceInBase:
    def test_price_times_rate(self):
        transaction = make_transaction(product=make_product("USD"), fx_rate=2)
        assert CurrencyConverter.trade_price_in_base(transaction, "EUR") == 25.0

    def test_raises_when_no_rate_available(self):
        transaction = make_transaction(
            product=make_product("USD"), fx_rate=0, total=0, total_in_base_currency=0
        )
        with pytest.raises(DegiroError):
            CurrencyConverter.trade_price_in_base(transaction, "EUR")


class TestTradeAmountInMarketCurrency:
    def test_same_currency_passthrough(self):
        transaction = make_transaction(product=make_product("EUR"))
        assert (
            CurrencyConverter.trade_amount_in_market_currency(transaction, 42, "EUR")
            == 42
        )

    def test_zero_amount_returns_zero(self):
        transaction = make_transaction(product=make_product("USD"))
        assert (
            CurrencyConverter.trade_amount_in_market_currency(transaction, 0, "EUR")
            == 0.0
        )

    def test_converts_by_dividing_rate(self):
        transaction = make_transaction(product=make_product("USD"), fx_rate=2)
        assert (
            CurrencyConverter.trade_amount_in_market_currency(transaction, 10, "EUR")
            == 5.0
        )

    def test_missing_rate_raises(self):
        transaction = make_transaction(
            product=make_product("USD"), fx_rate=0, total=0, total_in_base_currency=0
        )
        with pytest.raises(DegiroError):
            CurrencyConverter.trade_amount_in_market_currency(transaction, 10, "EUR")


