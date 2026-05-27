#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
POSTGIS_HOME="$ROOT_DIR/.services/postgis"
POSTGRES_DATA="$ROOT_DIR/.services/postgres-data"

if [[ -x "$POSTGIS_HOME/bin/pg_ctl" && -d "$POSTGRES_DATA" ]]; then
  "$POSTGIS_HOME/bin/pg_ctl" -D "$POSTGRES_DATA" stop -m fast || true
fi

if docker ps --format '{{.Names}}' | grep -qx 'graph-system-redis'; then
  docker stop graph-system-redis >/dev/null
fi

echo "Graph system services stopped"
