#!/usr/bin/env bash
set -euo pipefail

BACKEND_URL="${BACKEND_URL:-http://localhost:8082}"
FRONTEND_URL="${FRONTEND_URL:-http://localhost:5177}"

check_json() {
  local name="$1"
  local url="$2"
  local tmp
  tmp="$(mktemp)"
  local status
  status="$(curl -sS -o "$tmp" -w "%{http_code}" "$url")"
  if [[ "$status" -lt 200 || "$status" -ge 300 ]]; then
    echo "[FAIL] $name HTTP $status $url"
    cat "$tmp"
    rm -f "$tmp"
    exit 1
  fi
  python -m json.tool "$tmp" >/dev/null
  echo "[PASS] $name"
  rm -f "$tmp"
}

check_page() {
  local name="$1"
  local url="$2"
  local status
  status="$(curl -sS -o /tmp/graph-system-page.html -w "%{http_code}" "$url")"
  if [[ "$status" -lt 200 || "$status" -ge 300 ]]; then
    echo "[FAIL] $name HTTP $status $url"
    exit 1
  fi
  grep -qi '<div id="root"' /tmp/graph-system-page.html
  echo "[PASS] $name"
}

check_json "图谱总览" "$BACKEND_URL/api/graph/overview"
check_json "电网总览" "$BACKEND_URL/api/powertopology/overview"
check_json "电网拓扑默认边界" "$BACKEND_URL/api/powertopology/geo?limit=1&node_type=substation&sort_by=final_importance_score"
check_json "电网拓扑视野接口" "$BACKEND_URL/api/powertopology/viewport?min_lon=73&max_lon=135&min_lat=18&max_lat=54&limit=10&edge_limit=10"
check_json "电网拓扑 limit=0 边界" "$BACKEND_URL/api/powertopology/geo?limit=0"
check_json "电网重要性空分页边界" "$BACKEND_URL/api/powertopology/importance?limit=0"
check_json "显式节点数据集" "$BACKEND_URL/api/explicit-node-identification/datasets"
check_json "问答样例" "$BACKEND_URL/api/qa/examples?dataset=hillary"
check_json "任务列表" "$BACKEND_URL/api/task/list"
check_page "前端首页" "$FRONTEND_URL/"

echo "Smoke tests completed."
