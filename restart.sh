#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

CLEAN=false
for arg in "$@"; do
  case "$arg" in
    --clean|-c) CLEAN=true ;;
    *) echo "Usage: $0 [--clean|-c]"; exit 1 ;;
  esac
done

if [ "$CLEAN" = true ]; then
  echo "==> Stopping cluster and wiping all data volumes..."
  docker compose down -v
else
  echo "==> Stopping cluster (data volumes preserved)..."
  docker compose down
fi

echo "==> Rebuilding and starting cluster..."
docker compose up --build -d

echo "==> Waiting for nodes to be ready..."
for port in 8001 8002 8003 8004 8005; do
  for i in $(seq 1 20); do
    if curl -sf "http://localhost:$port/admin/status" > /dev/null 2>&1; then
      echo "  node on port $port: ready"
      break
    fi
    if [ "$i" -eq 20 ]; then
      echo "  node on port $port: timed out waiting"
      exit 1
    fi
    sleep 1
  done
done

echo "==> Cluster is up. Frontend: http://localhost:3000"
