"""Tests for the core TermuxAgent tool-calling loop and Telegram bot."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from termux_agent.config import AgentConfig
from termux_agent.core.agent import TermuxAgent
from termux_agent.providers.base import BaseProvider, LLMResponse, TokenUsage, ToolCall, ToolDefinition
from termux_agent.telegram.api import split_telegram_message
from termux_agent.telegram.bot import TermuxTelegramBot


class FakeProvider(BaseProvider):
    name = "fake"

    def __init__(self, responses: list[LLMResponse]) -> None:
        self._responses = list(responses)
        self.calls: list[list[dict[str, Any]]] = []

    async def chat(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[ToolDefinition] | None = None,
        temperature: float = 0.4,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        self.calls.append(list(messages))
        return self._responses.pop(0)


class FakeTelegramAPI:
    def __init__(self) -> None:
        self.sent_messages: list[tuple[int, str, Any]] = []
        self.edited_messages: list[tuple[int, int, str]] = []
        self.answered_callbacks: list[tuple[str, str]] = []
        self.actions: list[tuple[int, str]] = []

    async def send_message(self, chat_id: int, text: str, reply_markup: Any = None, parse_mode: str | None = "HTML"):
        self.sent_messages.append((chat_id, text, reply_markup))
        return [{"message_id": len(self.sent_messages)}]

    async def edit_message_text(self, chat_id: int, message_id: int, text: str, reply_markup: Any = None):
        self.edited_messages.append((chat_id, message_id, text))
        return {}

    async def delete_message(self, chat_id: int, message_id: int) -> bool:
        return True

    async def answer_callback_query(self, callback_query_id: str, text: str = "") -> bool:
        self.answered_callbacks.append((callback_query_id, text))
        return True

    async def send_chat_action(self, chat_id: int, action: str = "typing") -> bool:
        self.actions.append((chat_id, action))
        return True

    async def aclose(self) -> None:
        return None


class AgentAndTelegramTests(unittest.IsolatedAsyncioTestCase):
    async def test_agent_executes_tool_and_returns_final_reply(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "demo.txt").write_text("secret_value_42", encoding="utf-8")

            provider = FakeProvider(
                [
                    LLMResponse(
                        content="",
                        tool_calls=[ToolCall(id="tc_1", name="read_file", arguments={"path": "demo.txt"})],
                        model="fake-model",
                        usage=TokenUsage(10, 5, 15),
                    ),
                    LLMResponse(
                        content="В файле записано: secret_value_42",
                        model="fake-model",
                        usage=TokenUsage(20, 10, 30),
                    ),
                ]
            )
            cfg = AgentConfig(data_dir=tmp, workspace=tmp, provider="openrouter", model="fake-model")
            events: list[tuple[str, bool]] = []

            def on_event(name: str, args: dict[str, Any], result: str | None) -> None:
                events.append((name, result is not None))

            agent = TermuxAgent(cfg, session_id="t1", provider=provider, tool_event_callback=on_event)
            res = await agent.run("Прочитай demo.txt")

            self.assertEqual(res.iterations, 2)
            self.assertEqual(res.tool_calls_count, 1)
            self.assertIn("secret_value_42", res.reply)
            self.assertEqual(res.usage.total_tokens, 45)
            self.assertEqual(events, [("read_file", False), ("read_file", True)])
            # Verify tool output was passed back into the second LLM call
            tool_msgs = [m for m in provider.calls[1] if m.get("role") == "tool"]
            self.assertEqual(len(tool_msgs), 1)
            self.assertIn("secret_value_42", tool_msgs[0]["content"])

    async def test_telegram_bot_whitelist_and_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AgentConfig(data_dir=tmp, workspace=tmp)
            cfg.telegram.allowed_user_ids = [777]
            fake_api = FakeTelegramAPI()
            bot = TermuxTelegramBot(cfg, api=fake_api)  # type: ignore[arg-type]

            # Unauthorized user gets rejected
            await bot.handle_update({"message": {"chat": {"id": 100}, "from": {"id": 999}, "text": "hello"}})
            self.assertIn("Access Denied", fake_api.sent_messages[-1][1])

            # Authorized user can run /start and /role
            await bot.handle_update({"message": {"chat": {"id": 100}, "from": {"id": 777}, "text": "/start"}})
            self.assertIn("<b>Termux AI Agent", fake_api.sent_messages[-1][1])
            self.assertIn("<tg-emoji emoji-id=", fake_api.sent_messages[-1][1])
            self.assertIsNotNone(fake_api.sent_messages[-1][2])  # inline keyboard

            await bot.handle_update({"message": {"chat": {"id": 100}, "from": {"id": 777}, "text": "/role coder"}})
            self.assertEqual(bot.get_agent(100).role, "coder")

            # Callback query switches model and security mode
            await bot.handle_update(
                {
                    "callback_query": {
                        "id": "cb1",
                        "from": {"id": 777},
                        "message": {"chat": {"id": 100}, "message_id": 1},
                        "data": "setmodel:openai/gpt-4o",
                    }
                }
            )
            self.assertEqual(bot.get_agent(100).model, "openai/gpt-4o")

            await bot.handle_update(
                {
                    "callback_query": {
                        "id": "cb2",
                        "from": {"id": 777},
                        "message": {"chat": {"id": 100}, "message_id": 1},
                        "data": "setsec:safe",
                    }
                }
            )
            self.assertEqual(cfg.security.mode, "safe")

            # Live progress card + Markdown-to-HTML conversion on agent reply
            bot.get_agent(100)._provider = FakeProvider(
                [LLMResponse(content="**Ready** with `code`", model="fake-m", usage=TokenUsage(5, 5, 10))]
            )
            bot.get_agent(100)._owns_provider = False
            await bot.handle_update({"message": {"chat": {"id": 100}, "from": {"id": 777}, "text": "test html"}})
            self.assertTrue(len(fake_api.edited_messages) >= 1)
            final_text = fake_api.edited_messages[-1][2]
            self.assertIn("<b>Ready</b> with <code>code</code>", final_text)
            self.assertIn("10 tok", final_text)
            await bot.aclose()

    def test_split_telegram_message(self) -> None:
        long_text = ("строка текста\n" * 400).strip()
        chunks = split_telegram_message(long_text, limit=500)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(c) <= 500 for c in chunks))


if __name__ == "__main__":
    unittest.main()
