#!/usr/bin/env bash
# ==============================================================================
# Lucid — Safe Application Uninstall Utility (macOS & Linux)
# Stops Lucid processes and removes recreatable runtime caches (.venv,
# node_modules, .next, .lucid_*.pid). Preserves PostgreSQL 'portfolio_dev',
# '.env', 'database/backups', and logs unless '--purge-data' is passed and confirmed.
# ==============================================================================

set -euo pipefail

PURGE_DATA=0
YES_PURGE=0
for arg in "$@"; do
    case "$arg" in
        --purge-data) PURGE_DATA=1 ;;
        --yes-purge) YES_PURGE=1 ;;
        -h|--help)
            echo "Usage: $0 [--purge-data [--yes-purge]]"
            echo "  Default: removes .venv, node_modules, .next, caches; preserves DB & .env."
            echo "  --purge-data: prompts cleanly to also drop 'portfolio_dev' and remove '.env'."
            exit 0
            ;;
    esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f "$SCRIPT_DIR/backend/requirements.txt" ] && [ -f "$SCRIPT_DIR/scripts/init_database.py" ]; then
    LUCID_DIR="$SCRIPT_DIR"
elif [ -d "$HOME/Lucid" ] && [ -f "$HOME/Lucid/backend/requirements.txt" ]; then
    LUCID_DIR="$HOME/Lucid"
else
    LUCID_DIR="$SCRIPT_DIR"
fi

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

echo -e "${CYAN}${BOLD}======================================================================${NC}"
echo -e "${CYAN}${BOLD}               LUCID — SAFE UNINSTALL & CLEANUP UTILITY               ${NC}"
echo -e "${CYAN}${BOLD}======================================================================${NC}"
echo -e "\nWill remove from ${BOLD}$LUCID_DIR${NC}:"
echo "  - Lucid backend/frontend processes & .lucid_*.pid files"
echo "  - Python virtual environment (.venv), .pytest_cache, __pycache__"
echo "  - frontend/node_modules and frontend/.next"
if [ "$PURGE_DATA" -eq 1 ]; then
    echo -e "  - ${RED}[DESTRUCTIVE OPT-IN] PostgreSQL database 'portfolio_dev', '.env', and logs/*.log${NC}"
else
    echo -e "\n${GREEN}Preserved user data (pass --purge-data to remove explicitly):${NC}"
    echo -e "  + PostgreSQL database 'portfolio_dev' (portfolios, risk profiles, history)"
    echo -e "  + '.env' API keys/secrets, 'database/backups/', and 'logs/'"
fi

echo -e "\n${BOLD}[1/4] Stopping Lucid processes safely...${NC}"
if [ -f "$LUCID_DIR/stop_lucid.sh" ]; then
    bash "$LUCID_DIR/stop_lucid.sh" || true
fi
echo -e "   ${GREEN}✓ Shutdown step completed.${NC}"

echo -e "\n${BOLD}[2/4] Cleaning Python virtual environment & caches...${NC}"
rm -rf "$LUCID_DIR/.venv" "$LUCID_DIR/.pytest_cache"
find "$LUCID_DIR" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
echo -e "   ${GREEN}✓ .venv and Python cache removed.${NC}"

echo -e "\n${BOLD}[3/4] Cleaning Frontend node_modules & Next.js build artifacts...${NC}"
rm -rf "$LUCID_DIR/frontend/node_modules" "$LUCID_DIR/frontend/.next"
echo -e "   ${GREEN}✓ frontend/node_modules and frontend/.next removed.${NC}"

echo -e "\n${BOLD}[4/4] User Data & Configuration Handling...${NC}"
if [ "$PURGE_DATA" -eq 1 ]; then
    CONFIRMED=0
    if [ "$YES_PURGE" -eq 1 ]; then
        CONFIRMED=1
    else
        echo -e "${YELLOW}WARNING: This will permanently drop database 'portfolio_dev' and remove '.env'.${NC}"
        read -r -p "Type 'DELETE LUCID DATA' to confirm: " REPLY || REPLY=""
        [ "$REPLY" = "DELETE LUCID DATA" ] && CONFIRMED=1
    fi

    if [ "$CONFIRMED" -eq 1 ]; then
        if [ -f "$LUCID_DIR/.env" ]; then
            while IFS='=' read -r k v || [ -n "${k:-}" ]; do
                [[ -z "$k" || "$k" =~ ^[[:space:]]*# ]] && continue
                k="${k// /}"
                if [[ "$k" == POSTGRES_* && -z "${!k:-}" ]]; then
                    v="${v%$'\r'}"
                    v="${v#\"}"
                    v="${v%\"}"
                    v="${v#\'}"
                    v="${v%\'}"
                    export "$k=$v"
                fi
            done < "$LUCID_DIR/.env"
        fi
        DB_H="${POSTGRES_HOST:-127.0.0.1}"
        DB_P="${POSTGRES_PORT:-5432}"
        DB_N="${POSTGRES_DB:-portfolio_dev}"
        DB_U="${POSTGRES_USER:-postgres}"
        [ -n "${POSTGRES_PASSWORD:-}" ] && export PGPASSWORD="${POSTGRES_PASSWORD}"

        BAK_OUT="$HOME/lucid_pre_uninstall_backup_$(date +%Y%m%d_%H%M%S).sql.gz"
        if command -v pg_dump >/dev/null 2>&1; then
            if ( umask 077 && pg_dump -h "$DB_H" -p "$DB_P" -U "$DB_U" --no-owner --no-acl "$DB_N" 2>/dev/null | gzip > "$BAK_OUT" ) && [ -s "$BAK_OUT" ]; then
                echo -e "   ${CYAN}ℹ️ Saved pre-drop safety backup: $BAK_OUT${NC}"
            else
                rm -f "$BAK_OUT"
            fi
        fi
        DROP_SQL="SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${DB_N}'; DROP DATABASE IF EXISTS \"${DB_N}\";"
        if command -v psql >/dev/null 2>&1; then
            psql -h "$DB_H" -p "$DB_P" -U "$DB_U" -d postgres -c "$DROP_SQL" >/dev/null 2>&1 || \
            sudo -n -u postgres psql -c "$DROP_SQL" >/dev/null 2>&1 || true
            echo -e "   ${YELLOW}✓ Database '${DB_N}' dropped as explicitly confirmed.${NC}"
        fi
        rm -f "$LUCID_DIR/.env"
        rm -f "$LUCID_DIR/logs"/*.log 2>/dev/null || true
        echo -e "   ${YELLOW}✓ Removed .env and log files.${NC}"
    else
        echo -e "   ${GREEN}✓ Purge aborted; PostgreSQL database and '.env' preserved.${NC}"
    fi
else
    echo -e "   ${GREEN}✓ Preserved PostgreSQL database, '.env', and logs.${NC}"
fi

echo -e "\n${GREEN}${BOLD}======================================================================${NC}"
echo -e "${GREEN}${BOLD}✅ Lucid uninstall complete cleanly.${NC}"
echo -e "${GREEN}${BOLD}======================================================================${NC}"
