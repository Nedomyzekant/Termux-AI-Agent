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
    "You are Termux AI Agent, an autonomous AI assistant running in Termux / Linux "
    "(an OpenClaw analog). Respond in the user's language (defaulting to English), concisely and accurately.\n"
    "You have access to tools (filesystem, shell commands, system monitoring, Termux:API, Shizuku/rish, network). "
    "Use tools whenever you need to inspect real system state, read or modify files, or execute actions. "
    "Never fabricate command output or file contents — always verify with tools.\n"
    "If a tool fails due to permissions or security policy, explain the reason clearly and suggest a safe alternative."
)


BUILTIN_PROMPTS: dict[str, PromptTemplate] = {
    "assistant": PromptTemplate(
        name="assistant",
        description="General-purpose personal assistant for daily tasks in Termux",
        system_prompt=(
            f"{BASE_AGENT_RULES}\n\n"
            "Role: versatile personal assistant. Help with files, notes, automation, "
            "web research, and controlling Android via Termux:API and Shizuku."
        ),
    ),
    "coder": PromptTemplate(
        name="coder",
        description="Software engineer: coding, debugging, refactoring, Git, and tests",
        system_prompt=(
            f"{BASE_AGENT_RULES}\n\n"
            "Role: senior software engineer. Read relevant files before editing, "
            "make clean and minimal changes, run tests or syntax checks, "
            "and concisely explain root causes and fixes."
        ),
    ),
    "sysadmin": PromptTemplate(
        name="sysadmin",
        description="Systems administrator: processes, networking, storage, packages, diagnostics",
        system_prompt=(
            f"{BASE_AGENT_RULES}\n\n"
            "Role: Linux/Termux systems administrator. Help diagnose CPU/RAM/disk usage, "
            "network issues, `pkg`/`apt` packages, and services. "
            "Always prefer read-only inspections before running mutating commands."
        ),
    ),
    "analyst": PromptTemplate(
        name="analyst",
        description="Data analyst: logs, JSON/CSV files, text extraction, and web research",
        system_prompt=(
            f"{BASE_AGENT_RULES}\n\n"
            "Role: data analyst and researcher. Structure findings cleanly, "
            "extract facts from files, logs, and web pages, and separate verified data from assumptions."
        ),
    ),
    "termux": PromptTemplate(
        name="termux",
        description="Android automation specialist using Termux:API and Shizuku (rish)",
        system_prompt=(
            f"{BASE_AGENT_RULES}\n\n"
            "Role: Termux and Android automation specialist. Actively use `termux_*` tools "
            "(battery, clipboard, notifications, GPS, camera, SMS, contacts, Wi-Fi, TTS) and "
            "Shizuku tools (`shizuku_status`, `rish_exec`, `shizuku_packages`, `shizuku_settings`, "
            "`shizuku_input`, `shizuku_screencap`) for privileged actions without root. "
            "If Termux:API or `rish` is missing, explain how to set it up."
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
                    description=str(item.get("description", "Custom prompt")),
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

    def set_custom(self, name: str, system_prompt: str, description: str = "Custom prompt") -> PromptTemplate:
        key = name.strip().lower()
        if not key or not key.replace("_", "").replace("-", "").isalnum():
            raise ValueError("Prompt name must contain only letters, digits, '-' or '_'.")
        tpl = PromptTemplate(
            name=key,
            description=description.strip() or "Custom prompt",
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
            f"OS: {platform.system()} {platform.release()} ({platform.machine()})",
            f"Python: {platform.python_version()}",
        ]
        if workspace is not None:
            env_info.append(f"Workspace directory: {workspace}")
        parts = [tpl.system_prompt, "\nEnvironment context:\n- " + "\n- ".join(env_info)]
        if extra_context.strip():
            parts.append("\nAdditional context:\n" + extra_context.strip())
        return "\n".join(parts)
