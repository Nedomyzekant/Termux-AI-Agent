"""Unified abstractions for LLM providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    parameters: dict[str, Any]

    def to_openai_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    def to_anthropic_schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.parameters,
        }

    def to_gemini_schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": _sanitize_gemini_schema(self.parameters),
        }


def _sanitize_gemini_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Strip JSON Schema fields unsupported by Gemini functionDeclarations."""
    allowed = {"type", "description", "properties", "required", "items", "enum"}
    cleaned: dict[str, Any] = {}
    for key, value in schema.items():
        if key not in allowed:
            continue
        if key == "properties" and isinstance(value, dict):
            cleaned[key] = {
                prop_name: _sanitize_gemini_schema(prop_val)
                if isinstance(prop_val, dict)
                else prop_val
                for prop_name, prop_val in value.items()
            }
        elif key == "items" and isinstance(value, dict):
            cleaned[key] = _sanitize_gemini_schema(value)
        else:
            cleaned[key] = value
    return cleaned


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class TokenUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass
class LLMResponse:
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    model: str = ""
    finish_reason: str = ""
    usage: TokenUsage = field(default_factory=TokenUsage)


class ProviderError(RuntimeError):
    """Raised when an LLM provider request fails."""


class BaseProvider(ABC):
    """Abstract base class for all LLM providers."""

    name: str = "base"

    @abstractmethod
    async def chat(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[ToolDefinition] | None = None,
        temperature: float = 0.4,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        """Send conversation messages and optional tool definitions to the model."""

    async def list_models(self) -> list[str]:
        """Return available model IDs if supported by the provider."""
        return []

    async def aclose(self) -> None:
        """Release underlying HTTP resources."""
        return None
