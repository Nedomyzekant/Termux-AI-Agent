"""Telegram bot package."""

from termux_agent.telegram.api import TelegramAPI, TelegramAPIError, split_telegram_message
from termux_agent.telegram.bot import TermuxTelegramBot, main, run_bot
from termux_agent.telegram.emojis import EMOJI_CATALOG, build_llm_emoji_guide, em
from termux_agent.telegram.formatting import (
    escape_html,
    render_telegram_html,
    split_telegram_html,
    strip_html_tags,
)

__all__ = [
    "EMOJI_CATALOG",
    "TelegramAPI",
    "TelegramAPIError",
    "TermuxTelegramBot",
    "build_llm_emoji_guide",
    "em",
    "escape_html",
    "main",
    "render_telegram_html",
    "run_bot",
    "split_telegram_html",
    "split_telegram_message",
    "strip_html_tags",
]
