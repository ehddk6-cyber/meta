#!/usr/bin/env bash
set -euo pipefail

# Nightly optimization loop for F5 compiler.
# Usage:
#   ./scripts/nightly_optimize.sh data/golden_examples.jsonl data/batch_tasks.jsonl
#
# Args:
#   $1 golden JSONL path (optional)
#   $2 batch tasks JSONL path (optional, default: data/batch_tasks.jsonl)

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

GOLDEN_PATH="${1:-}"
BATCH_PATH="${2:-data/batch_tasks.jsonl}"

if [[ -n "$GOLDEN_PATH" && -f "$GOLDEN_PATH" ]]; then
  echo "[nightly] import golden examples: $GOLDEN_PATH"
  env PYTHONPATH=src python3 -m mpa_f5.cli import-golden-examples \
    --log-dir data \
    --source "$GOLDEN_PATH" || true
fi

if [[ -f "$BATCH_PATH" ]]; then
  echo "[nightly] run batch benchmark: $BATCH_PATH"
  env PYTHONPATH=src python3 -m mpa_f5.cli batch-run \
    --tasks-file "$BATCH_PATH" \
    --provider mock \
    --model mock-echo \
    --multi-agent \
    --multi-agent-mode native8 \
    --log-dir data
fi

echo "[nightly] retrain policy from logs"
env PYTHONPATH=src python3 -m mpa_f5.cli train-policy --log-dir data

echo "[nightly] done"
