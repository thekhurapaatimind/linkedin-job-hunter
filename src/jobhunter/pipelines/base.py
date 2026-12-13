"""Shared shape of every pipeline run (template method).

``run`` = ``setup`` -> for each item from ``items``: ``process`` -> ``finish``. A subclass raises ``StopRun``
to end the loop early (for example when the LLM is rate limited: unsaved items are retried next run).
Counts go into ``self.stats`` and are printed as the run summary.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter
from typing import Generic, Iterable, TypeVar

T = TypeVar("T")


class StopRun(Exception):
    """Stop processing further items; what was already done is kept."""


class Pipeline(ABC, Generic[T]):
    title = "pipeline"

    def __init__(self) -> None:
        self.stats: Counter = Counter()

    def run(self) -> int:
        self.setup()
        try:
            for item in self.items():
                self.process(item)
        except StopRun as stop:
            print(f"-> Stopping early: {stop}")
        return self.finish()

    def setup(self) -> None:
        """Hook: prepare storage, print a header."""

    @abstractmethod
    def items(self) -> Iterable[T]:
        ...

    @abstractmethod
    def process(self, item: T) -> None:
        ...

    def finish(self) -> int:
        """Hook: print the summary and return the process exit code."""
        print(f"\n=== {self.title} summary ===")
        for key, value in self.stats.items():
            print(f"{key:>12}: {value}")
        return 0
