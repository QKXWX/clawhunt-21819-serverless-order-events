"""In-memory store implementing the protocol in task.md."""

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
            if event_type not in ("charge", "refund"):
                raise ValueError(f"unsupported event type: {event_type}")
            self._seen.add(event_id)
            order = self._orders.get(order_id)
            if order is None:
                order = {"net_cents": 0, "event_count": 0, "last_event_at": occurred_at}
                self._orders[order_id] = order
            order["net_cents"] += amount_cents if event_type == "charge" else -amount_cents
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
