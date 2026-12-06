#!/usr/bin/env bash
# ==============================================================================
# Standalone External Broker Backtest Terminal Launcher
# Launches on an independent host/port (default 127.0.0.1:4000), separate from Lucid.
# ==============================================================================

set -e

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

BROKER_HOST="${BROKER_HOST:-127.0.0.1}"
BROKER_PORT="${BROKER_PORT:-4000}"
VENV_DIR="$ROOT_DIR/.venv"
PY_BIN="$VENV_DIR/bin/python"
if [ ! -x "$PY_BIN" ]; then
    PY_BIN="$(command -v python3)"
fi

mkdir -p "$ROOT_DIR/logs"

echo "Starting External Broker Backtest Terminal on http://${BROKER_HOST}:${BROKER_PORT} ..."
PYTHONPATH="$ROOT_DIR" BROKER_HOST="$BROKER_HOST" BROKER_PORT="$BROKER_PORT" \
    "$PY_BIN" -m uvicorn broker_app.main:app --host "$BROKER_HOST" --port "$BROKER_PORT"
