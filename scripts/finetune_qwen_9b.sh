#!/usr/bin/env bash
set -euo pipefail

# -----------------------------------------------------------------------------
# finetune_qwen_9b.sh
# 목적: collect_traces_for_ft.py로 모은 JSONL 데이터를 활용하여
#       로컬의 Qwen 9B 모델을 파인튜닝하고, Ollama로 패키징합니다.
# -----------------------------------------------------------------------------

HUB_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_SCRIPT="$HUB_ROOT/scripts/collect_traces_for_ft.py"
DATA_EXPORT="$HUB_ROOT/shared/finetune_data/qwen_9b_finetune_dataset.jsonl"
ADAPTER_OUTPUT_DIR="$HUB_ROOT/shared/finetune_models/qwen9b_adapter"

echo "[Phase 1] 데이터셋 생성 중..."
python3 "$DATA_SCRIPT"

if [ ! -f "$DATA_EXPORT" ]; then
    echo "[ERROR] 파인튜닝할 데이터셋($DATA_EXPORT)이 생성되지 않았습니다."
    exit 1
fi

COUNT=$(wc -l < "$DATA_EXPORT")
echo "[Phase 1 완료] 총 $COUNT 건의 훈련 데이터셋을 준비했습니다."

# --- 파인튜닝 주석 처리 부분 ---
# 실제 GPU 및 Unsloth, Llama-Factory 등의 환경에 맞추어 활성화해야 합니다.
# -----------------------------------------------------------------------------
echo "[Phase 2] Qwen 9B LoRA 파인튜닝 (Dry-run)"
echo "(실행 환경 GPU 세팅(Unsloth 등)에 맞춰 실제 훈련 코드를 아래에 주석 해제하여 실행하세요)"

# 예시 명령어 구조
# python3 /path/to/llama-factory/src/train.py \
#   --model_name_or_path qwen/Qwen-9B \
#   --dataset "$DATA_EXPORT" \
#   --output_dir "$ADAPTER_OUTPUT_DIR" \
#   --finetuning_type lora \
#   --lora_target q_proj,v_proj \
#   --num_train_epochs 3
# -----------------------------------------------------------------------------
# 훈련이 완료되었다고 가정하고 다음 페이즈로 넘어갑니다.

echo "[Phase 3] Ollama Modelfile 작성 및 모델 빌드"

MODEL_FILE="$HUB_ROOT/shared/finetune_models/Modelfile.qwen9b_meta"

cat << EOF > "$MODEL_FILE"
# =========================================================
# Qwen 9B Meta Prompt Generator (Fined-tuned)
# =========================================================

# 실제 GGUF 베이스 경로 또는 기본 Qwen 모델
FROM qwen3.5:14b

# (선택) Adapter 적용 시 GGUF 변환된 로라 어댑터 첨부
# ADAPTER ./qwen9b_adapter_gguf

# 기본 메타 파라미터 컨텍스트 설정
PARAMETER temperature 0.0
PARAMETER stop "<|im_end|>"
PARAMETER stop "<|im_start|>"

# 기본 시스템 프롬프트
SYSTEM """You are a highly capable Meta Prompt Engineer.
Follow the user's instructions strictly.
"""
EOF

echo "[Phase 3 완료] Modelfile 작성 됨 -> $MODEL_FILE"
echo "Ollama 모델 생성 시 다음을 실행하세요: ollama create qwen_meta_factory:9b -f $MODEL_FILE"
echo "모든 튜닝 토대 준비가 완료되었습니다."
