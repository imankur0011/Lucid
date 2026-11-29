#!/usr/bin/env bash
# ==============================================================================
# Lucid — Development Database Backup Utility
# ==============================================================================
# Exports a clean, sanitized PostgreSQL dump of the 'portfolio_dev' database.
# Excludes revoked session tokens and temporary verification codes.
# ==============================================================================

set -euo pipefail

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

TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_DIR="${BACKUP_DIR_OVERRIDE:-${SCRIPT_DIR}/backups}"
BACKUP_FILE="${BACKUP_DIR}/lucid_dev_backup_${TIMESTAMP}.sql.gz"

mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"
umask 077

echo "================================================================="
echo "📦 Exporting Lucid Development Database: ${DB_NAME}"
echo "   Host: ${DB_HOST}:${DB_PORT} | User: ${DB_USER}"
echo "================================================================="

# Export database excluding ephemeral session tables (owner-only 0600 permissions)
pg_dump -h "${DB_HOST}" -p "${DB_PORT}" -U "${DB_USER}" \
    --exclude-table-data='revoked_tokens' \
    --exclude-table-data='user_verification_codes' \
    --no-owner --no-acl "${DB_NAME}" | gzip > "${BACKUP_FILE}"
chmod 600 "${BACKUP_FILE}"

echo "✅ Backup successfully created at:"
echo "   ${BACKUP_FILE}"
echo "   Size: $(du -h "${BACKUP_FILE}" | cut -f1)"
echo "================================================================="

