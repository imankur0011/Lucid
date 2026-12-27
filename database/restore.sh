#!/usr/bin/env bash
# ==============================================================================
# Lucid — Development Database Restore Utility
# ==============================================================================
# Restores a gzipped SQL dump into the 'portfolio_dev' database (DESTRUCTIVE: overwrites existing DB data).
# Prompts for explicit confirmation unless '--yes' or '-y' is passed.
# ==============================================================================

set -euo pipefail

AUTO_YES=0
if [ "${1:-}" = "--yes" ] || [ "${1:-}" = "-y" ]; then
    AUTO_YES=1
    shift
fi

if [ "$#" -lt 1 ]; then
    echo "Usage: $0 [--yes|-y] <path_to_backup_file.sql.gz>"
    exit 1
fi

BACKUP_FILE="$1"
if [ ! -f "${BACKUP_FILE}" ]; then
    echo "❌ Error: Backup file not found: ${BACKUP_FILE}"
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
if [ -f "${ROOT_DIR}/.env" ]; then
    while IFS='=' read -r k v; do
        [[ -z "$k" || "$k" =~ ^[[:space:]]*# ]] && continue
        k="${k// /}"
        if [[ "$k" == POSTGRES_* && -z "${!k:-}" ]]; then
            v="${v%$'\r'}"
            export "$k=$v"
        fi
    done < "${ROOT_DIR}/.env"
fi

DB_NAME="${POSTGRES_DB:-portfolio_dev}"
DB_USER="${POSTGRES_USER:-postgres}"
DB_HOST="${POSTGRES_HOST:-localhost}"
DB_PORT="${POSTGRES_PORT:-5432}"
if [ -n "${POSTGRES_PASSWORD:-}" ] && [ -z "${PGPASSWORD:-}" ]; then
    export PGPASSWORD="${POSTGRES_PASSWORD}"
fi

echo "================================================================="
echo "⚠️  CAUTION: Restoring database '${DB_NAME}'"
echo "   File: ${BACKUP_FILE}"
echo "   Host: ${DB_HOST}:${DB_PORT} | User: ${DB_USER}"
echo "================================================================="
if [ "${AUTO_YES}" -ne 1 ]; then
    read -p "Are you sure you want to restore and overwrite data in '${DB_NAME}'? (y/N): " -r CONFIRM
    if [[ ! "${CONFIRM}" =~ ^[Yy]$ ]]; then
        echo "Operation cancelled."
        exit 0
    fi
fi

echo "Restoring database from compressed backup..."
gunzip -c "${BACKUP_FILE}" | psql -v ON_ERROR_STOP=1 -h "${DB_HOST}" -p "${DB_PORT}" -U "${DB_USER}" -d "${DB_NAME}"

echo "================================================================="
echo "✅ Database restored successfully!"
echo "================================================================="

