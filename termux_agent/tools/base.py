"""Tool base classes, execution context, and registry."""

from __future__ import annotations

import inspect
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable

from termux_agent.config import AgentConfig
from termux_agent.providers.base import ToolDefinition
from termux_agent.security import SecurityPolicy


ConfirmCallback = Callable[[str, str], Awaitable[bool]]


@dataclass
class ToolContext:
    config: AgentConfig
    security: SecurityPolicy
    workspace: Path
    confirm_callback: ConfirmCallback | None = None

    async def request_confirmation(self, action: str, detail: str) -> bool:
        if self.config.security.mode == "unrestricted":
            return True
        if self.config.security.mode == "safe":
            return False
        if self.confirm_callback is None:
            return False
        return await self.confirm_callback(action, detail)


ToolHandler = Callable[[dict[str, Any], ToolContext], Awaitable[str] | str]


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: ToolHandler
    category: str = "general"

    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=self.name,
            description=self.description,
            parameters=self.parameters,
        )


class ToolRegistry:
    """Stores available tools and executes tool calls safely."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def register_many(self, tools: list[Tool]) -> None:
        for tool in tools:
            self.register(tool)

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def list_tools(self) -> list[Tool]:
        return list(self._tools.values())

    def definitions(self) -> list[ToolDefinition]:
        return [tool.definition() for tool in self._tools.values()]

    async def execute(
        self,
        name: str,
        arguments: dict[str, Any],
        ctx: ToolContext,
    ) -> str:
        tool = self._tools.get(name)
        if tool is None:
            return f"Ошибка: неизвестный инструмент `{name}`."
        try:
            result = tool.handler(arguments or {}, ctx)
            if inspect.isawaitable(result):
                output = await result
            else:
                output = result
            text = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False, indent=2)
        except PermissionError as exc:
            return f"Отказ безопасности: {exc}"
        except Exception as exc:
            return f"Ошибка выполнения инструмента `{name}`: {type(exc).__name__}: {exc}"

        max_chars = ctx.config.security.max_output_chars
        if max_chars > 0 and len(text) > max_chars:
            omitted = len(text) - max_chars
            return text[:max_chars] + f"\n\n... [обрезано {omitted} символов]"
        return text
