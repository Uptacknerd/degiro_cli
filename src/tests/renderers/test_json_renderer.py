"""Unit tests for degiro_cli.renderers.json_renderer."""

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

from degiro_cli.renderers.json_renderer import (
    base_currency_json_data,
    redact_session_ids,
    to_json_data,
)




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


