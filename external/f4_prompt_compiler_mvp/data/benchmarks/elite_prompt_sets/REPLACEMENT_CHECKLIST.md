# Elite Prompt Replacement Checklist

목표:
- `seed_draft` 레코드를 실제 인간 프롬프트 원문(또는 검증된 내부 베스트 사례)로 교체
- task-type / benchmark-group / 요청-프롬프트 매칭을 유지
- provenance / quality review 메타를 남겨 재현성과 신뢰도를 확보

작업 입력 파일:
- `replacement_queue.jsonl` (교체 대상 슬롯 목록)
- `local_real_prompt_references.jsonl` (로컬 실제 human_prompt 참고셋, 비엘리트 baseline)
- `data/human_eval_train_tasks.jsonl`
- `data/human_eval_holdout_tasks.jsonl`

교체 기준 (accept):
- 실제 인간 작성 프롬프트 원문 또는 내부 검증된 베스트 사례
- 요청(`request`)과 프롬프트(`human_prompt`)의 목적이 일치
- task_type 일치 (`coding/research/agent/extraction`)
- 출처/권한 메타 기록 가능
- 과도한 장식 없이 재현 가능한 운영형 프롬프트

교체 기준 (reject):
- 모델 응답 본문을 프롬프트로 오인한 경우
- AI가 재생성한 프롬프트인데 출처가 인간 원문으로 주장되는 경우
- task_type이 맞지 않거나 요청-프롬프트 짝이 어색한 경우
- 권한/라이선스가 불명확한 외부 자료

레코드 교체 시 업데이트할 필드:
- `human_prompt` : 실제 인간 프롬프트 원문으로 교체
- `source` : 실제 소스 라벨 (예: `internal_best_prompts_repo`, `team_reviewed_prompt_bank`)
- `replacement_status` : `replaced_with_real_human_prompt`
- `provenance` :
  - `prompt_source_type` = `real_human_prompt`
  - `actual_human_prompt_verified` = `true`
  - `source_reference` = 파일/문서/레코드 식별자
  - `license_or_permission` = 사용 가능 근거
- `quality_review` :
  - `elite_claim` = `verified_elite` 또는 `candidate_needs_review`
  - `review_status` = `reviewed`
  - `reviewer`, `review_notes`, `last_reviewed_at`

권장 검수 루프:
1. `replacement_queue.jsonl`에서 슬롯 선택
2. 실제 인간 프롬프트 후보 수집/붙여넣기
3. 요청-프롬프트 매칭 검토 (task_type/목표/형식)
4. provenance / quality_review 메타 입력
5. `mpa-f4 compare --task-types <type> --save-report`로 smoke 비교
6. `human eval` 일부 추가 후 정책 재학습 반영

검수 우선순위 (추천):
1. `coding`, `research` (현재 벤치마크 활용도가 높음)
2. `agent` (안전/승인 정책 품질 차이가 큼)
3. `extraction` (스키마/null policy 우수 사례 확보 필요)
