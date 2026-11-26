"""Command-line interface and interactive REPL for Termux AI Agent."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import shutil
import sys
from pathlib import Path
from typing import Any

from termux_agent import __version__
from termux_agent.config import AgentConfig, load_config
from termux_agent.core.agent import TermuxAgent
from termux_agent.prompts import PromptManager
from termux_agent.providers import ProviderError, create_provider
from termux_agent.tools.base import ToolContext
from termux_agent.tools.shizuku import find_rish_binary


try:
    from rich.console import Console
    from rich.markdown import Markdown

    _CONSOLE: Console | None = Console()
except ImportError:
    _CONSOLE = None


def _print(text: str = "", style: str | None = None) -> None:
    if _CONSOLE is not None:
        _CONSOLE.print(text, style=style)
    else:
        print(text)


def _print_markdown(text: str) -> None:
    if _CONSOLE is not None:
        _CONSOLE.print(Markdown(text))
    else:
        print(text)


async def _cli_confirm(action: str, detail: str) -> bool:
    _print(f"\n[!] Подтверждение ({action}):\n{detail}", style="bold yellow")
    loop = asyncio.get_running_loop()
    answer = await loop.run_in_executor(None, lambda: input("Разрешить? [y/N]: ").strip().lower())
    return answer in ("y", "yes", "д", "да")


def _cli_tool_event(name: str, arguments: dict[str, Any], result: str | None) -> None:
    if result is None:
        preview = json.dumps(arguments, ensure_ascii=False)
        if len(preview) > 120:
            preview = preview[:117] + "..."
        _print(f"  -> [tool] {name}({preview})", style="cyan")
    else:
        first_line = result.splitlines()[0] if result else ""
        if len(first_line) > 120:
            first_line = first_line[:117] + "..."
        _print(f"  <- [done] {name}: {first_line}", style="dim")


def _print_help() -> None:
    _print(
        """
Доступные команды в чате:
  /help                         Показать эту справку
  /status                       Текущий провайдер, модель, роль, режим безопасности
  /model [имя]                  Показать или сменить модель на лету
  /provider [имя] [модель]      Сменить AI-провайдера (openrouter, openai, ollama, anthropic, gemini, custom)
  /role [имя]                   Показать роли или переключить роль
  /prompt add <имя> <текст>     Сохранить пользовательский промт
  /prompt del <имя>             Удалить пользовательский промт
  /session [имя]                Показать сессии или переключиться на другую
  /clear                        Очистить историю текущей сессии
  /rish <команда>               Выполнить команду через Shizuku (rish -c)
  /tools                        Показать список доступных инструментов
  /exit                         Выйти из чата
""".strip()
    )


async def _handle_slash_command(agent: TermuxAgent, line: str) -> bool:
    """Handle REPL slash command. Returns False to exit REPL."""
    parts = line.strip().split()
    cmd = parts[0].lower()
    args = parts[1:]

    if cmd in ("/exit", "/quit", "/q"):
        return False

    if cmd == "/help":
        _print_help()
        return True

    if cmd == "/status":
        _print(
            f"Сессия: {agent.session.session_id}\n"
            f"Провайдер: {agent.provider_name}\n"
            f"Модель: {agent.model}\n"
            f"Роль: {agent.role}\n"
            f"Режим безопасности: {agent.config.security.mode}\n"
            f"Рабочая папка: {agent.workspace}\n"
            f"Сообщений в истории: {len(agent.session.messages)}",
            style="green",
        )
        return True

    if cmd == "/model":
        if not args:
            _print(f"Текущая модель: {agent.model}")
            if agent.config.favorite_models:
                _print("Избранные модели:")
                for m in agent.config.favorite_models:
                    _print(f"  - {m}")
            return True
        agent.set_model(args[0])
        _print(f"Модель переключена на: {agent.model}", style="green")
        return True

    if cmd == "/provider":
        if not args:
            _print(f"Текущий провайдер: {agent.provider_name}")
            _print("Доступные: " + ", ".join(sorted(agent.config.providers.keys())))
            return True
        new_provider = args[0].lower()
        new_model = args[1] if len(args) > 1 else None
        try:
            await agent.set_provider(new_provider, new_model)
            _print(f"Провайдер: {agent.provider_name} | Модель: {agent.model}", style="green")
        except Exception as exc:
            _print(f"Ошибка смены провайдера: {exc}", style="bold red")
        return True

    if cmd == "/role":
        if not args:
            _print(f"Текущая роль: {agent.role}")
            for tpl in agent.prompts.list_prompts():
                tag = "builtin" if tpl.builtin else "custom"
                _print(f"  - {tpl.name} [{tag}]: {tpl.description}")
            return True
        if agent.set_role(args[0]):
            _print(f"Роль переключена на: {agent.role}", style="green")
        else:
            _print(f"Роль `{args[0]}` не найдена. Используйте `/role` для списка.", style="yellow")
        return True

    if cmd == "/prompt":
        if len(args) >= 3 and args[0].lower() == "add":
            name = args[1]
            text = line.strip().split(None, 3)[3]
            try:
                tpl = agent.prompts.set_custom(name, text)
                _print(f"Промт `{tpl.name}` сохранён. Активируйте через `/role {tpl.name}`.", style="green")
            except ValueError as exc:
                _print(f"Ошибка: {exc}", style="red")
            return True
        if len(args) >= 2 and args[0].lower() == "del":
            ok = agent.prompts.delete_custom(args[1])
            _print("Промт удалён." if ok else "Пользовательский промт не найден.", style="green" if ok else "yellow")
            return True
        _print("Использование: `/prompt add <имя> <текст>` или `/prompt del <имя>`")
        return True

    if cmd == "/session":
        if not args:
            items = agent.sessions.list_sessions()
            _print(f"Текущая сессия: {agent.session.session_id}")
            for s in items:
                _print(f"  - {s['session_id']} (сообщений: {s['messages']}, роль: {s['role']})")
            return True
        agent.switch_session(args[0])
        _print(f"Переключено на сессию: {agent.session.session_id}", style="green")
        return True

    if cmd == "/clear":
        agent.clear_history()
        _print("История текущей сессии очищена.", style="green")
        return True

    if cmd == "/rish":
        rish_cmd = line.strip()[len(parts[0]) :].strip()
        if not rish_cmd:
            _print("Использование: `/rish <команда>` (например, `/rish pm list packages -3`)")
            return True
        ctx = ToolContext(agent.config, agent.security, agent.workspace, confirm_callback=_cli_confirm)
        output = await agent.registry.execute("rish_exec", {"command": rish_cmd}, ctx)
        _print(output)
        return True

    if cmd == "/tools":
        by_cat: dict[str, list[str]] = {}
        for tool in agent.registry.list_tools():
            by_cat.setdefault(tool.category, []).append(f"{tool.name} — {tool.description}")
        for cat, items in by_cat.items():
            _print(f"\n[{cat}]", style="bold cyan")
            for item in items:
                _print(f"  - {item}")
        return True

    _print(f"Неизвестная команда `{cmd}`. Введите `/help`.", style="yellow")
    return True


async def run_repl(config: AgentConfig, session_id: str = "default") -> int:
    agent = TermuxAgent(
        config=config,
        session_id=session_id,
        confirm_callback=_cli_confirm,
        tool_event_callback=_cli_tool_event,
    )
    _print(
        f"Termux AI Agent v{__version__} | {agent.provider_name}/{agent.model} | "
        f"роль: {agent.role} | безопасность: {config.security.mode}",
        style="bold green",
    )
    _print("Введите сообщение или `/help` для списка команд. `/exit` для выхода.\n", style="dim")

    loop = asyncio.get_running_loop()
    try:
        while True:
            try:
                user_input = await loop.run_in_executor(None, lambda: input("Вы > ").strip())
            except (EOFError, KeyboardInterrupt):
                _print("\nВыход.")
                break

            if not user_input:
                continue

            if user_input.startswith("/"):
                keep_running = await _handle_slash_command(agent, user_input)
                if not keep_running:
                    break
                continue

            try:
                res = await agent.run(user_input)
                _print("")
                _print_markdown(res.reply)
                if res.usage.total_tokens:
                    _print(
                        f"\n[{res.provider}/{res.model} | шагов: {res.iterations}, "
                        f"инструментов: {res.tool_calls_count}, токенов: {res.usage.total_tokens}]\n",
                        style="dim",
                    )
                else:
                    _print("")
            except ProviderError as exc:
                _print(f"\nОшибка AI-провайдера: {exc}\n", style="bold red")
            except Exception as exc:
                _print(f"\nНепредвиденная ошибка: {type(exc).__name__}: {exc}\n", style="bold red")
    finally:
        await agent.aclose()
    return 0


async def run_single_prompt(config: AgentConfig, prompt: str, session_id: str = "default") -> int:
    agent = TermuxAgent(
        config=config,
        session_id=session_id,
        confirm_callback=_cli_confirm,
        tool_event_callback=_cli_tool_event,
    )
    try:
        res = await agent.run(prompt)
        _print_markdown(res.reply)
        return 0
    except ProviderError as exc:
        _print(f"Ошибка AI-провайдера: {exc}", style="bold red")
        return 1
    finally:
        await agent.aclose()


def run_init_wizard(config_path: str | None = None) -> int:
    """Interactive setup wizard creating `~/.termux-ai-agent/config.json`."""
    _print(f"=== Мастер настройки Termux AI Agent v{__version__} ===\n", style="bold cyan")
    cfg = load_config(config_path)

    provider = input(f"AI-провайдер [openrouter/openai/ollama/anthropic/gemini] ({cfg.provider}): ").strip().lower()
    if provider in cfg.providers:
        cfg.provider = provider

    pset = cfg.get_provider_settings(cfg.provider)
    if cfg.provider not in ("ollama", "llamacpp"):
        api_key = input(f"API-ключ для {cfg.provider} (Enter — оставить текущее): ").strip()
        if api_key:
            pset.api_key = api_key
    else:
        base_url = input(f"Base URL для {cfg.provider} ({pset.base_url}): ").strip()
        if base_url:
            pset.base_url = base_url

    default_model = pset.default_model or cfg.model
    model = input(f"Модель по умолчанию ({default_model}): ").strip()
    cfg.model = model or default_model

    sec_mode = input(f"Режим безопасности shell [safe/confirm/unrestricted] ({cfg.security.mode}): ").strip().lower()
    if sec_mode in ("safe", "confirm", "unrestricted"):
        cfg.security.mode = sec_mode

    tg_token = input("Telegram Bot Token (Enter — пропустить): ").strip()
    if tg_token:
        cfg.telegram.bot_token = tg_token
        tg_users = input("Разрешённые Telegram User ID через запятую (обязательно для доступа): ").strip()
        if tg_users:
            cfg.telegram.allowed_user_ids = [int(x.strip()) for x in tg_users.split(",") if x.strip().isdigit()]

    saved = cfg.save(config_path)
    _print(f"\nКонфигурация сохранена: {saved}", style="bold green")
    _print("Запуск CLI: `python main.py cli`")
    _print("Запуск Telegram-бота: `python main.py bot`")
    return 0


def run_doctor(config: AgentConfig) -> int:
    """Check environment, API keys, and Termux:API availability."""
    _print(f"=== Диагностика Termux AI Agent v{__version__} ===\n", style="bold cyan")
    is_termux = os.environ.get("PREFIX", "").startswith("/data/data/com.termux")
    _print(f"ОС: {platform.system()} {platform.release()} ({platform.machine()})")
    _print(f"Python: {platform.python_version()}")
    _print(f"Среда Termux: {'да' if is_termux else 'нет'}")
    _print(f"Директория данных: {config.resolved_data_dir}")
    _print(f"Рабочая директория: {config.resolved_workspace}")
    _print(f"Активный провайдер: {config.provider} | Модель: {config.model}")
    _print(f"Режим безопасности: {config.security.mode}")

    pset = config.get_provider_settings(config.provider)
    key_ok = bool(pset.api_key) or config.provider in ("ollama", "llamacpp")
    _print(f"API-ключ ({config.provider}): {'OK' if key_ok else 'НЕ ЗАДАН'}")
    _print(
        f"Telegram Bot: {'токен задан' if config.telegram.bot_token else 'не настроен'} | "
        f"allowed_user_ids: {config.telegram.allowed_user_ids or 'ПУСТО (доступ всем запрещён)'}"
    )

    termux_cmds = [
        "termux-battery-status",
        "termux-clipboard-get",
        "termux-notification",
        "termux-location",
        "termux-camera-photo",
        "termux-sms-list",
    ]
    available = [c for c in termux_cmds if shutil.which(c)]
    _print(f"Termux:API утилиты: {len(available)}/{len(termux_cmds)} доступно")
    if not available:
        _print("  Подсказка: в Termux установите приложение Termux:API из F-Droid и `pkg install termux-api`.")

    rish_bin = find_rish_binary(config.shizuku.rish_path)
    shz_state = (
        f"найден ({rish_bin})"
        if rish_bin
        else "не найден (экспортируйте rish и rish_shizuku.dex из Shizuku в $PREFIX/bin)"
    )
    _print(
        f"Shizuku (rish): {'включён' if config.shizuku.enabled else 'отключён'} | "
        f"бинарник: {shz_state} | RISH_APPLICATION_ID={config.shizuku.application_id}"
    )
    return 0


async def run_list_models(config: AgentConfig, provider_name: str | None) -> int:
    prov = create_provider(config, provider_name)
    try:
        models = await prov.list_models()
    finally:
        await prov.aclose()
    if not models:
        _print("Не удалось получить список моделей с API. Избранные модели из конфигурации:")
        for m in config.favorite_models:
            _print(f"  - {m}")
        return 0
    _print(f"Найдено моделей ({prov.name}): {len(models)}. Первые 40:")
    for m in models[:40]:
        _print(f"  - {m}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="termux-agent",
        description="Termux AI Agent — аналог OpenClaw для Termux (CLI + Telegram бот).",
    )
    parser.add_argument("-c", "--config", help="Путь к файлу config.json")
    parser.add_argument("--provider", help="Переопределить AI-провайдера")
    parser.add_argument("--model", help="Переопределить AI-модель")
    parser.add_argument("--role", help="Роль / системный промт")
    parser.add_argument("--session", default="default", help="ID сессии диалога")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    sub = parser.add_subparsers(dest="command")
    sub.add_parser("cli", help="Запустить интерактивный чат в терминале (по умолчанию)")

    ask_p = sub.add_parser("ask", help="Выполнить одиночный запрос и вывести ответ")
    ask_p.add_argument("prompt", nargs="+", help="Текст запроса")

    sub.add_parser("bot", help="Запустить Telegram-бота")
    sub.add_parser("init", help="Интерактивный мастер первоначальной настройки")
    sub.add_parser("doctor", help="Диагностика окружения, ключей и Termux:API")

    models_p = sub.add_parser("models", help="Показать список моделей провайдера")
    models_p.add_argument("--from-provider", dest="from_provider", help="Имя провайдера")

    sub.add_parser("prompts", help="Показать доступные роли и пользовательские промты")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    command = args.command or "cli"
    if command == "init":
        return run_init_wizard(args.config)

    config = load_config(args.config)
    if args.provider:
        config.provider = args.provider.lower()
    if args.model:
        config.model = args.model
    if args.role:
        config.default_role = args.role

    if command == "doctor":
        return run_doctor(config)
    if command == "prompts":
        pm = PromptManager(config.resolved_data_dir)
        for tpl in pm.list_prompts():
            tag = "builtin" if tpl.builtin else "custom"
            _print(f"- {tpl.name} [{tag}]: {tpl.description}")
        return 0
    if command == "models":
        return asyncio.run(run_list_models(config, args.from_provider))
    if command == "bot":
        from termux_agent.telegram.bot import run_bot

        return asyncio.run(run_bot(config))
    if command == "ask":
        return asyncio.run(run_single_prompt(config, " ".join(args.prompt), session_id=args.session))

    return asyncio.run(run_repl(config, session_id=args.session))


if __name__ == "__main__":
    sys.exit(main())
