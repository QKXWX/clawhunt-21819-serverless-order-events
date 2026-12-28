"""Pure batch processing: validation, per-record error isolation, and output."""

from __future__ import annotations

from typing import Any

from .validation import ValidationError, parse_body


def _message_id(record: Any) -> str | None:
    if isinstance(record, dict):
        value = record.get("messageId")
        if isinstance(value, str) and value.strip():
            return value
    return None


def process_batch(records: list[Any], store: Any) -> dict:
    processed = 0
    duplicates = 0
    failed = 0
    failures: list[dict] = []
    failed_message_ids: set[str] = set()
    touched_orders: list[str] = []
    touched_set: set[str] = set()

    for record in records:
        message_id = _message_id(record)

        def record_failure() -> None:
            nonlocal failed
            failed += 1
            if message_id is not None and message_id not in failed_message_ids:
                failed_message_ids.add(message_id)
                failures.append({"itemIdentifier": message_id})

        if not isinstance(record, dict):
            record_failure()
            continue
        try:
            event = parse_body(record.get("body"))
        except ValidationError:
            record_failure()
            continue

        try:
            applied = store.apply(
                event.event_id,
                event.order_id,
                event.event_type,
                event.amount_cents,
                event.occurred_at,
            )
        except Exception:
            record_failure()
            continue

        if applied:
            processed += 1
        else:
            duplicates += 1

        if event.order_id not in touched_set:
            touched_set.add(event.order_id)
            touched_orders.append(event.order_id)

    orders: dict[str, dict] = {}
    for order_id in touched_orders:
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
