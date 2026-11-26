# 🤖 Termux AI Agent - Полный AI-ассистент для Termux

> **Аналог OpenClaw для Termux** с поддержкой OpenRouter, OpenAI-совместимых API, Anthropic, Gemini, кастомных промтов, инструментов для файлов/shell/Termux:API и Telegram-бота.

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://python.org)
[![Termux](https://img.shields.io/badge/Termux-Android-green.svg)](https://termux.com)
[![OpenRouter](https://img.shields.io/badge/OpenRouter-200%2B%20Models-orange.svg)](https://openrouter.ai)
[![Telegram](https://img.shields.io/badge/Telegram-Bot-blue.svg)](https://core.telegram.org/bots)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 📋 Оглавление

- [Возможности](#-возможности)
- [Требования](#-требования)
- [Установка](#-установка)
- [Конфигурация](#-конфигурация)
- [Поддерживаемые AI модели](#-поддерживаемые-ai-модели)
- [Кастомные промты](#-кастомные-промты)
- [Telegram бот](#-telegram-бот)
- [API и инструменты](#-api-и-инструменты)
- [Примеры использования](#-примеры-использования)
- [Безопасность](#-безопасность)
- [Устранение проблем](#-устранение-проблем)
- [Лицензия](#-лицензия)

---

## 🚀 Возможности

### 🔥 **AI интеграция**
- ✅ **OpenRouter** — 200+ моделей через единый API
- ✅ **OpenAI** — GPT-4o / GPT-4o-mini / o-серия
- ✅ **Anthropic Claude** — нативный Messages API с tool calling
- ✅ **Google Gemini** — нативный `generateContent` API с function calling
- ✅ **Локальные модели** — Ollama, `llama.cpp` и любой OpenAI-совместимый `base_url`
- ✅ **Минимум зависимостей** — только pure-Python `httpx`, быстрая установка на Termux без компиляции Rust/C

### 📝 **Кастомные промты и сессии**
- ✅ **Встроенные роли** — `assistant`, `coder`, `sysadmin`, `analyst`, `termux`
- ✅ **Пользовательские промты** — создание, сохранение и удаление прямо из CLI или Telegram
- ✅ **Постоянная история** — сохранение и переключение сессий (`~/.termux-ai-agent/sessions/`)
- ✅ **Переключение моделей и провайдеров** — на лету без перезапуска

### 📁 **Файловая система**
- ✅ **Чтение / запись / точечное редактирование** — любые доступные файлы в Termux и `/sdcard`
- ✅ **Поиск файлов** — по имени (`glob`) и содержимому (regex)
- ✅ **Управление** — копирование, перемещение, удаление (с подтверждением)
- ✅ **Архивация** — создание и распаковка `.zip` и `.tar.gz`
- ✅ **Метаданные** — размер, дата изменения, хэши MD5 и SHA256

### ⚡ **Системные команды и мониторинг**
- ✅ **Shell команды** — выполнение в терминале с таймаутом и обрезкой вывода
- ✅ **Безопасность** — режимы `safe`, `confirm` и `unrestricted`, белый список команд и чёрный список опасных паттернов
- ✅ **Мониторинг** — CPU, RAM, диск, uptime, список процессов

### 📱 **Termux API**
- ✅ **Батарея** — заряд, температура, статус (`termux-battery-status`)
- ✅ **Буфер обмена** — чтение и запись (`termux-clipboard-get/set`)
- ✅ **Уведомления, toast и вибрация**
- ✅ **Камера** — фото с основной или фронтальной камеры
- ✅ **GPS** — координаты и статус местоположения
- ✅ **SMS и контакты** — чтение SMS/контактов, отправка SMS с подтверждением
- ✅ **Wi-Fi, сенсоры, озвучка текста (TTS)**

### 🌐 **Интернет и сеть**
- ✅ **HTTP / REST запросы** — GET, POST, PUT, PATCH, DELETE
- ✅ **Парсинг веб-страниц** — очистка HTML в читаемый текст
- ✅ **Скачивание файлов** — с лимитом безопасности

### 🤖 **Telegram бот**
- ✅ **Белый список пользователей** — доступ только по `TELEGRAM_ALLOWED_USERS`
- ✅ **Инлайн-клавиатура** — статус, батарея, выбор модели, выбор роли, очистка чата
- ✅ **Интерактивные подтверждения** — кнопки «Разрешить / Отклонить» для опасных команд
- ✅ **Голосовые сообщения** — распознавание через Whisper API
- ✅ **Файлы и фото** — приём файлов от пользователя и отправка файлов с устройства (`/sendfile`)
- ✅ **Прямой shell** — команда `/shell` через политику безопасности

---

## 📱 Требования

### Минимальные
- **Android 7.0+** (или Linux / macOS / Windows для локального запуска и разработки)
- **Termux** из [F-Droid](https://f-droid.org/packages/com.termux/) (НЕ из Play Market!)
- **Python 3.10+**
- **1 GB RAM** (рекомендуется 2+ GB)

### Опционально
- **Termux:API** (приложение из F-Droid + `pkg install termux-api`) — для доступа к камере, GPS, SMS, батарее и буферу обмена
- **OpenRouter API ключ** (или ключ OpenAI / Anthropic / Gemini, либо локальный Ollama)
- **Токен Telegram-бота** от `@BotFather`

---

## 📦 Установка

### Быстрая установка в Termux

```bash
pkg update && pkg install -y git python
git clone https://github.com/Nedomyzekant/Termux-AI-Agent.git
cd Termux-AI-Agent
chmod +x install.sh
./install.sh
```

Скрипт `install.sh` установит пакеты, создаст виртуальное окружение `.venv`, поставит зависимости (`httpx`), скопирует `.env.example` → `.env` и запустит диагностику `doctor`.

### Ручная установка (Termux / Linux / Windows)

```bash
git clone https://github.com/Nedomyzekant/Termux-AI-Agent.git
cd Termux-AI-Agent
python3 -m venv .venv
source .venv/bin/activate   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
```

### Доступ к файлам Android (`/sdcard`)

```bash
termux-setup-storage
```

---

## ⚙️ Конфигурация

Поддерживаются два удобных способа настройки (переменные окружения и `.env` имеют приоритет над `config.json`):

### 1. Интерактивный мастер (проще всего)

```bash
python main.py init
```

Мастер создаст `~/.termux-ai-agent/config.json` с правами `0600`.

### 2. Через `.env`

Скопируйте `.env.example` в `.env` и заполните нужные ключи:

```env
AI_PROVIDER=openrouter
AI_MODEL=openai/gpt-4o-mini
OPENROUTER_API_KEY=sk-or-v1-...

TELEGRAM_BOT_TOKEN=123456:ABC-DEF...
TELEGRAM_ALLOWED_USERS=123456789

SECURITY_MODE=confirm
```

Полный пример расширенной JSON-конфигурации находится в [`config.example.json`](config.example.json).

### Проверка конфигурации

```bash
python main.py doctor
```

---

## 🧠 Поддерживаемые AI модели

| Провайдер | `AI_PROVIDER` | Пример модели (`AI_MODEL`) | Примечание |
| --- | --- | --- | --- |
| OpenRouter | `openrouter` | `openai/gpt-4o-mini`, `anthropic/claude-3.5-sonnet`, `meta-llama/llama-3.3-70b-instruct:free` | 200+ моделей по одному ключу |
| OpenAI | `openai` | `gpt-4o-mini`, `gpt-4o` | Официальный API |
| Anthropic | `anthropic` | `claude-3-5-sonnet-latest` | Нативный Messages API |
| Google Gemini | `gemini` | `gemini-2.0-flash` | Нативный `generateContent` API |
| Ollama | `ollama` | `llama3.2`, `qwen2.5-coder` | Локально (`http://127.0.0.1:11434/v1`) |
| llama.cpp | `llamacpp` | `local-model` | Локальный `llama-server` (`http://127.0.0.1:8080/v1`) |
| Custom | `custom` | любая | Любой OpenAI-совместимый endpoint (`CUSTOM_BASE_URL`) |

Посмотреть список доступных моделей провайдера:

```bash
python main.py models
```

---

## 📝 Кастомные промты

Встроенные роли:
- `assistant` — универсальный помощник
- `coder` — разработчик (код, отладка, тесты)
- `sysadmin` — системный администратор Termux/Linux
- `analyst` — работа с логами, таблицами и веб-данными
- `termux` — автоматизация Android через Termux:API

Управление в CLI или Telegram:

```text
/role coder
/prompt add translator Ты профессиональный технический переводчик. Переводи тексты на русский.
/role translator
/prompt del translator
```

Пользовательские промты сохраняются в `~/.termux-ai-agent/prompts.json`.

---

## 🤖 Telegram бот

1. Создайте бота через `@BotFather` и получите `TELEGRAM_BOT_TOKEN`.
2. Узнайте свой числовой User ID (можно отправить боту `/id` — он ответит вашим ID, даже пока доступ закрыт).
3. Укажите `TELEGRAM_ALLOWED_USERS=<ваш_id>` в `.env` или `config.json`.
4. Запустите бота:

```bash
python main.py bot
```

### Команды бота
- `/start`, `/menu` — приветствие и инлайн-меню (Статус, Батарея, Модели, Роли, Очистить)
- `/status` — состояние агента и устройства
- `/model [имя]` — выбрать модель из кнопок или задать вручную
- `/provider [имя] [модель]` — сменить провайдера
- `/role [имя]` — сменить системную роль
- `/prompt add <имя> <текст>` / `/prompt del <имя>` — управление своими промтами
- `/shell <команда>` — выполнить shell-команду с проверкой безопасности
- `/sendfile <путь>` — отправить файл с телефона в Telegram-чат
- `/clear` — очистить историю диалога
- `/id` — показать ваш Telegram User ID

Для распознавания голосовых сообщений задайте `WHISPER_API_KEY` (или `OPENAI_API_KEY`) и при необходимости `WHISPER_BASE_URL` (поддерживаются OpenAI, Groq и другие совместимые `/audio/transcriptions` API).

---

## 🛠 API и инструменты

Агент использует цикл вызова инструментов (tool calling) и автоматически выбирает нужные инструменты:

- **Файлы:** `read_file`, `write_file`, `edit_file`, `list_dir`, `search_files`, `file_info`, `manage_file`, `archive_files`
- **Система:** `run_shell`, `system_info`, `list_processes`
- **Termux:API:** `termux_battery_status`, `termux_clipboard`, `termux_notification`, `termux_toast`, `termux_vibrate`, `termux_location`, `termux_camera_photo`, `termux_sms_list`, `termux_sms_send`, `termux_contacts`, `termux_wifi_info`, `termux_tts_speak`, `termux_sensor`
- **Сеть:** `http_request`, `fetch_webpage`, `download_file`

Список всех инструментов в CLI: `/tools`.

---

## 💡 Примеры использования

### Интерактивный CLI-чат

```bash
python main.py cli
```

### Одиночный запрос из скрипта или терминала

```bash
python main.py ask "Проверь свободное место на диске и найди самые большие файлы в текущей папке"
```

### Запуск с конкретным провайдером, моделью и ролью

```bash
python main.py --provider ollama --model llama3.2 --role sysadmin cli
```

### Запуск тестов

```bash
python -m unittest discover -s tests -v
```

---

## 🔒 Безопасность

1. **Три режима `SECURITY_MODE` для `run_shell`:**
   - `safe` — разрешены только команды из `allow_commands`, всё остальное блокируется (подходит для максимально безопасной работы).
   - `confirm` *(по умолчанию)* — команды из `allow_commands` выполняются сразу, остальные требуют подтверждения в CLI (`[y/N]`) или кнопкой в Telegram (`✅ Разрешить / ❌ Отклонить`).
   - `unrestricted` — выполнение без подтверждения (но всё равно блокируются катастрофические паттерны из `deny_patterns`, например `rm -rf /`, `mkfs`, fork-bomb).
2. **Ограничение путей (`allowed_paths`):** при желании можно указать список разрешённых директорий в `config.json`, за пределы которых файловые инструменты не смогут выйти.
3. **Защита Telegram-бота:** по умолчанию доступ закрыт для всех, пока не указан `TELEGRAM_ALLOWED_USERS`. Никогда не публикуйте `.env` и `config.json` в открытый доступ.

---

## 🩹 Устранение проблем

- **`Команда termux-* не найдена`:** установите приложение **Termux:API** из F-Droid (той же сборки, что и сам Termux) и выполните `pkg install termux-api`.
- **Telegram-бот пишет «Доступ запрещён»:** отправьте боту `/id`, скопируйте число и добавьте его в `TELEGRAM_ALLOWED_USERS` в `.env`.
- **Ошибка API-ключа (HTTP 401/403):** проверьте `python main.py doctor` и убедитесь, что задан ключ именно для активного `AI_PROVIDER`.
- **Бот засыпает при блокировке экрана Android:** выполните `termux-wake-lock` перед запуском `python main.py bot` и отключите оптимизацию батареи для Termux в настройках Android.

---

## 📄 Лицензия

Проект распространяется под лицензией [MIT](LICENSE).
