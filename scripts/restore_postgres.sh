#!/usr/bin/env bash
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "Usage: $0 <backup_file.dump> [target_db]" >&2
  exit 1
fi

BACKUP_FILE="$1"
TARGET_DB="${2:-mandimitra_restore_verify}"
CONTAINER_NAME="${CONTAINER_NAME:-agrimart-postgres}"
DB_USER="${POSTGRES_USER:-mandimitra}"
TMP_INSIDE="/tmp/agrimart_restore_input.dump"

if [ ! -f "${BACKUP_FILE}" ]; then
  echo "Backup file not found: ${BACKUP_FILE}" >&2
  exit 1
fi

if [ -f "${BACKUP_FILE}.sha256" ]; then
  sha256sum -c "${BACKUP_FILE}.sha256"
fi

ENV_ARGS=()
if [ -n "${PGPASSWORD:-}" ]; then
  ENV_ARGS=(-e "PGPASSWORD=${PGPASSWORD}")
fi

docker exec "${ENV_ARGS[@]}" "${CONTAINER_NAME}" psql -U "${DB_USER}" -d postgres -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE IF EXISTS ${TARGET_DB};"
docker exec "${ENV_ARGS[@]}" "${CONTAINER_NAME}" psql -U "${DB_USER}" -d postgres -v ON_ERROR_STOP=1 \
  -c "CREATE DATABASE ${TARGET_DB};"

docker cp "${BACKUP_FILE}" "${CONTAINER_NAME}:${TMP_INSIDE}"
trap 'docker exec "${CONTAINER_NAME}" rm -f "${TMP_INSIDE}" >/dev/null 2>&1 || true' EXIT

docker exec "${ENV_ARGS[@]}" "${CONTAINER_NAME}" pg_restore -U "${DB_USER}" -d "${TARGET_DB}" \
  --clean --if-exists --no-owner --no-privileges "${TMP_INSIDE}"

echo "Restore completed cleanly into target database: ${TARGET_DB}"
