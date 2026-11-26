"""Select the configured LLM provider behind one small interface."""

from __future__ import annotations

from discovery_engine.config import Settings
from discovery_engine.llm.anthropic_client import AnthropicClient
from discovery_engine.llm.errors import LLMError
from discovery_engine.llm.groq_client import GroqClient


def build_llm_client(settings: Settings):
    provider = (settings.llm_provider or "groq").strip().lower()
    if provider == "anthropic":
        return AnthropicClient(settings)
    if provider == "groq":
        return GroqClient(settings)
    raise LLMError(f"Unknown LLM_PROVIDER: {settings.llm_provider}")
