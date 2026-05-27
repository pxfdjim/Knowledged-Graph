#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

PYTHONPATH="${ROOT_DIR}/algorithm/src" python -m mpgtspr_rank run \
  --input-dir "${ROOT_DIR}/input/总图输入/outputs5.14/hillary" \
  --projection-root "${ROOT_DIR}/input/投影先验输入/outputs5.14" \
  --dataset-name hillary \
  --output-dir "${ROOT_DIR}/output/outputs/hillary"
