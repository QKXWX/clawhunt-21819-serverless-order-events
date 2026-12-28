import json
import unittest

from order_events import handler


def record(message_id: str, **body) -> dict:
    return {"messageId": message_id, "body": json.dumps(body)}


class BasicHandlerTests(unittest.TestCase):
    def test_empty_batch_returns_zeroes(self) -> None:
        result = handler({"Records": []})
        self.assertEqual(
            result,
            {
                "processed": 0,
                "duplicates": 0,
                "failed": 0,
                "orders": {},
                "batchItemFailures": [],
            },
        )

    def test_single_charge(self) -> None:
        event = {
            "Records": [
                record(
                    "msg-basic-1",
                    event_id="evt-basic-1",
                    order_id="ord-basic-1",
                    type="charge",
                    amount_cents=1500,
                    occurred_at="2026-01-01T00:00:00Z",
                )
            ]
        }
        result = handler(event)
        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(
            result["orders"]["ord-basic-1"],
            {
                "net_cents": 1500,
                "event_count": 1,
                "last_event_at": "2026-01-01T00:00:00Z",
            },
        )

    def test_charge_then_refund(self) -> None:
        event = {
            "Records": [
                record(
                    "msg-basic-2",
                    event_id="evt-basic-2",
                    order_id="ord-basic-2",
                    type="charge",
                    amount_cents=2500,
                    occurred_at="2026-01-01T01:00:00Z",
                ),
                record(
                    "msg-basic-3",
                    event_id="evt-basic-3",
                    order_id="ord-basic-2",
                    type="refund",
                    amount_cents=700,
                    occurred_at="2026-01-01T02:00:00Z",
                ),
            ]
        }
        result = handler(event)
        self.assertEqual(result["processed"], 2)
        self.assertEqual(
            result["orders"]["ord-basic-2"],
            {
                "net_cents": 1800,
                "event_count": 2,
                "last_event_at": "2026-01-01T02:00:00Z",
            },
        )

    def test_two_orders_are_independent(self) -> None:
        event = {
            "Records": [
                record(
                    "msg-basic-4",
                    event_id="evt-basic-4",
                    order_id="ord-basic-3",
                    type="charge",
                    amount_cents=100,
                    occurred_at="2026-01-02T00:00:00Z",
                ),
                record(
                    "msg-basic-5",
                    event_id="evt-basic-5",
                    order_id="ord-basic-4",
                    type="charge",
                    amount_cents=200,
                    occurred_at="2026-01-02T00:00:00Z",
                ),
            ]
        }
        result = handler(event)
        self.assertEqual(result["orders"]["ord-basic-3"]["net_cents"], 100)
        self.assertEqual(result["orders"]["ord-basic-4"]["net_cents"], 200)


if __name__ == "__main__":
    unittest.main()
