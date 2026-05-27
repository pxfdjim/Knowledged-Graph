#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
POSTGIS_HOME="$ROOT_DIR/.services/postgis"
POSTGRES_DATA="$ROOT_DIR/.services/postgres-data"
POSTGRES_LOG="$ROOT_DIR/.services/logs/postgres.log"

mkdir -p "$ROOT_DIR/.services/logs"

if docker ps --format '{{.Names}}' | grep -qx 'graph-system-redis'; then
  echo "Redis already running"
elif docker ps -a --format '{{.Names}}' | grep -qx 'graph-system-redis'; then
  docker start graph-system-redis >/dev/null
  echo "Redis started"
else
  docker run -d --restart unless-stopped \
    --name graph-system-redis \
    -p 0.0.0.0:6379:6379 \
    -v graph-system-redis-data:/data \
    redis:6-alpine \
    redis-server --requirepass 123456 --appendonly yes --bind 0.0.0.0 --protected-mode no >/dev/null
  echo "Redis created and started"
fi

if [[ ! -x "$POSTGIS_HOME/bin/pg_ctl" ]]; then
  echo "PostGIS runtime not found: $POSTGIS_HOME"
  echo "Install with: CONDA_PKGS_DIRS=/home/pengxf/.conda/pkgs conda create -y -p $POSTGIS_HOME -c conda-forge postgresql postgis"
  exit 1
fi

if [[ ! -d "$POSTGRES_DATA" ]]; then
  mkdir -p "$ROOT_DIR/.services/postgres-run"
  printf '123456\n' > "$ROOT_DIR/.services/postgres_pw"
  "$POSTGIS_HOME/bin/initdb" -D "$POSTGRES_DATA" \
    --username=graphsystem \
    --pwfile="$ROOT_DIR/.services/postgres_pw" \
    --auth-local=trust \
    --auth-host=md5 \
    --encoding=UTF8 \
    --locale=C
  {
    echo ""
    echo "listen_addresses = '*'"
    echo "port = 5432"
    echo "unix_socket_directories = '$ROOT_DIR/.services/postgres-run'"
  } >> "$POSTGRES_DATA/postgresql.conf"
  {
    echo ""
    echo "host all all 0.0.0.0/0 md5"
    echo "host all all ::/0 md5"
  } >> "$POSTGRES_DATA/pg_hba.conf"
fi

if "$POSTGIS_HOME/bin/pg_ctl" -D "$POSTGRES_DATA" status >/dev/null 2>&1; then
  echo "PostGIS already running"
else
  "$POSTGIS_HOME/bin/pg_ctl" -D "$POSTGRES_DATA" -l "$POSTGRES_LOG" start
fi

PGPASSWORD=123456 "$POSTGIS_HOME/bin/createdb" -h 127.0.0.1 -p 5432 -U graphsystem graphsystem >/dev/null 2>&1 || true
PGPASSWORD=123456 "$POSTGIS_HOME/bin/psql" -h 127.0.0.1 -p 5432 -U graphsystem -d graphsystem \
  -c 'CREATE EXTENSION IF NOT EXISTS postgis;' \
  -c 'CREATE EXTENSION IF NOT EXISTS postgis_topology;' >/dev/null

echo "Redis: 0.0.0.0:6379 password=123456"
echo "PostGIS: 0.0.0.0:5432 db=graphsystem user=graphsystem password=123456"
