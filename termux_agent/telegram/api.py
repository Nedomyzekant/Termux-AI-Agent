"""Lightweight pure-Python async Telegram Bot API client over httpx."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx


TELEGRAM_MAX_MESSAGE_LENGTH = 4096


class TelegramAPIError(RuntimeError):
    """Raised when Telegram Bot API returns an error."""


def split_telegram_message(text: str, limit: int = TELEGRAM_MAX_MESSAGE_LENGTH) -> list[str]:
    """Split long text into Telegram-safe chunks preserving line boundaries when possible."""
    if not text:
        return ["(пустой ответ)"]
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    remaining = text
    while len(remaining) > limit:
        cut = remaining.rfind("\n", 0, limit)
        if cut < limit // 3:
            cut = remaining.rfind(" ", 0, limit)
        if cut < limit // 3:
            cut = limit
        chunks.append(remaining[:cut].rstrip())
        remaining = remaining[cut:].lstrip("\n")
    if remaining:
        chunks.append(remaining)
    return chunks


class TelegramAPI:
    """Minimal async wrapper around Telegram Bot HTTP API."""

    def __init__(
        self,
        token: str,
        timeout: float = 45.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not token:
            raise TelegramAPIError("Не задан TELEGRAM_BOT_TOKEN.")
        self.token = token
        self.base_url = f"https://api.telegram.org/bot{token}"
        self.file_base_url = f"https://api.telegram.org/file/bot{token}"
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=timeout)

    async def _call(self, method: str, payload: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}/{method}"
        try:
            resp = await self._client.post(url, json=payload or {})
        except httpx.HTTPError as exc:
            raise TelegramAPIError(f"Сетевая ошибка Telegram ({method}): {exc}") from exc

        try:
            data = resp.json()
        except ValueError as exc:
            raise TelegramAPIError(f"Некорректный JSON от Telegram ({method}): {resp.text[:300]}") from exc

        if not data.get("ok"):
            desc = data.get("description") or resp.text[:300]
            raise TelegramAPIError(f"Telegram API error ({method}): {desc}")
        return data.get("result")

    async def get_me(self) -> dict[str, Any]:
        return await self._call("getMe")

    async def get_updates(self, offset: int | None = None, timeout: int = 30) -> list[dict[str, Any]]:
        payload: dict[str, Any] = {
            "timeout": timeout,
            "allowed_updates": ["message", "callback_query"],
        }
        if offset is not None:
            payload["offset"] = offset
        return await self._call("getUpdates", payload)

    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
        parse_mode: str | None = None,
    ) -> list[dict[str, Any]]:
        chunks = split_telegram_message(text)
        sent: list[dict[str, Any]] = []
        for idx, chunk in enumerate(chunks):
            payload: dict[str, Any] = {"chat_id": chat_id, "text": chunk}
            if parse_mode:
                payload["parse_mode"] = parse_mode
            if reply_markup and idx == len(chunks) - 1:
                payload["reply_markup"] = reply_markup
            try:
                msg = await self._call("sendMessage", payload)
            except TelegramAPIError:
                if parse_mode:
                    payload.pop("parse_mode", None)
                    msg = await self._call("sendMessage", payload)
                else:
                    raise
            sent.append(msg)
        return sent

    async def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text[:TELEGRAM_MAX_MESSAGE_LENGTH],
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        return await self._call("editMessageText", payload)

    async def answer_callback_query(self, callback_query_id: str, text: str = "") -> bool:
        payload: dict[str, Any] = {"callback_query_id": callback_query_id}
        if text:
            payload["text"] = text[:180]
        return bool(await self._call("answerCallbackQuery", payload))

    async def send_chat_action(self, chat_id: int, action: str = "typing") -> bool:
        return bool(await self._call("sendChatAction", {"chat_id": chat_id, "action": action}))

    async def send_document(self, chat_id: int, file_path: Path, caption: str = "") -> dict[str, Any]:
        url = f"{self.base_url}/sendDocument"
        data: dict[str, Any] = {"chat_id": str(chat_id)}
        if caption:
            data["caption"] = caption[:1024]
        with file_path.open("rb") as fh:
            resp = await self._client.post(url, data=data, files={"document": (file_path.name, fh)})
        payload = resp.json()
        if not payload.get("ok"):
            raise TelegramAPIError(f"sendDocument error: {payload.get('description')}")
        return payload["result"]

    async def send_photo(self, chat_id: int, file_path: Path, caption: str = "") -> dict[str, Any]:
        url = f"{self.base_url}/sendPhoto"
        data: dict[str, Any] = {"chat_id": str(chat_id)}
        if caption:
            data["caption"] = caption[:1024]
        with file_path.open("rb") as fh:
            resp = await self._client.post(url, data=data, files={"photo": (file_path.name, fh)})
        payload = resp.json()
        if not payload.get("ok"):
            raise TelegramAPIError(f"sendPhoto error: {payload.get('description')}")
        return payload["result"]

    async def download_file(self, file_id: str, destination: Path) -> Path:
        file_info = await self._call("getFile", {"file_id": file_id})
        file_path = file_info.get("file_path")
        if not file_path:
            raise TelegramAPIError("Telegram не вернул `file_path` для файла.")
        url = f"{self.file_base_url}/{file_path}"
        resp = await self._client.get(url)
        if resp.status_code >= 400:
            raise TelegramAPIError(f"Ошибка скачивания файла: HTTP {resp.status_code}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(resp.content)
        return destination

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()
