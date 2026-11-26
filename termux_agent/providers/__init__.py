"""Provider factory for Termux AI Agent."""

from __future__ import annotations

from termux_agent.config import AgentConfig
from termux_agent.providers.anthropic_provider import AnthropicProvider
from termux_agent.providers.base import BaseProvider, LLMResponse, ProviderError, TokenUsage, ToolCall, ToolDefinition
from termux_agent.providers.gemini_provider import GeminiProvider
from termux_agent.providers.openai_compat import OpenAICompatProvider, transcribe_audio_whisper


OPENAI_COMPAT_PROVIDERS = {"openrouter", "openai", "ollama", "llamacpp", "custom"}


def create_provider(config: AgentConfig, provider_name: str | None = None) -> BaseProvider:
    name = (provider_name or config.provider).strip().lower()
    settings = config.get_provider_settings(name)

    if name in OPENAI_COMPAT_PROVIDERS:
        return OpenAICompatProvider(
            name=name,
            base_url=settings.base_url,
            api_key=settings.api_key,
        )
    if name == "anthropic":
        return AnthropicProvider(
            api_key=settings.api_key,
            base_url=settings.base_url or "https://api.anthropic.com/v1",
        )
    if name == "gemini":
        return GeminiProvider(
            api_key=settings.api_key,
            base_url=settings.base_url or "https://generativelanguage.googleapis.com/v1beta",
        )
    raise ProviderError(f"Неподдерживаемый провайдер: {name}")


__all__ = [
    "AnthropicProvider",
    "BaseProvider",
    "GeminiProvider",
    "LLMResponse",
    "OpenAICompatProvider",
    "ProviderError",
    "TokenUsage",
    "ToolCall",
    "ToolDefinition",
    "create_provider",
    "transcribe_audio_whisper",
]
