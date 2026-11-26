"""Default toolset builder for Termux AI Agent."""

from __future__ import annotations

from termux_agent.tools.base import ConfirmCallback, Tool, ToolContext, ToolRegistry
from termux_agent.tools.filesystem import build_filesystem_tools
from termux_agent.tools.network import build_network_tools
from termux_agent.tools.shell import build_shell_tools
from termux_agent.tools.shizuku import build_shizuku_tools
from termux_agent.tools.termux_api import build_termux_api_tools


def create_default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register_many(build_filesystem_tools())
    registry.register_many(build_shell_tools())
    registry.register_many(build_termux_api_tools())
    registry.register_many(build_shizuku_tools())
    registry.register_many(build_network_tools())
    return registry


__all__ = [
    "ConfirmCallback",
    "Tool",
    "ToolContext",
    "ToolRegistry",
    "create_default_registry",
]
