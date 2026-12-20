#!/usr/bin/env bash
# Deploy a specific committed Git SHA to the single-EC2 staging stack.
# Preserves the PostgreSQL persistent volume and never prints secret values.
set -euo pipefail

if [ $# -ne 1 ]; then
  echo "Usage: $0 <GIT_COMMIT_SHA>" >&2
  exit 1
fi

COMMIT_SHA="$1"
APP_DIR="/opt/frostlink"
COMPOSE_FILE="infrastructure/staging/docker-compose.yml"

cd "$APP_DIR"

if [ ! -f ".env" ]; then
  echo "ERROR: ${APP_DIR}/.env is missing." >&2
  exit 1
fi

echo "[1/4] Fetching and checking out commit ${COMMIT_SHA}..."
git fetch --all --tags
git checkout --detach "$COMMIT_SHA"

echo "[2/4] Building and starting staging stack (preserving PostgreSQL volume)..."
docker compose -f "$COMPOSE_FILE" up -d --build

echo "[3/4] Waiting for PostgreSQL health..."
docker compose -f "$COMPOSE_FILE" exec -T postgres pg_isready -U "${POSTGRES_USER:-frostlink_user}" -d "${POSTGRES_DB:-frostlink}"

echo "[4/4] Verifying Streamlit app health endpoint..."
for i in $(seq 1 12); do
  if curl -fsS http://127.0.0.1:8501/_stcore/health > /dev/null; then
    echo "SUCCESS: FrostLink staging healthy at commit ${COMMIT_SHA}."
    exit 0
  fi
  sleep 5
done

echo "ERROR: App health check failed after 60s." >&2
docker compose -f "$COMPOSE_FILE" ps
exit 1
