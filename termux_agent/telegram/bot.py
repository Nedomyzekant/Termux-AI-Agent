"""Telegram Bot interface for Termux AI Agent with HTML rendering, custom emojis, and live progress."""

from __future__ import annotations

import asyncio
import logging
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from termux_agent import __version__
from termux_agent.config import AgentConfig, load_config
from termux_agent.core.agent import TermuxAgent
from termux_agent.providers import ProviderError, transcribe_audio_whisper
from termux_agent.security import SecurityPolicy, is_telegram_user_allowed
from termux_agent.telegram.api import TelegramAPI, TelegramAPIError
from termux_agent.telegram.emojis import build_llm_emoji_guide, em
from termux_agent.telegram.formatting import (
    TELEGRAM_MAX_MESSAGE_LENGTH,
    escape_html,
    render_telegram_html,
)
from termux_agent.tools.base import ToolContext
from termux_agent.tools.shizuku import find_rish_binary


logger = logging.getLogger("termux_agent.telegram")

BOT_COMMANDS: list[dict[str, str]] = [
    {"command": "menu", "description": "Open interactive control dashboard"},
    {"command": "status", "description": "Agent, system, and Shizuku diagnostics"},
    {"command": "model", "description": "View or switch AI model"},
    {"command": "provider", "description": "View or switch AI provider"},
    {"command": "role", "description": "Switch agent role / system prompt"},
    {"command": "prompt", "description": "Add or delete custom system prompts"},
    {"command": "tools", "description": "List available agent tools"},
    {"command": "shell", "description": "Run a shell command on device"},
    {"command": "rish", "description": "Run a privileged Shizuku (rish) command"},
    {"command": "sendfile", "description": "Send a local file or photo to chat"},
    {"command": "clear", "description": "Clear conversation history"},
    {"command": "id", "description": "Show your Telegram User ID"},
    {"command": "help", "description": "Show all bot commands"},
]


def _main_menu_keyboard() -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [
                {"text": "Status", "callback_data": "menu:status"},
                {"text": "Battery", "callback_data": "menu:battery"},
                {"text": "Shizuku", "callback_data": "menu:shizuku"},
            ],
            [
                {"text": "Models", "callback_data": "menu:models"},
                {"text": "Roles", "callback_data": "menu:roles"},
                {"text": "Security", "callback_data": "menu:security"},
            ],
            [
                {"text": "Tools", "callback_data": "menu:tools"},
                {"text": "Clear Chat", "callback_data": "menu:clear"},
            ],
        ]
    }


def _summarize_tool_args(arguments: dict[str, Any]) -> str:
    if not arguments:
        return ""
    for key in ("command", "path", "url", "package", "action", "query", "source"):
        val = arguments.get(key)
        if val:
            text = str(val).replace("\n", " ")
            return text[:60] + ("..." if len(text) > 60 else "")
    first_val = str(next(iter(arguments.values()))).replace("\n", " ")
    return first_val[:60] + ("..." if len(first_val) > 60 else "")


class TermuxTelegramBot:
    """Async Telegram bot wrapping per-chat `TermuxAgent` instances."""

    def __init__(self, config: AgentConfig, api: TelegramAPI | None = None) -> None:
        self.config = config
        self.api = api or TelegramAPI(
            token=config.telegram.bot_token,
            timeout=float(config.telegram.poll_timeout) + 15.0,
        )
        self._owns_api = api is None
        self._agents: dict[int, TermuxAgent] = {}
        self._chat_locks: dict[int, asyncio.Lock] = {}
        self._pending_confirmations: dict[str, asyncio.Future[bool]] = {}
        self._running = False
        self._downloads_dir = config.resolved_data_dir / "downloads"
        self._downloads_dir.mkdir(parents=True, exist_ok=True)

    def _e(self, key: str) -> str:
        return em(key, enabled=self.config.telegram.use_custom_emoji)

    def _get_lock(self, chat_id: int) -> asyncio.Lock:
        lock = self._chat_locks.get(chat_id)
        if lock is None:
            lock = asyncio.Lock()
            self._chat_locks[chat_id] = lock
        return lock

    def get_agent(self, chat_id: int) -> TermuxAgent:
        agent = self._agents.get(chat_id)
        if agent is None:
            async def confirm_cb(action: str, detail: str) -> bool:
                return await self._request_inline_confirmation(chat_id, action, detail)

            agent = TermuxAgent(
                config=self.config,
                session_id=f"tg_{chat_id}",
                confirm_callback=confirm_cb,
            )
            self._agents[chat_id] = agent
        return agent

    async def _request_inline_confirmation(self, chat_id: int, action: str, detail: str) -> bool:
        token = uuid.uuid4().hex[:10]
        loop = asyncio.get_running_loop()
        future: asyncio.Future[bool] = loop.create_future()
        self._pending_confirmations[token] = future

        keyboard = {
            "inline_keyboard": [
                [
                    {"text": "Allow", "callback_data": f"confirm:yes:{token}"},
                    {"text": "Deny", "callback_data": f"confirm:no:{token}"},
                ]
            ]
        }
        prompt_html = (
            f"{self._e('warning')} <b>Confirmation Required</b> (<code>{escape_html(action)}</code>)\n\n"
            f"<pre>{escape_html(detail)}</pre>\n"
            f"{self._e('clock')} <i>Expires in 60 seconds.</i>"
        )
        await self.api.send_message(chat_id, prompt_html, reply_markup=keyboard)
        try:
            return await asyncio.wait_for(future, timeout=60.0)
        except asyncio.TimeoutError:
            await self.api.send_message(
                chat_id,
                f"{self._e('clock')} Confirmation timed out. Action was denied.",
            )
            return False
        finally:
            self._pending_confirmations.pop(token, None)

    async def _keep_typing(self, chat_id: int, stop_event: asyncio.Event) -> None:
        while not stop_event.is_set():
            try:
                await self.api.send_chat_action(chat_id, "typing")
            except TelegramAPIError:
                pass
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=4.0)
            except asyncio.TimeoutError:
                continue

    async def handle_update(self, update: dict[str, Any]) -> None:
        if "callback_query" in update:
            await self._handle_callback(update["callback_query"])
        elif "message" in update:
            await self._handle_message(update["message"])

    async def _handle_callback(self, cb: dict[str, Any]) -> None:
        cb_id = str(cb.get("id", ""))
        user_id = int((cb.get("from") or {}).get("id") or 0)
        msg = cb.get("message") or {}
        chat_id = int((msg.get("chat") or {}).get("id") or 0)
        message_id = int(msg.get("message_id") or 0)
        data = str(cb.get("data") or "")

        if not is_telegram_user_allowed(user_id, self.config.telegram.allowed_user_ids):
            await self.api.answer_callback_query(cb_id, "Access denied.")
            return

        if data.startswith("confirm:"):
            parts = data.split(":")
            if len(parts) == 3:
                decision, token = parts[1], parts[2]
                fut = self._pending_confirmations.get(token)
                approved = decision == "yes"
                if fut and not fut.done():
                    fut.set_result(approved)
                    toast = "Approved" if approved else "Denied"
                    status_html = (
                        f"{self._e('check')} <b>Approved by user.</b>"
                        if approved
                        else f"{self._e('cross')} <b>Denied by user.</b>"
                    )
                    await self.api.answer_callback_query(cb_id, toast)
                    if message_id:
                        try:
                            await self.api.edit_message_text(
                                chat_id, message_id, status_html, reply_markup={"inline_keyboard": []}
                            )
                        except TelegramAPIError:
                            pass
                else:
                    await self.api.answer_callback_query(cb_id, "Request expired.")
            return

        agent = self.get_agent(chat_id)

        if data == "menu:status":
            await self.api.answer_callback_query(cb_id)
            await self._send_status(chat_id, agent)
        elif data == "menu:battery":
            await self.api.answer_callback_query(cb_id)
            ctx = ToolContext(self.config, agent.security, agent.workspace)
            res = await agent.registry.execute("termux_battery_status", {}, ctx)
            await self.api.send_message(
                chat_id,
                f"{self._e('lightning')} <b>Battery Status</b>\n<pre>{escape_html(res)}</pre>",
            )
        elif data == "menu:shizuku":
            await self.api.answer_callback_query(cb_id)
            ctx = ToolContext(self.config, agent.security, agent.workspace)
            res = await agent.registry.execute("shizuku_status", {}, ctx)
            await self.api.send_message(
                chat_id,
                f"{self._e('terminal')} <b>Shizuku (rish)</b>\n<pre>{escape_html(res)}</pre>",
            )
        elif data == "menu:models":
            await self.api.answer_callback_query(cb_id)
            buttons = [
                [{"text": ("* " if m == agent.model else "") + m, "callback_data": f"setmodel:{m}"}]
                for m in self.config.favorite_models[:8]
            ]
            await self.api.send_message(
                chat_id,
                f"{self._e('stars')} <b>Model Selection</b>\n"
                f"Active: <code>{escape_html(agent.model)}</code>\n"
                f"Pick a preset below or send <code>/model &lt;name&gt;</code>:",
                reply_markup={"inline_keyboard": buttons},
            )
        elif data == "menu:roles":
            await self.api.answer_callback_query(cb_id)
            buttons = [
                [
                    {
                        "text": ("* " if tpl.name == agent.role else "") + f"{tpl.name} - {tpl.description[:28]}",
                        "callback_data": f"setrole:{tpl.name}",
                    }
                ]
                for tpl in agent.prompts.list_prompts()[:10]
            ]
            await self.api.send_message(
                chat_id,
                f"{self._e('settings')} <b>Role Selection</b>\n"
                f"Active: <code>{escape_html(agent.role)}</code>",
                reply_markup={"inline_keyboard": buttons},
            )
        elif data == "menu:security":
            await self.api.answer_callback_query(cb_id)
            mode = self.config.security.mode
            buttons = [
                [
                    {"text": ("* " if m == mode else "") + m, "callback_data": f"setsec:{m}"}
                    for m in ("safe", "confirm", "unrestricted")
                ]
            ]
            await self.api.send_message(
                chat_id,
                f"{self._e('briefcase_lock')} <b>Security Mode</b>\n"
                f"Current mode: <code>{escape_html(mode)}</code>\n\n"
                f"• <b>safe</b> — allowlisted &amp; read-only commands only\n"
                f"• <b>confirm</b> — prompt with Allow/Deny buttons for privileged actions\n"
                f"• <b>unrestricted</b> — execute without confirmation (catastrophic denylist stays active)",
                reply_markup={"inline_keyboard": buttons},
            )
        elif data == "menu:tools":
            await self.api.answer_callback_query(cb_id)
            await self._send_tools(chat_id, agent)
        elif data == "menu:clear":
            agent.clear_history()
            await self.api.answer_callback_query(cb_id, "History cleared")
            await self.api.send_message(chat_id, f"{self._e('eraser')} Conversation history cleared.")
        elif data.startswith("setmodel:"):
            model_name = data[len("setmodel:") :]
            agent.set_model(model_name)
            await self.api.answer_callback_query(cb_id, f"Model: {model_name}")
            await self.api.send_message(
                chat_id,
                f"{self._e('check')} Active model switched to <code>{escape_html(model_name)}</code>.",
            )
        elif data.startswith("setrole:"):
            role_name = data[len("setrole:") :]
            ok = agent.set_role(role_name)
            await self.api.answer_callback_query(cb_id, f"Role: {role_name}" if ok else "Role not found")
            if ok:
                await self.api.send_message(
                    chat_id,
                    f"{self._e('check')} Active role switched to <code>{escape_html(role_name)}</code>.",
                )
        elif data.startswith("setsec:"):
            new_mode = data[len("setsec:") :]
            if new_mode in ("safe", "confirm", "unrestricted"):
                self.config.security.mode = new_mode
                for a in self._agents.values():
                    a.security = SecurityPolicy(self.config.security)
                await self.api.answer_callback_query(cb_id, f"Security: {new_mode}")
                await self.api.send_message(
                    chat_id,
                    f"{self._e('briefcase_lock')} Security mode updated to <code>{escape_html(new_mode)}</code>.",
                )
        else:
            await self.api.answer_callback_query(cb_id)

    async def _send_status(self, chat_id: int, agent: TermuxAgent) -> None:
        ctx = ToolContext(self.config, agent.security, agent.workspace)
        sys_info = await agent.registry.execute("system_info", {}, ctx)
        rish_bin = find_rish_binary(self.config.shizuku.rish_path)
        rish_line = f"found ({rish_bin})" if rish_bin else "not found"
        html_text = (
            f"{self._e('pulse_wave')} <b>Termux AI Agent v{escape_html(__version__)}</b>\n\n"
            f"{self._e('stars')} <b>Provider:</b> <code>{escape_html(agent.provider_name)}</code>\n"
            f"{self._e('cube_3d')} <b>Model:</b> <code>{escape_html(agent.model)}</code>\n"
            f"{self._e('settings')} <b>Role:</b> <code>{escape_html(agent.role)}</code>\n"
            f"{self._e('briefcase_lock')} <b>Security:</b> <code>{escape_html(self.config.security.mode)}</code>\n"
            f"{self._e('terminal')} <b>Shizuku (rish):</b> <code>{escape_html(rish_line)}</code>\n"
            f"{self._e('storage')} <b>History messages:</b> <code>{len(agent.session.messages)}</code>\n\n"
            f"<blockquote expandable>{escape_html(sys_info)}</blockquote>"
        )
        await self.api.send_message(chat_id, html_text, reply_markup=_main_menu_keyboard())

    async def _send_tools(self, chat_id: int, agent: TermuxAgent) -> None:
        by_cat: dict[str, list[str]] = {}
        for tool in agent.registry.list_tools():
            by_cat.setdefault(tool.category, []).append(
                f"• <code>{escape_html(tool.name)}</code> — {escape_html(tool.description)}"
            )
        sections: list[str] = []
        for cat, lines in by_cat.items():
            sections.append(f"<b>[{escape_html(cat.upper())}]</b>\n" + "\n".join(lines))
        body = "\n\n".join(sections)
        html_text = (
            f"{self._e('wrench')} <b>Available Tools ({len(agent.registry.list_tools())})</b>\n\n"
            f"<blockquote expandable>{body}</blockquote>"
        )
        await self.api.send_message(chat_id, html_text)

    async def _handle_message(self, message: dict[str, Any]) -> None:
        chat_id = int((message.get("chat") or {}).get("id") or 0)
        user_id = int((message.get("from") or {}).get("id") or 0)
        text = str(message.get("text") or message.get("caption") or "").strip()

        if text == "/id":
            await self.api.send_message(
                chat_id,
                f"{self._e('passport')} Your Telegram User ID: <code>{user_id}</code>",
            )
            return

        if not is_telegram_user_allowed(user_id, self.config.telegram.allowed_user_ids):
            await self.api.send_message(
                chat_id,
                f"{self._e('blocked')} <b>Access Denied</b>\n"
                f"Your User ID: <code>{user_id}</code>\n"
                f"Add this ID to <code>TELEGRAM_ALLOWED_USERS</code> in <code>.env</code> or <code>config.json</code>.",
            )
            return

        agent = self.get_agent(chat_id)

        if text.startswith("/"):
            handled = await self._handle_command(chat_id, agent, text)
            if handled:
                return

        # Handle voice messages via Whisper API
        if message.get("voice"):
            voice = message["voice"]
            file_id = str(voice.get("file_id", ""))
            whisper_key = (
                self.config.telegram.whisper_api_key
                or self.config.get_provider_settings("openai").api_key
            )
            if not whisper_key:
                await self.api.send_message(
                    chat_id,
                    f"{self._e('mic')} Configure <code>WHISPER_API_KEY</code> (or <code>OPENAI_API_KEY</code>) to enable voice transcription.",
                )
                return
            dest = self._downloads_dir / f"voice_{chat_id}_{uuid.uuid4().hex[:8]}.ogg"
            try:
                await self.api.send_chat_action(chat_id, "typing")
                await self.api.download_file(file_id, dest)
                transcript = await transcribe_audio_whisper(
                    dest,
                    api_key=whisper_key,
                    base_url=self.config.telegram.whisper_base_url,
                    model=self.config.telegram.whisper_model,
                )
                if not transcript:
                    await self.api.send_message(chat_id, f"{self._e('warning')} Could not transcribe voice message.")
                    return
                await self.api.send_message(
                    chat_id,
                    f"{self._e('captions')} <b>Transcribed:</b> <i>{escape_html(transcript)}</i>",
                )
                text = transcript
            except (TelegramAPIError, ProviderError) as exc:
                await self.api.send_message(chat_id, f"{self._e('cross')} Voice error: <code>{escape_html(str(exc))}</code>")
                return

        # Handle documents & photos
        extra_parts: list[str] = [build_llm_emoji_guide(enabled=self.config.telegram.use_custom_emoji)]
        if message.get("document"):
            doc = message["document"]
            fname = Path(str(doc.get("file_name") or f"doc_{uuid.uuid4().hex[:6]}")).name
            dest = self._downloads_dir / fname
            try:
                await self.api.download_file(str(doc["file_id"]), dest)
                extra_parts.append(f"The user uploaded a file saved at: {dest}")
                if not text:
                    text = f"I uploaded `{fname}` ({dest}). Inspect and summarize it."
            except TelegramAPIError as exc:
                await self.api.send_message(chat_id, f"{self._e('cross')} File download failed: <code>{escape_html(str(exc))}</code>")
                return
        elif message.get("photo"):
            largest = message["photo"][-1]
            dest = self._downloads_dir / f"photo_{chat_id}_{uuid.uuid4().hex[:6]}.jpg"
            try:
                await self.api.download_file(str(largest["file_id"]), dest)
                extra_parts.append(f"The user uploaded a photo saved at: {dest}")
                if not text:
                    text = f"I uploaded a photo saved at `{dest}`."
            except TelegramAPIError as exc:
                await self.api.send_message(chat_id, f"{self._e('cross')} Photo download failed: <code>{escape_html(str(exc))}</code>")
                return

        if not text:
            return

        async with self._get_lock(chat_id):
            await self._run_agent_with_live_progress(chat_id, agent, text, "\n\n".join(extra_parts))

    async def _run_agent_with_live_progress(
        self,
        chat_id: int,
        agent: TermuxAgent,
        user_text: str,
        extra_context: str,
    ) -> None:
        stop_typing = asyncio.Event()
        typing_task = asyncio.create_task(self._keep_typing(chat_id, stop_typing))

        progress_msg_id: int | None = None
        trace_lines: list[str] = []
        last_edit_ts = 0.0

        try:
            sent = await self.api.send_message(
                chat_id,
                f"{self._e('typing')} <b>Thinking...</b>",
            )
            if sent and isinstance(sent[0], dict) and sent[0].get("message_id"):
                progress_msg_id = int(sent[0]["message_id"])
        except TelegramAPIError:
            progress_msg_id = None

        async def on_tool_event(name: str, arguments: dict[str, Any], result: str | None) -> None:
            nonlocal last_edit_ts
            if result is None:
                summary = _summarize_tool_args(arguments)
                detail = f" (<code>{escape_html(summary)}</code>)" if summary else ""
                trace_lines.append(f"{self._e('arrow_right')} <code>{escape_html(name)}</code>{detail}")
            else:
                if trace_lines:
                    trace_lines[-1] = f"{self._e('check')} <code>{escape_html(name)}</code>"
                else:
                    trace_lines.append(f"{self._e('check')} <code>{escape_html(name)}</code>")

            now = time.monotonic()
            if progress_msg_id is not None and (now - last_edit_ts >= 0.7 or result is None):
                last_edit_ts = now
                shown = trace_lines[-8:]
                card = (
                    f"{self._e('lightning')} <b>Working...</b>\n"
                    f"<blockquote>" + "\n".join(shown) + "</blockquote>"
                )
                try:
                    await self.api.edit_message_text(chat_id, progress_msg_id, card)
                except TelegramAPIError:
                    pass

        prev_cb = agent.tool_event_callback
        agent.tool_event_callback = on_tool_event
        try:
            res = await agent.run(user_text, extra_context=extra_context)
            formatted_body = render_telegram_html(res.reply)
            meta_bits = [f"{res.provider}/{res.model}"]
            if res.tool_calls_count:
                meta_bits.append(f"{res.tool_calls_count} tool(s)")
            if res.usage.total_tokens:
                meta_bits.append(f"{res.usage.total_tokens} tok")
            footer = f"\n\n<i>{escape_html(' · '.join(meta_bits))}</i>"
            final_html = formatted_body + footer

            if progress_msg_id is not None and len(final_html) <= TELEGRAM_MAX_MESSAGE_LENGTH:
                await self.api.edit_message_text(chat_id, progress_msg_id, final_html)
            else:
                if progress_msg_id is not None:
                    await self.api.delete_message(chat_id, progress_msg_id)
                await self.api.send_message(chat_id, final_html)
        except ProviderError as exc:
            err_html = f"{self._e('cross')} <b>AI Provider Error</b>\n<pre>{escape_html(str(exc))}</pre>"
            if progress_msg_id is not None:
                await self.api.edit_message_text(chat_id, progress_msg_id, err_html)
            else:
                await self.api.send_message(chat_id, err_html)
        except Exception as exc:
            logger.exception("Agent execution failed")
            err_html = f"{self._e('cross')} <b>Agent Error</b>\n<pre>{escape_html(f'{type(exc).__name__}: {exc}')}</pre>"
            if progress_msg_id is not None:
                await self.api.edit_message_text(chat_id, progress_msg_id, err_html)
            else:
                await self.api.send_message(chat_id, err_html)
        finally:
            agent.tool_event_callback = prev_cb
            stop_typing.set()
            await typing_task

    async def _handle_command(self, chat_id: int, agent: TermuxAgent, text: str) -> bool:
        parts = text.split()
        cmd = parts[0].split("@")[0].lower()
        args = parts[1:]

        if cmd in ("/start", "/menu"):
            rish_ok = "ready" if find_rish_binary(self.config.shizuku.rish_path) else "not configured"
            welcome_html = (
                f"{self._e('stars')} <b>Termux AI Agent v{escape_html(__version__)}</b>\n\n"
                f"{self._e('cube_3d')} <b>Model:</b> <code>{escape_html(agent.provider_name)}/{escape_html(agent.model)}</code>\n"
                f"{self._e('settings')} <b>Role:</b> <code>{escape_html(agent.role)}</code>\n"
                f"{self._e('briefcase_lock')} <b>Security:</b> <code>{escape_html(self.config.security.mode)}</code>\n"
                f"{self._e('terminal')} <b>Shizuku:</b> <code>{escape_html(rish_ok)}</code>\n\n"
                "Send any message, file, photo, or voice note — I can manage files, run shell/Shizuku commands, "
                "use Termux:API, and query the web."
            )
            await self.api.send_message(chat_id, welcome_html, reply_markup=_main_menu_keyboard())
            return True

        if cmd == "/help":
            help_html = (
                f"{self._e('info')} <b>Available Commands</b>\n\n"
                "<code>/menu</code> — interactive control dashboard\n"
                "<code>/status</code> — agent, system &amp; Shizuku status\n"
                "<code>/model [name]</code> — view or switch model\n"
                "<code>/provider [name] [model]</code> — switch AI provider\n"
                "<code>/role [name]</code> — switch system role\n"
                "<code>/prompt add &lt;name&gt; &lt;text&gt;</code> — save custom prompt\n"
                "<code>/prompt del &lt;name&gt;</code> — delete custom prompt\n"
                "<code>/tools</code> — list all agent tools\n"
                "<code>/shell &lt;cmd&gt;</code> — execute a shell command\n"
                "<code>/rish &lt;cmd&gt;</code> — execute a Shizuku (<code>rish -c</code>) command\n"
                "<code>/sendfile &lt;path&gt;</code> — send a local file or photo\n"
                "<code>/clear</code> — clear chat history\n"
                "<code>/id</code> — show your Telegram User ID"
            )
            await self.api.send_message(chat_id, help_html)
            return True

        if cmd == "/status":
            await self._send_status(chat_id, agent)
            return True

        if cmd == "/tools":
            await self._send_tools(chat_id, agent)
            return True

        if cmd == "/clear":
            agent.clear_history()
            await self.api.send_message(chat_id, f"{self._e('eraser')} Conversation history cleared.")
            return True

        if cmd == "/model":
            if not args:
                buttons = [
                    [{"text": ("* " if m == agent.model else "") + m, "callback_data": f"setmodel:{m}"}]
                    for m in self.config.favorite_models[:8]
                ]
                await self.api.send_message(
                    chat_id,
                    f"{self._e('stars')} Active model: <code>{escape_html(agent.model)}</code>",
                    reply_markup={"inline_keyboard": buttons},
                )
            else:
                agent.set_model(args[0])
                await self.api.send_message(
                    chat_id,
                    f"{self._e('check')} Active model switched to <code>{escape_html(agent.model)}</code>.",
                )
            return True

        if cmd == "/provider":
            if not args:
                await self.api.send_message(
                    chat_id,
                    f"{self._e('cube_3d')} Active provider: <code>{escape_html(agent.provider_name)}</code>\n"
                    f"Available: <code>{escape_html(', '.join(sorted(self.config.providers.keys())))}</code>",
                )
            else:
                try:
                    await agent.set_provider(args[0], args[1] if len(args) > 1 else None)
                    await self.api.send_message(
                        chat_id,
                        f"{self._e('check')} Provider: <code>{escape_html(agent.provider_name)}</code> | "
                        f"Model: <code>{escape_html(agent.model)}</code>",
                    )
                except Exception as exc:
                    await self.api.send_message(
                        chat_id, f"{self._e('cross')} Failed to switch provider: <code>{escape_html(str(exc))}</code>"
                    )
            return True

        if cmd == "/role":
            if not args:
                roles_txt = "\n".join(
                    f"• <code>{escape_html(t.name)}</code> — {escape_html(t.description)}"
                    for t in agent.prompts.list_prompts()
                )
                await self.api.send_message(
                    chat_id,
                    f"{self._e('settings')} Active role: <code>{escape_html(agent.role)}</code>\n\n{roles_txt}",
                )
            elif agent.set_role(args[0]):
                await self.api.send_message(
                    chat_id, f"{self._e('check')} Active role switched to <code>{escape_html(agent.role)}</code>."
                )
            else:
                await self.api.send_message(
                    chat_id, f"{self._e('warning')} Role <code>{escape_html(args[0])}</code> not found."
                )
            return True

        if cmd == "/prompt":
            if len(args) >= 3 and args[0].lower() == "add":
                name = args[1]
                prompt_text = text.split(None, 3)[3]
                try:
                    tpl = agent.prompts.set_custom(name, prompt_text)
                    await self.api.send_message(
                        chat_id,
                        f"{self._e('check')} Saved custom prompt <code>{escape_html(tpl.name)}</code>. "
                        f"Activate with <code>/role {escape_html(tpl.name)}</code>.",
                    )
                except ValueError as exc:
                    await self.api.send_message(chat_id, f"{self._e('cross')} {escape_html(str(exc))}")
                return True
            if len(args) >= 2 and args[0].lower() == "del":
                ok = agent.prompts.delete_custom(args[1])
                await self.api.send_message(
                    chat_id,
                    f"{self._e('trash_minimal')} Prompt deleted." if ok else f"{self._e('warning')} Prompt not found.",
                )
                return True
            await self.api.send_message(
                chat_id,
                "Usage: <code>/prompt add &lt;name&gt; &lt;text&gt;</code> or <code>/prompt del &lt;name&gt;</code>",
            )
            return True

        if cmd == "/shell":
            shell_cmd = text[len(parts[0]) :].strip()
            if not shell_cmd:
                await self.api.send_message(chat_id, "Usage: <code>/shell &lt;command&gt;</code>")
                return True
            ctx = ToolContext(
                config=self.config,
                security=agent.security,
                workspace=agent.workspace,
                confirm_callback=lambda a, d: self._request_inline_confirmation(chat_id, a, d),
            )
            output = await agent.registry.execute("run_shell", {"command": shell_cmd}, ctx)
            await self.api.send_message(
                chat_id,
                f"{self._e('terminal')} <code>{escape_html(shell_cmd)}</code>\n<pre>{escape_html(output)}</pre>",
            )
            return True

        if cmd == "/rish":
            rish_cmd = text[len(parts[0]) :].strip()
            if not rish_cmd:
                await self.api.send_message(chat_id, "Usage: <code>/rish &lt;command&gt;</code>")
                return True
            ctx = ToolContext(
                config=self.config,
                security=agent.security,
                workspace=agent.workspace,
                confirm_callback=lambda a, d: self._request_inline_confirmation(chat_id, a, d),
            )
            output = await agent.registry.execute("rish_exec", {"command": rish_cmd}, ctx)
            await self.api.send_message(
                chat_id,
                f"{self._e('terminal')} <b>Shizuku</b> <code>{escape_html(rish_cmd)}</code>\n<pre>{escape_html(output)}</pre>",
            )
            return True

        if cmd == "/sendfile":
            file_arg = text[len(parts[0]) :].strip()
            if not file_arg:
                await self.api.send_message(chat_id, "Usage: <code>/sendfile &lt;path&gt;</code>")
                return True
            try:
                resolved = agent.security.check_path(file_arg, agent.workspace)
                if not resolved.is_file():
                    await self.api.send_message(
                        chat_id, f"{self._e('warning')} File not found: <code>{escape_html(str(resolved))}</code>"
                    )
                    return True
                caption = f"{self._e('attachment')} <code>{escape_html(resolved.name)}</code>"
                if resolved.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                    await self.api.send_photo(chat_id, resolved, caption=caption)
                else:
                    await self.api.send_document(chat_id, resolved, caption=caption)
            except (PermissionError, TelegramAPIError) as exc:
                await self.api.send_message(
                    chat_id, f"{self._e('cross')} Failed to send file: <code>{escape_html(str(exc))}</code>"
                )
            return True

        return False

    async def run_forever(self) -> None:
        me = await self.api.get_me()
        username = me.get("username", "unknown")
        try:
            await self.api.set_my_commands(BOT_COMMANDS)
        except TelegramAPIError as exc:
            logger.debug("setMyCommands failed: %s", exc)
        print(
            f"Telegram bot @{username} started! "
            f"Allowed user IDs: {self.config.telegram.allowed_user_ids or 'EMPTY (all access denied)'}"
        )
        self._running = True
        offset: int | None = None
        backoff = 2.0
        tasks: set[asyncio.Task[Any]] = set()

        try:
            while self._running:
                try:
                    updates = await self.api.get_updates(
                        offset=offset,
                        timeout=self.config.telegram.poll_timeout,
                    )
                    backoff = 2.0
                    for upd in updates:
                        offset = int(upd["update_id"]) + 1
                        task = asyncio.create_task(self.handle_update(upd))
                        tasks.add(task)
                        task.add_done_callback(tasks.discard)
                except asyncio.CancelledError:
                    break
                except Exception as exc:
                    logger.warning("Polling error: %s. Retrying in %.1fs...", exc, backoff)
                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 2, 30.0)
        finally:
            if tasks:
                for t in tasks:
                    t.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
            await self.aclose()

    def stop(self) -> None:
        self._running = False

    async def aclose(self) -> None:
        for agent in self._agents.values():
            await agent.aclose()
        if self._owns_api:
            await self.api.aclose()


async def run_bot(config: AgentConfig) -> int:
    if not config.telegram.bot_token:
        print("Error: TELEGRAM_BOT_TOKEN is not set. Run `termux-agent init` or configure `.env`.")
        return 1
    bot = TermuxTelegramBot(config)
    try:
        await bot.run_forever()
    except KeyboardInterrupt:
        bot.stop()
    return 0


def main() -> int:
    config = load_config()
    return asyncio.run(run_bot(config))


if __name__ == "__main__":
    sys.exit(main())
