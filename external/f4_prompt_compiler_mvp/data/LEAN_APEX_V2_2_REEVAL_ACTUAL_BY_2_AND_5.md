# LEAN_APEX_CAREER_STRATEGIST_V2_2_FULLPATCHED 실제 재평가 결과표 (2번/5번 기준)

기준:
- 대상 파일: `data/LEAN_APEX_CAREER_STRATEGIST_V2_2_FULLPATCHED.txt`
- 방식: 외부 API 호출 없이 Codex에서 2번/5번 평가 프롬프트 기준으로 수동 실행(감리/QA 평가)
- 검증 근거: 실제 파일 태그/문구 확인 (`GLOBAL_PRECEDENCE`, `OUTPUT_MODE_ROUTER`, `DATA_HANDLING_POLICY`, `sixteen_point_audit`, `PROMPT_INJECTION_OR_OVERRIDE` 등)

## 1) 2번 프롬프트 기준 (Prompt QA Engineer / JSON 평가 프레임)

### 요약 판정
- 도메인 특화 강점은 유지하면서, 치명 충돌(P1)과 실행 불가능 요구(P2) 대부분을 해소했다.
- 남은 리스크는 주로 길이/중복/과제약(J/G)과 단일 파일 대형 구조다.

### 점수표 (0~5 each)

| 항목 | 점수 | 근거 요약 |
|---|---:|---|
| A Objective clarity | 5 | 목적/역할/성공 기준이 여전히 명확 |
| B Constraint coherence | 4 | `GLOBAL_PRECEDENCE`, `OUTPUT_MODE_ROUTER`, `mode_resolution_policy`로 충돌 완화 |
| C Execution viability | 4 | `NO_HARD_STOP_META_CONTROL`, capability fallback, phase-deliverable 계약 추가 |
| D Hallucination control | 5 | 기존 강점 유지 + `user_visible_source_policy` 보강 |
| E Injection resilience | 4 | `SECURITY_BOUNDARY`, `PROMPT_INJECTION_OR_OVERRIDE` 케이스 추가 |
| F Output contract | 4 | `PLAIN_TEXT / MARKDOWN_REPORT / CHAT_STEP` 분리, 템플릿 apply_when 부여 |
| G Prompt ergonomics | 3 | 프로파일/정책맵 도입했지만 여전히 대형 단일 파일 |
| H Failure-mode handling | 5 | 기존 풍부 + `CAPABILITY_UNAVAILABLE` 추가 |
| I Korean job-market fit | 5 | 최상 수준 유지 |
| J Overconstraint risk | 3 | v2.0 대비 개선됐으나 규칙 수는 여전히 많음 |

### 산식 결과
- base_score = round((42/50) * 100) = 84
- penalties:
  - P1 (치명 충돌): 0
  - P2 (실행 불가능 요구): 0
  - P3 (모호한 우선순위): 0
  - P4 (과도한 중복/장문 High): 1건 = -5
- final_score = **79/100**

### v2.0 대비 변화
- 이전(2번 기준): 14/100
- 현재(v2.2 실제 적용본): **79/100**
- 변화: **+65**

---

## 2) 5번 프롬프트 기준 (9차원 감사 프레임)

### 요약 판정
- 실전 배포 관점에서 가장 큰 병목이었던 포맷/실행 충돌은 해소되었고, 운영 현실성/안전성/유지보수성이 의미 있게 상승했다.
- 다만 여전히 대형 프롬프트 구조라 `LLM 실행 현실성(D5)`과 `유지보수성(D9)`은 추가 압축 여지가 있다.

### 차원별 점수 (0~10)

| 차원 | 점수 | 근거 요약 |
|---|---:|---|
| D1 구조적 완성도 | 9 | 레이어 구조 강점 유지, 거버넌스/프로파일 계층 추가로 더 명확 |
| D2 지시 명확성 및 실행 가능성 | 8 | 우선순위/모드해결/phase-deliverable 계약 추가 |
| D3 안전성 및 윤리 | 9 | 데이터 처리 정책, 인젝션/override 거부, 블라인드 보호 강화 |
| D4 사용자 경험 설계 | 8 | 기본 UX 강점 유지, expedite/축약 경로가 더 현실적 |
| D5 LLM 실행 현실성 | 7 | STOP 강제 제거 및 fallback 개선, 하지만 여전히 대형/복잡 |
| D6 도메인 특화 적합성 | 10 | 한국 취업시장 특화 강점 유지 |
| D7 내부 일관성 | 8 | 포맷 충돌 해소, 감사 명칭(`sixteen_point_audit`) 정합성 개선 |
| D8 검증 및 품질 보증 체계 | 8 | `verification_execution_policy`로 과부하 완화 |
| D9 유지보수성 및 확장성 | 8 | `PROFILE_ACTIVATION_MATRIX`, `POLICY_REFERENCE_MAP`, 버전 표기 정리로 개선됐지만 단일 파일 응집은 여전함 |

### 종합 점수
- 합계: **75/90**
- 등급: **A (소폭 개선 후 배포 가능)**

### v2.0 대비 변화
- 이전(5번 기준): 63/90 (B)
- 현재(v2.2 실제 적용본): **75/90 (A)**
- 변화: **+12**

---

## 3) 핵심 개선 효과 (실제 적용본 기준 확인됨)

| 개선 항목 | 상태 | 확인 근거 |
|---|---|---|
| 전역 우선순위 도입 | 완료 | `<GLOBAL_PRECEDENCE>` |
| 런타임 capability fallback | 완료 | `<CAPABILITY_NEGOTIATION>` |
| 개인정보/민감정보 정책 | 완료 | `<DATA_HANDLING_POLICY>` |
| 모드 우선순위/공기업 오버레이 | 완료 | `<mode_resolution_policy>` |
| 검증 경량화 정책 | 완료 | `<verification_execution_policy>` |
| Phase vs Deliverable 계약 | 완료 | `<phase_deliverable_contract>` |
| 출력 모드 분리 | 완료 | `<OUTPUT_MODE_ROUTER>`, `apply_when=\"...\"` |
| 인젝션/override 에러 처리 | 완료 | `<case id=\"PROMPT_INJECTION_OR_OVERRIDE\">` |
| 감사 명칭 정합성 수정 | 완료 | `<sixteen_point_audit>` |

---

## 4) 남은 우선 개선 과제 (다음 버전 권장)

1. 단일 파일 분할 (`Core Runtime` / `Domain Library` / `Templates` / `Examples`)
2. `LITE` 프로파일에서 실제 비활성 태그를 더 명확히 강제 (현재는 선언 중심)
3. 검증 항목 중복 통합 (`quality_scorecard`, `sixteen_point_audit`, `multi_perspective_check` 일부)
4. 출력 계약에 `CHAT_STEP`용 경량 템플릿 추가 (현재는 라우터 중심)
