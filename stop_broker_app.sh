#!/usr/bin/env bash
# ==============================================================================
# Stops standalone External Broker Backtest Terminal running on BROKER_PORT (default 4000).
# ==============================================================================

set -e

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BROKER_PORT="${BROKER_PORT:-4000}"

if [ -f "$ROOT_DIR/.lucid_broker.pid" ]; then
    pid=$(cat "$ROOT_DIR/.lucid_broker.pid" 2>/dev/null || true)
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
        kill "$pid" 2>/dev/null || true
    fi
    rm -f "$ROOT_DIR/.lucid_broker.pid"
fi

if command -v lsof >/dev/null 2>&1; then
    pids=$(lsof -i :"$BROKER_PORT" -sTCP:LISTEN -t 2>/dev/null || true)
    for pid in $pids; do
        cmdline=$(ps -p "$pid" -o command= 2>/dev/null || true)
        if echo "$cmdline" | grep -qE "broker_app\.main|$ROOT_DIR"; then
            kill "$pid" 2>/dev/null || true
        fi
    done
fi

echo "External Broker Backtest Terminal stopped (port ${BROKER_PORT})."
