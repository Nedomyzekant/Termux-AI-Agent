"""Configuration management for Termux AI Agent.

Loads settings with the following priority (highest wins):
1. Environment variables (and local `.env` file)
2. Explicit config path or `config.json` in CWD / `~/.termux-ai-agent/config.json`
3. Built-in defaults
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_ALLOW_COMMANDS: list[str] = [
    "ls", "pwd", "cat", "head", "tail", "wc", "find", "grep", "rg",
    "echo", "date", "uname", "whoami", "id", "df", "du", "free",
    "uptime", "ps", "top", "env", "which", "file", "stat", "tree",
    "git", "python", "python3", "pip", "node", "npm", "pkg", "apt",
    "curl", "wget", "ping", "ip", "ifconfig", "ss", "netstat",
    "termux-battery-status", "termux-info", "termux-wifi-connectioninfo",
    "termux-clipboard-get", "termux-location", "termux-sensor",
]

DEFAULT_DENY_PATTERNS: list[str] = [
    r"\brm\s+(?:-[a-zA-Z]+\s+)+(?:/\*?|~(?:/\*)?|\$HOME(?:/\*)?)(?:\s|$)",
    r"mkfs\.",
    r"dd\s+if=",
    r":\(\)\s*\{\s*:\|:\s*&\s*\};:",
    r"chmod\s+-R\s+777\s+/",
    r"\b(shutdown|reboot|poweroff|halt)\b",
    r">\s*/dev/sd[a-z]",
]

DEFAULT_FAVORITE_MODELS: list[str] = [
    "openai/gpt-4o-mini",
    "anthropic/claude-3.5-sonnet",
    "google/gemini-2.0-flash-001",
    "meta-llama/llama-3.3-70b-instruct:free",
    "mistralai/mistral-small-3.1-24b-instruct:free",
]


@dataclass
class ProviderSettings:
    api_key: str = ""
    base_url: str = ""
    default_model: str = ""


@dataclass
class TelegramSettings:
    bot_token: str = ""
    allowed_user_ids: list[int] = field(default_factory=list)
    poll_timeout: int = 30
    use_custom_emoji: bool = True
    whisper_api_key: str = ""
    whisper_base_url: str = "https://api.openai.com/v1"
    whisper_model: str = "whisper-1"


@dataclass
class SecuritySettings:
    # Modes: "safe" (allowlist only), "confirm" (confirm non-allowlisted), "unrestricted"
    mode: str = "confirm"
    shell_timeout: int = 30
    max_output_chars: int = 12000
    allow_commands: list[str] = field(default_factory=lambda: list(DEFAULT_ALLOW_COMMANDS))
    deny_patterns: list[str] = field(default_factory=lambda: list(DEFAULT_DENY_PATTERNS))
    allowed_paths: list[str] = field(default_factory=list)


@dataclass
class ShizukuSettings:
    enabled: bool = True
    rish_path: str = ""
    application_id: str = "com.termux"
    timeout: int = 30


def _default_providers() -> dict[str, ProviderSettings]:
    return {
        "openrouter": ProviderSettings(
            base_url="https://openrouter.ai/api/v1",
            default_model="openai/gpt-4o-mini",
        ),
        "openai": ProviderSettings(
            base_url="https://api.openai.com/v1",
            default_model="gpt-4o-mini",
        ),
        "ollama": ProviderSettings(
            api_key="ollama",
            base_url="http://127.0.0.1:11434/v1",
            default_model="llama3.2",
        ),
        "llamacpp": ProviderSettings(
            api_key="llamacpp",
            base_url="http://127.0.0.1:8080/v1",
            default_model="local-model",
        ),
        "anthropic": ProviderSettings(
            base_url="https://api.anthropic.com/v1",
            default_model="claude-3-5-sonnet-latest",
        ),
        "gemini": ProviderSettings(
            base_url="https://generativelanguage.googleapis.com/v1beta",
            default_model="gemini-2.0-flash",
        ),
        "custom": ProviderSettings(
            base_url="",
            default_model="",
        ),
    }


@dataclass
class AgentConfig:
    provider: str = "openrouter"
    model: str = "openai/gpt-4o-mini"
    temperature: float = 0.4
    max_tokens: int = 2048
    max_iterations: int = 12
    max_history_messages: int = 40
    default_role: str = "assistant"
    workspace: str = ""
    data_dir: str = "~/.termux-ai-agent"
    providers: dict[str, ProviderSettings] = field(default_factory=_default_providers)
    telegram: TelegramSettings = field(default_factory=TelegramSettings)
    security: SecuritySettings = field(default_factory=SecuritySettings)
    shizuku: ShizukuSettings = field(default_factory=ShizukuSettings)
    favorite_models: list[str] = field(default_factory=lambda: list(DEFAULT_FAVORITE_MODELS))

    @property
    def resolved_data_dir(self) -> Path:
        path = Path(self.data_dir).expanduser().resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def resolved_workspace(self) -> Path:
        if self.workspace:
            return Path(self.workspace).expanduser().resolve()
        return Path.cwd().resolve()

    def get_provider_settings(self, provider_name: str | None = None) -> ProviderSettings:
        name = (provider_name or self.provider).lower()
        if name not in self.providers:
            raise ValueError(f"Unknown provider: {name}")
        return self.providers[name]

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "max_iterations": self.max_iterations,
            "max_history_messages": self.max_history_messages,
            "default_role": self.default_role,
            "workspace": self.workspace,
            "data_dir": self.data_dir,
            "providers": {
                name: {
                    "api_key": p.api_key,
                    "base_url": p.base_url,
                    "default_model": p.default_model,
                }
                for name, p in self.providers.items()
            },
            "telegram": {
                "bot_token": self.telegram.bot_token,
                "allowed_user_ids": self.telegram.allowed_user_ids,
                "poll_timeout": self.telegram.poll_timeout,
                "use_custom_emoji": self.telegram.use_custom_emoji,
                "whisper_api_key": self.telegram.whisper_api_key,
                "whisper_base_url": self.telegram.whisper_base_url,
                "whisper_model": self.telegram.whisper_model,
            },
            "security": {
                "mode": self.security.mode,
                "shell_timeout": self.security.shell_timeout,
                "max_output_chars": self.security.max_output_chars,
                "allow_commands": self.security.allow_commands,
                "deny_patterns": self.security.deny_patterns,
                "allowed_paths": self.security.allowed_paths,
            },
            "shizuku": {
                "enabled": self.shizuku.enabled,
                "rish_path": self.shizuku.rish_path,
                "application_id": self.shizuku.application_id,
                "timeout": self.shizuku.timeout,
            },
            "favorite_models": self.favorite_models,
        }

    def save(self, path: str | Path | None = None) -> Path:
        target = Path(path).expanduser() if path else self.resolved_data_dir / "config.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
        return target


def parse_dotenv(path: Path) -> dict[str, str]:
    """Minimal, dependency-free `.env` parser."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def _parse_int_list(raw: str) -> list[int]:
    result: list[int] = []
    for part in raw.split(","):
        item = part.strip()
        if not item:
            continue
        try:
            result.append(int(item))
        except ValueError:
            continue
    return result


def _merge_dict_into_config(cfg: AgentConfig, data: dict[str, Any]) -> None:
    scalar_fields = (
        "provider",
        "model",
        "temperature",
        "max_tokens",
        "max_iterations",
        "max_history_messages",
        "default_role",
        "workspace",
        "data_dir",
    )
    for key in scalar_fields:
        if key in data and data[key] is not None:
            setattr(cfg, key, data[key])

    if isinstance(data.get("favorite_models"), list):
        cfg.favorite_models = [str(m) for m in data["favorite_models"]]

    if isinstance(data.get("providers"), dict):
        for name, pdata in data["providers"].items():
            if not isinstance(pdata, dict):
                continue
            existing = cfg.providers.get(name, ProviderSettings())
            cfg.providers[name] = ProviderSettings(
                api_key=str(pdata.get("api_key", existing.api_key) or ""),
                base_url=str(pdata.get("base_url", existing.base_url) or ""),
                default_model=str(pdata.get("default_model", existing.default_model) or ""),
            )

    if isinstance(data.get("telegram"), dict):
        tg = data["telegram"]
        if "bot_token" in tg:
            cfg.telegram.bot_token = str(tg["bot_token"] or "")
        if isinstance(tg.get("allowed_user_ids"), list):
            cfg.telegram.allowed_user_ids = [int(x) for x in tg["allowed_user_ids"]]
        if "poll_timeout" in tg:
            cfg.telegram.poll_timeout = int(tg["poll_timeout"])
        if "use_custom_emoji" in tg:
            cfg.telegram.use_custom_emoji = bool(tg["use_custom_emoji"])
        if "whisper_api_key" in tg:
            cfg.telegram.whisper_api_key = str(tg["whisper_api_key"] or "")
        if "whisper_base_url" in tg:
            cfg.telegram.whisper_base_url = str(tg["whisper_base_url"] or cfg.telegram.whisper_base_url)
        if "whisper_model" in tg:
            cfg.telegram.whisper_model = str(tg["whisper_model"] or cfg.telegram.whisper_model)

    if isinstance(data.get("security"), dict):
        sec = data["security"]
        if "mode" in sec and sec["mode"] in ("safe", "confirm", "unrestricted"):
            cfg.security.mode = sec["mode"]
        if "shell_timeout" in sec:
            cfg.security.shell_timeout = int(sec["shell_timeout"])
        if "max_output_chars" in sec:
            cfg.security.max_output_chars = int(sec["max_output_chars"])
        if isinstance(sec.get("allow_commands"), list):
            cfg.security.allow_commands = [str(x) for x in sec["allow_commands"]]
        if isinstance(sec.get("deny_patterns"), list):
            cfg.security.deny_patterns = [str(x) for x in sec["deny_patterns"]]
        if isinstance(sec.get("allowed_paths"), list):
            cfg.security.allowed_paths = [str(x) for x in sec["allowed_paths"]]

    if isinstance(data.get("shizuku"), dict):
        shz = data["shizuku"]
        if "enabled" in shz:
            cfg.shizuku.enabled = bool(shz["enabled"])
        if "rish_path" in shz:
            cfg.shizuku.rish_path = str(shz["rish_path"] or "")
        if "application_id" in shz and shz["application_id"]:
            cfg.shizuku.application_id = str(shz["application_id"])
        if "timeout" in shz:
            cfg.shizuku.timeout = int(shz["timeout"])


def _apply_env_overrides(cfg: AgentConfig, env: dict[str, str]) -> None:
    def get(key: str) -> str:
        return env.get(key, "").strip()

    if get("AI_PROVIDER"):
        cfg.provider = get("AI_PROVIDER").lower()
    if get("AI_MODEL"):
        cfg.model = get("AI_MODEL")
    if get("AGENT_ROLE"):
        cfg.default_role = get("AGENT_ROLE")
    if get("AGENT_WORKSPACE"):
        cfg.workspace = get("AGENT_WORKSPACE")
    if get("AGENT_DATA_DIR"):
        cfg.data_dir = get("AGENT_DATA_DIR")
    if get("AGENT_MAX_ITERATIONS"):
        try:
            cfg.max_iterations = int(get("AGENT_MAX_ITERATIONS"))
        except ValueError:
            pass
    if get("SECURITY_MODE") in ("safe", "confirm", "unrestricted"):
        cfg.security.mode = get("SECURITY_MODE")

    provider_env_map = {
        "openrouter": ("OPENROUTER_API_KEY", "OPENROUTER_BASE_URL"),
        "openai": ("OPENAI_API_KEY", "OPENAI_BASE_URL"),
        "ollama": ("OLLAMA_API_KEY", "OLLAMA_BASE_URL"),
        "llamacpp": ("LLAMACPP_API_KEY", "LLAMACPP_BASE_URL"),
        "anthropic": ("ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL"),
        "gemini": ("GEMINI_API_KEY", "GEMINI_BASE_URL"),
        "custom": ("CUSTOM_API_KEY", "CUSTOM_BASE_URL"),
    }
    for pname, (key_var, url_var) in provider_env_map.items():
        settings = cfg.providers.setdefault(pname, ProviderSettings())
        if get(key_var):
            settings.api_key = get(key_var)
        if get(url_var):
            settings.base_url = get(url_var)

    if get("TELEGRAM_BOT_TOKEN"):
        cfg.telegram.bot_token = get("TELEGRAM_BOT_TOKEN")
    if get("TELEGRAM_ALLOWED_USERS"):
        cfg.telegram.allowed_user_ids = _parse_int_list(get("TELEGRAM_ALLOWED_USERS"))
    if get("TELEGRAM_CUSTOM_EMOJI"):
        cfg.telegram.use_custom_emoji = get("TELEGRAM_CUSTOM_EMOJI").lower() not in ("0", "false", "no", "off")
    if get("WHISPER_API_KEY"):
        cfg.telegram.whisper_api_key = get("WHISPER_API_KEY")
    if get("WHISPER_BASE_URL"):
        cfg.telegram.whisper_base_url = get("WHISPER_BASE_URL")
    if get("WHISPER_MODEL"):
        cfg.telegram.whisper_model = get("WHISPER_MODEL")

    if get("SHIZUKU_ENABLED"):
        cfg.shizuku.enabled = get("SHIZUKU_ENABLED").lower() not in ("0", "false", "no", "off")
    if get("SHIZUKU_RISH_PATH"):
        cfg.shizuku.rish_path = get("SHIZUKU_RISH_PATH")
    if get("RISH_APPLICATION_ID"):
        cfg.shizuku.application_id = get("RISH_APPLICATION_ID")


def load_config(
    config_path: str | Path | None = None,
    env_file: str | Path | None = None,
    environ: dict[str, str] | None = None,
) -> AgentConfig:
    """Load `AgentConfig` from defaults -> JSON file -> `.env` -> process env."""
    cfg = AgentConfig()

    candidate_paths: list[Path] = []
    if config_path:
        candidate_paths.append(Path(config_path).expanduser())
    else:
        candidate_paths.append(Path("~/.termux-ai-agent/config.json").expanduser())
        candidate_paths.append(Path.cwd() / "config.json")

    for path in candidate_paths:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                _merge_dict_into_config(cfg, data)

    merged_env: dict[str, str] = {}
    dotenv_candidates = [Path(env_file).expanduser()] if env_file else [
        Path("~/.termux-ai-agent/.env").expanduser(),
        Path.cwd() / ".env",
    ]
    for dp in dotenv_candidates:
        merged_env.update(parse_dotenv(dp))

    merged_env.update(os.environ if environ is None else environ)
    _apply_env_overrides(cfg, merged_env)

    # If provider changed via env/config and model is empty, use provider default
    if not cfg.model and cfg.provider in cfg.providers:
        cfg.model = cfg.providers[cfg.provider].default_model

    return cfg
