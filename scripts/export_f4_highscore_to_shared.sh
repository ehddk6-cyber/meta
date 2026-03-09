#!/usr/bin/env bash
set -euo pipefail

HUB_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
F4_ROOT="$HUB_ROOT/external/f4_prompt_compiler_mvp"
OUT_PATH="$HUB_ROOT/shared/golden_examples/f4_highscore_export.jsonl"
MIN_SCORE="${1:-9.0}"

python3 - << PY
import json
from pathlib import Path

f4_root = Path("$F4_ROOT")
out_path = Path("$OUT_PATH")
min_score = float("$MIN_SCORE")

sessions_path = f4_root / "data" / "sessions.jsonl"
if not sessions_path.exists():
    print(f"[warn] sessions file not found: {sessions_path}")
    raise SystemExit(0)

rows = []
for line in sessions_path.read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line:
        continue
    try:
        sess = json.loads(line)
    except Exception:
        continue
    comp = sess.get("compile") or {}
    run = sess.get("run") or {}
    evals = sess.get("evaluations") or []
    if not run or run.get("status") != "success":
        continue
    if not evals:
        continue
    ev = evals[-1]
    try:
        score = float(ev.get("overall_score", 0))
    except Exception:
        score = 0.0
    if score < min_score:
        continue

    task = sess.get("task") or {}
    decision = comp.get("decision") or {}
    policy = comp.get("policy") or {}

    rows.append({
        "request": task.get("user_request_raw", ""),
        "response_text": comp.get("final_prompt", ""),
        "domain": decision.get("domain_playbook", "general"),
        "target_model_family": task.get("target_model_family", "GENERAL"),
        "intent_class": decision.get("intent_class", "OTHER"),
        "overall_score": score,
        "selected_variant": policy.get("selected_variant", "minimal"),
        "tags": ["f4_export", "highscore"],
    })

out_path.parent.mkdir(parents=True, exist_ok=True)
with out_path.open("w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\\n")

print(f"[export] wrote {len(rows)} rows -> {out_path}")
PY
