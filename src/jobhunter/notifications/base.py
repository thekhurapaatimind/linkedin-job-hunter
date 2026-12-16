from abc import ABC, abstractmethod
from typing import List


class Notifier(ABC):
    """Delivers a formatted message. Returns True only if it was actually delivered, so callers can retry."""

    @abstractmethod
    def send(self, text: str) -> bool:
        ...


class RecordingNotifier(Notifier):
    """In-memory notifier for tests and dry runs."""

    def __init__(self, succeed: bool = True):
        self.sent: List[str] = []
        self.succeed = succeed

    def send(self, text: str) -> bool:
        if self.succeed:
            self.sent.append(text)
        return self.succeed


class PrefixNotifier(Notifier):
    """Starts every message with a tag such as "[Aayushi]" so two watchers can share one chat."""

    def __init__(self, inner: Notifier, prefix: str):
        self.inner, self.prefix = inner, prefix

    def send(self, text: str) -> bool:
        return self.inner.send(f"{self.prefix} {text}")
