"""CSV rendering for portfolio positions."""

from __future__ import annotations

import csv
import json
import sys
from dataclasses import asdict

from degiro_api.models import AccountInfo, Position

from .currency import CurrencyConverter


def render_portfolio_csv(
    positions: list[Position], account_info: AccountInfo
) -> None:
    prices_in_base = [
        CurrencyConverter.position_price_in_base(position, account_info)
        for position in positions
    ]
    position_fields = (
        "id",
        "position_type",
        "size",
        "price",
        "price_in_base_currency",
        "base_currency",
        "value",
        "accrued_interest",
        "pl_base",
        "today_pl_base",
        "portfolio_value_correction",
        "break_even_price",
        "average_fx_rate",
        "realized_product_pl",
        "realized_fx_pl",
        "today_realized_product_pl",
        "today_realized_fx_pl",
    )
    product_fields = (
        "id",
        "name",
        "isin",
        "symbol",
        "currency",
        "category",
        "product_type_id",
        "contract_size",
        "active",
    )
    fieldnames = [
        *position_fields,
        *(f"product_{field}" for field in product_fields),
    ]
    writer = csv.DictWriter(
        sys.stdout,
        fieldnames=fieldnames,
        lineterminator="\n",
    )
    writer.writeheader()
    for position, price_in_base in zip(positions, prices_in_base):
        row = asdict(position)
        row["price_in_base_currency"] = price_in_base
        row["base_currency"] = account_info.base_currency
        product = row.pop("product")
        for field in ("pl_base", "today_pl_base"):
            row[field] = json.dumps(row[field], sort_keys=True)
        row.update(
            {
                f"product_{field}": value
                for field, value in (product or {}).items()
            }
        )
        writer.writerow(row)
