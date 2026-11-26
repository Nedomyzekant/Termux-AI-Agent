"""Telegram Bot interface for Termux AI Agent."""

from __future__ import annotations

import asyncio
import logging
import sys
import uuid
from pathlib import Path
from typing import Any

from termux_agent import __version__
from termux_agent.config import AgentConfig, load_config
from termux_agent.core.agent import TermuxAgent
from termux_agent.providers import ProviderError, transcribe_audio_whisper
from termux_agent.security import is_telegram_user_allowed
from termux_agent.telegram.api import TelegramAPI, TelegramAPIError
from termux_agent.tools.base import ToolContext


logger = logging.getLogger("termux_agent.telegram")


def _main_menu_keyboard() -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [
                {"text": "📊 Статус", "callback_data": "menu:status"},
                {"text": "🔋 Батарея", "callback_data": "menu:battery"},
            ],
            [
                {"text": "🤖 Модели", "callback_data": "menu:models"},
                {"text": "🎭 Роли", "callback_data": "menu:roles"},
            ],
            [
                {"text": "🧹 Очистить чат", "callback_data": "menu:clear"},
            ],
        ]
    }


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
                    {"text": "✅ Разрешить", "callback_data": f"confirm:yes:{token}"},
                    {"text": "❌ Отклонить", "callback_data": f"confirm:no:{token}"},
                ]
            ]
        }
        await self.api.send_message(
            chat_id,
            f"⚠️ Требуется подтверждение ({action}):\n\n{detail}\n\nОжидание ответа: 60 сек.",
            reply_markup=keyboard,
        )
        try:
            return await asyncio.wait_for(future, timeout=60.0)
        except asyncio.TimeoutError:
            await self.api.send_message(chat_id, "⏱ Время подтверждения истекло. Действие отклонено.")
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
            await self.api.answer_callback_query(cb_id, "Доступ запрещён.")
            return

        if data.startswith("confirm:"):
            parts = data.split(":")
            if len(parts) == 3:
                decision, token = parts[1], parts[2]
                fut = self._pending_confirmations.get(token)
                approved = decision == "yes"
                if fut and not fut.done():
                    fut.set_result(approved)
                    status_text = "✅ Разрешено пользователем." if approved else "❌ Отклонено пользователем."
                    await self.api.answer_callback_query(cb_id, status_text)
                    if message_id:
                        try:
                            await self.api.edit_message_text(chat_id, message_id, status_text, reply_markup={"inline_keyboard": []})
                        except TelegramAPIError:
                            pass
                else:
                    await self.api.answer_callback_query(cb_id, "Запрос уже неактуален.")
            return

        agent = self.get_agent(chat_id)

        if data == "menu:status":
            await self.api.answer_callback_query(cb_id)
            await self._send_status(chat_id, agent)
        elif data == "menu:battery":
            await self.api.answer_callback_query(cb_id)
            ctx = ToolContext(self.config, agent.security, agent.workspace)
            res = await agent.registry.execute("termux_battery_status", {}, ctx)
            await self.api.send_message(chat_id, f"🔋 Батарея:\n{res}")
        elif data == "menu:models":
            await self.api.answer_callback_query(cb_id)
            buttons = [
                [{"text": ("✅ " if m == agent.model else "") + m, "callback_data": f"setmodel:{m}"}]
                for m in self.config.favorite_models[:8]
            ]
            await self.api.send_message(
                chat_id,
                f"Текущая модель: `{agent.model}`\nВыберите модель или отправьте `/model <имя>`:",
                reply_markup={"inline_keyboard": buttons},
            )
        elif data == "menu:roles":
            await self.api.answer_callback_query(cb_id)
            buttons = [
                [
                    {
                        "text": ("✅ " if tpl.name == agent.role else "") + f"{tpl.name} — {tpl.description[:28]}",
                        "callback_data": f"setrole:{tpl.name}",
                    }
                ]
                for tpl in agent.prompts.list_prompts()[:10]
            ]
            await self.api.send_message(
                chat_id,
                f"Текущая роль: `{agent.role}`\nВыберите роль:",
                reply_markup={"inline_keyboard": buttons},
            )
        elif data == "menu:clear":
            agent.clear_history()
            await self.api.answer_callback_query(cb_id, "История очищена")
            await self.api.send_message(chat_id, "🧹 История диалога очищена.")
        elif data.startswith("setmodel:"):
            model_name = data[len("setmodel:") :]
            agent.set_model(model_name)
            await self.api.answer_callback_query(cb_id, f"Модель: {model_name}")
            await self.api.send_message(chat_id, f"🤖 Модель переключена на: {model_name}")
        elif data.startswith("setrole:"):
            role_name = data[len("setrole:") :]
            ok = agent.set_role(role_name)
            await self.api.answer_callback_query(cb_id, f"Роль: {role_name}" if ok else "Роль не найдена")
            if ok:
                await self.api.send_message(chat_id, f"🎭 Роль переключена на: {role_name}")
        else:
            await self.api.answer_callback_query(cb_id)

    async def _send_status(self, chat_id: int, agent: TermuxAgent) -> None:
        ctx = ToolContext(self.config, agent.security, agent.workspace)
        sys_info = await agent.registry.execute("system_info", {}, ctx)
        text = (
            f"🤖 Termux AI Agent v{__version__}\n"
            f"Провайдер: {agent.provider_name}\n"
            f"Модель: {agent.model}\n"
            f"Роль: {agent.role}\n"
            f"Безопасность: {self.config.security.mode}\n"
            f"Сообщений в истории: {len(agent.session.messages)}\n\n"
            f"{sys_info}"
        )
        await self.api.send_message(chat_id, text, reply_markup=_main_menu_keyboard())

    async def _handle_message(self, message: dict[str, Any]) -> None:
        chat_id = int((message.get("chat") or {}).get("id") or 0)
        user_id = int((message.get("from") or {}).get("id") or 0)
        text = str(message.get("text") or message.get("caption") or "").strip()

        if text == "/id":
            await self.api.send_message(chat_id, f"Ваш Telegram User ID: {user_id}")
            return

        if not is_telegram_user_allowed(user_id, self.config.telegram.allowed_user_ids):
            await self.api.send_message(
                chat_id,
                f"⛔ Доступ запрещён.\nВаш User ID: {user_id}\n"
                "Добавьте этот ID в `TELEGRAM_ALLOWED_USERS` или `config.json`.",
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
                    "🎤 Для распознавания голосовых задайте `WHISPER_API_KEY` (или `OPENAI_API_KEY`).",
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
                    await self.api.send_message(chat_id, "Не удалось распознать речь.")
                    return
                await self.api.send_message(chat_id, f"🎤 Распознано: {transcript}")
                text = transcript
            except (TelegramAPIError, ProviderError) as exc:
                await self.api.send_message(chat_id, f"Ошибка обработки голоса: {exc}")
                return

        # Handle documents & photos
        extra_context = ""
        if message.get("document"):
            doc = message["document"]
            fname = Path(str(doc.get("file_name") or f"doc_{uuid.uuid4().hex[:6]}")).name
            dest = self._downloads_dir / fname
            try:
                await self.api.download_file(str(doc["file_id"]), dest)
                extra_context = f"Пользователь отправил файл, сохранён по пути: {dest}"
                if not text:
                    text = f"Я отправил файл `{fname}` ({dest}). Проанализируй его содержимое."
            except TelegramAPIError as exc:
                await self.api.send_message(chat_id, f"Ошибка загрузки файла: {exc}")
                return
        elif message.get("photo"):
            largest = message["photo"][-1]
            dest = self._downloads_dir / f"photo_{chat_id}_{uuid.uuid4().hex[:6]}.jpg"
            try:
                await self.api.download_file(str(largest["file_id"]), dest)
                extra_context = f"Пользователь отправил фото, сохранено по пути: {dest}"
                if not text:
                    text = f"Я отправил фото, оно сохранено по пути `{dest}`."
            except TelegramAPIError as exc:
                await self.api.send_message(chat_id, f"Ошибка загрузки фото: {exc}")
                return

        if not text:
            return

        async with self._get_lock(chat_id):
            stop_typing = asyncio.Event()
            typing_task = asyncio.create_task(self._keep_typing(chat_id, stop_typing))
            try:
                res = await agent.run(text, extra_context=extra_context)
                await self.api.send_message(chat_id, res.reply)
            except ProviderError as exc:
                await self.api.send_message(chat_id, f"❌ Ошибка AI-провайдера: {exc}")
            except Exception as exc:
                logger.exception("Agent execution failed")
                await self.api.send_message(chat_id, f"❌ Ошибка агента: {type(exc).__name__}: {exc}")
            finally:
                stop_typing.set()
                await typing_task

    async def _handle_command(self, chat_id: int, agent: TermuxAgent, text: str) -> bool:
        parts = text.split()
        cmd = parts[0].split("@")[0].lower()
        args = parts[1:]

        if cmd in ("/start", "/menu"):
            await self.api.send_message(
                chat_id,
                f"👋 Привет! Я Termux AI Agent v{__version__}.\n"
                f"Провайдер: {agent.provider_name} | Модель: {agent.model} | Роль: {agent.role}\n\n"
                "Пишите любые задачи, отправляйте файлы или голосовые — я умею работать с файлами, "
                "терминалом, сетью и Termux:API.",
                reply_markup=_main_menu_keyboard(),
            )
            return True

        if cmd == "/help":
            await self.api.send_message(
                chat_id,
                "Команды бота:\n"
                "/menu — быстрые кнопки\n"
                "/status — статус агента и системы\n"
                "/model [имя] — показать или сменить модель\n"
                "/provider [имя] [модель] — сменить провайдера\n"
                "/role [имя] — сменить системную роль\n"
                "/prompt add <имя> <текст> — добавить свой промт\n"
                "/prompt del <имя> — удалить свой промт\n"
                "/shell <команда> — выполнить команду в терминале\n"
                "/rish <команда> — выполнить команду через Shizuku (rish -c)\n"
                "/sendfile <путь> — прислать файл с устройства в чат\n"
                "/clear — очистить историю диалога\n"
                "/id — узнать свой Telegram User ID",
            )
            return True

        if cmd == "/status":
            await self._send_status(chat_id, agent)
            return True

        if cmd == "/clear":
            agent.clear_history()
            await self.api.send_message(chat_id, "🧹 История диалога очищена.")
            return True

        if cmd == "/model":
            if not args:
                buttons = [
                    [{"text": ("✅ " if m == agent.model else "") + m, "callback_data": f"setmodel:{m}"}]
                    for m in self.config.favorite_models[:8]
                ]
                await self.api.send_message(
                    chat_id,
                    f"Текущая модель: {agent.model}",
                    reply_markup={"inline_keyboard": buttons},
                )
            else:
                agent.set_model(args[0])
                await self.api.send_message(chat_id, f"🤖 Модель переключена на: {agent.model}")
            return True

        if cmd == "/provider":
            if not args:
                await self.api.send_message(
                    chat_id,
                    f"Текущий провайдер: {agent.provider_name}\n"
                    f"Доступные: {', '.join(sorted(self.config.providers.keys()))}",
                )
            else:
                try:
                    await agent.set_provider(args[0], args[1] if len(args) > 1 else None)
                    await self.api.send_message(
                        chat_id, f"✅ Провайдер: {agent.provider_name} | Модель: {agent.model}"
                    )
                except Exception as exc:
                    await self.api.send_message(chat_id, f"❌ Ошибка: {exc}")
            return True

        if cmd == "/role":
            if not args:
                roles_txt = "\n".join(f"• {t.name}: {t.description}" for t in agent.prompts.list_prompts())
                await self.api.send_message(chat_id, f"Текущая роль: {agent.role}\n\n{roles_txt}")
            elif agent.set_role(args[0]):
                await self.api.send_message(chat_id, f"🎭 Роль переключена на: {agent.role}")
            else:
                await self.api.send_message(chat_id, f"Роль `{args[0]}` не найдена.")
            return True

        if cmd == "/prompt":
            if len(args) >= 3 and args[0].lower() == "add":
                name = args[1]
                prompt_text = text.split(None, 3)[3]
                try:
                    tpl = agent.prompts.set_custom(name, prompt_text)
                    await self.api.send_message(chat_id, f"✅ Промт `{tpl.name}` сохранён. Переключите через `/role {tpl.name}`.")
                except ValueError as exc:
                    await self.api.send_message(chat_id, f"❌ {exc}")
                return True
            if len(args) >= 2 and args[0].lower() == "del":
                ok = agent.prompts.delete_custom(args[1])
                await self.api.send_message(chat_id, "✅ Промт удалён." if ok else "Промт не найден.")
                return True
            await self.api.send_message(chat_id, "Использование: `/prompt add <имя> <текст>` или `/prompt del <имя>`")
            return True

        if cmd == "/shell":
            shell_cmd = text[len(parts[0]) :].strip()
            if not shell_cmd:
                await self.api.send_message(chat_id, "Использование: `/shell <команда>`")
                return True
            ctx = ToolContext(
                config=self.config,
                security=agent.security,
                workspace=agent.workspace,
                confirm_callback=lambda a, d: self._request_inline_confirmation(chat_id, a, d),
            )
            output = await agent.registry.execute("run_shell", {"command": shell_cmd}, ctx)
            await self.api.send_message(chat_id, output)
            return True

        if cmd == "/rish":
            rish_cmd = text[len(parts[0]) :].strip()
            if not rish_cmd:
                await self.api.send_message(chat_id, "Использование: `/rish <команда>`")
                return True
            ctx = ToolContext(
                config=self.config,
                security=agent.security,
                workspace=agent.workspace,
                confirm_callback=lambda a, d: self._request_inline_confirmation(chat_id, a, d),
            )
            output = await agent.registry.execute("rish_exec", {"command": rish_cmd}, ctx)
            await self.api.send_message(chat_id, output)
            return True

        if cmd == "/sendfile":
            file_arg = text[len(parts[0]) :].strip()
            if not file_arg:
                await self.api.send_message(chat_id, "Использование: `/sendfile <путь_к_файлу>`")
                return True
            try:
                resolved = agent.security.check_path(file_arg, agent.workspace)
                if not resolved.is_file():
                    await self.api.send_message(chat_id, f"Файл не найден: {resolved}")
                    return True
                if resolved.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                    await self.api.send_photo(chat_id, resolved, caption=resolved.name)
                else:
                    await self.api.send_document(chat_id, resolved, caption=resolved.name)
            except (PermissionError, TelegramAPIError) as exc:
                await self.api.send_message(chat_id, f"❌ Не удалось отправить файл: {exc}")
            return True

        return False

    async def run_forever(self) -> None:
        me = await self.api.get_me()
        username = me.get("username", "unknown")
        print(
            f"Telegram-бот @{username} запущен! "
            f"Разрешённые user_id: {self.config.telegram.allowed_user_ids or 'НЕ ЗАДАНЫ (доступ всем закрыт)'}"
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
        print("Ошибка: не задан TELEGRAM_BOT_TOKEN. Запустите `python main.py init` или заполните `.env`.")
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
