"""Claude clients: the Claude Code CLI (uses a Claude subscription token) or the Messages API (API credits)."""
from __future__ import annotations

import os
import subprocess

import requests

from jobhunter.core.errors import LLMError, RateLimited
from jobhunter.llm.base import LLMClient, is_rate_limit, parse_json_object


class ClaudeCliClient(LLMClient):
    """Runs ``claude -p`` with CLAUDE_CODE_OAUTH_TOKEN (from ``claude setup-token``)."""

    def __init__(self, oauth_token: str, model: str, timeout: int = 120, runner=subprocess.run):
        self.name = f"claude-cli:{model}"
        self.oauth_token = oauth_token
        self.model = model
        self.timeout = timeout
        self.runner = runner

    def complete_json(self, prompt: str) -> dict:
        env = {**os.environ, "CLAUDE_CODE_OAUTH_TOKEN": self.oauth_token}
        env.pop("ANTHROPIC_API_KEY", None)  # make sure the subscription token is the credential used
        try:
            out = self.runner(["claude", "-p", prompt, "--model", self.model, "--output-format", "text"],
                              capture_output=True, text=True, timeout=self.timeout, env=env)
        except Exception as exc:  # noqa: BLE001 - timeout, missing binary
            raise LLMError(str(exc)) from exc
        if out.returncode != 0:
            msg = (out.stderr or out.stdout or "")[:200]
            raise (RateLimited if is_rate_limit(Exception(msg)) else LLMError)(msg)
        try:
            return parse_json_object(out.stdout)
        except ValueError as exc:
            raise LLMError(f"unusable JSON: {exc}") from exc


class AnthropicApiClient(LLMClient):
    URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, api_key: str, model: str, max_tokens: int = 300, timeout: int = 60):
        self.name = f"anthropic-api:{model}"
        self.api_key = api_key
        self.model = model
        self.max_tokens = max_tokens
        self.timeout = timeout

    def complete_json(self, prompt: str) -> dict:
        body = {"model": self.model, "max_tokens": self.max_tokens, "messages": [{"role": "user", "content": prompt}]}
        try:
            r = requests.post(self.URL, json=body, timeout=self.timeout,
                              headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01"})
            if r.status_code == 429:
                raise RateLimited("anthropic 429")
            r.raise_for_status()
            return parse_json_object("".join(b.get("text", "") for b in r.json().get("content", [])))
        except LLMError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise LLMError(str(exc)) from exc
