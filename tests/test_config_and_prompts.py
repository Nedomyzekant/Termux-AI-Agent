"""Tests for configuration loading, prompt management, and session storage."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from termux_agent.config import AgentConfig, load_config, parse_dotenv
from termux_agent.memory import SessionStore
from termux_agent.prompts import PromptManager


class ConfigAndPromptsTests(unittest.TestCase):
    def test_config_priority_json_dotenv_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg_file = root / "config.json"
            cfg_file.write_text(
                json.dumps(
                    {
                        "provider": "openai",
                        "model": "gpt-4o-mini",
                        "security": {"mode": "safe"},
                        "telegram": {"allowed_user_ids": [111]},
                    }
                ),
                encoding="utf-8",
            )
            env_file = root / ".env"
            env_file.write_text(
                "AI_PROVIDER=openrouter\n"
                "OPENROUTER_API_KEY=from_dotenv\n"
                "TELEGRAM_ALLOWED_USERS=123, 456\n",
                encoding="utf-8",
            )

            cfg = load_config(
                config_path=cfg_file,
                env_file=env_file,
                environ={"OPENROUTER_API_KEY": "from_env", "SECURITY_MODE": "confirm"},
            )
            self.assertEqual(cfg.provider, "openrouter")
            self.assertEqual(cfg.get_provider_settings("openrouter").api_key, "from_env")
            self.assertEqual(cfg.security.mode, "confirm")
            self.assertEqual(cfg.telegram.allowed_user_ids, [123, 456])

    def test_parse_dotenv_handles_quotes_and_export(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text(
                "# comment\nexport FOO='bar baz'\nQUOTED=\"hello\"\nEMPTY=\n",
                encoding="utf-8",
            )
            parsed = parse_dotenv(env_path)
            self.assertEqual(parsed["FOO"], "bar baz")
            self.assertEqual(parsed["QUOTED"], "hello")
            self.assertEqual(parsed["EMPTY"], "")

    def test_config_save_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AgentConfig(provider="ollama", model="llama3.2", data_dir=tmp)
            saved = cfg.save(Path(tmp) / "out.json")
            reloaded = load_config(config_path=saved, environ={})
            self.assertEqual(reloaded.provider, "ollama")
            self.assertEqual(reloaded.model, "llama3.2")

    def test_prompt_manager_crud(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pm = PromptManager(Path(tmp))
            self.assertIsNotNone(pm.get("coder"))
            tpl = pm.set_custom("translator", "Переводи на русский.", "Переводчик")
            self.assertEqual(tpl.name, "translator")

            pm2 = PromptManager(Path(tmp))
            loaded = pm2.get("translator")
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.system_prompt, "Переводи на русский.")
            self.assertTrue(pm2.delete_custom("translator"))
            self.assertIsNone(pm2.get("translator"))

    def test_session_store_and_trimming(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SessionStore(Path(tmp))
            session = store.load("chat 1")
            session.messages = [
                {"role": "user", "content": "hi"},
                {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "name": "ls", "arguments": {}}]},
                {"role": "tool", "tool_call_id": "1", "content": "a.txt"},
                {"role": "assistant", "content": "done"},
            ]
            store.save(session)
            reloaded = store.load("chat 1")
            self.assertEqual(len(reloaded.messages), 4)

            # Trimming to 2 must drop orphan leading `tool` message
            trimmed = SessionStore.trim_messages(reloaded.messages, 2)
            self.assertEqual(trimmed[0]["role"], "assistant")
            self.assertEqual(len(trimmed), 1)


if __name__ == "__main__":
    unittest.main()
