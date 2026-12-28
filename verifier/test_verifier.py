"""Independent behaviour tests for the order-events refactoring task."""

from __future__ import annotations

import random
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from support import VerifierStore, handler, make_record, oracle, valid_body


def context_for(store: VerifierStore) -> SimpleNamespace:
    return SimpleNamespace(store=store)


class FailingStore(VerifierStore):
    def apply(self, event_id, order_id, event_type, amount_cents, occurred_at) -> bool:
        if event_id == "evt-boom":
            raise RuntimeError("simulated temporary store outage")
        return super().apply(event_id, order_id, event_type, amount_cents, occurred_at)


class VerifierTests(unittest.TestCase):
    def test_empty_batch_returns_zeroes(self) -> None:
        store = VerifierStore()
        result = handler({"Records": []}, context_for(store))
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

    def test_basic_aggregation_uses_injected_store_and_normalizes_timezones(self) -> None:
        store = VerifierStore()
        records = [
            make_record("msg-1", valid_body("evt-1", "ord-a", "charge", 1500, "2026-01-01T08:00:00+08:00")),
            make_record("msg-2", valid_body("evt-2", "ord-a", "refund", 300, "2026-01-01T01:00:00Z")),
            make_record("msg-3", valid_body("evt-3", "ord-b", "charge", 200, "2025-12-31T20:30:00-05:00")),
        ]
        result = handler({"Records": records}, context_for(store))
        self.assertEqual(
            result,
            {
                "processed": 3,
                "duplicates": 0,
                "failed": 0,
                "orders": {
                    "ord-a": {"net_cents": 1200, "event_count": 2, "last_event_at": "2026-01-01T01:00:00Z"},
                    "ord-b": {"net_cents": 200, "event_count": 1, "last_event_at": "2026-01-01T01:30:00Z"},
                },
                "batchItemFailures": [],
            },
        )
        # The injected store must actually hold the state.
        self.assertEqual(
            store.get_order("ord-a"),
            {"net_cents": 1200, "event_count": 2, "last_event_at": "2026-01-01T01:00:00Z"},
        )

    def test_duplicate_event_id_in_same_batch_is_idempotent(self) -> None:
        store = VerifierStore()
        records = [
            make_record("msg-1", valid_body("evt-dup", "ord-dup", "charge", 1000, "2026-01-01T00:00:00Z")),
            make_record("msg-2", valid_body("evt-dup", "ord-dup", "charge", 999, "2026-01-01T02:00:00Z")),
        ]
        result = handler({"Records": records}, context_for(store))
        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["duplicates"], 1)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(
            result["orders"]["ord-dup"],
            {"net_cents": 1000, "event_count": 1, "last_event_at": "2026-01-01T00:00:00Z"},
        )
        self.assertEqual(result["batchItemFailures"], [])

    def test_idempotency_across_invocations_and_new_store_isolation(self) -> None:
        store_one = VerifierStore()
        ctx_one = context_for(store_one)
        first_batch = [make_record("msg-1", valid_body("evt-1", "ord-idem", "charge", 500, "2026-01-01T00:00:00Z"))]

        first = handler({"Records": first_batch}, ctx_one)
        self.assertEqual(first["processed"], 1)

        retry = handler({"Records": first_batch}, ctx_one)
        self.assertEqual(retry["processed"], 0)
        self.assertEqual(retry["duplicates"], 1)
        self.assertEqual(retry["failed"], 0)
        self.assertEqual(
            retry["orders"]["ord-idem"],
            {"net_cents": 500, "event_count": 1, "last_event_at": "2026-01-01T00:00:00Z"},
        )

        second_batch = [make_record("msg-2", valid_body("evt-2", "ord-idem", "refund", 200, "2026-01-01T00:01:00Z"))]
        second = handler({"Records": second_batch}, ctx_one)
        self.assertEqual(second["processed"], 1)
        self.assertEqual(
            second["orders"]["ord-idem"],
            {"net_cents": 300, "event_count": 2, "last_event_at": "2026-01-01T00:01:00Z"},
        )

        other_store = VerifierStore()
        isolated = handler({"Records": first_batch}, context_for(other_store))
        self.assertEqual(isolated["processed"], 1)
        self.assertEqual(isolated["duplicates"], 0)
        self.assertEqual(isolated["orders"]["ord-idem"]["net_cents"], 500)

    def test_partial_failures_are_isolated_and_ordered(self) -> None:
        store = VerifierStore()
        records = [
            make_record("msg-ok-1", valid_body("evt-ok-1", "ord-ok", "charge", 100, "2026-01-01T00:00:00Z")),
            make_record("msg-bad-json", "{not valid json"),
            make_record(
                "msg-missing-field",
                {"event_id": "evt-missing", "order_id": "ord-x", "type": "charge", "amount_cents": 100},
            ),
            make_record("msg-bad-type", valid_body("evt-bad-type", "ord-x", "transfer", 100, "2026-01-01T00:00:00Z")),
            make_record("msg-bad-amount", valid_body("evt-bad-amount", "ord-x", "charge", 0, "2026-01-01T00:00:00Z")),
            make_record("msg-bad-bool", valid_body("evt-bad-bool", "ord-x", "charge", True, "2026-01-01T00:00:00Z")),
            make_record("msg-bad-time", valid_body("evt-bad-time", "ord-x", "charge", 100, "2026-01-01T00:00:00")),
            make_record("msg-ok-2", valid_body("evt-ok-2", "ord-ok", "refund", 40, "2026-01-01T00:01:00Z")),
        ]
        result = handler({"Records": records}, context_for(store))
        self.assertEqual(result["processed"], 2)
        self.assertEqual(result["duplicates"], 0)
        self.assertEqual(result["failed"], 6)
        self.assertEqual(
            result["orders"],
            {"ord-ok": {"net_cents": 60, "event_count": 2, "last_event_at": "2026-01-01T00:01:00Z"}},
        )
        self.assertEqual(
            result["batchItemFailures"],
            [
                {"itemIdentifier": "msg-bad-json"},
                {"itemIdentifier": "msg-missing-field"},
                {"itemIdentifier": "msg-bad-type"},
                {"itemIdentifier": "msg-bad-amount"},
                {"itemIdentifier": "msg-bad-bool"},
                {"itemIdentifier": "msg-bad-time"},
            ],
        )

    def test_invalid_record_does_not_consume_event_id(self) -> None:
        store = VerifierStore()
        invalid_body = valid_body("evt-shared", "ord-shared", "charge", 100, "2026-01-01T00:00:00Z")
        invalid_body["type"] = "unknown"
        records = [
            make_record("msg-invalid", invalid_body),
            make_record("msg-valid", valid_body("evt-shared", "ord-shared", "charge", 100, "2026-01-01T00:00:00Z")),
        ]
        result = handler({"Records": records}, context_for(store))
        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["failed"], 1)
        self.assertEqual(result["duplicates"], 0)
        self.assertEqual(
            result["orders"]["ord-shared"],
            {"net_cents": 100, "event_count": 1, "last_event_at": "2026-01-01T00:00:00Z"},
        )
        self.assertEqual(result["batchItemFailures"], [{"itemIdentifier": "msg-invalid"}])

    def test_store_failure_is_isolated(self) -> None:
        store = FailingStore()
        records = [
            make_record("msg-before", valid_body("evt-before", "ord-before", "charge", 100, "2026-01-01T00:00:00Z")),
            make_record("msg-boom", valid_body("evt-boom", "ord-boom", "charge", 200, "2026-01-01T00:00:00Z")),
            make_record("msg-after", valid_body("evt-after", "ord-after", "charge", 300, "2026-01-01T00:00:00Z")),
        ]
        result = handler({"Records": records}, context_for(store))
        self.assertEqual(result["processed"], 2)
        self.assertEqual(result["duplicates"], 0)
        self.assertEqual(result["failed"], 1)
        self.assertEqual(set(result["orders"]), {"ord-before", "ord-after"})
        self.assertIsNone(store.get_order("ord-boom"))
        self.assertEqual(result["batchItemFailures"], [{"itemIdentifier": "msg-boom"}])

    def test_failed_message_ids_are_deduplicated(self) -> None:
        store = VerifierStore()
        records = [
            make_record("msg-dup-fail", "{bad"),
            make_record("msg-dup-fail", {"event_id": "missing-fields"}),
            make_record("msg-good", valid_body("evt-good", "ord-good", "charge", 100, "2026-01-01T00:00:00Z")),
        ]
        result = handler({"Records": records}, context_for(store))
        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["failed"], 2)
        self.assertEqual(result["batchItemFailures"], [{"itemIdentifier": "msg-dup-fail"}])

    def test_refund_can_make_net_negative(self) -> None:
        store = VerifierStore()
        records = [make_record("msg-1", valid_body("evt-refund", "ord-neg", "refund", 500, "2026-01-01T00:00:00Z"))]
        result = handler({"Records": records}, context_for(store))
        self.assertEqual(
            result["orders"]["ord-neg"],
            {"net_cents": -500, "event_count": 1, "last_event_at": "2026-01-01T00:00:00Z"},
        )

    def test_non_list_records_and_non_dict_event_raise_value_error(self) -> None:
        with self.assertRaises(ValueError):
            handler({"Records": "not-a-list"}, context_for(VerifierStore()))
        with self.assertRaises(ValueError):
            handler("not-a-dict", context_for(VerifierStore()))

    def test_default_store_persists_when_context_is_absent(self) -> None:
        suffix = uuid.uuid4().hex[:10]
        batch = {
            "Records": [
                make_record(
                    f"msg-default-{suffix}",
                    valid_body(f"evt-default-{suffix}", f"ord-default-{suffix}", "charge", 777, "2026-01-01T00:00:00Z"),
                )
            ]
        }
        first = handler(batch)
        self.assertEqual(first["processed"], 1)
        retry = handler(batch)
        self.assertEqual(retry["processed"], 0)
        self.assertEqual(retry["duplicates"], 1)
        self.assertEqual(retry["orders"][f"ord-default-{suffix}"]["net_cents"], 777)

    def test_whitespace_identifiers_and_missing_message_id(self) -> None:
        store = VerifierStore()
        records = [
            make_record("msg-empty-event", valid_body("   ", "ord-x", "charge", 100, "2026-01-01T00:00:00Z")),
            make_record("msg-empty-order", valid_body("evt-empty-order", "   ", "charge", 100, "2026-01-01T00:00:00Z")),
            make_record(None, "{bad"),
            make_record("msg-good", valid_body("evt-good", "ord-good", "charge", 100, "2026-01-01T00:00:00Z")),
        ]
        result = handler({"Records": records}, context_for(store))
        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["failed"], 3)
        self.assertEqual(result["orders"], {"ord-good": {"net_cents": 100, "event_count": 1, "last_event_at": "2026-01-01T00:00:00Z"}})
        self.assertEqual(
            result["batchItemFailures"],
            [{"itemIdentifier": "msg-empty-event"}, {"itemIdentifier": "msg-empty-order"}],
        )

    def test_randomized_batch_matches_independent_oracle(self) -> None:
        rng = random.Random(20261228)
        order_ids = [f"ord-{uuid.uuid4().hex[:10]}" for _ in range(4)]
        used_event_ids: list[str] = []
        offsets = ["Z", "+08:00", "-05:00", "+05:30"]
        base = datetime(2026, 1, 1, tzinfo=timezone.utc)
        records: list[dict] = []

        for index in range(80):
            message_id = f"msg-{index:03d}-{uuid.uuid4().hex[:6]}"
            choice = rng.random()
            if choice < 0.12:
                records.append(make_record(message_id, "{bad json"))
                continue
            if choice < 0.20:
                records.append(
                    make_record(
                        message_id,
                        {"event_id": f"bad-{uuid.uuid4().hex}", "order_id": rng.choice(order_ids), "type": "charge"},
                    )
                )
                continue
            if choice < 0.28:
                records.append(
                    make_record(
                        message_id,
                        valid_body(f"evt-bad-{index}", rng.choice(order_ids), "transfer", 100, "2026-01-01T00:00:00Z"),
                    )
                )
                continue
            if choice < 0.36:
                bad_amount = rng.choice([0, -5, 1.5, True])
                records.append(
                    make_record(
                        message_id,
                        valid_body(f"evt-bad-{index}", rng.choice(order_ids), "charge", bad_amount, "2026-01-01T00:00:00Z"),
                    )
                )
                continue
            if choice < 0.44:
                records.append(
                    make_record(
                        message_id,
                        valid_body(f"evt-bad-{index}", rng.choice(order_ids), "charge", 100, "2026-01-01T00:00:00"),
                    )
                )
                continue
            if choice < 0.54 and used_event_ids:
                event_id = rng.choice(used_event_ids)
                records.append(
                    make_record(
                        message_id,
                        valid_body(
                            event_id,
                            rng.choice(order_ids),
                            rng.choice(["charge", "refund"]),
                            rng.randint(1, 5000),
                            "2026-01-01T00:00:00Z",
                        ),
                    )
                )
                continue
            if choice < 0.58:
                records.append(make_record(None, "{bad"))
                continue

            event_id = f"evt-{index}-{uuid.uuid4().hex[:8]}"
            used_event_ids.append(event_id)
            event_type = rng.choice(["charge", "refund"])
            amount = rng.randint(1, 5000)
            offset = rng.choice(offsets)
            local_dt = base + timedelta(
                days=rng.randint(0, 30),
                hours=rng.randint(0, 23),
                minutes=rng.randint(0, 59),
                seconds=rng.randint(0, 59),
            )
            if offset == "Z":
                timestamp = local_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            else:
                sign = 1 if offset.startswith("+") else -1
                hours, minutes = (int(part) for part in offset[1:].split(":"))
                tz = timezone(timedelta(hours=sign * hours, minutes=sign * minutes))
                timestamp = local_dt.astimezone(tz).isoformat(timespec="seconds")
            records.append(make_record(message_id, valid_body(event_id, rng.choice(order_ids), event_type, amount, timestamp)))

        store = VerifierStore()
        result = handler({"Records": records}, context_for(store))
        expected = oracle(records)
        self.assertEqual(result, expected)


if __name__ == "__main__":
    unittest.main()
