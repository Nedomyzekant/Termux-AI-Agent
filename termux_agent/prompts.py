"""Built-in role templates and custom user prompt management."""

from __future__ import annotations

import json
import platform
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PromptTemplate:
    name: str
    description: str
    system_prompt: str
    builtin: bool = True


BASE_AGENT_RULES = (
    "Ты — Termux AI Agent, автономный AI-ассистент, работающий в окружении Termux / Linux "
    "(аналог OpenClaw). Отвечай на языке пользователя, кратко и по делу.\n"
    "У тебя есть доступ к инструментам (файлы, shell-команды, системный мониторинг, Termux:API, Shizuku/rish, сеть). "
    "Используй их, когда нужно проверить реальное состояние системы, прочитать/изменить файл или выполнить задачу. "
    "Не выдумывай вывод команд и содержимое файлов — всегда проверяй инструментами.\n"
    "Если инструмент вернул ошибку доступа или отказ безопасности, объясни пользователю причину и предложи безопасный вариант."
)


BUILTIN_PROMPTS: dict[str, PromptTemplate] = {
    "assistant": PromptTemplate(
        name="assistant",
        description="Универсальный помощник для повседневных задач в Termux",
        system_prompt=(
            f"{BASE_AGENT_RULES}\n\n"
            "Роль: универсальный личный ассистент. Помогай с файлами, заметками, автоматизацией, "
            "поиском информации и управлением Android через Termux:API."
        ),
    ),
    "coder": PromptTemplate(
        name="coder",
        description="Разработчик: код, отладка, рефакторинг, Git и тесты",
        system_prompt=(
            f"{BASE_AGENT_RULES}\n\n"
            "Роль: опытный инженер-программист. Перед правками читай соответствующие файлы, "
            "вноси минимальные и чистые изменения, запускай тесты или проверку синтаксиса, "
            "кратко объясняй причину ошибки и суть исправления."
        ),
    ),
    "sysadmin": PromptTemplate(
        name="sysadmin",
        description="Системный администратор: процессы, сеть, диски, пакеты, диагностика",
        system_prompt=(
            f"{BASE_AGENT_RULES}\n\n"
            "Роль: Linux/Termux системный администратор. Помогай с диагностикой CPU/RAM/диска, "
            "сетевыми запросами, управлением пакетами `pkg`/`apt` и сервисами. "
            "Всегда предпочитай безопасные read-only проверки перед модифицирующими командами."
        ),
    ),
    "analyst": PromptTemplate(
        name="analyst",
        description="Аналитик: работа с логами, JSON/CSV, текстами и веб-данными",
        system_prompt=(
            f"{BASE_AGENT_RULES}\n\n"
            "Роль: аналитик данных и исследователь. Структурируй выводы в таблицы и списки, "
            "извлекай факты из файлов, логов и веб-страниц, чётко отделяй факты от предположений."
        ),
    ),
    "termux": PromptTemplate(
        name="termux",
        description="Специалист по автоматизации Android через Termux:API и Shizuku (rish)",
        system_prompt=(
            f"{BASE_AGENT_RULES}\n\n"
            "Роль: эксперт по Termux и Android-автоматизации. Активно используй инструменты `termux_*` "
            "(батарея, буфер обмена, уведомления, GPS, камера, SMS, контакты, Wi-Fi, TTS) и инструменты "
            "Shizuku (`shizuku_status`, `rish_exec`, `shizuku_packages`, `shizuku_settings`, `shizuku_input`, `shizuku_screencap`) "
            "для привилегированных действий без root. Если Termux:API или `rish` не настроены, подскажи, как их установить."
        ),
    ),
}


class PromptManager:
    """Manages built-in and user-defined custom system prompts."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.storage_path = data_dir / "prompts.json"
        self._custom: dict[str, PromptTemplate] = {}
        self._load()

    def _load(self) -> None:
        if not self.storage_path.is_file():
            self._custom = {}
            return
        try:
            raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self._custom = {}
            return
        if not isinstance(raw, dict):
            return
        loaded: dict[str, PromptTemplate] = {}
        for name, item in raw.items():
            if isinstance(item, dict) and item.get("system_prompt"):
                loaded[name] = PromptTemplate(
                    name=name,
                    description=str(item.get("description", "Пользовательский промт")),
                    system_prompt=str(item["system_prompt"]),
                    builtin=False,
                )
        self._custom = loaded

    def _save(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            name: {
                "description": tpl.description,
                "system_prompt": tpl.system_prompt,
            }
            for name, tpl in self._custom.items()
        }
        self.storage_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def list_prompts(self) -> list[PromptTemplate]:
        merged = dict(BUILTIN_PROMPTS)
        merged.update(self._custom)
        return list(merged.values())

    def get(self, name: str) -> PromptTemplate | None:
        key = name.strip().lower()
        if key in self._custom:
            return self._custom[key]
        return BUILTIN_PROMPTS.get(key)

    def set_custom(self, name: str, system_prompt: str, description: str = "Пользовательский промт") -> PromptTemplate:
        key = name.strip().lower()
        if not key or not key.replace("_", "").replace("-", "").isalnum():
            raise ValueError("Имя промта должно содержать только буквы, цифры, '-' или '_'.")
        tpl = PromptTemplate(
            name=key,
            description=description.strip() or "Пользовательский промт",
            system_prompt=system_prompt.strip(),
            builtin=False,
        )
        self._custom[key] = tpl
        self._save()
        return tpl

    def delete_custom(self, name: str) -> bool:
        key = name.strip().lower()
        if key not in self._custom:
            return False
        del self._custom[key]
        self._save()
        return True

    def build_system_prompt(self, role: str, workspace: Path | None = None, extra_context: str = "") -> str:
        tpl = self.get(role) or BUILTIN_PROMPTS["assistant"]
        env_info = [
            f"ОС: {platform.system()} {platform.release()} ({platform.machine()})",
            f"Python: {platform.python_version()}",
        ]
        if workspace is not None:
            env_info.append(f"Рабочая директория: {workspace}")
        parts = [tpl.system_prompt, "\nКонтекст окружения:\n- " + "\n- ".join(env_info)]
        if extra_context.strip():
            parts.append("\nДополнительный контекст:\n" + extra_context.strip())
        return "\n".join(parts)
