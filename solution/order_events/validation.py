"""Validation and normalization for one order-event body."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


class ValidationError(ValueError):
    """Raised when a record or event body violates the public contract."""


@dataclass(frozen=True)
class NormalizedEvent:
    event_id: str
    order_id: str
    event_type: str
    amount_cents: int
    occurred_at: str


def normalize_timestamp(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("occurred_at must be a non-empty ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValidationError("occurred_at must be an ISO-8601 datetime") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValidationError("occurred_at must include an explicit timezone")
    utc = parsed.astimezone(timezone.utc).replace(microsecond=0)
    return utc.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_body(body: Any) -> NormalizedEvent:
    if not isinstance(body, str):
        raise ValidationError("body must be a JSON string")
    try:
        payload = json.loads(body)
    except (TypeError, ValueError) as exc:
        raise ValidationError("body must be valid JSON") from exc
    if not isinstance(payload, dict):
        raise ValidationError("body must be a JSON object")

    event_id = payload.get("event_id")
    if not isinstance(event_id, str) or not event_id.strip():
        raise ValidationError("event_id must be a non-empty string")
    order_id = payload.get("order_id")
    if not isinstance(order_id, str) or not order_id.strip():
        raise ValidationError("order_id must be a non-empty string")
    event_type = payload.get("type")
    if event_type not in ("charge", "refund"):
        raise ValidationError("type must be 'charge' or 'refund'")
    amount_cents = payload.get("amount_cents")
    if isinstance(amount_cents, bool) or not isinstance(amount_cents, int) or amount_cents <= 0:
        raise ValidationError("amount_cents must be a positive integer")
    occurred_at = normalize_timestamp(payload.get("occurred_at"))

    return NormalizedEvent(
        event_id=event_id.strip(),
        order_id=order_id.strip(),
        event_type=event_type,
        amount_cents=amount_cents,
        occurred_at=occurred_at,
    )
