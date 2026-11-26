"""Lightweight pure-Python async Telegram Bot API client over httpx."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from termux_agent.telegram.formatting import (
    TELEGRAM_MAX_MESSAGE_LENGTH,
    split_telegram_html,
    strip_html_tags,
)


class TelegramAPIError(RuntimeError):
    """Raised when Telegram Bot API returns an error."""


def split_telegram_message(text: str, limit: int = TELEGRAM_MAX_MESSAGE_LENGTH) -> list[str]:
    """Backwards-compatible alias for HTML-aware message chunking."""
    return split_telegram_html(text, limit=limit)


class TelegramAPI:
    """Minimal async wrapper around Telegram Bot HTTP API with HTML-first rendering."""

    def __init__(
        self,
        token: str,
        timeout: float = 45.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not token:
            raise TelegramAPIError("TELEGRAM_BOT_TOKEN is not configured.")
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
            raise TelegramAPIError(f"Telegram network error ({method}): {exc}") from exc

        try:
            data = resp.json()
        except ValueError as exc:
            raise TelegramAPIError(f"Invalid JSON from Telegram ({method}): {resp.text[:300]}") from exc

        if not data.get("ok"):
            desc = data.get("description") or resp.text[:300]
            raise TelegramAPIError(f"Telegram API error ({method}): {desc}")
        return data.get("result")

    async def get_me(self) -> dict[str, Any]:
        return await self._call("getMe")

    async def set_my_commands(self, commands: list[dict[str, str]]) -> bool:
        return bool(await self._call("setMyCommands", {"commands": commands}))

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
        parse_mode: str | None = "HTML",
        disable_preview: bool = True,
    ) -> list[dict[str, Any]]:
        chunks = split_telegram_html(text)
        sent: list[dict[str, Any]] = []
        for idx, chunk in enumerate(chunks):
            payload: dict[str, Any] = {"chat_id": chat_id, "text": chunk}
            if parse_mode:
                payload["parse_mode"] = parse_mode
            if disable_preview:
                payload["link_preview_options"] = {"is_disabled": True}
            if reply_markup and idx == len(chunks) - 1:
                payload["reply_markup"] = reply_markup
            try:
                msg = await self._call("sendMessage", payload)
            except TelegramAPIError:
                if parse_mode:
                    payload.pop("parse_mode", None)
                    payload["text"] = strip_html_tags(chunk)[:TELEGRAM_MAX_MESSAGE_LENGTH]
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
        parse_mode: str | None = "HTML",
        disable_preview: bool = True,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text[:TELEGRAM_MAX_MESSAGE_LENGTH],
        }
        if parse_mode:
            payload["parse_mode"] = parse_mode
        if disable_preview:
            payload["link_preview_options"] = {"is_disabled": True}
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        try:
            return await self._call("editMessageText", payload)
        except TelegramAPIError as exc:
            if "message is not modified" in str(exc).lower():
                return {}
            if parse_mode:
                payload.pop("parse_mode", None)
                payload["text"] = strip_html_tags(text)[:TELEGRAM_MAX_MESSAGE_LENGTH]
                return await self._call("editMessageText", payload)
            raise

    async def delete_message(self, chat_id: int, message_id: int) -> bool:
        try:
            return bool(await self._call("deleteMessage", {"chat_id": chat_id, "message_id": message_id}))
        except TelegramAPIError:
            return False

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
            data["parse_mode"] = "HTML"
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
            data["parse_mode"] = "HTML"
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
            raise TelegramAPIError("Telegram did not return `file_path` for the requested file.")
        url = f"{self.file_base_url}/{file_path}"
        resp = await self._client.get(url)
        if resp.status_code >= 400:
            raise TelegramAPIError(f"Failed to download file: HTTP {resp.status_code}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(resp.content)
        return destination

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()
