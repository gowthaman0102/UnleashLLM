#!/usr/bin/env bash
set -euo pipefail

CERT_DIR="${TLS_CERTS_DIR:-./docker/nginx/certs}"
DOMAIN="${1:-localhost}"

mkdir -p "$CERT_DIR"
openssl req -x509 -nodes -newkey rsa:2048 -days 365 \
  -keyout "$CERT_DIR/privkey.pem" \
  -out "$CERT_DIR/fullchain.pem" \
  -subj "/CN=${DOMAIN}" \
  -addext "subjectAltName=DNS:${DOMAIN},DNS:localhost,IP:127.0.0.1"

chmod 600 "$CERT_DIR/privkey.pem"
chmod 644 "$CERT_DIR/fullchain.pem"
echo "Generated self-signed TLS certificate in $CERT_DIR for $DOMAIN"
