"""Termux:API wrappers with graceful fallback when running outside Termux."""

from __future__ import annotations

import asyncio
import shutil
from typing import Any

from termux_agent.tools.base import Tool, ToolContext


TERMUX_API_HINT = (
    "Команда `{cmd}` не найдена. Для работы с функциями Android установите:\n"
    "1. Приложение Termux:API из F-Droid\n"
    "2. Пакет в Termux: `pkg install termux-api`"
)


async def _run_termux_cmd(
    argv: list[str],
    timeout: int = 20,
    stdin_text: str | None = None,
) -> str:
    binary = argv[0]
    if shutil.which(binary) is None:
        return TERMUX_API_HINT.format(cmd=binary)

    proc = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.PIPE if stdin_text is not None else None,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout_b, stderr_b = await asyncio.wait_for(
            proc.communicate(stdin_text.encode("utf-8") if stdin_text is not None else None),
            timeout=timeout,
        )
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return f"Команда `{binary}` превысила таймаут ({timeout} сек)."

    stdout = stdout_b.decode("utf-8", errors="replace").strip()
    stderr = stderr_b.decode("utf-8", errors="replace").strip()
    if proc.returncode != 0:
        return f"Ошибка `{binary}` (код {proc.returncode}): {stderr or stdout}"
    return stdout or "Готово."


async def _battery_status(args: dict[str, Any], ctx: ToolContext) -> str:
    return await _run_termux_cmd(["termux-battery-status"])


async def _clipboard(args: dict[str, Any], ctx: ToolContext) -> str:
    action = str(args.get("action", "get")).strip().lower()
    if action == "set":
        text = str(args.get("text", ""))
        return await _run_termux_cmd(["termux-clipboard-set"], stdin_text=text)
    return await _run_termux_cmd(["termux-clipboard-get"])


async def _notification(args: dict[str, Any], ctx: ToolContext) -> str:
    title = str(args.get("title", "Termux AI Agent")).strip()
    content = str(args.get("content", "")).strip()
    if not content:
        return "Ошибка: параметр `content` обязателен."
    argv = ["termux-notification", "--title", title, "--content", content]
    if args.get("id"):
        argv.extend(["--id", str(args["id"])])
    return await _run_termux_cmd(argv)


async def _toast(args: dict[str, Any], ctx: ToolContext) -> str:
    text = str(args.get("text", "")).strip()
    if not text:
        return "Ошибка: параметр `text` обязателен."
    return await _run_termux_cmd(["termux-toast", text])


async def _vibrate(args: dict[str, Any], ctx: ToolContext) -> str:
    duration_ms = max(50, min(int(args.get("duration_ms") or 300), 5000))
    return await _run_termux_cmd(["termux-vibrate", "-d", str(duration_ms)])


async def _location(args: dict[str, Any], ctx: ToolContext) -> str:
    provider = str(args.get("provider") or "gps").strip().lower()
    if provider not in ("gps", "network", "passive"):
        provider = "gps"
    request = str(args.get("request") or "once").strip().lower()
    if request not in ("once", "last"):
        request = "once"
    return await _run_termux_cmd(["termux-location", "-p", provider, "-r", request], timeout=35)


async def _camera_photo(args: dict[str, Any], ctx: ToolContext) -> str:
    output = str(args.get("output_path") or "photo.jpg").strip()
    camera_id = str(args.get("camera_id") or "0").strip()
    resolved = ctx.security.check_path(output, ctx.workspace)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    res = await _run_termux_cmd(["termux-camera-photo", "-c", camera_id, str(resolved)], timeout=25)
    if res == "Готово.":
        return f"Фото сохранено: {resolved}"
    return res


async def _sms_list(args: dict[str, Any], ctx: ToolContext) -> str:
    limit = max(1, min(int(args.get("limit") or 10), 50))
    return await _run_termux_cmd(["termux-sms-list", "-l", str(limit)])


async def _sms_send(args: dict[str, Any], ctx: ToolContext) -> str:
    number = str(args.get("number", "")).strip()
    message = str(args.get("message", "")).strip()
    if not number or not message:
        return "Ошибка: укажите `number` и `message`."
    approved = await ctx.request_confirmation("sms_send", f"Отправить SMS на {number}:\n{message}")
    if not approved:
        return "Отправка SMS отклонена политикой безопасности или пользователем."
    return await _run_termux_cmd(["termux-sms-send", "-n", number, message])


async def _contacts_list(args: dict[str, Any], ctx: ToolContext) -> str:
    query = str(args.get("query") or "").strip().lower()
    raw = await _run_termux_cmd(["termux-contact-list"])
    if not query or raw.startswith("Команда `"):
        return raw
    matched = [line for line in raw.splitlines() if query in line.lower()]
    return "\n".join(matched) if matched else f"Контакты по запросу `{query}` не найдены."


async def _wifi_info(args: dict[str, Any], ctx: ToolContext) -> str:
    return await _run_termux_cmd(["termux-wifi-connectioninfo"])


async def _tts_speak(args: dict[str, Any], ctx: ToolContext) -> str:
    text = str(args.get("text", "")).strip()
    if not text:
        return "Ошибка: параметр `text` обязателен."
    return await _run_termux_cmd(["termux-tts-speak", text])


async def _sensor_info(args: dict[str, Any], ctx: ToolContext) -> str:
    sensor = str(args.get("sensor") or "").strip()
    if not sensor:
        return await _run_termux_cmd(["termux-sensor", "-l"])
    return await _run_termux_cmd(["termux-sensor", "-s", sensor, "-n", "1"], timeout=15)


def build_termux_api_tools() -> list[Tool]:
    return [
        Tool(
            name="termux_battery_status",
            category="termux",
            description="Получить заряд, температуру и статус батареи Android через Termux:API.",
            parameters={"type": "object", "properties": {}},
            handler=_battery_status,
        ),
        Tool(
            name="termux_clipboard",
            category="termux",
            description="Прочитать (`get`) или записать (`set`) текст в буфер обмена Android.",
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["get", "set"]},
                    "text": {"type": "string", "description": "Текст для записи (при action=set)"},
                },
                "required": ["action"],
            },
            handler=_clipboard,
        ),
        Tool(
            name="termux_notification",
            category="termux",
            description="Отправить системное уведомление на Android.",
            parameters={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Заголовок уведомления"},
                    "content": {"type": "string", "description": "Текст уведомления"},
                    "id": {"type": "string", "description": "ID уведомления (опционально)"},
                },
                "required": ["content"],
            },
            handler=_notification,
        ),
        Tool(
            name="termux_toast",
            category="termux",
            description="Показать всплывающее toast-сообщение на экране Android.",
            parameters={
                "type": "object",
                "properties": {"text": {"type": "string", "description": "Текст сообщения"}},
                "required": ["text"],
            },
            handler=_toast,
        ),
        Tool(
            name="termux_vibrate",
            category="termux",
            description="Включить вибрацию телефона на заданное время (мс).",
            parameters={
                "type": "object",
                "properties": {"duration_ms": {"type": "integer", "description": "Длительность в мс (50-5000)"}},
            },
            handler=_vibrate,
        ),
        Tool(
            name="termux_location",
            category="termux",
            description="Получить GPS/сетевые координаты устройства.",
            parameters={
                "type": "object",
                "properties": {
                    "provider": {"type": "string", "enum": ["gps", "network", "passive"]},
                    "request": {"type": "string", "enum": ["once", "last"]},
                },
            },
            handler=_location,
        ),
        Tool(
            name="termux_camera_photo",
            category="termux",
            description="Сделать снимок камерой Android и сохранить в файл.",
            parameters={
                "type": "object",
                "properties": {
                    "output_path": {"type": "string", "description": "Путь для сохранения фото"},
                    "camera_id": {"type": "string", "description": "ID камеры (0 — основная, 1 — фронтальная)"},
                },
            },
            handler=_camera_photo,
        ),
        Tool(
            name="termux_sms_list",
            category="termux",
            description="Получить список последних SMS-сообщений.",
            parameters={
                "type": "object",
                "properties": {"limit": {"type": "integer", "description": "Количество сообщений (1-50)"}},
            },
            handler=_sms_list,
        ),
        Tool(
            name="termux_sms_send",
            category="termux",
            description="Отправить SMS на указанный номер (требует подтверждения).",
            parameters={
                "type": "object",
                "properties": {
                    "number": {"type": "string", "description": "Номер телефона"},
                    "message": {"type": "string", "description": "Текст SMS"},
                },
                "required": ["number", "message"],
            },
            handler=_sms_send,
        ),
        Tool(
            name="termux_contacts",
            category="termux",
            description="Получить список контактов (с опциональным поиском).",
            parameters={
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Подстрока для фильтрации"}},
            },
            handler=_contacts_list,
        ),
        Tool(
            name="termux_wifi_info",
            category="termux",
            description="Получить информацию о текущем Wi-Fi подключении.",
            parameters={"type": "object", "properties": {}},
            handler=_wifi_info,
        ),
        Tool(
            name="termux_tts_speak",
            category="termux",
            description="Озвучить текст голосом через Android Text-to-Speech.",
            parameters={
                "type": "object",
                "properties": {"text": {"type": "string", "description": "Текст для озвучки"}},
                "required": ["text"],
            },
            handler=_tts_speak,
        ),
        Tool(
            name="termux_sensor",
            category="termux",
            description="Получить список датчиков устройства или снять показания конкретного датчика.",
            parameters={
                "type": "object",
                "properties": {"sensor": {"type": "string", "description": "Имя датчика (пусто — показать список)"}},
            },
            handler=_sensor_info,
        ),
    ]
