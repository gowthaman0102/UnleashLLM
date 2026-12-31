#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="${ENV_FILE:-.env.docker}"
if [ -f "$ENV_FILE" ]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

MODEL="${1:-${OLLAMA_MODEL:-qwen3:4b}}"
echo "Pulling Ollama model '$MODEL' into persistent ollama_models volume..."
docker compose --env-file "$ENV_FILE" exec -T ollama ollama pull "$MODEL"
echo "Installed models:"
docker compose --env-file "$ENV_FILE" exec -T ollama ollama list
