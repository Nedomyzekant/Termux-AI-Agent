#!/usr/bin/env bash
set -euo pipefail

echo "=== Установка Termux AI Agent ==="

# 1. Установка системных пакетов в Termux (если запущено в Termux)
if [ -n "${PREFIX:-}" ] && [[ "${PREFIX}" == /data/data/com.termux* ]]; then
  echo "[1/4] Обновление пакетов Termux..."
  pkg update -y
  pkg install -y python git curl
  if ! command -v termux-battery-status >/dev/null 2>&1; then
    echo "Устанавливаем termux-api (для камеры, GPS, уведомлений и буфера обмена)..."
    pkg install -y termux-api || true
  fi
else
  echo "[1/4] Запуск вне Termux — пропускаем pkg install."
fi

# 2. Виртуальное окружение и Python-зависимости
echo "[2/4] Настройка Python-окружения..."
python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
pip install -e .

# 3. Создание .env при отсутствии
if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "[3/4] Создан файл .env из шаблона .env.example"
else
  echo "[3/4] Файл .env уже существует — оставляем без изменений."
fi

# 4. Глобальный запуск из любой папки (симлинки в $PREFIX/bin или ~/.local/bin)
BIN_DIR=""
if [ -n "${PREFIX:-}" ] && [ -d "${PREFIX}/bin" ]; then
  BIN_DIR="${PREFIX}/bin"
elif [ -d "${HOME}/.local/bin" ]; then
  BIN_DIR="${HOME}/.local/bin"
fi

if [ -n "${BIN_DIR}" ]; then
  ln -sf "$(pwd)/.venv/bin/termux-agent" "${BIN_DIR}/termux-agent"
  ln -sf "$(pwd)/.venv/bin/termux-agent-bot" "${BIN_DIR}/termux-agent-bot"
  echo "[4/5] Добавлены глобальные команды: ${BIN_DIR}/termux-agent и ${BIN_DIR}/termux-agent-bot"
else
  echo "[4/5] Пропущено создание симлинков (используйте source .venv/bin/activate)"
fi

# 5. Проверка окружения
echo "[5/5] Запуск диагностики..."
python main.py doctor

echo ""
echo "Установка завершена!"
echo "Теперь можно запускать из любой папки:"
echo "  termux-agent init    # первоначальная настройка"
echo "  termux-agent         # интерактивный чат"
echo "  termux-agent bot     # Telegram-бот"
