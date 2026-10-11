"""Builds the LLM provider named by LLM_PROVIDER. A new provider is one adapter file and one line here (NFR-BE-15)."""

import httpx

from app.agent.provider import LLMProvider
from app.agent.providers.gemini import GeminiProvider
from app.settings import Settings


def get_provider(settings: Settings, transport: httpx.BaseTransport | None = None) -> LLMProvider:
    # `transport` lets tests swap the network for a fake.
    if settings.LLM_PROVIDER == "gemini":
        if not settings.GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY is not set")
        return GeminiProvider(
            settings.GEMINI_API_KEY,
            settings.GEMINI_MODEL,
            settings.GEMINI_FALLBACK_MODEL,
            settings.LLM_TEMPERATURE,
            settings.LLM_TIMEOUT_SECONDS,
            transport,
            settings.GEMINI_PRIMARY_COOLDOWN_SECONDS,
        )
    raise ValueError(f"LLM_PROVIDER '{settings.LLM_PROVIDER}' is not supported (use: gemini)")
