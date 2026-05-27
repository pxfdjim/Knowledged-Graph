#!/usr/bin/env bash
set -euo pipefail

pkill -f '/home/pengxf/jim/project/GraphSystemFullstack/backend.*spring-boot:run' || true
pkill -f '/home/pengxf/jim/project/GraphSystemFullstack/backend/target/classes' || true
pkill -f '/home/pengxf/jim/project/GraphSystemFullstack/frontend/node_modules/.bin/vite' || true

echo "Graph system app processes stopped"
