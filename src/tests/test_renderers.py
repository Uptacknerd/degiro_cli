"""Unit tests for the deggiro_cli renderer modules."""

from __future__ import annotations

import csv
import io
import json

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
from degiro_cli.renderers.csv_renderer import render_portfolio_csv
from degiro_cli.renderers.formatters import format_movement_date, format_number
from degiro_cli.renderers.json_renderer import (
    base_currency_json_data,
    redact_session_ids,
    to_json_data,
)
from degiro_cli.renderers.text_renderer import (
    render_text,
    render_text_account,
    render_text_cash,
    render_text_movements,
    render_text_portfolio,
    render_text_portfolio_value,
    render_text_products,
    render_text_transactions,
)


# ---------------------------------------------------------------------------
# Fixtures / factories
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# formatters
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# currency.CurrencyConverter
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# json_renderer
# ---------------------------------------------------------------------------


class TestToJsonData:
    def test_dataclass_becomes_dict(self):
        data = to_json_data(make_product())
        assert isinstance(data, dict)
        assert data["name"] == "Example Fund"
        assert data["currency"] == "EUR"

    def test_list_of_dataclasses(self):
        data = to_json_data([make_product(), make_product()])
        assert isinstance(data, list)
        assert all(isinstance(item, dict) for item in data)
        assert len(data) == 2

    def test_nested_dict_values_converted(self):
        data = to_json_data({"product": make_product(), "count": 2})
        assert data["product"]["symbol"] == "EXM"
        assert data["count"] == 2

    def test_plain_value_passthrough(self):
        assert to_json_data(7) == 7
        assert to_json_data("text") == "text"
        assert to_json_data(None) is None


class TestRedactSessionIds:
    def test_top_level_session_id_redacted(self):
        data = {"sessionID": "secret", "username": "alice"}
        result = redact_session_ids(data)
        assert result["sessionID"] == "[REDACTED]"
        assert result["username"] == "alice"

    def test_nested_session_id_redacted(self):
        data = {"session": {"sessionId": "secret", "user": "bob"}}
        result = redact_session_ids(data)
        assert result["session"]["sessionId"] == "[REDACTED]"
        assert result["session"]["user"] == "bob"

    def test_case_and_underscore_insensitive(self):
        data = {"SESSION_ID": "a", "session_id": "b", "SessionId": "c"}
        result = redact_session_ids(data)
        assert result == {"SESSION_ID": "[REDACTED]", "session_id": "[REDACTED]", "SessionId": "[REDACTED]"}

    def test_non_session_keys_preserved(self):
        data = {"sessionToken": "keep", "list": [{"sessionId": "x", "other": 1}]}
        result = redact_session_ids(data)
        assert result["sessionToken"] == "keep"
        assert result["list"][0]["sessionId"] == "[REDACTED]"
        assert result["list"][0]["other"] == 1


class TestBaseCurrencyJsonData:
    def test_portfolio_adds_base_currency_fields(self):
        position = make_position(product=make_product("EUR"), price=12.5)
        data = base_currency_json_data("portfolio", [position], make_account())
        assert data[0]["price_in_base_currency"] == 12.5
        assert data[0]["base_currency"] == "EUR"

    def test_trades_adds_base_currency_fields(self):
        transaction = make_transaction(product=make_product("EUR"), price=12.5)
        data = base_currency_json_data("trades", [transaction], make_account())
        assert data[0]["price_in_base_currency"] == 12.5
        assert data[0]["base_currency"] == "EUR"

    def test_other_command_passes_through(self):
        data = base_currency_json_data("account", make_account(), make_account())
        assert data["base_currency"] == "EUR"
        assert "price_in_base_currency" not in data


# ---------------------------------------------------------------------------
# csv_renderer
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# text_renderer
# ---------------------------------------------------------------------------


class TestRenderTextAccount:
    def test_contains_base_currency_and_margin_type(self):
        text = render_text_account(make_account())
        assert "EUR" in text
        assert "MARGIN" in text


class TestRenderTextPortfolio:
    def test_base_mode(self):
        position = make_position(product=make_product("EUR"), price=12.5, value=25)
        text = render_text_portfolio([position], make_account(), "base")
        lines = text.splitlines()
        assert lines[0].startswith("NAME")
        assert "Example Fund" in lines[1]
        assert "EXM" in lines[1]
        assert "EUR" in lines[1]

    def test_market_mode_converts_values(self):
        # USD product, EUR base, EURUSD=2: value 20 EUR -> 40 USD.
        position = make_position(
            product=make_product("USD"), price=10, value=20, pl_base={"EUR": 5}
        )
        text = render_text_portfolio([position], make_account(), "market")
        row = text.splitlines()[1]
        assert "USD" in row
        # market value 40.00 and latent P/L (20+5)*2 = 50.00
        assert "40.00" in row
        assert "50.00" in row

    def test_header_line_present(self):
        text = render_text_portfolio([], make_account(), "base")
        assert text.startswith("NAME")


class TestRenderTextPortfolioValue:
    def test_header_and_data_rows(self):
        text = render_text_portfolio_value(
            [PortfolioValuePoint(date="2026-01-02", value=123.45)]
        )
        lines = text.splitlines()
        assert lines[0].startswith("DATE")
        assert "2026-01-02" in lines[1]
        assert "123.45" in lines[1]


class TestRenderTextProducts:
    def test_header_and_product_rows(self):
        text = render_text_products({"42": make_product()})
        lines = text.splitlines()
        assert lines[0].startswith("ID")
        assert "42" in lines[1]
        assert "EXM" in lines[1]
        assert "EXAMPLE" in lines[1]
        assert "Example Fund" in lines[1]


class TestRenderTextTransactions:
    def test_base_mode_with_account_info(self):
        transaction = make_transaction(product=make_product("EUR"), price=12.5)
        text = render_text_transactions([transaction], make_account(), "base")
        lines = text.splitlines()
        assert lines[0].startswith("DATE")
        assert "Example Fund" in lines[1]
        assert "EUR" in lines[1]
        assert "12.50" in lines[1]

    def test_market_mode(self):
        transaction = make_transaction(product=make_product("USD"), price=10)
        text = render_text_transactions([transaction], make_account(), "market")
        row = text.splitlines()[1]
        assert "USD" in row
        assert "10.00" in row

    def test_no_account_info_uses_transaction_fields(self):
        transaction = make_transaction(product=make_product("USD"), price=10, total=20)
        text = render_text_transactions([transaction])
        row = text.splitlines()[1]
        assert "USD" in row
        assert "10.00" in row
        assert "20.00" in row


class TestRenderTextCash:
    def test_balances_and_total(self):
        text = render_text_cash(make_cash_overview())
        assert "Cash balances (total in EUR):" in text
        assert "EUR: 100.00" in text
        assert "USD: 50.00" in text
        assert "Total: 150.00 EUR" in text


class TestRenderTextMovements:
    def test_header_and_movement_rows(self):
        text = render_text_movements([make_movement(change=100)])
        lines = text.splitlines()
        assert lines[0].startswith("DATE")
        assert "2026-01-02 14:11:35" in lines[1]
        assert "EUR" in lines[1]
        assert "100.00" in lines[1]
        assert "Deposit" in lines[1]

    def test_none_change_renders_empty(self):
        text = render_text_movements([make_movement(change=None)])
        assert "Deposit" in text.splitlines()[1]


class TestRenderTextDispatch:
    def test_account(self):
        assert "EUR" in render_text("account", make_account())

    def test_portfolio(self):
        position = make_position(product=make_product("EUR"))
        assert "Example Fund" in render_text(
            "portfolio", [position], account_info=make_account()
        )

    def test_portfolio_value(self):
        text = render_text(
            "portfolio-value", [PortfolioValuePoint(date="2026-01-02", value=1.0)]
        )
        assert text.startswith("DATE")

    def test_products(self):
        text = render_text("products", {"42": make_product()})
        assert "Example Fund" in text

    def test_trades_uses_account_info(self):
        transaction = make_transaction(product=make_product("EUR"))
        text = render_text(
            "trades", [transaction], account_info=make_account(), currency_mode="base"
        )
        assert "Example Fund" in text

    def test_transactions_ignores_account_info(self):
        transaction = make_transaction(product=make_product("USD"))
        text = render_text(
            "transactions", [transaction], account_info=make_account()
        )
        assert "USD" in text.splitlines()[1]

    def test_dividends(self):
        transaction = make_transaction(product=make_product("EUR"))
        text = render_text("dividends", [transaction])
        assert "Example Fund" in text

    def test_cash(self):
        text = render_text("cash", make_cash_overview())
        assert "Total: 150.00 EUR" in text

    def test_movements(self):
        text = render_text("movements", [make_movement()])
        assert "Deposit" in text

    def test_cash_flows(self):
        text = render_text("cash-flows", [make_movement()])
        assert "Deposit" in text

    def test_unknown_command_raises(self):
        with pytest.raises(DegiroError):
            render_text("bogus", [])