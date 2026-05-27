#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

PYTHONPATH="${ROOT_DIR}/algorithm/src" python -m hetero_visible run \
  --input-dir "${ROOT_DIR}/input/总图输入/outputs5.14/hillary" \
  --output-dir "${ROOT_DIR}/output/投影先验生成结果/hillary" \
  --dataset-name hillary

PYTHONPATH="${ROOT_DIR}/algorithm/src" python -m mpgtspr_rank run \
  --input-dir "${ROOT_DIR}/input/总图输入/outputs5.14/hillary" \
  --projection-root "${ROOT_DIR}/output/投影先验生成结果" \
  --dataset-name hillary \
  --output-dir "${ROOT_DIR}/output/outputs/hillary"
