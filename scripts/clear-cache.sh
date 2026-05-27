#!/usr/bin/env bash
set -euo pipefail

API_BASE="${API_BASE:-http://127.0.0.1:8082/api}"
curl -s -X DELETE "$API_BASE/cache/power"
echo
