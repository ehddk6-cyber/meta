# Shared Pipeline (DSPy 학습 + F4 운영 통합)

## 목적
- 코드베이스는 분리 유지
  - 운영: `external/f4_prompt_compiler_mvp`
  - 학습/실험: `meta_prompt_factory_hub` (DSPy)
- 데이터만 공용 경로로 통합
  - `shared/golden_examples`
  - `shared/benchmarks`
  - `shared/reports`

## 운영 표준 루프
1. F4 실사용 생성 + 피드백 축적
2. 고득점 사례를 공유 골든으로 export
3. 공유 골든을 F4에 re-import
4. batch/compare로 holdout 검증

## 명령

### 1) F4 고득점 사례를 공유 골든으로 내보내기
```bash
bash /root/meta_prompt_factory_hub/scripts/export_f4_highscore_to_shared.sh 9.0
```

### 2) 공유 골든을 F4에 주입
```bash
bash /root/meta_prompt_factory_hub/scripts/sync_shared_to_f4.sh
```

### 3) F4 장기 최적화 실행
```bash
cd /root/meta_prompt_factory_hub/external/f4_prompt_compiler_mvp
./scripts/nightly_optimize.sh /root/meta_prompt_factory_hub/shared/golden_examples/f4_highscore_export.jsonl /root/meta_prompt_factory_hub/shared/benchmarks/batch_tasks.jsonl
```

## JSONL 예시 (golden)
```json
{"request":"B2B 랜딩페이지 카피 프롬프트 작성","response_text":"<instructions>...</instructions>","domain":"creative","target_model_family":"GPT","intent_class":"CREATIVE","overall_score":9.8,"tags":["golden","v1"]}
```
