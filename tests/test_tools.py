"""Tests for filesystem, shell, Termux:API, and network tools."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from termux_agent.config import AgentConfig
from termux_agent.security import SecurityPolicy
from termux_agent.tools import ToolContext, create_default_registry
from termux_agent.tools.network import _html_to_text


class ToolsTests(unittest.IsolatedAsyncioTestCase):
    async def test_filesystem_tools_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = AgentConfig(data_dir=tmp, workspace=tmp)
            cfg.security.mode = "confirm"
            registry = create_default_registry()

            async def approve(action: str, detail: str) -> bool:
                return True

            ctx = ToolContext(cfg, SecurityPolicy(cfg.security), root, confirm_callback=approve)

            out = await registry.execute("write_file", {"path": "hello.txt", "content": "line1\nline2\n"}, ctx)
            self.assertIn("Записано", out)

            out = await registry.execute("read_file", {"path": "hello.txt"}, ctx)
            self.assertIn("1: line1", out)
            self.assertIn("2: line2", out)

            out = await registry.execute(
                "edit_file", {"path": "hello.txt", "old_text": "line2", "new_text": "updated"}, ctx
            )
            self.assertIn("замен — 1", out)

            out = await registry.execute("search_files", {"path": ".", "text": "updated"}, ctx)
            self.assertIn("hello.txt:2: updated", out)

            out = await registry.execute("file_info", {"path": "hello.txt"}, ctx)
            self.assertIn("SHA256:", out)

            out = await registry.execute(
                "archive_files",
                {"action": "create", "archive_path": "pack.zip", "target_path": "hello.txt"},
                ctx,
            )
            self.assertIn("ZIP-архив", out)

            out = await registry.execute(
                "archive_files",
                {"action": "extract", "archive_path": "pack.zip", "target_path": "unpacked"},
                ctx,
            )
            self.assertTrue((root / "unpacked" / "hello.txt").is_file())

            out = await registry.execute("manage_file", {"action": "delete", "source": "hello.txt"}, ctx)
            self.assertIn("Удалено", out)
            self.assertFalse((root / "hello.txt").exists())

    async def test_shell_tool_and_system_info(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AgentConfig(data_dir=tmp, workspace=tmp)
            cfg.security.mode = "safe"
            registry = create_default_registry()
            ctx = ToolContext(cfg, SecurityPolicy(cfg.security), Path(tmp))

            ok = await registry.execute("run_shell", {"command": "echo hello_agent"}, ctx)
            self.assertIn("hello_agent", ok)

            blocked = await registry.execute("run_shell", {"command": "rm -rf /"}, ctx)
            self.assertIn("Заблокировано", blocked)

            info = await registry.execute("system_info", {}, ctx)
            self.assertIn("Платформа:", info)
            self.assertIn("Диск", info)

    async def test_termux_api_graceful_fallback_when_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AgentConfig(data_dir=tmp, workspace=tmp)
            registry = create_default_registry()
            ctx = ToolContext(cfg, SecurityPolicy(cfg.security), Path(tmp))

            with patch("shutil.which", return_value=None):
                res = await registry.execute("termux_battery_status", {}, ctx)
            self.assertIn("pkg install termux-api", res)

    def test_html_to_text(self) -> None:
        html_doc = "<html><head><style>body{color:red}</style></head><body><h1>Привет</h1><p>Мир &amp; Termux</p></body></html>"
        text = _html_to_text(html_doc)
        self.assertIn("Привет", text)
        self.assertIn("Мир & Termux", text)
        self.assertNotIn("color:red", text)


if __name__ == "__main__":
    unittest.main()
