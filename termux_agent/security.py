"""Security policies for shell commands, file paths, and Telegram access."""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from termux_agent.config import SecuritySettings


class CommandDecision(str, Enum):
    ALLOW = "allow"
    CONFIRM = "confirm"
    DENY = "deny"


@dataclass(frozen=True)
class CommandEvaluation:
    decision: CommandDecision
    reason: str
    command: str
    executables: tuple[str, ...] = ()


SHELL_CHAIN_OPERATORS = re.compile(r"\s*(?:&&|\|\||;|\|)\s*")
SUBSHELL_PATTERN = re.compile(r"`|\$\(")


class SecurityPolicy:
    """Evaluates shell commands and filesystem paths against `SecuritySettings`."""

    def __init__(self, settings: SecuritySettings) -> None:
        self.settings = settings
        self._allow_set = {cmd.strip().lower() for cmd in settings.allow_commands if cmd.strip()}
        self._deny_regexes = [re.compile(pat, re.IGNORECASE) for pat in settings.deny_patterns]
        self._allowed_paths = [Path(p).expanduser().resolve() for p in settings.allowed_paths if p.strip()]

    def evaluate_command(self, command: str) -> CommandEvaluation:
        cmd = command.strip()
        if not cmd:
            return CommandEvaluation(CommandDecision.DENY, "Пустая команда.", cmd)

        # Always enforce catastrophic denylist patterns across all modes
        for rx in self._deny_regexes:
            if rx.search(cmd):
                return CommandEvaluation(
                    CommandDecision.DENY,
                    f"Команда заблокирована правилом безопасности (`{rx.pattern}`).",
                    cmd,
                )

        if self.settings.mode == "unrestricted":
            return CommandEvaluation(CommandDecision.ALLOW, "Режим unrestricted.", cmd)

        # Detect command substitution (`...` or $(...)) — require confirmation or block in safe mode
        has_subshell = bool(SUBSHELL_PATTERN.search(cmd))
        segments = [seg.strip() for seg in SHELL_CHAIN_OPERATORS.split(cmd) if seg.strip()]
        executables: list[str] = []
        disallowed: list[str] = []

        for seg in segments:
            exe = self._extract_executable(seg)
            if not exe:
                disallowed.append(seg)
                continue
            executables.append(exe)
            if exe not in self._allow_set:
                disallowed.append(exe)

        if not disallowed and not has_subshell:
            return CommandEvaluation(
                CommandDecision.ALLOW,
                "Все команды входят в белый список.",
                cmd,
                tuple(executables),
            )

        detail = (
            "Обнаружена подстановка подкоманд (`$(...)` или `` `...` ``)."
            if has_subshell and not disallowed
            else f"Команды вне белого списка: {', '.join(disallowed)}."
        )

        if self.settings.mode == "safe":
            return CommandEvaluation(
                CommandDecision.DENY,
                f"Заблокировано в режиме `safe`. {detail}",
                cmd,
                tuple(executables),
            )

        return CommandEvaluation(
            CommandDecision.CONFIRM,
            f"Требуется подтверждение пользователя. {detail}",
            cmd,
            tuple(executables),
        )

    @staticmethod
    def _extract_executable(segment: str) -> str:
        try:
            tokens = shlex.split(segment, posix=True)
        except ValueError:
            tokens = segment.split()
        for token in tokens:
            # Skip inline env assignments like FOO=bar
            if "=" in token and not token.startswith(("=", "/", ".")):
                key, _ = token.split("=", 1)
                if key.isidentifier():
                    continue
            return Path(token).name.lower()
        return ""

    def check_path(self, target_path: str | Path, base_dir: Path | None = None) -> Path:
        """Resolve a path and ensure it falls within `allowed_paths` if configured."""
        raw = Path(target_path).expanduser()
        if not raw.is_absolute() and base_dir is not None:
            resolved = (base_dir / raw).resolve()
        else:
            resolved = raw.resolve()

        if not self._allowed_paths:
            return resolved

        for allowed in self._allowed_paths:
            try:
                resolved.relative_to(allowed)
                return resolved
            except ValueError:
                continue

        raise PermissionError(
            f"Доступ к пути `{resolved}` запрещён политикой `allowed_paths`."
        )


def is_telegram_user_allowed(user_id: int, allowed_user_ids: list[int]) -> bool:
    """Deny-by-default whitelist check for Telegram users."""
    if not allowed_user_ids:
        return False
    return int(user_id) in allowed_user_ids
