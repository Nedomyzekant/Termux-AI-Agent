# Termux AI Agent

Autonomous AI agent for **Termux (Android)** featuring iterative tool calling, multi-provider LLM support, **Termux:API**, **Shizuku (`rish`)**, an interactive CLI, and an HTML-formatted Telegram bot with live tool execution progress.

[![Status: Raw Beta](https://img.shields.io/badge/Status-Raw%20Beta-EF4444?style=flat-square)](https://github.com/Nedomyzekant/Termux-AI-Agent)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square)](https://python.org)
[![Termux](https://img.shields.io/badge/Termux-Android-111111?style=flat-square)](https://termux.dev)
[![OpenRouter](https://img.shields.io/badge/OpenRouter-200%2B%20Models-6366F1?style=flat-square)](https://openrouter.ai)
[![Shizuku](https://img.shields.io/badge/Shizuku-rish%20supported-2563EB?style=flat-square)](https://shizuku.rikka.app)
[![License: MIT](https://img.shields.io/badge/License-MIT-22C55E?style=flat-square)](LICENSE)

> [!WARNING]
> **Early / Raw Beta:** This project is under active early development. APIs, configuration formats, CLI flags, and Telegram bot behavior may change without notice, and some edge cases on different Android/Termux setups are not yet battle-tested. Use `SECURITY_MODE=confirm` or `safe` when testing.

---

## Contents

- [Architecture](#architecture)
- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Supported Providers](#supported-providers)
- [Shizuku (`rish`) Support](#shizuku-rish-support)
- [Agent Tools](#agent-tools)
- [Custom Prompts and Roles](#custom-prompts-and-roles)
- [Telegram Bot](#telegram-bot)
- [Security](#security)
- [Usage Examples](#usage-examples)
- [Diagnostics and Troubleshooting](#diagnostics-and-troubleshooting)
- [License](#license)

---

## Architecture

```mermaid
flowchart LR
    CLI["CLI / REPL"] --> Core["TermuxAgent (Tool-Calling Loop)"]
    TG["Telegram Bot\n(HTML + Live Progress + Custom Emoji)"] --> Core
    Core --> Providers["LLM Providers\n(OpenRouter / OpenAI / Ollama / Anthropic / Gemini)"]
    Core --> Sessions["Session Store\n(JSON)"]
    Core --> Prompts["Prompt Manager\n(Roles & Custom Prompts)"]
    Core --> Security["Security Policy\n(safe / confirm / unrestricted)"]
    Security --> Tools["Tool Registry\n(FS / Shell / Network / Termux:API / Shizuku rish)"]
```

The only required external dependency is pure-Python `httpx`. Because there are no Rust or C extensions to compile, installation in Termux finishes in seconds.

---

## Features

- **Multi-Provider AI:** OpenRouter (200+ models), OpenAI, local Ollama / `llama.cpp`, any OpenAI-compatible `base_url`, plus native Anthropic Messages API and Google Gemini API clients.
- **Autonomous Tool-Calling Loop:** multi-step tool execution, persistent JSON sessions, and live model/provider/role switching without restart.
- **Filesystem Tools:** read, write, targeted edit, directory listing, filename glob and regex content search, metadata with MD5/SHA256 hashes, copy/move/delete, and `.zip` / `.tar.gz` archiving.
- **Terminal & Monitoring:** shell command execution with timeouts and security enforcement, CPU/RAM/disk/uptime inspection, and process listing.
- **Termux:API:** battery, clipboard, notifications, toast, vibration, GPS, camera, SMS, contacts, Wi-Fi, TTS, and hardware sensors.
- **Shizuku (`rish`):** rootless ADB-level Android privileges — package management (`pm`, `am`), system/secure/global settings (`settings`), input simulation (`input`), screenshots (`screencap`), and arbitrary `rish -c` commands.
- **Telegram Bot:** HTML-rendered responses (with automatic Markdown-to-HTML conversion and tag balancing), live editable tool-progress cards, interactive inline dashboard, custom `<tg-emoji>` icon catalog, Allow/Deny confirmation buttons, file/photo transfers, and Whisper voice transcription.

---

## Requirements

**Required:**
- Android 7.0+ with **Termux** from [F-Droid](https://f-droid.org/packages/com.termux/) (Play Store builds are deprecated) — or Linux / macOS / Windows
- Python 3.10+

**Optional:**
- **Termux:API** (F-Droid app + `pkg install termux-api`) for Android hardware integrations
- **Shizuku** for privileged `rish` commands without root
- API key for your chosen LLM provider (or a local Ollama / `llama.cpp` server)
- Telegram bot token from `@BotFather`

---

## Installation

### Quick Install in Termux

```bash
pkg update && pkg install -y git python
git clone https://github.com/Nedomyzekant/Termux-AI-Agent.git ~/Termux-AI-Agent
cd ~/Termux-AI-Agent
chmod +x install.sh
./install.sh
```

`install.sh` installs any missing packages, creates `.venv`, installs dependencies, prepares `.env`, registers global symlinks (`termux-agent` and `termux-agent-bot` in `$PREFIX/bin`), and runs `doctor`.

Once installed, run from any directory:

```bash
termux-agent init    # interactive setup wizard
termux-agent         # launch interactive CLI
termux-agent bot     # launch Telegram bot
```

### Manual Install (Termux / Linux / Windows)

```bash
git clone https://github.com/Nedomyzekant/Termux-AI-Agent.git
cd Termux-AI-Agent
python3 -m venv .venv
source .venv/bin/activate   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
```

Grant access to Android shared storage (`/sdcard`):

```bash
termux-setup-storage
```

---

## Configuration

Settings resolve in order of precedence: **environment variables / `.env` > `config.json` > built-in defaults**.

### Interactive Wizard

```bash
termux-agent init
```

Saves `~/.termux-ai-agent/config.json` with `0600` permissions.

### Environment Variables (`.env`)

Copy `.env.example` to `.env` and fill in your credentials:

```env
AI_PROVIDER=openrouter
AI_MODEL=openai/gpt-4o-mini
OPENROUTER_API_KEY=sk-or-v1-...

TELEGRAM_BOT_TOKEN=123456:ABC-DEF...
TELEGRAM_ALLOWED_USERS=123456789
TELEGRAM_CUSTOM_EMOJI=true

SECURITY_MODE=confirm

# Shizuku (optional)
SHIZUKU_ENABLED=true
SHIZUKU_RISH_PATH=
RISH_APPLICATION_ID=com.termux
```

See [`config.example.json`](config.example.json) for the full JSON configuration schema.

---

## Supported Providers

| Provider | `AI_PROVIDER` | Example `AI_MODEL` | Endpoint |
| --- | --- | --- | --- |
| OpenRouter | `openrouter` | `openai/gpt-4o-mini`, `anthropic/claude-3.5-sonnet` | `https://openrouter.ai/api/v1` |
| OpenAI | `openai` | `gpt-4o-mini`, `gpt-4o` | `https://api.openai.com/v1` |
| Anthropic | `anthropic` | `claude-3-5-sonnet-latest` | `https://api.anthropic.com/v1` |
| Google Gemini | `gemini` | `gemini-2.0-flash` | `https://generativelanguage.googleapis.com/v1beta` |
| Ollama | `ollama` | `llama3.2`, `qwen2.5-coder` | `http://127.0.0.1:11434/v1` |
| llama.cpp | `llamacpp` | `local-model` | `http://127.0.0.1:8080/v1` |
| Custom | `custom` | any model ID | configured via `CUSTOM_BASE_URL` |

List live models for the active provider:

```bash
termux-agent models
```

---

## Shizuku (`rish`) Support

Termux AI Agent integrates directly with **Shizuku** via `rish -c`, providing ADB shell privileges (`uid=2000`) without root.

### Setup in Termux

1. Start the **Shizuku** service in the Shizuku app (Wireless Debugging or ADB).
2. Open **Use Shizuku in terminal apps** -> **Export files** (`rish` and `rish_shizuku.dex`).
3. Copy both files to `$PREFIX/bin` (or `~/rish`) and make `rish` executable:

```bash
cp /sdcard/Download/rish /sdcard/Download/rish_shizuku.dex "$PREFIX/bin/"
chmod +x "$PREFIX/bin/rish"
```

4. Run `termux-agent doctor` to verify detection. `RISH_APPLICATION_ID=com.termux` is injected automatically.

### `rish` Safety Rules

- Read-only inspection commands (`id`, `getprop`, `dumpsys`, `pm list`, `pm path`, `settings get/list`, `wm size/density`) execute immediately in `safe` and `confirm` modes.
- Mutating commands (`am force-stop`, `pm disable-user`, `settings put`, `input tap/swipe/text`, arbitrary `rish_exec`) are blocked in `safe` mode and prompt for confirmation in `confirm` mode.
- Catastrophic denylist patterns (`rm -rf /`, `dd`, `mkfs`, etc.) are blocked in all modes.

Direct execution in CLI or Telegram:

```text
/rish pm list packages -3
```

---

## Agent Tools

| Category | Tools |
| --- | --- |
| Filesystem | `read_file`, `write_file`, `edit_file`, `list_dir`, `search_files`, `file_info`, `manage_file`, `archive_files` |
| System | `run_shell`, `system_info`, `list_processes` |
| Termux:API | `termux_battery_status`, `termux_clipboard`, `termux_notification`, `termux_toast`, `termux_vibrate`, `termux_location`, `termux_camera_photo`, `termux_sms_list`, `termux_sms_send`, `termux_contacts`, `termux_wifi_info`, `termux_tts_speak`, `termux_sensor` |
| Shizuku (`rish`) | `shizuku_status`, `rish_exec`, `shizuku_packages`, `shizuku_settings`, `shizuku_input`, `shizuku_screencap` |
| Network | `http_request`, `fetch_webpage`, `download_file` |

List all tools interactively with `/tools`.

---

## Custom Prompts and Roles

Built-in roles: `assistant`, `coder`, `sysadmin`, `analyst`, `termux`.

Manage roles and custom prompts in both CLI and Telegram:

```text
/role coder
/prompt add reviewer Perform strict code reviews focusing on correctness, concurrency, and security.
/role reviewer
/prompt del reviewer
```

Custom prompts are stored in `~/.termux-ai-agent/prompts.json`.

---

## Telegram Bot

1. Create a bot via `@BotFather` and set `TELEGRAM_BOT_TOKEN`.
2. Send `/id` to your bot to retrieve your numeric user ID, then add it to `TELEGRAM_ALLOWED_USERS`.
3. Launch the bot:

```bash
termux-agent bot
```

### Formatting and Custom Emojis

- All bot UI messages and AI responses use **Telegram HTML** (`parse_mode="HTML"`).
- Any Markdown emitted by an LLM is automatically converted to valid Telegram HTML (`<b>`, `<i>`, `<code>`, `<pre>`, `<blockquote>`, `<a>`), with HTML tag balancing and safe 4096-character chunking.
- A curated catalog of custom `<tg-emoji>` icons ([`emojis.py`](termux_agent/telegram/emojis.py)) powers the bot UI and is exposed to the AI in Telegram mode. Set `TELEGRAM_CUSTOM_EMOJI=false` to fall back to standard glyphs.
- While the agent runs tools, a **live status card** updates in place with each tool call and then turns into the final response with a compact model/token footer.

### Bot Commands

| Command | Description |
| --- | --- |
| `/start`, `/menu` | Interactive control dashboard (Status, Battery, Shizuku, Models, Roles, Security, Tools, Clear) |
| `/status` | Agent, system, and Shizuku diagnostics |
| `/model [name]` | Switch model via inline buttons or argument |
| `/provider [name] [model]` | Switch AI provider at runtime |
| `/role [name]` | Switch active role / system prompt |
| `/prompt add <name> <text>` | Save a custom system prompt (`/prompt del <name>` to delete) |
| `/tools` | Collapsible list of all registered tools |
| `/shell <command>` | Run a shell command through the security policy |
| `/rish <command>` | Run a privileged Shizuku command (`rish -c`) |
| `/sendfile <path>` | Send a local file or photo from the device to chat |
| `/clear` | Clear conversation history |
| `/id` | Display your Telegram User ID |

Voice notes are transcribed automatically when `WHISPER_API_KEY` (or `OPENAI_API_KEY`) is configured.

---

## Security

| `SECURITY_MODE` | Behavior |
| --- | --- |
| `safe` | Permits only allowlisted shell commands and read-only `rish` commands. Everything else is denied. |
| `confirm` *(default)* | Safe commands run immediately; other shell/`rish` commands, file deletions, and SMS sending require explicit confirmation (`[y/N]` in CLI or Allow/Deny buttons in Telegram). |
| `unrestricted` | Runs without confirmation prompts while still enforcing the catastrophic denylist (`deny_patterns`). |

Additional protections:
- **Path sandboxing:** set `security.allowed_paths` in `config.json` to restrict filesystem access to specific directories.
- **Deny-by-default Telegram access:** if `TELEGRAM_ALLOWED_USERS` is empty, the bot rejects all incoming requests.

---

## Usage Examples

Start interactive REPL in the current directory:

```bash
termux-agent
```

One-shot query:

```bash
termux-agent ask "Check Shizuku status and list installed third-party packages"
```

Run with local Ollama and the `coder` role:

```bash
termux-agent --provider ollama --model qwen2.5-coder --role coder
```

Run the test suite:

```bash
python -m unittest discover -s tests -v
```

---

## Diagnostics and Troubleshooting

```bash
termux-agent doctor
```

Common fixes:
- **`rish` not found:** place both `rish` and `rish_shizuku.dex` in the same directory (such as `$PREFIX/bin`) and run `chmod +x "$PREFIX/bin/rish"`.
- **Shizuku not responding:** open the Shizuku app, confirm the service is active, and authorize Termux.
- **`termux-*` not found:** install **Termux:API** from F-Droid (matching Termux's signing key) and run `pkg install termux-api`.
- **Bot pauses when screen locks:** run `termux-wake-lock` before starting `termux-agent bot` and disable Android battery optimization for Termux.

---

## License

Released under the [MIT License](LICENSE).
