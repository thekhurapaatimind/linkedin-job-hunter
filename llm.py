"""Shared LLM helper (Groq's OpenAI-compatible endpoint).

Why this exists: evaluator.py and post_evaluator.py each built an OpenAI client at import time
(which raises if the API key is missing, even for unit tests) and handled rate limits in
different ways. One failed call could stop a whole run. This module gives both a single,
predictable contract:

    chat_json(prompt) -> dict            (parsed JSON object)
    raises RateLimited                   (every model said 429)  -> caller should stop and retry next run
    raises LLMError                      (bad JSON / API error)  -> caller should skip THIS item only
"""
import json
import os
import re
import time
from typing import Sequence

from config import OPENAI_API_KEY

DEFAULT_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b")
BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")


class LLMError(Exception):
    """The model call failed or returned something unusable. Safe to skip the item."""


class RateLimited(LLMError):
    """All models were rate limited. Stop the run and try again later."""


_client = None


def get_client():
    """Create the client lazily so importing this module never needs an API key."""
    global _client
    if _client is None:
        if not OPENAI_API_KEY:
            raise LLMError("No OPENAI_API_KEY / GROQ_API_KEY set")
        from openai import OpenAI

        _client = OpenAI(api_key=OPENAI_API_KEY, base_url=BASE_URL)
    return _client


def parse_json_object(text: str) -> dict:
    """Parse a JSON object out of model output, tolerating ```json fences and chatter."""
    if not text:
        raise ValueError("empty response")
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.I)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise
        data = json.loads(cleaned[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("response is not a JSON object")
    return data


def _is_rate_limit(error) -> bool:
    if getattr(error, "status_code", None) == 429:
        return True
    m = str(error).lower()
    return "429" in m or "rate_limit" in m or "rate limit" in m or "too many requests" in m


def chat_json(
    prompt: str,
    models: Sequence[str] = DEFAULT_MODELS,
    attempts_per_model: int = 2,
    temperature: float = 0.1,
    sleep=time.sleep,
) -> dict:
    client = get_client()
    saw_rate_limit = False
    last_error = None

    for model in models:
        for attempt in range(attempts_per_model):
            try:
                response = client.chat.completions.create(
                    model=model,
                    messages=[{"role": "user", "content": prompt}],
                    response_format={"type": "json_object"},
                    temperature=temperature,
                )
                return parse_json_object(response.choices[0].message.content or "")
            except Exception as exc:  # noqa: BLE001 - we classify below
                last_error = exc
                if _is_rate_limit(exc):
                    saw_rate_limit = True
                    print(f"[LLM] 429 on {model} (attempt {attempt + 1}); backing off")
                    sleep(2 * (attempt + 1))
                    continue
                if isinstance(exc, (ValueError, json.JSONDecodeError)):
                    print(f"[LLM] {model} returned unusable JSON: {exc}")
                    continue
                print(f"[LLM] {model} error: {exc}")
                break  # non-retryable for this model, try the next one

    if saw_rate_limit and (last_error is None or _is_rate_limit(last_error)):
        raise RateLimited(str(last_error))
    raise LLMError(str(last_error))
