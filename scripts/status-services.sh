#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
POSTGIS_HOME="$ROOT_DIR/.services/postgis"
POSTGRES_DATA="$ROOT_DIR/.services/postgres-data"

docker ps --format 'Redis container: {{.Names}} {{.Status}} {{.Ports}}' | grep 'graph-system-redis' || echo 'Redis container: not running'

if [[ -x "$POSTGIS_HOME/bin/pg_ctl" && -d "$POSTGRES_DATA" ]]; then
  "$POSTGIS_HOME/bin/pg_ctl" -D "$POSTGRES_DATA" status || true
else
  echo "PostGIS: not initialized"
fi

ss -ltnp | grep -E ':6379|:5432|:8082|:5177' || true
