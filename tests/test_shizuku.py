"""Tests for Shizuku (`rish`) tools, safety rules, and Telegram /rish command."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from termux_agent.config import AgentConfig, load_config
from termux_agent.security import SecurityPolicy
from termux_agent.telegram.bot import TermuxTelegramBot
from termux_agent.tools import ToolContext, create_default_registry
from termux_agent.tools.shizuku import find_rish_binary, is_rish_command_readonly


class _FakeProc:
    def __init__(self, returncode: int = 0, stdout: bytes = b"", stderr: bytes = b"") -> None:
        self.returncode = returncode
        self._stdout = stdout
        self._stderr = stderr

    async def communicate(self) -> tuple[bytes, bytes]:
        return self._stdout, self._stderr

    def kill(self) -> None:
        return None

    async def wait(self) -> int:
        return self.returncode


class _FakeTelegramAPI:
    def __init__(self) -> None:
        self.sent: list[tuple[int, str]] = []

    async def send_message(self, chat_id: int, text: str, reply_markup=None, parse_mode=None):
        self.sent.append((chat_id, text))
        return [{"message_id": len(self.sent)}]

    async def aclose(self) -> None:
        return None


class ShizukuTests(unittest.IsolatedAsyncioTestCase):
    def test_shizuku_config_env_overrides(self) -> None:
        cfg = load_config(
            environ={
                "SHIZUKU_ENABLED": "false",
                "SHIZUKU_RISH_PATH": "/custom/bin/rish",
                "RISH_APPLICATION_ID": "com.termux.custom",
            }
        )
        self.assertFalse(cfg.shizuku.enabled)
        self.assertEqual(cfg.shizuku.rish_path, "/custom/bin/rish")
        self.assertEqual(cfg.shizuku.application_id, "com.termux.custom")

    def test_find_rish_binary_explicit_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_rish = Path(tmp) / "rish"
            fake_rish.write_text("#!/bin/sh\n", encoding="utf-8")
            self.assertEqual(find_rish_binary(str(fake_rish)), str(fake_rish))

    def test_readonly_classification(self) -> None:
        self.assertTrue(is_rish_command_readonly("id"))
        self.assertTrue(is_rish_command_readonly("pm list packages -3"))
        self.assertTrue(is_rish_command_readonly("settings get system screen_brightness"))
        self.assertTrue(is_rish_command_readonly("dumpsys battery && wm size"))

        self.assertFalse(is_rish_command_readonly("pm disable-user --user 0 com.example.app"))
        self.assertFalse(is_rish_command_readonly("settings put system screen_brightness 200"))
        self.assertFalse(is_rish_command_readonly("am force-stop com.example.app"))
        self.assertFalse(is_rish_command_readonly("id > /sdcard/out.txt"))
        self.assertFalse(is_rish_command_readonly("pm list $(whoami)"))

    async def test_shizuku_status_missing_binary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AgentConfig(data_dir=tmp, workspace=tmp)
            reg = create_default_registry()
            ctx = ToolContext(cfg, SecurityPolicy(cfg.security), Path(tmp))
            with patch("termux_agent.tools.shizuku.find_rish_binary", return_value=None):
                out = await reg.execute("shizuku_status", {}, ctx)
            self.assertIn("rish_shizuku.dex", out)

    async def test_shizuku_status_and_rish_exec_with_mock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AgentConfig(data_dir=tmp, workspace=tmp)
            cfg.security.mode = "confirm"
            cfg.shizuku.application_id = "com.termux"
            reg = create_default_registry()

            confirmations: list[str] = []

            async def confirm(action: str, detail: str) -> bool:
                confirmations.append(f"{action}:{detail}")
                return True

            ctx = ToolContext(cfg, SecurityPolicy(cfg.security), Path(tmp), confirm_callback=confirm)
            captured_calls: list[tuple[tuple, dict]] = []

            async def fake_exec(*args, **kwargs):
                captured_calls.append((args, kwargs))
                return _FakeProc(0, stdout=b"uid=2000(shell) gid=2000(shell)")

            with (
                patch("termux_agent.tools.shizuku.find_rish_binary", return_value="/data/data/com.termux/files/usr/bin/rish"),
                patch("asyncio.create_subprocess_exec", side_effect=fake_exec),
            ):
                status = await reg.execute("shizuku_status", {}, ctx)
                self.assertIn("Shizuku активен", status)
                self.assertIn("uid=2000(shell)", status)

                # Read-only command does NOT trigger confirmation
                ro = await reg.execute("rish_exec", {"command": "pm list packages -3"}, ctx)
                self.assertIn("Exit code: 0", ro)
                self.assertEqual(len(confirmations), 0)

                # Verify RISH_APPLICATION_ID is injected in env
                _, kwargs = captured_calls[-1]
                self.assertEqual(kwargs["env"]["RISH_APPLICATION_ID"], "com.termux")

                # Mutating command triggers confirmation
                mut = await reg.execute("rish_exec", {"command": "am force-stop com.example.app"}, ctx)
                self.assertIn("Exit code: 0", mut)
                self.assertEqual(len(confirmations), 1)

                # Catastrophic command is ALWAYS denied
                cat = await reg.execute("rish_exec", {"command": "rm -rf /"}, ctx)
                self.assertIn("Заблокировано безопасностью", cat)

    async def test_rish_mutating_blocked_in_safe_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AgentConfig(data_dir=tmp, workspace=tmp)
            cfg.security.mode = "safe"
            reg = create_default_registry()
            ctx = ToolContext(cfg, SecurityPolicy(cfg.security), Path(tmp))

            out = await reg.execute("rish_exec", {"command": "settings put system screen_brightness 100"}, ctx)
            self.assertIn("Заблокировано в режиме `safe`", out)

    async def test_shizuku_packages_settings_input_screencap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AgentConfig(data_dir=tmp, workspace=tmp)
            cfg.security.mode = "unrestricted"
            reg = create_default_registry()
            ctx = ToolContext(cfg, SecurityPolicy(cfg.security), Path(tmp))

            async def fake_exec(*args, **kwargs):
                cmd = args[2]
                if cmd.startswith("pm list packages"):
                    return _FakeProc(0, stdout=b"package:com.termux\npackage:com.whatsapp\n")
                return _FakeProc(0, stdout=b"ok")

            with (
                patch("termux_agent.tools.shizuku.find_rish_binary", return_value="/usr/bin/rish"),
                patch("asyncio.create_subprocess_exec", side_effect=fake_exec),
            ):
                pkgs = await reg.execute("shizuku_packages", {"action": "list", "filter": "termux"}, ctx)
                self.assertIn("com.termux", pkgs)
                self.assertNotIn("com.whatsapp", pkgs)

                st = await reg.execute(
                    "shizuku_settings", {"action": "put", "namespace": "system", "key": "screen_brightness", "value": "120"}, ctx
                )
                self.assertIn("Exit code: 0", st)

                inp = await reg.execute("shizuku_input", {"action": "tap", "x": 100, "y": 200}, ctx)
                self.assertIn("Exit code: 0", inp)

                shot = await reg.execute("shizuku_screencap", {"output_path": "cap.png"}, ctx)
                self.assertIn("Скриншот сохранён", shot)

    async def test_telegram_rish_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AgentConfig(data_dir=tmp, workspace=tmp)
            cfg.telegram.allowed_user_ids = [42]
            fake_api = _FakeTelegramAPI()
            bot = TermuxTelegramBot(cfg, api=fake_api)  # type: ignore[arg-type]

            async def fake_exec(*args, **kwargs):
                return _FakeProc(0, stdout=b"uid=2000(shell)")

            with (
                patch("termux_agent.tools.shizuku.find_rish_binary", return_value="/usr/bin/rish"),
                patch("asyncio.create_subprocess_exec", side_effect=fake_exec),
            ):
                await bot.handle_update(
                    {"message": {"chat": {"id": 10}, "from": {"id": 42}, "text": "/rish id"}}
                )
            self.assertIn("uid=2000(shell)", fake_api.sent[-1][1])
            await bot.aclose()


if __name__ == "__main__":
    unittest.main()
