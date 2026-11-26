"""Persistent JSON session storage for conversation history."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _safe_session_id(session_id: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]+", "_", session_id.strip())
    return cleaned or "default"


@dataclass
class SessionData:
    session_id: str
    role: str = "assistant"
    provider: str = ""
    model: str = ""
    created_at: str = field(default_factory=_utc_now_iso)
    updated_at: str = field(default_factory=_utc_now_iso)
    messages: list[dict[str, Any]] = field(default_factory=list)


class SessionStore:
    """Stores and loads chat sessions under `<data_dir>/sessions/`."""

    def __init__(self, data_dir: Path) -> None:
        self.sessions_dir = data_dir / "sessions"
        self.sessions_dir.mkdir(parents=True, exist_ok=True)

    def _path_for(self, session_id: str) -> Path:
        return self.sessions_dir / f"{_safe_session_id(session_id)}.json"

    def load(self, session_id: str = "default") -> SessionData:
        safe_id = _safe_session_id(session_id)
        path = self._path_for(safe_id)
        if not path.is_file():
            return SessionData(session_id=safe_id)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return SessionData(session_id=safe_id)
        return SessionData(
            session_id=str(raw.get("session_id", safe_id)),
            role=str(raw.get("role", "assistant")),
            provider=str(raw.get("provider", "")),
            model=str(raw.get("model", "")),
            created_at=str(raw.get("created_at", _utc_now_iso())),
            updated_at=str(raw.get("updated_at", _utc_now_iso())),
            messages=list(raw.get("messages", [])) if isinstance(raw.get("messages"), list) else [],
        )

    def save(self, session: SessionData) -> Path:
        session.updated_at = _utc_now_iso()
        path = self._path_for(session.session_id)
        payload = {
            "session_id": session.session_id,
            "role": session.role,
            "provider": session.provider,
            "model": session.model,
            "created_at": session.created_at,
            "updated_at": session.updated_at,
            "messages": session.messages,
        }
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return path

    def clear(self, session_id: str) -> SessionData:
        session = self.load(session_id)
        session.messages = []
        self.save(session)
        return session

    def delete(self, session_id: str) -> bool:
        path = self._path_for(session_id)
        if path.is_file():
            path.unlink()
            return True
        return False

    def list_sessions(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for path in sorted(self.sessions_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                items.append(
                    {
                        "session_id": raw.get("session_id", path.stem),
                        "role": raw.get("role", "assistant"),
                        "model": raw.get("model", ""),
                        "messages": len(raw.get("messages", [])),
                        "updated_at": raw.get("updated_at", ""),
                    }
                )
            except (OSError, json.JSONDecodeError):
                continue
        return items

    @staticmethod
    def trim_messages(messages: list[dict[str, Any]], max_messages: int) -> list[dict[str, Any]]:
        """Trim history while preserving valid assistant->tool_result sequences."""
        if max_messages <= 0 or len(messages) <= max_messages:
            return messages
        trimmed = messages[-max_messages:]
        # Never start trimmed history with an orphan `tool` message
        while trimmed and trimmed[0].get("role") == "tool":
            trimmed = trimmed[1:]
        return trimmed
