"""LLM interface. Callers depend on ``LLMClient`` only, never on a vendor SDK (dependency inversion)."""
from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Sequence

from jobhunter.core.errors import LLMError, RateLimited


class LLMClient(ABC):
    name: str = "llm"

    @abstractmethod
    def complete_json(self, prompt: str) -> dict:
        """Send one prompt, return the parsed JSON object.

        Raises ``RateLimited`` when throttled and ``LLMError`` for anything else (bad JSON, API error).
        """


def parse_json_object(text: str) -> dict:
    """Parse a JSON object out of model output, tolerating ```json fences and chatter around it."""
    if not text:
        raise ValueError("empty response")
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise
        data = json.loads(cleaned[start:end + 1])
    if not isinstance(data, dict):
        raise ValueError("response is not a JSON object")
    return data


def is_rate_limit(error: BaseException) -> bool:
    if getattr(error, "status_code", None) == 429:
        return True
    m = str(error).lower()
    return "429" in m or "rate_limit" in m or "rate limit" in m or "too many requests" in m


class FallbackLLM(LLMClient):
    """Tries each client in order. Raises ``RateLimited`` only if the last failure was a rate limit."""

    def __init__(self, clients: Sequence[LLMClient]):
        if not clients:
            raise ValueError("FallbackLLM needs at least one client")
        self.clients = list(clients)
        self.name = " -> ".join(c.name for c in self.clients)

    def complete_json(self, prompt: str) -> dict:
        last: LLMError = LLMError("no client tried")
        for client in self.clients:
            try:
                return client.complete_json(prompt)
            except LLMError as exc:
                print(f"[LLM] {client.name} failed: {exc}")
                last = exc
        raise last if isinstance(last, RateLimited) else LLMError(str(last))
