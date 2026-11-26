"""Native Anthropic Messages API provider over httpx."""

from __future__ import annotations

import uuid
from typing import Any

import httpx

from termux_agent.providers.base import (
    BaseProvider,
    LLMResponse,
    ProviderError,
    TokenUsage,
    ToolCall,
    ToolDefinition,
)


class AnthropicProvider(BaseProvider):
    name = "anthropic"

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.anthropic.com/v1",
        timeout: float = 120.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=timeout)

    async def chat(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[ToolDefinition] | None = None,
        temperature: float = 0.4,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        if not self.api_key:
            raise ProviderError("Provider `anthropic`: ANTHROPIC_API_KEY is not configured.")

        system_parts: list[str] = []
        converted: list[dict[str, Any]] = []

        for msg in messages:
            role = msg.get("role", "user")
            if role == "system":
                system_parts.append(str(msg.get("content", "")))
            elif role == "assistant":
                blocks: list[dict[str, Any]] = []
                text = str(msg.get("content") or "")
                if text:
                    blocks.append({"type": "text", "text": text})
                for tc in msg.get("tool_calls") or []:
                    blocks.append(
                        {
                            "type": "tool_use",
                            "id": str(tc["id"]),
                            "name": str(tc["name"]),
                            "input": tc.get("arguments") if isinstance(tc.get("arguments"), dict) else {},
                        }
                    )
                if blocks:
                    converted.append({"role": "assistant", "content": blocks})
            elif role == "tool":
                tool_block = {
                    "type": "tool_result",
                    "tool_use_id": str(msg.get("tool_call_id", "")),
                    "content": str(msg.get("content", "")),
                }
                if converted and converted[-1]["role"] == "user" and isinstance(converted[-1]["content"], list):
                    converted[-1]["content"].append(tool_block)
                else:
                    converted.append({"role": "user", "content": [tool_block]})
            else:
                converted.append({"role": "user", "content": str(msg.get("content", ""))})

        payload: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": converted,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)
        if tools:
            payload["tools"] = [t.to_anthropic_schema() for t in tools]

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

        try:
            resp = await self._client.post(f"{self.base_url}/messages", headers=headers, json=payload)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Anthropic network error: {exc}") from exc

        if resp.status_code >= 400:
            raise ProviderError(f"Anthropic API error (HTTP {resp.status_code}): {resp.text[:400]}")

        data = resp.json()
        text_chunks: list[str] = []
        tool_calls: list[ToolCall] = []
        for block in data.get("content") or []:
            btype = block.get("type")
            if btype == "text":
                text_chunks.append(str(block.get("text", "")))
            elif btype == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=str(block.get("id") or f"toolu_{uuid.uuid4().hex[:10]}"),
                        name=str(block.get("name", "")),
                        arguments=block.get("input") if isinstance(block.get("input"), dict) else {},
                    )
                )

        raw_usage = data.get("usage") or {}
        in_tok = int(raw_usage.get("input_tokens") or 0)
        out_tok = int(raw_usage.get("output_tokens") or 0)
        return LLMResponse(
            content="\n".join(text_chunks).strip(),
            tool_calls=tool_calls,
            model=str(data.get("model") or model),
            finish_reason=str(data.get("stop_reason") or ""),
            usage=TokenUsage(prompt_tokens=in_tok, completion_tokens=out_tok, total_tokens=in_tok + out_tok),
        )

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()
