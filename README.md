# Termux AI Agent

Автономный AI-агент для **Termux (Android)** с поддержкой инструментов (tool calling), мультипровайдерного LLM-слоя, **Termux:API**, **Shizuku (`rish`)**, интерактивного CLI и Telegram-бота.

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square)](https://python.org)
[![Termux](https://img.shields.io/badge/Termux-Android-111111?style=flat-square)](https://termux.dev)
[![OpenRouter](https://img.shields.io/badge/OpenRouter-200%2B%20Models-6366F1?style=flat-square)](https://openrouter.ai)
[![Shizuku](https://img.shields.io/badge/Shizuku-rish%20supported-2563EB?style=flat-square)](https://shizuku.rikka.app)
[![License: MIT](https://img.shields.io/badge/License-MIT-22C55E?style=flat-square)](LICENSE)

---

## Содержание

- [Архитектура](#архитектура)
- [Возможности](#возможности)
- [Требования](#требования)
- [Установка](#установка)
- [Конфигурация](#конфигурация)
- [Поддерживаемые провайдеры](#поддерживаемые-провайдеры)
- [Поддержка Shizuku (`rish`)](#поддержка-shizuku-rish)
- [Инструменты агента](#инструменты-агента)
- [Кастомные промты и роли](#кастомные-промты-и-роли)
- [Telegram-бот](#telegram-бот)
- [Безопасность](#безопасность)
- [Примеры использования](#примеры-использования)
- [Диагностика и решение проблем](#диагностика-и-решение-проблем)
- [Лицензия](#лицензия)

---

## Архитектура

```mermaid
flowchart LR
    CLI["CLI / REPL"] --> Core["TermuxAgent (Tool-Calling Loop)"]
    TG["Telegram Bot"] --> Core
    Core --> Providers["LLM Providers\n(OpenRouter / OpenAI / Ollama / Anthropic / Gemini)"]
    Core --> Sessions["Session Store\n(JSON)"]
    Core --> Prompts["Prompt Manager\n(Roles & Custom Prompts)"]
    Core --> Security["Security Policy\n(safe / confirm / unrestricted)"]
    Security --> Tools["Tool Registry\n(FS / Shell / Network / Termux:API / Shizuku rish)"]
```

Единственная обязательная внешняя зависимость — pure-Python библиотека `httpx`. Благодаря отсутствию расширений на Rust/C установка в Termux занимает несколько секунд и не требует компилятора.

---

## Возможности

- **AI-провайдеры:** OpenRouter (200+ моделей), OpenAI, локальные Ollama / `llama.cpp`, любой OpenAI-совместимый endpoint, а также нативные клиенты Anthropic Messages API и Google Gemini API.
- **Агентный цикл:** автоматический вызов инструментов в несколько шагов, сохранение и переключение сессий, смена модели, провайдера и роли без перезапуска.
- **Файловая система:** чтение, запись, точечное редактирование, поиск по `glob` и регулярным выражениям, метаданные + MD5/SHA256, копирование/перемещение/удаление, работа с `.zip` и `.tar.gz`.
- **Терминал и мониторинг:** выполнение shell-команд с таймаутом и политикой безопасности, проверка CPU/RAM/диска/uptime и списка процессов.
- **Termux:API:** батарея, буфер обмена, системные уведомления, toast, вибрация, GPS, камера, SMS, контакты, Wi-Fi, TTS и сенсоры.
- **Shizuku (`rish`):** выполнение ADB-уровня команд без root — управление пакетами (`pm`, `am`), чтение и изменение системных настроек (`settings`), эмуляция ввода (`input`), снятие скриншотов (`screencap`) и произвольные команды `rish -c`.
- **Telegram-бот:** удалённое управление устройством, строгий белый список `user_id`, инлайн-меню, интерактивное подтверждение опасных команд кнопками, приём и отправка файлов, распознавание голосовых через Whisper API.

---

## Требования

**Обязательные:**
- Android 7.0+ и **Termux** из [F-Droid](https://f-droid.org/packages/com.termux/) (сборка из Google Play устарела) — либо Linux / macOS / Windows
- Python 3.10+

**Опциональные:**
- **Termux:API** (приложение из F-Droid + `pkg install termux-api`) — для доступа к аппаратным функциям Android
- **Shizuku** — для привилегированных команд через `rish` без root
- API-ключ выбранного провайдера (OpenRouter / OpenAI / Anthropic / Gemini) или локальный Ollama
- Токен Telegram-бота от `@BotFather`

---

## Установка

### Быстрая установка в Termux

```bash
pkg update && pkg install -y git python
git clone https://github.com/Nedomyzekant/Termux-AI-Agent.git
cd Termux-AI-Agent
chmod +x install.sh
./install.sh
```

Скрипт `install.sh` установит зависимости Termux, создаст виртуальное окружение `.venv`, поставит пакеты из `requirements.txt`, подготовит `.env`, создаст симлинки `termux-agent` и `termux-agent-bot` в `$PREFIX/bin` (для запуска из любой папки) и запустит проверку `python main.py doctor`.

После установки можно сразу запускать из любой директории:

```bash
termux-agent init    # первоначальная настройка
termux-agent         # интерактивный чат
termux-agent bot     # Telegram-бот
```

### Ручная установка (Termux / Linux / Windows)

```bash
git clone https://github.com/Nedomyzekant/Termux-AI-Agent.git
cd Termux-AI-Agent
python3 -m venv .venv
source .venv/bin/activate   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
```

Чтобы дать агенту доступ к пользовательским файлам Android (`/sdcard`):

```bash
termux-setup-storage
```

---

## Конфигурация

Настройки загружаются с приоритетом: **переменные окружения / `.env` > `config.json` > значения по умолчанию**.

### Интерактивный мастер

```bash
python main.py init
```

Конфигурация сохраняется в `~/.termux-ai-agent/config.json` с правами `0600`.

### Настройка через `.env`

Скопируйте `.env.example` в `.env` и укажите нужные параметры:

```env
AI_PROVIDER=openrouter
AI_MODEL=openai/gpt-4o-mini
OPENROUTER_API_KEY=sk-or-v1-...

TELEGRAM_BOT_TOKEN=123456:ABC-DEF...
TELEGRAM_ALLOWED_USERS=123456789

SECURITY_MODE=confirm

# Shizuku (опционально)
SHIZUKU_ENABLED=true
SHIZUKU_RISH_PATH=
RISH_APPLICATION_ID=com.termux
```

Полный шаблон JSON-конфигурации находится в [`config.example.json`](config.example.json).

---

## Поддерживаемые провайдеры

| Провайдер | `AI_PROVIDER` | Пример `AI_MODEL` | API / Базовый URL |
| --- | --- | --- | --- |
| OpenRouter | `openrouter` | `openai/gpt-4o-mini`, `anthropic/claude-3.5-sonnet` | `https://openrouter.ai/api/v1` |
| OpenAI | `openai` | `gpt-4o-mini`, `gpt-4o` | `https://api.openai.com/v1` |
| Anthropic | `anthropic` | `claude-3-5-sonnet-latest` | `https://api.anthropic.com/v1` |
| Google Gemini | `gemini` | `gemini-2.0-flash` | `https://generativelanguage.googleapis.com/v1beta` |
| Ollama | `ollama` | `llama3.2`, `qwen2.5-coder` | `http://127.0.0.1:11434/v1` |
| llama.cpp | `llamacpp` | `local-model` | `http://127.0.0.1:8080/v1` |
| Custom | `custom` | любая модель | задаётся через `CUSTOM_BASE_URL` |

Получить список доступных моделей активного провайдера:

```bash
python main.py models
```

---

## Поддержка Shizuku (`rish`)

Агент умеет работать с **Shizuku** напрямую через `rish -c`, что открывает привилегии ADB-shell (`uid=2000`) без root-прав.

### Настройка `rish` в Termux

1. Запустите службу **Shizuku** в приложении Shizuku (через беспроводную отладку или ADB).
2. Откройте в Shizuku раздел **Use Shizuku in terminal apps** и нажмите **Export files** (`rish` и `rish_shizuku.dex`).
3. Поместите оба файла в `$PREFIX/bin` (или `~/rish`) и выдайте права на запуск:

```bash
cp /sdcard/Download/rish /sdcard/Download/rish_shizuku.dex "$PREFIX/bin/"
chmod +x "$PREFIX/bin/rish"
```

4. Убедитесь, что `python main.py doctor` видит бинарник `rish`. Переменная `RISH_APPLICATION_ID=com.termux` подставляется агентом автоматически (можно переопределить в `.env` или `config.json`).

### Безопасность `rish`

- Read-only команды (`id`, `getprop`, `dumpsys`, `pm list`, `pm path`, `settings get/list`, `wm size/density`) выполняются сразу в режимах `safe` и `confirm`.
- Изменяющие команды (`am force-stop`, `pm disable-user`, `settings put`, `input tap/swipe/text`, произвольные `rish_exec`) блокируются в режиме `safe` и запрашивают явное подтверждение пользователя в режиме `confirm` (в терминале или кнопками в Telegram).
- Катастрофические паттерны (`rm -rf /`, `dd`, `mkfs` и т.д.) заблокированы во всех режимах.

Прямой вызов из CLI или Telegram:

```text
/rish pm list packages -3
```

---

## Инструменты агента

| Категория | Инструменты |
| --- | --- |
| Файлы | `read_file`, `write_file`, `edit_file`, `list_dir`, `search_files`, `file_info`, `manage_file`, `archive_files` |
| Система | `run_shell`, `system_info`, `list_processes` |
| Termux:API | `termux_battery_status`, `termux_clipboard`, `termux_notification`, `termux_toast`, `termux_vibrate`, `termux_location`, `termux_camera_photo`, `termux_sms_list`, `termux_sms_send`, `termux_contacts`, `termux_wifi_info`, `termux_tts_speak`, `termux_sensor` |
| Shizuku (`rish`) | `shizuku_status`, `rish_exec`, `shizuku_packages`, `shizuku_settings`, `shizuku_input`, `shizuku_screencap` |
| Сеть | `http_request`, `fetch_webpage`, `download_file` |

Посмотреть список всех инструментов в чате: `/tools`.

---

## Кастомные промты и роли

Встроенные роли: `assistant`, `coder`, `sysadmin`, `analyst`, `termux`.

Управление ролями и пользовательскими промтами (работает одинаково в CLI и Telegram):

```text
/role sysadmin
/prompt add reviewer Проводи строгий code review: ищи баги, гонки и проблемы безопасности.
/role reviewer
/prompt del reviewer
```

Пользовательские промты хранятся в `~/.termux-ai-agent/prompts.json`.

---

## Telegram-бот

1. Получите токен бота у `@BotFather` и укажите его в `TELEGRAM_BOT_TOKEN`.
2. Узнайте свой числовой ID (отправьте боту `/id`) и добавьте его в `TELEGRAM_ALLOWED_USERS`.
3. Запустите бота:

```bash
python main.py bot
```

| Команда | Назначение |
| --- | --- |
| `/start`, `/menu` | Инлайн-меню (статус, батарея, модели, роли, очистка чата) |
| `/status` | Текущие настройки агента и состояние устройства |
| `/model [имя]` | Выбор модели кнопками или ввод вручную |
| `/provider [имя] [модель]` | Смена AI-провайдера на лету |
| `/role [имя]` | Смена роли / системного промта |
| `/prompt add <имя> <текст>` | Сохранение собственного промта (`/prompt del <имя>` — удаление) |
| `/shell <команда>` | Прямой запуск команды через политику безопасности |
| `/rish <команда>` | Прямой запуск команды через Shizuku (`rish -c`) |
| `/sendfile <путь>` | Отправка файла или фото с устройства в Telegram |
| `/clear` | Очистка истории текущего чата |
| `/id` | Показать ваш Telegram User ID |

Голосовые сообщения автоматически расшифровываются, если задан `WHISPER_API_KEY` (или `OPENAI_API_KEY`).

---

## Безопасность

| Режим `SECURITY_MODE` | Поведение |
| --- | --- |
| `safe` | Разрешены только команды из белого списка `allow_commands` и read-only команды `rish`. Всё остальное блокируется. |
| `confirm` *(по умолчанию)* | Безопасные команды выполняются сразу; остальные shell/rish команды, удаление файлов и отправка SMS требуют явного подтверждения (`[y/N]` в CLI или кнопки в Telegram). |
| `unrestricted` | Выполнение без подтверждений; чёрный список катастрофических команд (`deny_patterns`) остаётся активным. |

Дополнительные меры:
- **Изоляция путей:** параметр `security.allowed_paths` в `config.json` позволяет ограничить файловые операции конкретными директориями.
- **Закрытый доступ по умолчанию в Telegram:** если `TELEGRAM_ALLOWED_USERS` пуст, бот не принимает команды ни от кого.

---

## Примеры использования

Интерактивный чат в терминале:

```bash
python main.py cli
```

Одиночный запрос:

```bash
python main.py ask "Проверь статус Shizuku и покажи 10 последних установленных пользовательских приложений"
```

Запуск с локальной моделью Ollama и ролью `coder`:

```bash
python main.py --provider ollama --model qwen2.5-coder --role coder cli
```

Запуск модульных тестов:

```bash
python -m unittest discover -s tests -v
```

---

## Диагностика и решение проблем

Запустите встроенную диагностику:

```bash
python main.py doctor
```

Частые проблемы:
- **`rish` не найден:** проверьте, что оба файла (`rish` и `rish_shizuku.dex`) скопированы в одну папку (например, `$PREFIX/bin`), и для `rish` установлен бит исполнения (`chmod +x`).
- **Shizuku не отвечает:** откройте приложение Shizuku, убедитесь, что служба запущена и Termux разрешён в списке приложений.
- **`termux-*` не найден:** установите приложение **Termux:API** из F-Droid (той же подписи, что и Termux) и выполните `pkg install termux-api`.
- **Бот останавливается при блокировке экрана:** запустите `termux-wake-lock` перед `python main.py bot` и отключите оптимизацию батареи для Termux в настройках Android.

---

## Лицензия

Распространяется под лицензией [MIT](LICENSE).
