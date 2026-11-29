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
            while IFS= read -r line || [ -n "${line:-}" ]; do
                line="${line%$'\r'}"
                [[ -z "$line" || "$line" =~ ^[[:space:]]*# ]] && continue
                [[ "$line" != *"="* ]] && continue
                k="${line%%=*}"
                v="${line#*=}"
                k="${k//[[:space:]]/}"
                if [[ "$k" == POSTGRES_* && -z "${!k:-}" ]]; then
                    if [[ "$v" == \"*\" && "$v" == *\" && ${#v} -ge 2 ]]; then
                        v="${v:1:${#v}-2}"
                    elif [[ "$v" == \'*\' && "$v" == *\' && ${#v} -ge 2 ]]; then
                        v="${v:1:${#v}-2}"
                    fi
                    export "$k=$v"
                fi
            done < "$LUCID_DIR/.env"
        fi
        DB_H="${POSTGRES_HOST:-127.0.0.1}"
        DB_P="${POSTGRES_PORT:-5432}"
        DB_N="${POSTGRES_DB:-portfolio_dev}"
        DB_U="${POSTGRES_USER:-postgres}"
        [ -n "${POSTGRES_PASSWORD:-}" ] && export PGPASSWORD="${POSTGRES_PASSWORD}"

        case "$DB_N" in
            postgres|template0|template1|rdsadmin|"")
                echo -e "   ${RED}❌ Refusing to drop protected system database '$DB_N'. Aborting destructive purge.${NC}" >&2
                exit 1
                ;;
        esac

        DB_EXISTS=0
        if command -v psql >/dev/null 2>&1; then
            EXISTS_OUT=$(printf "%s\n" "SELECT 1 FROM pg_database WHERE datname = :'target_db';" | psql -h "$DB_H" -p "$DB_P" -U "$DB_U" -d postgres -v target_db="$DB_N" -Atq 2>/dev/null || true)
            if [ "$EXISTS_OUT" = "1" ]; then
                DB_EXISTS=1
            fi
        fi

        if [ "$DB_EXISTS" -eq 1 ]; then
            # Refuse to drop a database belonging to another application unless Lucid domain tables exist
            FINGERPRINT_COUNT=$(psql -h "$DB_H" -p "$DB_P" -U "$DB_U" -d "$DB_N" -Atq -c "SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_name IN ('investor_portfolios','risk_questions','securities');" 2>/dev/null || echo "0")
            if [ "${FINGERPRINT_COUNT:-0}" != "3" ]; then
                echo -e "   ${RED}❌ Safety Block: Database '$DB_N' does not match Lucid's schema (found ${FINGERPRINT_COUNT:-0}/3 fingerprint tables). Refusing to drop potential third-party database.${NC}" >&2
                exit 1
            fi

            if ! command -v pg_dump >/dev/null 2>&1; then
                echo -e "   ${RED}❌ Safety Block: 'pg_dump' is required to create a pre-drop backup before deleting '$DB_N'. Aborting.${NC}" >&2
                exit 1
            fi

            BAK_OUT="$HOME/lucid_pre_uninstall_backup_$(date +%Y%m%d_%H%M%S).sql.gz"
            if ! ( umask 077 && pg_dump -h "$DB_H" -p "$DB_P" -U "$DB_U" --no-owner --no-acl "$DB_N" | gzip > "$BAK_OUT" ); then
                rm -f "$BAK_OUT"
                echo -e "   ${RED}❌ Safety Block: Pre-drop backup failed for '$DB_N'. Destructive database drop aborted!${NC}" >&2
                exit 1
            fi
            if [ ! -s "$BAK_OUT" ] || ! gzip -t "$BAK_OUT" >/dev/null 2>&1; then
                rm -f "$BAK_OUT"
                echo -e "   ${RED}❌ Safety Block: Backup file invalid or empty. Destructive database drop aborted!${NC}" >&2
                exit 1
            fi
            chmod 600 "$BAK_OUT" 2>/dev/null || true
            echo -e "   ${CYAN}ℹ️ Saved verified pre-drop backup (mode 0600): $BAK_OUT${NC}"

            psql -h "$DB_H" -p "$DB_P" -U "$DB_U" -d postgres -v ON_ERROR_STOP=1 -v target_db="$DB_N" >/dev/null <<'SQL'
SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = :'target_db' AND pid <> pg_backend_pid();
SQL
            psql -h "$DB_H" -p "$DB_P" -U "$DB_U" -d postgres -v ON_ERROR_STOP=1 -v target_db="$DB_N" >/dev/null <<'SQL'
DROP DATABASE IF EXISTS :"target_db";
SQL
            echo -e "   ${YELLOW}✓ Database '${DB_N}' dropped as explicitly confirmed.${NC}"
        else
            echo -e "   ${CYAN}ℹ️ Database '${DB_N}' not present on ${DB_H}:${DB_P}; nothing to drop.${NC}"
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
