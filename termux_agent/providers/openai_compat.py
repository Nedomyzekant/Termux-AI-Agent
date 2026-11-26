"""OpenAI-compatible provider (OpenRouter, OpenAI, Ollama, llama.cpp, custom)."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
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


class OpenAICompatProvider(BaseProvider):
    """Supports any OpenAI Chat Completions compatible API."""

    def __init__(
        self,
        name: str,
        base_url: str,
        api_key: str = "",
        timeout: float = 120.0,
        extra_headers: dict[str, str] | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.extra_headers = dict(extra_headers or {})
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=timeout)

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            **self.extra_headers,
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if self.name == "openrouter":
            headers.setdefault("HTTP-Referer", "https://github.com/Nedomyzekant/Termux-AI-Agent")
            headers.setdefault("X-Title", "Termux AI Agent")
        return headers

    async def chat(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[ToolDefinition] | None = None,
        temperature: float = 0.4,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        if not self.base_url:
            raise ProviderError(f"Провайдер `{self.name}`: не указан `base_url`.")
        if self.name in ("openrouter", "openai") and not self.api_key:
            raise ProviderError(
                f"Провайдер `{self.name}`: не указан API-ключ. Задайте его в `.env` или `config.json`."
            )

        payload: dict[str, Any] = {
            "model": model,
            "messages": _format_openai_messages(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = [t.to_openai_schema() for t in tools]
            payload["tool_choice"] = "auto"

        url = f"{self.base_url}/chat/completions"
        try:
            resp = await self._client.post(url, headers=self._headers(), json=payload)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Сетевая ошибка ({self.name}): {exc}") from exc

        if resp.status_code >= 400:
            raise ProviderError(
                f"Ошибка API {self.name} (HTTP {resp.status_code}): {_extract_error_message(resp)}"
            )

        try:
            data = resp.json()
        except ValueError as exc:
            raise ProviderError(f"Некорректный JSON от {self.name}: {resp.text[:300]}") from exc

        choices = data.get("choices") or []
        if not choices:
            raise ProviderError(f"Пустой ответ от {self.name}: {data}")

        choice = choices[0]
        msg = choice.get("message") or {}
        content = msg.get("content") or ""
        if isinstance(content, list):
            content = "\n".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )

        parsed_calls: list[ToolCall] = []
        for raw_call in msg.get("tool_calls") or []:
            fn = raw_call.get("function") or {}
            raw_args = fn.get("arguments", "{}")
            args = _safe_parse_json_object(raw_args)
            parsed_calls.append(
                ToolCall(
                    id=str(raw_call.get("id") or f"call_{uuid.uuid4().hex[:10]}"),
                    name=str(fn.get("name") or ""),
                    arguments=args,
                )
            )

        raw_usage = data.get("usage") or {}
        usage = TokenUsage(
            prompt_tokens=int(raw_usage.get("prompt_tokens") or 0),
            completion_tokens=int(raw_usage.get("completion_tokens") or 0),
            total_tokens=int(raw_usage.get("total_tokens") or 0),
        )
        return LLMResponse(
            content=str(content),
            tool_calls=parsed_calls,
            model=str(data.get("model") or model),
            finish_reason=str(choice.get("finish_reason") or ""),
            usage=usage,
        )

    async def list_models(self) -> list[str]:
        if not self.base_url:
            return []
        url = f"{self.base_url}/models"
        try:
            resp = await self._client.get(url, headers=self._headers())
            if resp.status_code >= 400:
                return []
            data = resp.json()
        except (httpx.HTTPError, ValueError):
            return []
        items = data.get("data") or []
        return [str(m["id"]) for m in items if isinstance(m, dict) and m.get("id")]

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()


async def transcribe_audio_whisper(
    audio_path: Path,
    api_key: str,
    base_url: str = "https://api.openai.com/v1",
    model: str = "whisper-1",
    client: httpx.AsyncClient | None = None,
) -> str:
    """Transcribe an audio file using an OpenAI-compatible `/audio/transcriptions` endpoint."""
    if not api_key:
        raise ProviderError("Не указан WHISPER_API_KEY (или OPENAI_API_KEY) для распознавания голоса.")
    url = f"{base_url.rstrip('/')}/audio/transcriptions"
    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=120.0)
    try:
        audio_bytes = audio_path.read_bytes()
        files = {"file": (audio_path.name, audio_bytes, "audio/ogg")}
        data = {"model": model}
        headers = {"Authorization": f"Bearer {api_key}"}
        resp = await http.post(url, headers=headers, data=data, files=files)
        if resp.status_code >= 400:
            raise ProviderError(
                f"Ошибка Whisper API (HTTP {resp.status_code}): {_extract_error_message(resp)}"
            )
        payload = resp.json()
        return str(payload.get("text", "")).strip()
    except httpx.HTTPError as exc:
        raise ProviderError(f"Сетевая ошибка Whisper API: {exc}") from exc
    finally:
        if owns_client:
            await http.aclose()


def _format_openai_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    formatted: list[dict[str, Any]] = []
    for msg in messages:
        role = msg.get("role", "user")
        if role == "tool":
            formatted.append(
                {
                    "role": "tool",
                    "tool_call_id": str(msg.get("tool_call_id", "")),
                    "content": str(msg.get("content", "")),
                }
            )
        elif role == "assistant" and msg.get("tool_calls"):
            entry: dict[str, Any] = {
                "role": "assistant",
                "content": msg.get("content") or "",
                "tool_calls": [
                    {
                        "id": str(tc["id"]),
                        "type": "function",
                        "function": {
                            "name": str(tc["name"]),
                            "arguments": (
                                tc["arguments"]
                                if isinstance(tc["arguments"], str)
                                else json.dumps(tc.get("arguments", {}), ensure_ascii=False)
                            ),
                        },
                    }
                    for tc in msg["tool_calls"]
                ],
            }
            formatted.append(entry)
        else:
            formatted.append({"role": role, "content": str(msg.get("content", ""))})
    return formatted


def _safe_parse_json_object(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {"value": parsed}
    except json.JSONDecodeError:
        return {"raw": raw}


def _extract_error_message(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                return str(err.get("message") or err)
            if err:
                return str(err)
            if data.get("message"):
                return str(data["message"])
    except ValueError:
        pass
    return resp.text[:400]
