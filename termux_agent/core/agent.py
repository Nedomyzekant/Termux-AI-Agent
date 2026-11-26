"""Core ReAct / Tool-Calling Agent loop with session persistence."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable

from termux_agent.config import AgentConfig
from termux_agent.memory import SessionData, SessionStore
from termux_agent.prompts import PromptManager
from termux_agent.providers import BaseProvider, LLMResponse, TokenUsage, create_provider
from termux_agent.security import SecurityPolicy
from termux_agent.tools import ConfirmCallback, ToolContext, ToolRegistry, create_default_registry


ToolEventCallback = Callable[[str, dict[str, Any], str | None], Awaitable[None] | None]


@dataclass
class AgentResult:
    reply: str
    model: str
    provider: str
    iterations: int = 0
    tool_calls_count: int = 0
    usage: TokenUsage = field(default_factory=TokenUsage)


class TermuxAgent:
    """Orchestrates LLM calls, tool execution, safety policies, and session state."""

    def __init__(
        self,
        config: AgentConfig,
        session_id: str = "default",
        provider: BaseProvider | None = None,
        registry: ToolRegistry | None = None,
        confirm_callback: ConfirmCallback | None = None,
        tool_event_callback: ToolEventCallback | None = None,
    ) -> None:
        self.config = config
        self.data_dir: Path = config.resolved_data_dir
        self.workspace: Path = config.resolved_workspace
        self.prompts = PromptManager(self.data_dir)
        self.sessions = SessionStore(self.data_dir)
        self.security = SecurityPolicy(config.security)
        self.registry = registry or create_default_registry()
        self.confirm_callback = confirm_callback
        self.tool_event_callback = tool_event_callback

        self._provider_name = config.provider
        self._model = config.model
        self._provider: BaseProvider = provider or create_provider(config, self._provider_name)
        self._owns_provider = provider is None

        self.session: SessionData = self.sessions.load(session_id)
        if not self.session.role:
            self.session.role = config.default_role
        if not self.session.provider:
            self.session.provider = self._provider_name
        if not self.session.model:
            self.session.model = self._model

    @property
    def provider_name(self) -> str:
        return self._provider_name

    @property
    def model(self) -> str:
        return self._model

    @property
    def role(self) -> str:
        return self.session.role

    async def set_provider(self, provider_name: str, model: str | None = None) -> None:
        name = provider_name.strip().lower()
        settings = self.config.get_provider_settings(name)
        new_provider = create_provider(self.config, name)
        if self._owns_provider:
            await self._provider.aclose()
        self._provider = new_provider
        self._owns_provider = True
        self._provider_name = name
        self._model = model or settings.default_model or self._model
        self.session.provider = self._provider_name
        self.session.model = self._model
        self.sessions.save(self.session)

    def set_model(self, model: str) -> None:
        self._model = model.strip()
        self.session.model = self._model
        self.sessions.save(self.session)

    def set_role(self, role: str) -> bool:
        tpl = self.prompts.get(role)
        if tpl is None:
            return False
        self.session.role = tpl.name
        self.sessions.save(self.session)
        return True

    def switch_session(self, session_id: str) -> SessionData:
        self.session = self.sessions.load(session_id)
        if not self.session.role:
            self.session.role = self.config.default_role
        return self.session

    def clear_history(self) -> None:
        self.session = self.sessions.clear(self.session.session_id)

    async def _emit_tool_event(self, name: str, arguments: dict[str, Any], result: str | None) -> None:
        if self.tool_event_callback is None:
            return
        maybe = self.tool_event_callback(name, arguments, result)
        if maybe is not None:
            await maybe

    async def run(self, user_message: str, extra_context: str = "") -> AgentResult:
        """Process a user prompt through the iterative tool-calling loop."""
        self.session.messages.append({"role": "user", "content": user_message})
        self.session.messages = SessionStore.trim_messages(
            self.session.messages, self.config.max_history_messages
        )

        system_prompt = self.prompts.build_system_prompt(
            self.session.role,
            workspace=self.workspace,
            extra_context=extra_context,
        )
        tool_defs = self.registry.definitions()
        ctx = ToolContext(
            config=self.config,
            security=self.security,
            workspace=self.workspace,
            confirm_callback=self.confirm_callback,
        )

        total_usage = TokenUsage()
        tool_calls_count = 0
        iterations = 0
        final_reply = ""
        used_model = self._model

        max_iter = max(1, self.config.max_iterations)
        for iterations in range(1, max_iter + 1):
            request_messages = [{"role": "system", "content": system_prompt}, *self.session.messages]
            response: LLMResponse = await self._provider.chat(
                messages=request_messages,
                model=self._model,
                tools=tool_defs if tool_defs else None,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            )
            used_model = response.model or self._model
            total_usage.prompt_tokens += response.usage.prompt_tokens
            total_usage.completion_tokens += response.usage.completion_tokens
            total_usage.total_tokens += response.usage.total_tokens

            if response.tool_calls:
                self.session.messages.append(
                    {
                        "role": "assistant",
                        "content": response.content,
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "name": tc.name,
                                "arguments": tc.arguments,
                            }
                            for tc in response.tool_calls
                        ],
                    }
                )
                for tc in response.tool_calls:
                    tool_calls_count += 1
                    await self._emit_tool_event(tc.name, tc.arguments, None)
                    tool_output = await self.registry.execute(tc.name, tc.arguments, ctx)
                    await self._emit_tool_event(tc.name, tc.arguments, tool_output)
                    self.session.messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "name": tc.name,
                            "content": tool_output,
                        }
                    )
                continue

            final_reply = response.content.strip() or "(empty response from model)"
            self.session.messages.append({"role": "assistant", "content": final_reply})
            break
        else:
            final_reply = (
                "Reached maximum tool-calling iterations "
                f"(`max_iterations={max_iter}`). Please refine your request."
            )
            self.session.messages.append({"role": "assistant", "content": final_reply})

        self.session.messages = SessionStore.trim_messages(
            self.session.messages, self.config.max_history_messages
        )
        self.session.provider = self._provider_name
        self.session.model = self._model
        self.sessions.save(self.session)

        return AgentResult(
            reply=final_reply,
            model=used_model,
            provider=self._provider_name,
            iterations=iterations,
            tool_calls_count=tool_calls_count,
            usage=total_usage,
        )

    async def aclose(self) -> None:
        if self._owns_provider:
            await self._provider.aclose()
