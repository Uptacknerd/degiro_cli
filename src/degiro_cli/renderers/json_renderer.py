"""JSON serialisation and redaction helpers."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from typing import Any

from degiro_api.models import AccountInfo

from .currency import CurrencyConverter


def to_json_data(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    if isinstance(value, list):
        return [to_json_data(item) for item in value]
    if isinstance(value, dict):
        return {key: to_json_data(item) for key, item in value.items()}
    return value


def redact_session_ids(value: Any) -> Any:
    if isinstance(value, list):
        return [redact_session_ids(item) for item in value]
    if isinstance(value, dict):
        return {
            key: (
                "[REDACTED]"
                if isinstance(key, str)
                and key.replace("_", "").casefold() == "sessionid"
                else redact_session_ids(item)
            )
            for key, item in value.items()
        }
    return value


def base_currency_json_data(
    command: str,
    result: Any,
    account_info: AccountInfo,
) -> Any:
    data = to_json_data(result)
    base_currency = CurrencyConverter.require_base_currency(account_info)
    if command == "portfolio":
        for position, row in zip(result, data):
            row["price_in_base_currency"] = CurrencyConverter.position_price_in_base(
                position, account_info
            )
            row["base_currency"] = base_currency
    elif command == "trades":
        for transaction, row in zip(result, data):
            row["price_in_base_currency"] = CurrencyConverter.trade_price_in_base(
                transaction, base_currency
            )
            row["base_currency"] = base_currency
    return data
