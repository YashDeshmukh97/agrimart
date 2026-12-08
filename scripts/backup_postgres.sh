#!/usr/bin/env bash
set -euo pipefail

CONTAINER_NAME="${CONTAINER_NAME:-agrimart-postgres}"
DB_USER="${POSTGRES_USER:-mandimitra}"
DB_NAME="${POSTGRES_DB:-mandimitra}"
OUTPUT_DIR="${OUTPUT_DIR:-backups}"

mkdir -p "${OUTPUT_DIR}"
TIMESTAMP="$(date -u +%Y%m%d_%H%M%S)"
DUMP_FILE="${OUTPUT_DIR}/agrimart_${DB_NAME}_${TIMESTAMP}.dump"
CHECKSUM_FILE="${DUMP_FILE}.sha256"
TMP_INSIDE="/tmp/agrimart_backup_${TIMESTAMP}.dump"

if [ -n "${PGPASSWORD:-}" ]; then
  docker exec -e "PGPASSWORD=${PGPASSWORD}" "${CONTAINER_NAME}" \
    pg_dump -U "${DB_USER}" -d "${DB_NAME}" -Fc -Z 9 -f "${TMP_INSIDE}"
else
  docker exec "${CONTAINER_NAME}" \
    pg_dump -U "${DB_USER}" -d "${DB_NAME}" -Fc -Z 9 -f "${TMP_INSIDE}"
fi

docker cp "${CONTAINER_NAME}:${TMP_INSIDE}" "${DUMP_FILE}"
docker exec "${CONTAINER_NAME}" rm -f "${TMP_INSIDE}"

sha256sum "${DUMP_FILE}" > "${CHECKSUM_FILE}"
echo "Backup created cleanly: ${DUMP_FILE}"
echo "SHA-256 checksum saved: ${CHECKSUM_FILE}"
