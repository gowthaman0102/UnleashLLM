#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="${ENV_FILE:-.env.docker}"
BACKUP_DIR="${BACKUP_DIR:-./backups/postgres}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"

if [ -f "$ENV_FILE" ]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

POSTGRES_DB="${POSTGRES_DB:-terratrace_db}"
POSTGRES_USER="${POSTGRES_USER:-terratrace}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-$RETENTION_DAYS}"

mkdir -p "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DUMP_FILE="$BACKUP_DIR/terratrace_${POSTGRES_DB}_${STAMP}.dump"
SHA_FILE="${DUMP_FILE}.sha256"

echo "Creating PostgreSQL custom-format backup: $DUMP_FILE"
docker compose --env-file "$ENV_FILE" exec -T postgres \
  pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc --no-owner --no-privileges \
  > "$DUMP_FILE"

echo "Verifying backup archive TOC via pg_restore --list..."
docker compose --env-file "$ENV_FILE" exec -T postgres \
  pg_restore --list < "$DUMP_FILE" >/dev/null

sha256sum "$DUMP_FILE" > "$SHA_FILE"
echo "Backup verified and checksum saved: $SHA_FILE"

echo "Applying retention policy (${RETENTION_DAYS} days) in $BACKUP_DIR..."
find "$BACKUP_DIR" -type f \( -name "*.dump" -o -name "*.dump.sha256" \) -mtime "+${RETENTION_DAYS}" -delete
echo "Backup complete."
