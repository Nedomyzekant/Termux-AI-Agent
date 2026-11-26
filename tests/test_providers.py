"""Tests for LLM providers using httpx.MockTransport (no network calls)."""

from __future__ import annotations

import json
import unittest

import httpx

from termux_agent.providers.anthropic_provider import AnthropicProvider
from termux_agent.providers.base import ToolDefinition
from termux_agent.providers.gemini_provider import GeminiProvider
from termux_agent.providers.openai_compat import OpenAICompatProvider


SAMPLE_TOOL = ToolDefinition(
    name="read_file",
    description="Read file",
    parameters={"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
)


class ProvidersTests(unittest.IsolatedAsyncioTestCase):
    async def test_openrouter_provider_tool_call_parsing(self) -> None:
        captured_headers: dict[str, str] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured_headers.update(dict(request.headers))
            return httpx.Response(
                200,
                json={
                    "model": "openai/gpt-4o-mini",
                    "choices": [
                        {
                            "finish_reason": "tool_calls",
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {
                                            "name": "read_file",
                                            "arguments": json.dumps({"path": "README.md"}),
                                        },
                                    }
                                ],
                            },
                        }
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
                },
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        prov = OpenAICompatProvider(
            name="openrouter",
            base_url="https://openrouter.ai/api/v1",
            api_key="test-key",
            client=client,
        )
        try:
            resp = await prov.chat(
                messages=[{"role": "user", "content": "Read README"}],
                model="openai/gpt-4o-mini",
                tools=[SAMPLE_TOOL],
            )
            self.assertEqual(len(resp.tool_calls), 1)
            self.assertEqual(resp.tool_calls[0].name, "read_file")
            self.assertEqual(resp.tool_calls[0].arguments["path"], "README.md")
            self.assertEqual(resp.usage.total_tokens, 15)
            self.assertEqual(captured_headers.get("x-title"), "Termux AI Agent")
        finally:
            await client.aclose()

    async def test_anthropic_provider_tool_use_parsing(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "model": "claude-3-5-sonnet-latest",
                    "stop_reason": "tool_use",
                    "content": [
                        {"type": "text", "text": "Читаю файл"},
                        {"type": "tool_use", "id": "toolu_1", "name": "read_file", "input": {"path": "a.txt"}},
                    ],
                    "usage": {"input_tokens": 20, "output_tokens": 12},
                },
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        prov = AnthropicProvider(api_key="sk-ant", client=client)
        try:
            resp = await prov.chat(
                messages=[{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}],
                model="claude-3-5-sonnet-latest",
                tools=[SAMPLE_TOOL],
            )
            self.assertEqual(resp.content, "Читаю файл")
            self.assertEqual(len(resp.tool_calls), 1)
            self.assertEqual(resp.tool_calls[0].arguments, {"path": "a.txt"})
            self.assertEqual(resp.usage.total_tokens, 32)
        finally:
            await client.aclose()

    async def test_gemini_provider_function_call_parsing(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "finishReason": "STOP",
                            "content": {
                                "role": "model",
                                "parts": [
                                    {"functionCall": {"name": "read_file", "args": {"path": "notes.md"}}}
                                ],
                            },
                        }
                    ],
                    "usageMetadata": {
                        "promptTokenCount": 8,
                        "candidatesTokenCount": 4,
                        "totalTokenCount": 12,
                    },
                },
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        prov = GeminiProvider(api_key="gem-key", client=client)
        try:
            resp = await prov.chat(
                messages=[{"role": "user", "content": "open notes"}],
                model="gemini-2.0-flash",
                tools=[SAMPLE_TOOL],
            )
            self.assertEqual(len(resp.tool_calls), 1)
            self.assertEqual(resp.tool_calls[0].name, "read_file")
            self.assertEqual(resp.tool_calls[0].arguments["path"], "notes.md")
            self.assertEqual(resp.usage.total_tokens, 12)
        finally:
            await client.aclose()


if __name__ == "__main__":
    unittest.main()
