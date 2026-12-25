#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

command -v docker >/dev/null 2>&1 || { echo "Error: docker is required." >&2; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Error: docker compose v2 is required." >&2; exit 1; }

echo "[1/3] Validating docker-compose.yml ..."
docker compose config --quiet

echo "[2/3] Building and starting ArbitraFlow stack ..."
docker compose up -d --build

FRONTEND_PORT="${FRONTEND_PORT:-5173}"
HEALTH_URL="http://127.0.0.1:${FRONTEND_PORT}/api/health"

echo "[3/3] Waiting for ${HEALTH_URL} ..."
for i in $(seq 1 40); do
  if curl -fsS "$HEALTH_URL" >/tmp/arbitraflow_health.json 2>/dev/null; then
    echo "ArbitraFlow is ready at http://127.0.0.1:${FRONTEND_PORT}"
    cat /tmp/arbitraflow_health.json
    echo ""
    rm -f /tmp/arbitraflow_health.json
    exit 0
  fi
  sleep 2
done

echo "Error: ArbitraFlow did not become healthy within timeout." >&2
docker compose ps
exit 1
