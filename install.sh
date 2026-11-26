#!/usr/bin/env bash
set -euo pipefail

echo "=== Installing Termux AI Agent ==="

# 1. Install only missing Termux packages (avoid redundant pkg update)
if [ -n "${PREFIX:-}" ] && [[ "${PREFIX}" == /data/data/com.termux* ]]; then
  MISSING_PKGS=""
  command -v python3 >/dev/null 2>&1 || MISSING_PKGS="$MISSING_PKGS python"
  command -v git >/dev/null 2>&1 || MISSING_PKGS="$MISSING_PKGS git"
  command -v curl >/dev/null 2>&1 || MISSING_PKGS="$MISSING_PKGS curl"
  command -v termux-battery-status >/dev/null 2>&1 || MISSING_PKGS="$MISSING_PKGS termux-api"

  if [ -n "${MISSING_PKGS}" ]; then
    echo "[1/5] Installing missing Termux packages:${MISSING_PKGS}..."
    pkg install -y${MISSING_PKGS} || true
  else
    echo "[1/5] All required Termux packages are already installed — skipping pkg."
  fi
else
  echo "[1/5] Non-Termux environment — skipping pkg install."
fi

# 2. Create virtual environment and install Python dependencies
echo "[2/5] Setting up Python virtual environment..."
python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
pip install -e .

# 3. Create .env from template if missing
if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "[3/5] Created .env from .env.example"
else
  echo "[3/5] .env already exists — keeping existing file."
fi

# 4. Register global commands in $PREFIX/bin (Termux) or ~/.local/bin (Linux)
BIN_DIR=""
if [ -n "${PREFIX:-}" ] && [ -d "${PREFIX}/bin" ]; then
  BIN_DIR="${PREFIX}/bin"
elif [ -d "${HOME}/.local/bin" ]; then
  BIN_DIR="${HOME}/.local/bin"
fi

if [ -n "${BIN_DIR}" ]; then
  ln -sf "$(pwd)/.venv/bin/termux-agent" "${BIN_DIR}/termux-agent"
  ln -sf "$(pwd)/.venv/bin/termux-agent-bot" "${BIN_DIR}/termux-agent-bot"
  echo "[4/5] Registered global commands: ${BIN_DIR}/termux-agent and ${BIN_DIR}/termux-agent-bot"
else
  echo "[4/5] Skipped global symlinks (activate via: source .venv/bin/activate)"
fi

# 5. Run diagnostics
echo "[5/5] Running diagnostics..."
python main.py doctor

echo ""
echo "Installation complete!"
echo "You can now run from any directory:"
echo "  termux-agent init    # interactive setup wizard"
echo "  termux-agent         # launch interactive CLI"
echo "  termux-agent bot     # launch Telegram bot"
