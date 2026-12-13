"""One model behind an OpenAI-compatible endpoint (Groq by default)."""
from __future__ import annotations

import json
import time
from typing import Callable, Optional

from jobhunter.core.errors import LLMError, RateLimited
from jobhunter.llm.base import LLMClient, is_rate_limit, parse_json_object

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GROQ_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b")


class OpenAICompatibleModel(LLMClient):
    def __init__(self, model: str, api_key: str = "", base_url: str = GROQ_BASE_URL, attempts: int = 2,
                 temperature: float = 0.1, sdk_client=None, sleep: Callable[[float], None] = time.sleep):
        self.name = model
        self.model = model
        self.api_key = api_key
        self.base_url = base_url
        self.attempts = attempts
        self.temperature = temperature
        self.sleep = sleep
        self._sdk = sdk_client

    @property
    def sdk(self):
        """Created lazily, so building the object never needs a key or the openai package."""
        if self._sdk is None:
            if not self.api_key:
                raise LLMError("No GROQ_API_KEY / OPENAI_API_KEY set")
            from openai import OpenAI

            self._sdk = OpenAI(api_key=self.api_key, base_url=self.base_url)
        return self._sdk

    def complete_json(self, prompt: str) -> dict:
        last: Optional[Exception] = None
        for attempt in range(self.attempts):
            try:
                response = self.sdk.chat.completions.create(
                    model=self.model, messages=[{"role": "user", "content": prompt}],
                    response_format={"type": "json_object"}, temperature=self.temperature)
                return parse_json_object(response.choices[0].message.content or "")
            except LLMError:
                raise
            except Exception as exc:  # noqa: BLE001 - classified below
                last = exc
                if is_rate_limit(exc):
                    self.sleep(2 * (attempt + 1))
                    continue
                if isinstance(exc, (ValueError, json.JSONDecodeError)):
                    continue  # unusable JSON: ask again
                raise LLMError(f"{self.model}: {exc}") from exc
        if last is not None and is_rate_limit(last):
            raise RateLimited(f"{self.model}: {last}")
        raise LLMError(f"{self.model}: {last}")
