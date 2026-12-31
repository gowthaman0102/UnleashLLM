# syntax=docker/dockerfile:1.7

FROM python:3.12-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
COPY backend/requirements.prod.txt /tmp/requirements.prod.txt
RUN /opt/venv/bin/pip install --default-timeout=120 --retries 5 -r /tmp/requirements.prod.txt


FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app/backend" \
    UPLOAD_DIR="/app/storage/uploads" \
    REPORT_DIR="/app/storage/reports" \
    EXTRACTION_TEMP_DIR="/app/storage/extraction-temp"

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    fonts-lohit-taml \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system --gid 10001 terratrace \
    && useradd --system --uid 10001 --gid terratrace --home-dir /home/terratrace --create-home terratrace

WORKDIR /app/backend

COPY --from=builder /opt/venv /opt/venv
COPY backend/alembic.ini /app/backend/alembic.ini
COPY backend/alembic /app/backend/alembic
COPY backend/app /app/backend/app
COPY docker/backend-entrypoint.sh /usr/local/bin/backend-entrypoint.sh

RUN sed -i 's/\r$//' /usr/local/bin/backend-entrypoint.sh \
    && chmod 0755 /usr/local/bin/backend-entrypoint.sh \
    && mkdir -p /app/storage/uploads /app/storage/reports /app/storage/extraction-temp \
    && chown -R terratrace:terratrace /app

USER terratrace

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/ready', timeout=4).read()"]

ENTRYPOINT ["/usr/local/bin/backend-entrypoint.sh"]
