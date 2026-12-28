"""In-memory store used for local runs and tests.

The legacy handler does not use this module yet.  The store already implements
the idempotent protocol described in task.md so candidates can migrate the
handler onto it (or provide another store with the same methods).
"""

from __future__ import annotations

from threading import Lock


class MemoryStore:
    def __init__(self) -> None:
        self._seen: set[str] = set()
        self._orders: dict[str, dict] = {}
        self._lock = Lock()

    def apply(
        self,
        event_id: str,
        order_id: str,
        event_type: str,
        amount_cents: int,
        occurred_at: str,
    ) -> bool:
        with self._lock:
            if event_id in self._seen:
                return False
            self._seen.add(event_id)
            order = self._orders.get(order_id)
            if order is None:
                order = {"net_cents": 0, "event_count": 0, "last_event_at": occurred_at}
                self._orders[order_id] = order
            if event_type == "charge":
                order["net_cents"] += amount_cents
            elif event_type == "refund":
                order["net_cents"] -= amount_cents
            else:
                raise ValueError(f"unsupported event type: {event_type}")
            order["event_count"] += 1
            if occurred_at > order["last_event_at"]:
                order["last_event_at"] = occurred_at
            return True

    def get_order(self, order_id: str) -> dict | None:
        with self._lock:
            order = self._orders.get(order_id)
            return dict(order) if order is not None else None


_DEFAULT_STORE = MemoryStore()


def get_default_store() -> MemoryStore:
    return _DEFAULT_STORE
