"""Thin AWS Lambda-style entry point with dependency injection."""

from __future__ import annotations

from .domain import process_batch
from .store import get_default_store


def handler(event: dict, context: object | None = None) -> dict:
    if not isinstance(event, dict):
        raise ValueError("event must be a dict")
    records = event.get("Records", [])
    if not isinstance(records, list):
        raise ValueError("Records must be a list")
    store = getattr(context, "store", None)
    if store is None:
        store = get_default_store()
    return process_batch(records, store)
