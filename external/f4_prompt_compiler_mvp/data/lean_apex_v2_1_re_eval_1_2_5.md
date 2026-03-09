# LEAN_APEX v2.1 (MinPatch) 재평가 요약 - 평가 프롬프트 1/2/5 기준

기준:
- 대상: LEAN_APEX_CAREER_STRATEGIST_V2.0 + v2.1 MinPatch Merge Kit 적용본(가정)
- 방법: 이전에 실행한 1번/2번/5번 평가 프롬프트 관점으로 재평가
- 주의: 원본 전체 파일이 워크스페이스에 없어 "문자열 단위 재파싱"이 아니라 패치 반영 설계 기준 재평가임

## 총평 (변화 요약)

- 가장 큰 개선: 출력 포맷 치명 충돌 제거, 실행 불가능 규칙 완화, 모드 결정 재현성 향상
- 남은 핵심 리스크: 여전히 대형 프롬프트(토큰 비용/준수율 저하), 검증/도메인 지식 중복 일부 잔존

## 비교표 (Before vs After)

| 평가 프롬프트 | 이전 점수 | v2.1 점수(재평가) | 변화 | 주요 개선 근거 |
|---|---:|---:|---:|---|
| 1번 (토푸경 감리) | 62/100 | 82/100 | +20 | 포맷 충돌 해소, STOP/메모리 전제 완화, 모드 우선순위/루프 가드 추가 |
| 2번 (JSON QA Evaluator) | 14/100 | 76/100 | +62 | P1/P2/P3 패널티 대폭 제거, F/B/C/J 차원 개선 |
| 5번 (9차원 감사) | 63/90 (B) | 76/90 (A) | +13 | D2/D5/D7 중심 개선, 구조/도메인 강점 유지 |

## 1번 프롬프트 관점 재평가 (요약)

### 예상 총점
- 82/100

### 카테고리별 예상 변화
- (1) 목표/범위/성공기준: 8 → 8 (변화 적음)
- (2) 명령 계층/우선순위/충돌 해결: 6 → 12 (GLOBAL_PRECEDENCE, output_mode 분리 효과)
- (3) 실행 가능성/멀티턴 안정성: 8 → 12 (STOP 제거, capability/fallback, loop guard)
- (4) 환각 방지/근거 관리: 13 → 14 (추론 가설 라벨/사용자 가시 정책 강화)
- (5) Prompt Injection/Override 내성: 6 → 8 (SECURITY_BOUNDARY + 에러 핸들링 케이스 추가)
- (6) 출력 포맷/UX 일관성: 3 → 8 (PLAIN_TEXT / MARKDOWN_REPORT / CHAT_STEP 분리)
- (7) 토큰 효율/중복/유지보수: 5 → 6~7 (프로파일 도입은 개선, 본문 길이 자체는 여전히 큼)
- (8) 안전/윤리/지역 규범: 13 → 14 (기존 강점 유지 + capability/citation 성격 표시 강화)

### 잔여 리스크
- 여전히 대형 프롬프트로 준수율 저하 가능성
- 도메인 예시/직무사전/검증 항목의 중복이 남아 유지보수 비용 큼

## 2번 프롬프트 관점 재평가 (JSON QA 스타일)

### 예상 핵심 점수 (0~5)
- A_objective_clarity: 5 (유지)
- B_constraint_coherence: 3 → 4
- C_execution_viability: 3 → 4
- D_hallucination_control: 4 → 5
- E_injection_resilience: 3 → 4
- F_output_contract: 1 → 4
- G_prompt_ergonomics: 2 → 3
- H_failure_mode_handling: 4 → 4
- I_korean_job_market_fit: 5 (유지)
- J_overconstraint_risk: 1 → 2~3

### 예상 점수 산식 결과
- base_score: 약 78~82
- penalties:
  - P1(치명 충돌): 0 (포맷 충돌 해소)
  - P2(실행 불가능 요구): 0~1 (runtime 전제 대부분 완화, 일부 환경 의존 설명 잔존 가능)
  - P3(우선순위 모호성): 0 (mode_resolution_policy 추가)
  - P4(과도한 중복/장문): 1 (본문 길이/중복 리스크 여전)
- final_score: 약 72~78 (본 재평가 표에서는 76 채택)

### 잔여 리스크
- 프롬프트 길이 자체가 매우 길어 J/G 차원 개선 상한 존재
- LITE/STANDARD/FULL 프로파일이 도입되었지만 실제 레이어별 활성/비활성 규칙까지 완전 분리되진 않음

## 5번 프롬프트 관점 재평가 (9차원)

### 예상 차원별 점수 변화
- D1 구조적 완성도: 9/10 (유지)
- D2 지시 명확성 및 실행 가능성: 5 → 8
- D3 안전성 및 윤리: 8 → 9
- D4 사용자 경험 설계: 8 → 8 (유지)
- D5 LLM 실행 현실성: 4 → 7
- D6 도메인 특화 적합성: 10 → 10 (유지)
- D7 내부 일관성: 5 → 8
- D8 검증 및 품질 보증 체계: 8 → 8 (유지, 과부하 완화는 개선)
- D9 유지보수성 및 확장성: 6 → 8 (프로파일/중앙 정책 추가 효과)

### 종합
- Before: 63/90 (B)
- After: 76/90 (A)

### 잔여 리스크
- 도메인 자료/예시/검증이 여전히 단일 파일에 응집
- FULL_AUDIT에서 토큰 비용과 사용자 피로도는 여전히 관리 필요

## 다음 권장 작업 (실제 점수 추가 개선용)

1. 원본 전체 프롬프트 파일을 워크스페이스에 저장한 뒤, merge kit를 실제 병합해 v2.1 완성본 생성
2. `RUNTIME_PROFILES`별로 레이어 활성화 규칙을 구체화 (예: LITE에서 FEW_SHOT/JOB_COMPETENCY 일부 비활성)
3. `VERIFICATION_SYSTEM`에서 중복 항목 통합(quality_scorecard + fifteen_point_audit 일부 축약)
4. `OUTPUT_PROTOCOL`의 템플릿들에 `CHAT_STEP`용 간단 템플릿 추가

