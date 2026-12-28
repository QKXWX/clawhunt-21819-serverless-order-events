"""A structurally different correct implementation used by the verifier.

It deliberately keeps everything in one class/file and does not reuse the
reference solution's modules.  It must pass the same external-behaviour tests.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any


class _LocalStore:
    def __init__(self) -> None:
        self._seen: set[str] = set()
        self._orders: dict[str, dict] = {}

    def apply(self, event_id: str, order_id: str, event_type: str, amount_cents: int, occurred_at: str) -> bool:
        if event_id in self._seen:
            return False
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


_DEFAULT_STORE = _LocalStore()


class EventBatchProcessor:
    def __init__(self, store: Any) -> None:
        self.store = store

    @staticmethod
    def _canonical_time(raw: Any) -> str:
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError("occurred_at is required")
        parsed = datetime.fromisoformat(raw.strip())
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("occurred_at needs a timezone")
        return parsed.astimezone(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")

    @classmethod
    def _decode(cls, body: Any) -> tuple[str, str, str, int, str]:
        if not isinstance(body, str):
            raise ValueError("body must be a JSON string")
        document = json.loads(body)
        if not isinstance(document, dict):
            raise ValueError("body must be an object")
        event_id = document.get("event_id")
        order_id = document.get("order_id")
        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("event_id is required")
        if not isinstance(order_id, str) or not order_id.strip():
            raise ValueError("order_id is required")
        event_type = document.get("type")
        if event_type not in ("charge", "refund"):
            raise ValueError("type is invalid")
        amount = document.get("amount_cents")
        if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
            raise ValueError("amount_cents is invalid")
        return event_id.strip(), order_id.strip(), event_type, amount, cls._canonical_time(document.get("occurred_at"))

    def process(self, records: list[Any]) -> dict:
        processed = duplicates = failed = 0
        failure_ids: set[str] = set()
        batch_item_failures: list[dict] = []
        order_ids: list[str] = []
        seen_order_ids: set[str] = set()

        for record in records:
            message_id = record.get("messageId") if isinstance(record, dict) else None
            has_message_id = isinstance(message_id, str) and bool(message_id.strip())
            try:
                if not isinstance(record, dict) or not has_message_id:
                    raise ValueError("invalid record")
                event = self._decode(record.get("body"))
            except Exception:
                failed += 1
                if has_message_id and message_id not in failure_ids:
                    failure_ids.add(message_id)
                    batch_item_failures.append({"itemIdentifier": message_id})
                continue

            try:
                was_new = self.store.apply(*event)
            except Exception:
                failed += 1
                if has_message_id and message_id not in failure_ids:
                    failure_ids.add(message_id)
                    batch_item_failures.append({"itemIdentifier": message_id})
                continue

            if was_new:
                processed += 1
            else:
                duplicates += 1
            if event[1] not in seen_order_ids:
                seen_order_ids.add(event[1])
                order_ids.append(event[1])

        orders: dict[str, dict] = {}
        for order_id in order_ids:
            snapshot = self.store.get_order(order_id)
            if snapshot is not None:
                orders[order_id] = snapshot
        return {
            "processed": processed,
            "duplicates": duplicates,
            "failed": failed,
            "orders": orders,
            "batchItemFailures": batch_item_failures,
        }


def handler(event: dict, context: object | None = None) -> dict:
    if not isinstance(event, dict):
        raise ValueError("event must be a dict")
    records = event.get("Records", [])
    if not isinstance(records, list):
        raise ValueError("Records must be a list")
    store = getattr(context, "store", None)
    if store is None:
        store = _DEFAULT_STORE
    return EventBatchProcessor(store).process(records)
