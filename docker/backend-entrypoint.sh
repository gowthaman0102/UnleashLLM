#!/bin/sh
set -eu

if [ -z "${DATABASE_URL:-}" ] && [ -n "${POSTGRES_PASSWORD:-}" ]; then
    DATABASE_URL="$(python -c 'import os, urllib.parse; u=urllib.parse.quote_plus(os.environ.get("POSTGRES_USER","terratrace")); p=urllib.parse.quote_plus(os.environ["POSTGRES_PASSWORD"]); h=os.environ.get("POSTGRES_HOST","postgres"); port=os.environ.get("POSTGRES_PORT","5432"); db=urllib.parse.quote_plus(os.environ.get("POSTGRES_DB","terratrace_db")); print(f"postgresql+psycopg://{u}:{p}@{h}:{port}/{db}")')"
    export DATABASE_URL
fi

if [ -z "${REDIS_URL:-}" ] && [ -n "${REDIS_PASSWORD:-}" ]; then
    REDIS_URL="$(python -c 'import os, urllib.parse; p=urllib.parse.quote_plus(os.environ["REDIS_PASSWORD"]); h=os.environ.get("REDIS_HOST","redis"); port=os.environ.get("REDIS_PORT","6379"); db=os.environ.get("REDIS_DB","0"); print(f"redis://:{p}@{h}:{port}/{db}")')"
    export REDIS_URL
fi

if [ "$#" -gt 0 ]; then
    exec "$@"
fi

HOST="${BACKEND_HOST:-0.0.0.0}"
PORT="${BACKEND_PORT:-8000}"
WORKERS="${UVICORN_WORKERS:-1}"
FORWARDED_IPS="${FORWARDED_ALLOW_IPS:-127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16}"
GRACEFUL_TIMEOUT="${GRACEFUL_SHUTDOWN_TIMEOUT:-30}"

exec python -m uvicorn app.main:app \
    --host "${HOST}" \
    --port "${PORT}" \
    --workers "${WORKERS}" \
    --proxy-headers \
    --forwarded-allow-ips "${FORWARDED_IPS}" \
    --timeout-graceful-shutdown "${GRACEFUL_TIMEOUT}"
