"""Shared formatting and pagination helpers for API schemas."""

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from pydantic import BaseModel, PlainSerializer

RUB_QUANT = Decimal("0.0001")
TARIFF_QUANT = Decimal("0.000001")


def quantize_rub(value: Decimal) -> Decimal:
    """Quantize a RUB monetary value to 4 decimal places."""
    return value.quantize(RUB_QUANT, rounding=ROUND_HALF_UP)


def quantize_tariff(value: Decimal) -> Decimal:
    """Quantize a per-1M-token tariff to 6 decimal places."""
    return value.quantize(TARIFF_QUANT, rounding=ROUND_HALF_UP)


def format_rub(value: Decimal) -> str:
    """Format Decimal RUB amount as fixed 4-decimal string."""
    return f"{quantize_rub(value):.4f}"


def format_tariff(value: Decimal) -> str:
    """Format Decimal tariff as fixed 6-decimal string."""
    return f"{quantize_tariff(value):.6f}"


def format_utc_iso(dt: datetime) -> str:
    """Format datetime as ISO-8601 UTC string ending with Z."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    else:
        dt = dt.astimezone(UTC)
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


RubStr = Annotated[
    Decimal,
    PlainSerializer(lambda v: format_rub(v), return_type=str, when_used="json"),
]

TariffStr = Annotated[
    Decimal,
    PlainSerializer(lambda v: format_tariff(v), return_type=str, when_used="json"),
]

UtcDatetime = Annotated[
    datetime,
    PlainSerializer(lambda v: format_utc_iso(v), return_type=str, when_used="json"),
]


class HealthResponse(BaseModel):
    """Public healthcheck response."""

    status: str
    db: str
    ai_provider_mode: str
    registration_mode: str
    version: str
