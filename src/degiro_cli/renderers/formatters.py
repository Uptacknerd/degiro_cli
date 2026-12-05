"""Number and date formatting helpers."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any


def format_number(value: Any, decimal_places: int) -> str:
    """Format a numeric value with decimal half-up rounding."""
    quantum = Decimal(1).scaleb(-decimal_places)
    rounded = Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP)
    if rounded.is_zero():
        rounded = abs(rounded)
    return f"{rounded:.{decimal_places}f}"


def format_movement_date(value: str) -> str:
    """Render an ISO 8601 movement timestamp as ``YYYY-MM-DD HH:MM:SS``."""
    try:
        return datetime.fromisoformat(value).strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return value
