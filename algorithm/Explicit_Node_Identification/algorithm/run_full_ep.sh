#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

PYTHONPATH="${ROOT_DIR}/algorithm/src" python -m hetero_visible run \
  --input-dir "${ROOT_DIR}/input/总图输入/outputs5.14/ep" \
  --output-dir "${ROOT_DIR}/output/投影先验生成结果/ep" \
  --dataset-name ep

PYTHONPATH="${ROOT_DIR}/algorithm/src" python -m mpgtspr_rank run \
  --input-dir "${ROOT_DIR}/input/总图输入/outputs5.14/ep" \
  --projection-root "${ROOT_DIR}/output/投影先验生成结果" \
  --dataset-name ep \
  --output-dir "${ROOT_DIR}/output/outputs/ep"
