# Elite Human Prompt Sets (Task-Split)

이 디렉터리는 "상위 인간 프롬프트" 벤치마크를 태스크 타입별로 수집/관리하기 위한 기본 구조입니다.

파일 구성:
- `coding.jsonl`
- `research.jsonl`
- `agent.jsonl`
- `extraction.jsonl`
- `career.jsonl`

운영 원칙:
- 각 줄은 하나의 JSON 객체(JSONL)
- 동일 비교를 위해 같은 `request`를 사용하고, `human_prompt`만 인간 작성본으로 넣습니다
- `human_tier`는 가능하면 `top0.1` / `elite` 같은 값으로 표기합니다
- `target_model_family`는 비교 대상군에 맞춰 지정합니다 (`GPT`, `CLAUDE`, `GEMINI`, `GROK`, `GENERAL`)

권장 레코드 스키마(예시):

```json
{
  "label": "coding_refactor_minimal_patch_001",
  "task_type": "coding",
  "benchmark_group": "elite",
  "human_tier": "top0.1",
  "request": "버그 원인 분석 후 최소 수정과 회귀 테스트까지 포함하는 프롬프트를 작성해줘",
  "human_prompt": "역할/목표, 재현 절차, 최소 수정 원칙, 테스트 검증 순서를 포함한 실행 프롬프트...",
  "target_model_family": "GPT",
  "notes": "실제 우수 사례에서 추출/정제"
}
```

반복 비교 실행 예시 (동일 모델/동일 조건):

```bash
mpa-f4 compare \
  --compare-file data/benchmarks/elite_prompt_sets \
  --task-types coding research career \
  --provider mock \
  --model mock-echo \
  --rubric-version auto_v2 \
  --rounds 3 \
  --temperature 0.2 \
  --max-output-tokens 256 \
  --save-report
```

인간 평가 섞어서 편향 보정:
- compare로 F4 세션을 누적 저장 (`--persist-f4-sessions`)
- 일부 케이스에 `feedback` 또는 `import-feedback-sheet`로 human eval 추가
- 정책 재학습(`train-policy`) 시 human+auto 혼합 가중치/보정이 자동 적용됩니다
