"""Thin coordinator that delegates to focused renderers."""

from __future__ import annotations

import json
from typing import Any

from degiro_api import DegiroError
from degiro_api.models import AccountInfo

from ..renderers import (
    CurrencyConverter,
    redact_session_ids,
    render_portfolio_csv,
    render_text,
    to_json_data,
)
from ..renderers.json_renderer import base_currency_json_data


class OutputMixin:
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
            config = redact_session_ids(to_json_data(result))
            print(json.dumps(config, indent=2))
            return
        if as_csv:
            if account_info is None:
                raise DegiroError(
                    "Account information is required for base-currency output."
                )
            CurrencyConverter.require_base_currency(account_info)
            render_portfolio_csv(result, account_info)
            return
        if as_json:
            if command in ("portfolio", "trades"):
                if account_info is None:
                    raise DegiroError(
                        "Account information is required for base-currency output."
                    )
                data = base_currency_json_data(command, result, account_info)
            else:
                data = to_json_data(result)
            print(json.dumps(data, indent=2))
            return

        print(render_text(command, result, account_info=account_info, currency_mode=currency_mode))
