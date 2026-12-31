#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 2 ]; then
  echo "Usage: $0 <dump-file> <target-db> [--force-overwrite-live]" >&2
  exit 1
fi

DUMP_FILE="$1"
TARGET_DB="$2"
FORCE_LIVE="${3:-}"
ENV_FILE="${ENV_FILE:-.env.docker}"

if [ ! -f "$DUMP_FILE" ]; then
  echo "Backup file not found: $DUMP_FILE" >&2
  exit 1
fi

if [ -f "$ENV_FILE" ]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

LIVE_DB="${POSTGRES_DB:-terratrace_db}"
POSTGRES_USER="${POSTGRES_USER:-terratrace}"

if [ "$TARGET_DB" = "$LIVE_DB" ] && [ "$FORCE_LIVE" != "--force-overwrite-live" ]; then
  echo "Refusing to restore directly into live database '$LIVE_DB' without --force-overwrite-live." >&2
  exit 1
fi

if [ -f "${DUMP_FILE}.sha256" ]; then
  echo "Verifying backup SHA-256 checksum..."
  sha256sum -c "${DUMP_FILE}.sha256"
fi

echo "Verifying backup archive readability..."
docker compose --env-file "$ENV_FILE" exec -T postgres \
  pg_restore --list < "$DUMP_FILE" >/dev/null

if [ "$TARGET_DB" != "$LIVE_DB" ]; then
  echo "Creating isolated restore database '$TARGET_DB'..."
  docker compose --env-file "$ENV_FILE" exec -T postgres \
    psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres \
    -c "DROP DATABASE IF EXISTS \"$TARGET_DB\";" \
    -c "CREATE DATABASE \"$TARGET_DB\" OWNER \"$POSTGRES_USER\";"
fi

echo "Restoring '$DUMP_FILE' into '$TARGET_DB'..."
docker compose --env-file "$ENV_FILE" exec -T postgres \
  pg_restore --no-owner --no-privileges --clean --if-exists -U "$POSTGRES_USER" -d "$TARGET_DB" \
  < "$DUMP_FILE"

echo "Verifying restored Alembic version and table count..."
docker compose --env-file "$ENV_FILE" exec -T postgres \
  psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$TARGET_DB" \
  -c "SELECT version_num FROM alembic_version;" \
  -c "SELECT count(*) AS public_table_count FROM information_schema.tables WHERE table_schema = 'public';"

echo "Restore verification complete for '$TARGET_DB'."
