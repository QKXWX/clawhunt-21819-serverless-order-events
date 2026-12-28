"""Legacy order-events handler.

This implementation was written for a quick launch and mixes parsing,
validation, aggregation and response building in one function.  It keeps
orders in a module-level dictionary, ignores ``context.store``, and does not
handle duplicate deliveries or partial batch failures.

Your job is to refactor/migrate it according to task.md without changing the
public input/output contract.
"""

from __future__ import annotations

import json

_LEGACY_ORDERS: dict[str, dict] = {}


def handler(event: dict, context: object | None = None) -> dict:
    records = event.get("Records", [])
    processed = 0
    orders: dict[str, dict] = {}

    for record in records:
        body = json.loads(record["body"])
        order_id = body["order_id"]
        event_type = body["type"]
        amount_cents = body["amount_cents"]
        occurred_at = body["occurred_at"]

        order = _LEGACY_ORDERS.get(order_id)
        if order is None:
            order = {"net_cents": 0, "event_count": 0, "last_event_at": occurred_at}
            _LEGACY_ORDERS[order_id] = order

        if event_type == "charge":
            order["net_cents"] += amount_cents
        elif event_type == "refund":
            order["net_cents"] -= amount_cents
        else:
            raise ValueError(f"unsupported event type: {event_type}")

        order["event_count"] += 1
        if occurred_at > order["last_event_at"]:
            order["last_event_at"] = occurred_at
        orders[order_id] = dict(order)
        processed += 1

    return {
        "processed": processed,
        "duplicates": 0,
        "failed": 0,
        "orders": orders,
        "batchItemFailures": [],
    }
