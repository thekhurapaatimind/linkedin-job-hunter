"""Where matched items are recorded besides Telegram (Google Sheets, Notion).

Sinks subscribe to "this item matched". ``SinkGroup`` fans one event out to all of them and isolates failures:
a broken sink is logged and the others still run, because the alert itself must not depend on them.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Generic, Sequence, TypeVar

Item = TypeVar("Item")
Result = TypeVar("Result")


class Sink(ABC, Generic[Item, Result]):
    name = "sink"

    @abstractmethod
    def publish(self, item: Item, result: Result) -> None:
        ...


class SinkGroup(Sink[Item, Result]):
    name = "all-sinks"

    def __init__(self, sinks: Sequence[Sink[Item, Result]]):
        self.sinks = list(sinks)

    def publish(self, item: Item, result: Result) -> None:
        for sink in self.sinks:
            try:
                sink.publish(item, result)
            except Exception as exc:  # noqa: BLE001 - best effort by design
                print(f"[{sink.name}] failed: {exc}")
