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

# 4. Проверка окружения
echo "[4/4] Запуск диагностики..."
python main.py doctor

echo ""
echo "Установка завершена!"
echo "Активируйте окружение:  source .venv/bin/activate"
echo "Мастер настройки:       python main.py init"
echo "Запуск CLI-чата:        python main.py cli"
echo "Запуск Telegram-бота:   python main.py bot"
