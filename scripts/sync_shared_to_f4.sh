#!/usr/bin/env bash
set -euo pipefail

HUB_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
F4_ROOT="$HUB_ROOT/external/f4_prompt_compiler_mvp"
SHARED_GOLDEN_DIR="$HUB_ROOT/shared/golden_examples"

if [[ ! -d "$F4_ROOT" ]]; then
  echo "[error] f4 root not found: $F4_ROOT" >&2
  exit 1
fi

# Default: merge all *.jsonl under shared/golden_examples
mapfile -t FILES < <(find "$SHARED_GOLDEN_DIR" -maxdepth 1 -type f -name '*.jsonl' | sort)
if [[ ${#FILES[@]} -eq 0 ]]; then
  echo "[warn] no jsonl files found in $SHARED_GOLDEN_DIR"
  exit 0
fi

for f in "${FILES[@]}"; do
  echo "[sync] import golden -> f4: $f"
  env PYTHONPATH="$F4_ROOT/src" python3 -m mpa_f5.cli import-golden-examples \
    --log-dir "$F4_ROOT/data" \
    --source "$f"
done

echo "[sync] done"
