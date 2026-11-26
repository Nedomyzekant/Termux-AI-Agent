"""Native Google Gemini API provider over httpx."""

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


class GeminiProvider(BaseProvider):
    name = "gemini"

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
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
            raise ProviderError("Provider `gemini`: GEMINI_API_KEY is not configured.")

        system_parts: list[str] = []
        contents: list[dict[str, Any]] = []
        call_id_to_name: dict[str, str] = {}

        for msg in messages:
            role = msg.get("role", "user")
            if role == "system":
                system_parts.append(str(msg.get("content", "")))
            elif role == "assistant":
                parts: list[dict[str, Any]] = []
                text = str(msg.get("content") or "")
                if text:
                    parts.append({"text": text})
                for tc in msg.get("tool_calls") or []:
                    call_id_to_name[str(tc["id"])] = str(tc["name"])
                    parts.append(
                        {
                            "functionCall": {
                                "name": str(tc["name"]),
                                "args": tc.get("arguments") if isinstance(tc.get("arguments"), dict) else {},
                            }
                        }
                    )
                if parts:
                    contents.append({"role": "model", "parts": parts})
            elif role == "tool":
                fn_name = str(msg.get("name") or call_id_to_name.get(str(msg.get("tool_call_id", "")), "tool"))
                fn_resp_part = {
                    "functionResponse": {
                        "name": fn_name,
                        "response": {"result": str(msg.get("content", ""))},
                    }
                }
                if contents and contents[-1]["role"] == "user" and all(
                    "functionResponse" in p for p in contents[-1]["parts"]
                ):
                    contents[-1]["parts"].append(fn_resp_part)
                else:
                    contents.append({"role": "user", "parts": [fn_resp_part]})
            else:
                contents.append({"role": "user", "parts": [{"text": str(msg.get("content", ""))}]})

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            },
        }
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        if tools:
            payload["tools"] = [{"functionDeclarations": [t.to_gemini_schema() for t in tools]}]

        clean_model = model if model.startswith("models/") else f"models/{model}"
        url = f"{self.base_url}/{clean_model}:generateContent"
        try:
            resp = await self._client.post(
                url,
                params={"key": self.api_key},
                headers={"Content-Type": "application/json"},
                json=payload,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Gemini network error: {exc}") from exc

        if resp.status_code >= 400:
            raise ProviderError(f"Gemini API error (HTTP {resp.status_code}): {resp.text[:400]}")

        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderError(f"Empty response from Gemini: {data}")

        cand = candidates[0]
        parts = (cand.get("content") or {}).get("parts") or []
        text_chunks: list[str] = []
        tool_calls: list[ToolCall] = []

        for part in parts:
            if "text" in part:
                text_chunks.append(str(part["text"]))
            elif "functionCall" in part:
                fc = part["functionCall"]
                tool_calls.append(
                    ToolCall(
                        id=f"gem_{uuid.uuid4().hex[:10]}",
                        name=str(fc.get("name", "")),
                        arguments=fc.get("args") if isinstance(fc.get("args"), dict) else {},
                    )
                )

        meta = data.get("usageMetadata") or {}
        return LLMResponse(
            content="\n".join(text_chunks).strip(),
            tool_calls=tool_calls,
            model=model,
            finish_reason=str(cand.get("finishReason") or ""),
            usage=TokenUsage(
                prompt_tokens=int(meta.get("promptTokenCount") or 0),
                completion_tokens=int(meta.get("candidatesTokenCount") or 0),
                total_tokens=int(meta.get("totalTokenCount") or 0),
            ),
        )

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()
