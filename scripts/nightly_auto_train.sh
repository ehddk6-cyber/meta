#!/usr/bin/env bash
set -euo pipefail

# -----------------------------------------------------------------------------
# nightly_auto_train.sh
# 목적: F4 MVP의 고득점 데이터를 추출하고, 일정 개수 이상 누적 시
#       meta_prompt_factory_hub의 재학습(컴파일) 파이프라인을 자동 트리거합니다.
# -----------------------------------------------------------------------------

HUB_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT_DIR="$HUB_ROOT/scripts"
DATA_EXPORT="$HUB_ROOT/shared/golden_examples/f4_highscore_export.jsonl"
MIN_TRIGGER_COUNT=40

echo "[INFO] 1. F4 운영 데이터 고득점 사례 추출 시작..."
# 기존 데이터 추출 스크립트 호출 (9.0점 이상)
bash "$SCRIPT_DIR/export_f4_highscore_to_shared.sh" 9.0 || true

# 추출된 데이터 개수 확인
if [ ! -f "$DATA_EXPORT" ]; then
    echo "[WARN] 추출된 데이터가 없습니다 ($DATA_EXPORT)"
    exit 0
fi

DATA_COUNT=$(wc -l < "$DATA_EXPORT")
echo "[INFO] 현재 누적된 고득점 데이터 개수: $DATA_COUNT"

if [ "$DATA_COUNT" -lt "$MIN_TRIGGER_COUNT" ]; then
    echo "[INFO] 누적 데이터($DATA_COUNT)가 설정된 재학습 기준치($MIN_TRIGGER_COUNT)보다 적습니다. 학습을 건너뜁니다."
    exit 0
fi

echo "[INFO] 2. 데이터 임계치 초과 - 백그라운드 자동 컴파일(Training) 트리거..."
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
NEW_ARTIFACT="$HUB_ROOT/artifacts/auto_compiler_${TIMESTAMP}.json"

echo "==========================================================="
echo "   DSPy Meta Prompt Factory CI Pipeline"
echo "   Artifact: $NEW_ARTIFACT"
echo "==========================================================="

# 컴파일 스크립트 실행 (안정성 높은 mipro 엔진 사용 지정)
python3 "$HUB_ROOT/src/meta_prompt_factory.py" \
  --optimizer mipro \
  --train-limit 50 \
  --dev-ratio 0.2 \
  --auto light \
  --num-candidates 3 \
  --num-threads 2 \
  --max-bootstrapped-demos 3 \
  --max-labeled-demos 5 \
  --enable-judge \
  --output "$NEW_ARTIFACT"

if [ $? -eq 0 ]; then
    echo "[SUCCESS] 파이프라인 컴파일 완료 및 평가 점수 레지스트리 자동 갱신"
    # registry.json 갱신 및 배포 스와핑 로직은 meta_prompt_factory.py 내부에서 수행됨.
else
    echo "[ERROR] 파이프라인 컴파일 실패"
    exit 1
fi
