from __future__ import annotations

import csv
import io
import json
from dataclasses import replace
from datetime import date

import pytest

from degiro_api.exceptions import (
    AccountBlockedError,
    BadCredentialsError,
    DegiroError,
    InAppTotpRequiredError,
    SessionExpiredError,
    SmsRequiredError,
    TotpRequiredError,
)
from degiro_api.models import (
    AccountInfo,
    CashBalance,
    CashMovement,
    CashOverview,
    PortfolioValuePoint,
    Position,
    ProductInfo,
    Session,
    Transaction,
)
from degiro_cli import session_store
from degiro_cli.cli import main
from degiro_cli.session_store import SessionStoreError


def _make_session() -> Session:
    return Session(
        int_account="11061182",
        session_id="7840D022570D6C090D9E2A7BD0FA2E33.prod_dcv_ch59_3",
        username="alice",
        device_id="device-1",
    )


class FakeClient:
    def __init__(self, *, failure: Exception | None = None) -> None:
        self.failure = failure
        self.calls: list[tuple[str, tuple[object, ...], dict[str, object]]] = []
        self.totp_code: str | None = None
        self.sms_code: str | None = None
        self.device_code: str | None = None
        self.save_device = False
        self._stored_session: Session | None = None
        self.session: Session | None = None

    def _activate_session(self) -> None:
        self.session = _make_session()

    async def __aenter__(self) -> FakeClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def login(
        self,
        username: str,
        password: str,
        *,
        save_device: bool = False,
    ) -> None:
        self.calls.append(
            ("login", (username, password), {"save_device": save_device})
        )
        if self.failure:
            raise self.failure
        self._activate_session()

    async def login_totp(self, code: str, *, save_device: bool = False) -> None:
        self.calls.append(("login_totp", (code,), {"save_device": save_device}))
        self._activate_session()

    async def request_sms_code(self) -> dict[str, object]:
        self.calls.append(("request_sms_code", (), {}))
        return {}

    async def login_sms(self, code: str, *, save_device: bool = False) -> None:
        self.calls.append(("login_sms", (code,), {"save_device": save_device}))
        self._activate_session()

    async def request_in_app_token(self) -> str:
        self.calls.append(("request_in_app_token", (), {}))
        return "token"

    async def login_in_app(self, **kwargs: object) -> None:
        self.calls.append(("login_in_app", (), kwargs))
        self._activate_session()

    async def login_device(self, pass_code: str) -> None:
        self.calls.append(("login_device", (pass_code,), {}))
        self._activate_session()

    def set_session(self, session: Session) -> None:
        self.calls.append(("set_session", (session,), {}))
        self.session = session

    async def logout(self) -> None:
        self.calls.append(("logout", (), {}))
        if self.failure:
            raise self.failure

    async def get_account_info(self) -> AccountInfo:
        self.calls.append(("get_account_info", (), {}))
        return AccountInfo(
            client_id=123,
            base_currency="EUR",
            margin_type="MARGIN",
        )

    async def get_positions(
        self, *, include_closed: bool, with_product_info: bool
    ) -> list[Position]:
        self.calls.append(
            (
                "get_positions",
                (),
                {
                    "include_closed": include_closed,
                    "with_product_info": with_product_info,
                },
            )
        )
        return [
            Position(
                id="42",
                position_type="PRODUCT",
                size=2,
                price=12.5,
                value=25,
                accrued_interest=None,
                pl_base={"EUR": 3.5},
                today_pl_base={},
                portfolio_value_correction=0,
                break_even_price=10,
                average_fx_rate=1,
                realized_product_pl=0,
                realized_fx_pl=0,
                today_realized_product_pl=0,
                today_realized_fx_pl=0,
                product=ProductInfo(
                    id="42",
                    name="Example Fund",
                    isin="EXAMPLE",
                    symbol="EXM",
                    currency="EUR",
                    category="E",
                    product_type_id=1,
                    contract_size=1,
                    active=True,
                ),
            )
        ]

    async def get_cash(self) -> CashOverview:
        self.calls.append(("get_cash", (), {}))
        return CashOverview(
            balances={
                "EUR": CashBalance(
                    total=100,
                    flatex_cash=90,
                    unsettled_cash=10,
                )
            },
            total_in_base=100,
            base_currency="EUR",
        )

    async def get_cash_movements(
        self, from_date: object = None, to_date: object = None
    ) -> list[CashMovement]:
        self.calls.append(
            ("get_cash_movements", (from_date, to_date), {})
        )
        return [
            CashMovement(
                id=1,
                type="CASH_TRANSACTION",
                currency="EUR",
                date="2026-01-02T14:11:35+01:00",
                value_date="2026-01-02",
                description="Deposit",
                change=100,
                balance=CashBalance(100, 100, 0),
            )
        ]

    async def get_cash_flows(
        self, from_date: object = None, to_date: object = None
    ) -> list[CashMovement]:
        self.calls.append(("get_cash_flows", (from_date, to_date), {}))
        return await self.get_cash_movements(from_date, to_date)

    async def get_config(self) -> dict[str, object]:
        self.calls.append(("get_config", (), {}))
        return {"tradingUrl": "https://example.invalid"}

    async def get_portfolio_value(
        self, period: str = "ONE_YEAR"
    ) -> list[PortfolioValuePoint]:
        self.calls.append(("get_portfolio_value", (period,), {}))
        return [PortfolioValuePoint(date="2026-01-02", value=123.45)]

    async def get_product_info(
        self, product_ids: list[str]
    ) -> dict[str, ProductInfo]:
        self.calls.append(("get_product_info", (product_ids,), {}))
        return {
            product_id: ProductInfo(
                id=product_id,
                name="Example Fund",
                isin="EXAMPLE",
                symbol="EXM",
                currency="EUR",
                category="E",
                product_type_id=1,
                contract_size=1,
                active=True,
            )
            for product_id in product_ids
        }

    async def get_transactions(
        self,
        from_date: object = None,
        to_date: object = None,
        *,
        transaction_type_ids: list[int] | None = None,
        with_product_info: bool = False,
    ) -> list[Transaction]:
        self.calls.append(
            (
                "get_transactions",
                (from_date, to_date),
                {
                    "transaction_type_ids": transaction_type_ids,
                    "with_product_info": with_product_info,
                },
            )
        )
        return [
            Transaction(
                id=1,
                date="2026-01-02T14:11:35+01:00",
                transaction_type_id=0,
                buy_sell="B",
                product_id=42,
                quantity=2,
                price=12.5,
                total=25,
                total_in_base_currency=25,
                fee_in_base_currency=1,
                auto_fx_fee_in_base_currency=0,
                total_fees_in_base_currency=1,
                total_plus_fee_in_base_currency=26,
                total_plus_all_fees_in_base_currency=26,
                fx_rate=1,
            )
        ]

    async def get_trades(
        self,
        from_date: object = None,
        to_date: object = None,
        *,
        with_product_info: bool = False,
    ) -> list[Transaction]:
        self.calls.append(
            (
                "get_trades",
                (from_date, to_date),
                {"with_product_info": with_product_info},
            )
        )
        return await self.get_transactions(from_date, to_date)

    async def get_dividends(
        self,
        from_date: object = None,
        to_date: object = None,
        *,
        with_product_info: bool = False,
    ) -> list[Transaction]:
        self.calls.append(
            (
                "get_dividends",
                (from_date, to_date),
                {"with_product_info": with_product_info},
            )
        )
        return await self.get_transactions(from_date, to_date)


class ExpiredSessionClient(FakeClient):
    """FakeClient whose first ``get_account_info`` call reports an expired session."""

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._account_calls = 0

    async def get_account_info(self) -> AccountInfo:
        self.calls.append(("get_account_info", (), {}))
        self._account_calls += 1
        if self._account_calls == 1:
            raise SessionExpiredError("Session expired. Log in again.")
        return AccountInfo(
            client_id=123,
            base_currency="EUR",
            margin_type="MARGIN",
        )


def install_fake(monkeypatch, client: FakeClient) -> None:
    monkeypatch.setenv("DEGIRO_USERNAME", "alice")
    monkeypatch.setenv("DEGIRO_PASSWORD", "not-for-output")
    monkeypatch.setattr("degiro_cli.cli.DegiroClient", lambda: client)
    monkeypatch.setattr(
        session_store,
        "save_session",
        lambda session: setattr(client, "_stored_session", session),
    )
    monkeypatch.setattr(
        session_store,
        "load_session",
        lambda username: client._stored_session,
    )
    monkeypatch.setattr(
        session_store,
        "delete_session",
        lambda username: setattr(client, "_stored_session", None),
    )


def test_login_authenticates_without_printing_credentials_or_session(
    monkeypatch, capsys
) -> None:
    client = FakeClient()
    install_fake(monkeypatch, client)

    status = main(["login"])

    assert status == 0
    assert client.calls == [
        ("login", ("alice", "not-for-output"), {"save_device": False})
    ]
    output = capsys.readouterr().out
    assert "alice" in output
    assert "not-for-output" not in output


def test_login_save_device_option(monkeypatch) -> None:
    client = FakeClient()
    install_fake(monkeypatch, client)

    status = main(["login", "--save-device"])

    assert status == 0
    assert client.calls == [
        ("login", ("alice", "not-for-output"), {"save_device": True})
    ]


def test_login_supports_totp_challenge(monkeypatch, capsys) -> None:
    client = FakeClient(
        failure=TotpRequiredError("Authenticator-app TOTP code required")
    )
    install_fake(monkeypatch, client)
    monkeypatch.setattr("builtins.input", lambda prompt: "123456")

    status = main(["login"])

    assert status == 0
    assert client.calls[-1] == (
        "login_totp",
        ("123456",),
        {"save_device": False},
    )
    assert client._stored_session == _make_session()
    assert "2FA" not in capsys.readouterr().out


def test_login_supports_sms_challenge(monkeypatch) -> None:
    client = FakeClient(failure=SmsRequiredError("SMS verification code required"))
    install_fake(monkeypatch, client)
    monkeypatch.setattr("builtins.input", lambda prompt: "654321")

    status = main(["login"])

    assert status == 0
    assert client.calls[-2][0] == "request_sms_code"
    assert client.calls[-1] == (
        "login_sms",
        ("654321",),
        {"save_device": False},
    )


def test_login_supports_in_app_challenge(monkeypatch) -> None:
    client = FakeClient(
        failure=InAppTotpRequiredError("Degiro app approval required")
    )
    install_fake(monkeypatch, client)

    status = main(["login"])

    assert status == 0
    assert client.calls[-2][0] == "request_in_app_token"
    assert client.calls[-1][0] == "login_in_app"


def test_login_supports_device_passcode_challenge(monkeypatch) -> None:
    client = FakeClient(
        failure=AccountBlockedError(
            "Account requires manual action",
            status_text="accountBlockedPassCode",
        )
    )
    install_fake(monkeypatch, client)
    monkeypatch.setattr("builtins.input", lambda prompt: "112233")

    status = main(["login"])

    assert status == 0
    assert client.calls[-1] == ("login_device", ("112233",), {})


def test_account_command_displays_read_only_account_metadata(
    monkeypatch, capsys
) -> None:
    client = FakeClient()
    client._stored_session = _make_session()
    install_fake(monkeypatch, client)

    status = main(["account"])

    assert status == 0
    assert client.calls[-1][0] == "get_account_info"
    assert "EUR" in capsys.readouterr().out


def test_portfolio_json_includes_product_details_and_uses_api_options(
    monkeypatch, capsys
) -> None:
    client = FakeClient()
    client._stored_session = _make_session()
    install_fake(monkeypatch, client)

    status = main(["portfolio", "--json", "--include-closed"])

    assert status == 0
    assert client.calls[-1] == (
        "get_positions",
        (),
        {"include_closed": True, "with_product_info": True},
    )
    result = json.loads(capsys.readouterr().out)
    assert result[0]["product"]["name"] == "Example Fund"


@pytest.mark.parametrize("output_format", ["text", "json", "csv"])
def test_portfolio_positions_are_sorted_by_name(
    monkeypatch, capsys, output_format
) -> None:
    class UnsortedPortfolioClient(FakeClient):
        async def get_positions(
            self, *, include_closed: bool, with_product_info: bool
        ) -> list[Position]:
            positions = await super().get_positions(
                include_closed=include_closed,
                with_product_info=with_product_info,
            )
            position = positions[0]
            assert position.product is not None
            return [
                replace(
                    position,
                    id="43",
                    product=replace(
                        position.product, id="43", name="Zulu Fund"
                    ),
                ),
                replace(
                    position,
                    product=replace(position.product, name="Alpha Fund"),
                ),
            ]

    client = UnsortedPortfolioClient()
    client._stored_session = _make_session()
    install_fake(monkeypatch, client)
    options = {
        "text": [],
        "json": ["--json"],
        "csv": ["--csv"],
    }[output_format]

    assert main(["portfolio", *options]) == 0
    output = capsys.readouterr().out
    if output_format == "json":
        names = [item["product"]["name"] for item in json.loads(output)]
    elif output_format == "csv":
        names = [
            row["product_name"]
            for row in csv.DictReader(io.StringIO(output))
        ]
    else:
        names = [line[:32].strip() for line in output.splitlines()[1:]]
    assert names == ["Alpha Fund", "Zulu Fund"]


def test_portfolio_csv_includes_position_and_product_details(
    monkeypatch, capsys
) -> None:
    client = FakeClient()
    client._stored_session = _make_session()
    install_fake(monkeypatch, client)

    status = main(["portfolio", "--csv"])

    assert status == 0
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert rows[0]["id"] == "42"
    assert rows[0]["size"] == "2"
    assert rows[0]["pl_base"] == '{"EUR": 3.5}'
    assert rows[0]["product_name"] == "Example Fund"
    assert rows[0]["product_symbol"] == "EXM"


def test_portfolio_text_displays_position_currency(monkeypatch, capsys) -> None:
    client = FakeClient()
    client._stored_session = _make_session()
    install_fake(monkeypatch, client)

    assert main(["portfolio"]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert "CURRENCY" in lines[0]
    assert "EUR" in lines[1]


def test_portfolio_rejects_multiple_output_formats(monkeypatch, capsys) -> None:
    client = FakeClient()
    install_fake(monkeypatch, client)

    with pytest.raises(SystemExit) as exc_info:
        main(["portfolio", "--csv", "--json"])

    assert exc_info.value.code == 2
    assert "not allowed with" in capsys.readouterr().err
    assert client.calls == []


def test_cash_and_movements_commands_display_api_results(monkeypatch, capsys) -> None:
    client = FakeClient()
    client._stored_session = _make_session()
    install_fake(monkeypatch, client)

    assert main(["cash"]) == 0
    assert "100" in capsys.readouterr().out

    assert main(["movements", "--from-date", "2026-01-01"]) == 0
    output = capsys.readouterr().out
    assert "Deposit" in output
    assert "2026-01-02 14:11:35" in output
    assert client.calls[-1][0] == "get_cash_movements"
    assert client.calls[-1][1][0].isoformat() == "2026-01-01"


def test_portfolio_value_command_supports_period_and_json(
    monkeypatch, capsys
) -> None:
    client = FakeClient()
    client._stored_session = _make_session()
    install_fake(monkeypatch, client)

    assert main(["portfolio-value", "--period", "ONE_MONTH", "--json"]) == 0

    result = json.loads(capsys.readouterr().out)
    assert result == [{"date": "2026-01-02", "value": 123.45}]
    assert client.calls[-1] == ("get_portfolio_value", ("ONE_MONTH",), {})


def test_config_and_product_commands_expose_api_data(monkeypatch, capsys) -> None:
    client = FakeClient()
    client._stored_session = _make_session()
    install_fake(monkeypatch, client)

    assert main(["config"]) == 0
    assert json.loads(capsys.readouterr().out)["tradingUrl"].endswith(
        "example.invalid"
    )

    assert main(["products", "--product-ids", "42, 43", "--json"]) == 0
    products = json.loads(capsys.readouterr().out)
    assert products["42"]["name"] == "Example Fund"
    assert client.calls[-1] == ("get_product_info", (["42", "43"],), {})


def test_config_redacts_session_ids_from_output(monkeypatch, capsys) -> None:
    class ConfigClient(FakeClient):
        async def get_config(self) -> dict[str, object]:
            return {
                "sessionID": "config-session-placeholder",
                "services": [
                    {"sessionId": "nested-session-placeholder"},
                ],
                "tradingUrl": "https://example.invalid",
            }

    client = ConfigClient()
    client._stored_session = _make_session()
    install_fake(monkeypatch, client)

    assert main(["config"]) == 0

    output = capsys.readouterr().out
    result = json.loads(output)
    assert result["sessionID"] == "[REDACTED]"
    assert result["services"][0]["sessionId"] == "[REDACTED]"
    assert result["tradingUrl"] == "https://example.invalid"
    assert "config-session-placeholder" not in output
    assert "nested-session-placeholder" not in output


def test_transaction_commands_pass_dates_and_render_json(monkeypatch, capsys) -> None:
    client = FakeClient()
    client._stored_session = _make_session()
    install_fake(monkeypatch, client)

    assert main(
        ["transactions", "--from-date", "2026-01-01", "--to-date", "2026-01-31", "--json"]
    ) == 0
    transactions = json.loads(capsys.readouterr().out)
    assert transactions[0]["transaction_type_id"] == 0
    assert client.calls[-1] == (
        "get_transactions",
        (date(2026, 1, 1), date(2026, 1, 31)),
        {"transaction_type_ids": None, "with_product_info": True},
    )

    assert main(["trades"]) == 0
    assert client.calls[-2][0] == "get_trades"
    capsys.readouterr()

    assert main(["dividends"]) == 0
    assert client.calls[-2][0] == "get_dividends"
    capsys.readouterr()

    assert main(["cash-flows"]) == 0
    assert client.calls[-2][0] == "get_cash_flows"
    assert "Deposit" in capsys.readouterr().out


def test_api_login_failure_is_reported_with_nonzero_status(
    monkeypatch, capsys
) -> None:
    client = FakeClient(failure=BadCredentialsError("Invalid username or password"))
    install_fake(monkeypatch, client)

    status = main(["login"])

    assert status != 0
    captured = capsys.readouterr()
    assert "Invalid username or password" in captured.err
    assert "not-for-output" not in captured.out + captured.err


def test_api_query_failure_is_reported_with_nonzero_status(
    monkeypatch, capsys
) -> None:
    class FailedQueryClient(FakeClient):
        async def get_account_info(self) -> AccountInfo:
            raise DegiroError("account service unavailable")

    client = FailedQueryClient()
    client._stored_session = _make_session()
    install_fake(monkeypatch, client)

    assert main(["account"]) != 0
    assert "account service unavailable" in capsys.readouterr().err


def test_query_command_uses_stored_session_without_password(
    monkeypatch, capsys
) -> None:
    client = FakeClient()
    client._stored_session = _make_session()
    install_fake(monkeypatch, client)
    monkeypatch.delenv("DEGIRO_PASSWORD")

    status = main(["account"])

    assert status == 0
    assert client.calls == [
        ("set_session", (_make_session(),), {}),
        ("get_account_info", (), {}),
    ]
    assert "EUR" in capsys.readouterr().out


def test_query_command_without_stored_session_fails(
    monkeypatch, capsys
) -> None:
    client = FakeClient()
    install_fake(monkeypatch, client)
    monkeypatch.delenv("DEGIRO_PASSWORD")

    status = main(["account"])

    assert status != 0
    assert "run 'degiro login' first" in capsys.readouterr().err
    assert client.calls == []


def test_query_command_fails_when_session_expired(
    monkeypatch, capsys
) -> None:
    client = ExpiredSessionClient()
    client._stored_session = _make_session()
    install_fake(monkeypatch, client)
    monkeypatch.delenv("DEGIRO_PASSWORD")

    status = main(["account"])

    assert status != 0
    assert "Log in again" in capsys.readouterr().err
    assert client.calls == [
        ("set_session", (_make_session(),), {}),
        ("get_account_info", (), {}),
    ]


def test_invalid_movement_date_is_rejected_before_login(monkeypatch) -> None:
    client = FakeClient()
    install_fake(monkeypatch, client)

    with pytest.raises(SystemExit) as exc_info:
        main(["movements", "--from-date", "not-a-date"])

    assert exc_info.value.code == 2
    assert client.calls == []


def test_logout_restores_stored_session_and_logs_out_without_password(
    monkeypatch, capsys
) -> None:
    client = FakeClient()
    client._stored_session = _make_session()
    install_fake(monkeypatch, client)

    status = main(["logout"])

    assert status == 0
    assert client.calls == [
        ("set_session", (_make_session(),), {}),
        ("logout", (), {}),
    ]
    assert "alice" in capsys.readouterr().out


def test_logout_without_stored_session_reports_error(
    monkeypatch, capsys
) -> None:
    client = FakeClient()  # no stored session
    install_fake(monkeypatch, client)

    status = main(["logout"])

    assert status != 0
    assert client.calls == []
    assert "not logged in" in capsys.readouterr().err


def test_logout_failure_is_reported_with_nonzero_status(
    monkeypatch, capsys
) -> None:
    client = FakeClient(failure=DegiroError("logout request failed"))
    client._stored_session = _make_session()
    install_fake(monkeypatch, client)

    status = main(["logout"])

    assert status != 0
    assert client.calls[-1] == ("logout", (), {})
    assert "logout request failed" in capsys.readouterr().err


def test_login_persists_session_in_cli_store(monkeypatch) -> None:
    client = FakeClient()
    install_fake(monkeypatch, client)
    saved: list[Session] = []
    monkeypatch.setattr(session_store, "save_session", saved.append)

    assert main(["login"]) == 0

    assert saved == [client.session]


def test_query_loads_and_activates_stored_session(monkeypatch, capsys) -> None:
    client = FakeClient()
    session = _make_session()
    install_fake(monkeypatch, client)
    monkeypatch.setattr(session_store, "load_session", lambda username: session)
    monkeypatch.delenv("DEGIRO_PASSWORD")

    assert main(["account"]) == 0

    assert client.calls[:2] == [
        ("set_session", (session,), {}),
        ("get_account_info", (), {}),
    ]
    assert "EUR" in capsys.readouterr().out


def test_logout_deletes_cli_session_after_success(monkeypatch) -> None:
    client = FakeClient()
    session = _make_session()
    install_fake(monkeypatch, client)
    deleted: list[str] = []
    monkeypatch.setattr(session_store, "load_session", lambda username: session)
    monkeypatch.setattr(session_store, "delete_session", deleted.append)

    assert main(["logout"]) == 0

    assert client.calls == [
        ("set_session", (session,), {}),
        ("logout", (), {}),
    ]
    assert deleted == ["alice"]


def test_login_reports_session_store_failure(monkeypatch, capsys) -> None:
    client = FakeClient()
    install_fake(monkeypatch, client)

    def fail_to_save(session: Session) -> None:
        raise SessionStoreError("keyring unavailable")

    monkeypatch.setattr(session_store, "save_session", fail_to_save)

    assert main(["login"]) != 0
    assert "keyring unavailable" in capsys.readouterr().err
