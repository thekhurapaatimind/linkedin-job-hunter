"""Builds the right ``LLMClient`` from whatever credentials are configured."""
from __future__ import annotations

import shutil
from typing import Optional

from jobhunter.config.settings import Settings
from jobhunter.llm.base import FallbackLLM, LLMClient
from jobhunter.llm.claude import AnthropicApiClient, ClaudeCliClient
from jobhunter.llm.openai_compatible import GROQ_MODELS, OpenAICompatibleModel


def evaluation_llm(settings: Settings) -> LLMClient:
    """Job and post evaluation: Groq models, larger first, falling back to the smaller one."""
    return FallbackLLM([OpenAICompatibleModel(m, api_key=settings.groq_api_key) for m in GROQ_MODELS])


def scoring_llm(settings: Settings, which=shutil.which) -> Optional[LLMClient]:
    """Career-tracker scoring with Claude. Prefers the subscription token, then API credits; None if neither."""
    if settings.claude_oauth_token and which("claude"):
        return ClaudeCliClient(settings.claude_oauth_token, settings.score_model)
    if settings.anthropic_api_key:
        return AnthropicApiClient(settings.anthropic_api_key, settings.score_model)
    return None
