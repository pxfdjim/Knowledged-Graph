#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
mkdir -p "$ROOT_DIR/.services/logs"

if ss -ltn | grep -q ':8082 '; then
  echo "Backend already listening on 8082"
else
  setsid mvn -f "$ROOT_DIR/backend/pom.xml" spring-boot:run \
    > "$ROOT_DIR/.services/logs/backend.log" 2>&1 < /dev/null &
  echo "Backend starting on 0.0.0.0:8082"
fi

if ss -ltn | grep -q ':5177 '; then
  echo "Frontend already listening on 5177"
else
  setsid npm --prefix "$ROOT_DIR/frontend" run dev -- --host 0.0.0.0 --port 5177 \
    > "$ROOT_DIR/.services/logs/frontend.log" 2>&1 < /dev/null &
  echo "Frontend starting on 0.0.0.0:5177"
fi
