"""Shared helpers for the independent verifier.

The target implementation is selected by ORDER_EVENTS_TARGET_ROOT and loaded
fresh in its own unittest process.  Nothing here imports code from the reference
solution; the oracle and store below are independent implementations of the
public contract in task.md.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
TARGET_ROOT = Path(os.environ.get("ORDER_EVENTS_TARGET_ROOT", str(ROOT / "solution"))).resolve()

if not (TARGET_ROOT / "order_events").is_dir():
    raise RuntimeError(f"order_events package not found under {TARGET_ROOT}")

for _name in list(sys.modules):
    if _name == "order_events" or _name.startswith("order_events."):
        del sys.modules[_name]
sys.path.insert(0, str(TARGET_ROOT))
import order_events  # noqa: E402

handler = order_events.handler


def canonical_time(value: str) -> str:
    parsed = datetime.fromisoformat(value.strip())
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timezone is required")
    return parsed.astimezone(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


class VerifierStore:
    """Independent implementation of the documented store protocol."""

    def __init__(self) -> None:
        self._seen: set[str] = set()
        self._orders: dict[str, dict] = {}

    def apply(
        self,
        event_id: str,
        order_id: str,
        event_type: str,
        amount_cents: int,
        occurred_at: str,
    ) -> bool:
        occurred_at = canonical_time(occurred_at)
        if event_id in self._seen:
            return False
        if event_type not in ("charge", "refund"):
            raise ValueError("unsupported event type")
        self._seen.add(event_id)
        state = self._orders.get(order_id)
        if state is None:
            state = {"net_cents": 0, "event_count": 0, "last_event_at": occurred_at}
            self._orders[order_id] = state
        state["net_cents"] += amount_cents if event_type == "charge" else -amount_cents
        state["event_count"] += 1
        if occurred_at > state["last_event_at"]:
            state["last_event_at"] = occurred_at
        return True

    def get_order(self, order_id: str) -> dict | None:
        state = self._orders.get(order_id)
        return dict(state) if state is not None else None


def make_record(message_id: Any, body: Any) -> dict:
    record: dict[str, Any] = {}
    if message_id is not None:
        record["messageId"] = message_id
    record["body"] = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
    return record


def valid_body(
    event_id: str,
    order_id: str,
    event_type: str = "charge",
    amount_cents: int = 1000,
    occurred_at: str = "2026-01-01T00:00:00Z",
    **extra: Any,
) -> dict:
    body = {
        "event_id": event_id,
        "order_id": order_id,
        "type": event_type,
        "amount_cents": amount_cents,
        "occurred_at": occurred_at,
    }
    body.update(extra)
    return body


def oracle(records: list[Any]) -> dict:
    """Independent expected-result computation for a batch."""
    store = VerifierStore()
    processed = duplicates = failed = 0
    failures: list[dict] = []
    failed_ids: set[str] = set()
    touched: list[str] = []
    touched_set: set[str] = set()

    for record in records:
        message_id = record.get("messageId") if isinstance(record, dict) else None
        has_message_id = isinstance(message_id, str) and bool(message_id.strip())

        def fail() -> None:
            nonlocal failed
            failed += 1
            if has_message_id and message_id not in failed_ids:
                failed_ids.add(message_id)
                failures.append({"itemIdentifier": message_id})

        if not isinstance(record, dict) or not has_message_id:
            fail()
            continue
        body = record.get("body")
        if not isinstance(body, str):
            fail()
            continue
        try:
            document = json.loads(body)
        except (TypeError, ValueError):
            fail()
            continue
        if not isinstance(document, dict):
            fail()
            continue
        event_id = document.get("event_id")
        order_id = document.get("order_id")
        event_type = document.get("type")
        amount_cents = document.get("amount_cents")
        occurred_at = document.get("occurred_at")
        if not isinstance(event_id, str) or not event_id.strip():
            fail()
            continue
        if not isinstance(order_id, str) or not order_id.strip():
            fail()
            continue
        if event_type not in ("charge", "refund"):
            fail()
            continue
        if isinstance(amount_cents, bool) or not isinstance(amount_cents, int) or amount_cents <= 0:
            fail()
            continue
        if not isinstance(occurred_at, str) or not occurred_at.strip():
            fail()
            continue
        try:
            normalized_time = canonical_time(occurred_at)
        except ValueError:
            fail()
            continue
        try:
            applied = store.apply(event_id.strip(), order_id.strip(), event_type, amount_cents, normalized_time)
        except Exception:
            fail()
            continue
        if applied:
            processed += 1
        else:
            duplicates += 1
        clean_order_id = order_id.strip()
        if clean_order_id not in touched_set:
            touched_set.add(clean_order_id)
            touched.append(clean_order_id)

    orders: dict[str, dict] = {}
    for order_id in touched:
        snapshot = store.get_order(order_id)
        if snapshot is not None:
            orders[order_id] = snapshot
    return {
        "processed": processed,
        "duplicates": duplicates,
        "failed": failed,
        "orders": orders,
        "batchItemFailures": failures,
    }
