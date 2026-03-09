# Curated 100 Prompt Catalog: Auto Labeling Rules (v1)

이 문서는 `curated_100_prompts.csv`에 적용한 자동 라벨링 규칙을 요약합니다.

## 1) `record_role` 분류 규칙 (요약)

- `core_prompt`
  - `rep=Y` 이고 `You are ...`, `Your task is ...`, `INSTRUCTIONS:` 등 완결된 역할/과업 문장이 있는 경우
  - 예외적으로 `rep=Y` + 충분한 길이(대략 80자+)이면 core로 승격
- `policy_fragment`
  - `CORE MISSION:`, `PERSONA:`, `FACTUALITY AND ACCURACY:`, `AUTONOMY & PLANNING:` 등 섹션 조각
- `format_contract_fragment`
  - `Output Format:`, `Return only JSON`, JSON-only 응답 계약 문구
- `example_input`
  - `User: ...`, `Human: ...`, `fixed_responses[...]`, `My first request is ...`, 입력 예시/테스트 케이스
- `example_output`
  - JSON/배열/객체 형태로 시작하는 출력 예시
- `warning_or_policy_note`
  - 경고/주의 문구 중심(예: prompt injection 경고)으로 완결 프롬프트가 아닌 항목
- `template_stub` / `format_or_completion_wrapper`
  - 매우 짧은 래퍼/턴 포맷/스텁

## 2) `standalone_usable` 규칙

- `true`
  - `core_prompt` (텍스트 길이 너무 짧지 않은 경우)
  - 이미지 프롬프트(텍스트 compare용은 아니지만 standalone로 간주)
- `false`
  - fragment / policy note / format-only / example input-output / wrapper / stub

## 3) `benchmark_ready` (row-level) 규칙

- `true` (`standalone_compare_candidate`)
  - `modality=text`
  - `catalog_task_type ∈ {coding, research, agent, extraction}`
  - `standalone_usable=true`
  - 경고 노트 단독 항목이 아님
- `false`
  - 이미지 모달리티
  - F4 compare focus 밖 task type
  - fragment/example라서 `bundle_required_or_fragment`

## 4) `group_id` 번들 재구성 템플릿 규칙

- `rep=Y` 또는 `core_prompt`를 중심으로 bundle core slot 구성
- 나머지를 역할별 슬롯으로 배치:
  - `policy_fragments`
  - `output_contract_fragments`
  - `example_input_or_user_template`
  - `example_output`
  - `supporting_misc`
- text + F4 focus task + core 존재 시 `bundle_compare_ready=true`

## 5) F4 학습용 추천(P-ID) 점수 기준 (요약)

- task_type 일치/인접성
- `core_prompt` / fragment 재사용성
- output contract / grounding / tool-op 패턴 존재
- source_type / level / row 품질 점수
- group 다양성 유지 (한 group 과집중 방지)
