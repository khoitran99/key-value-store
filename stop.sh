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
  echo "==> Stopping cluster and removing all data volumes..."
  docker compose down -v
  echo "==> Cluster stopped. All node data wiped."
else
  echo "==> Stopping cluster (data volumes preserved)..."
  docker compose down
  echo "==> Cluster stopped. Run ./start.sh to restart."
fi
