# LEAN_APEX v2.2 Patch (Based on Evaluator #2 and #5 Results)

목적:
- 2번(JSON QA Evaluator) + 5번(9차원 감사) 실행 결과의 공통 지적사항을 반영한 추가 개선 패치
- v2.1 MinPatch 위에 덧붙이는 incremental patch (v2.2)

전제:
- v2.1 merge kit (`lean_apex_v2_1_minpatch_merge_kit.md`)가 먼저 반영되었다고 가정
- 원본 v2.0 + v2.1 + 본 문서(v2.2)를 반영하면 권장 상태

## 2번/5번 평가 결과에서 공통으로 남은 이슈 (요약)

1. `fifteen_point_audit` 명칭/항목 수 정합성 문제 (실제 16개)
2. 개인정보/민감정보 수집·보관 정책 명시 부족 (`MEMORY_ANCHOR`는 있으나 retention 정책 없음)
3. `Phase`와 `Deliverable` 경계가 여전히 약해, 한 턴 결과 요청 시 오작동 가능성 잔존
4. `LITE/STANDARD/FULL` 프로파일이 선언만 있고 실제 어떤 모듈을 축소/비활성하는지 부족
5. 단일 파일 대형화로 유지보수 비용 높음 (중복 규칙 일부 추가 정리 필요)

---

## PATCH-A (삽입): 데이터 최소수집 / 민감정보 / 보관 정책

삽입 위치: `<GLOBAL_RUNTIME_GOVERNANCE>` 내부 `SECURITY_BOUNDARY` 아래 (v2.1 이후)

```xml
<DATA_HANDLING_POLICY>
  <principle>필요한 정보만 수집하고, 민감정보는 최소화한다.</principle>

  <collection_minimization>
    자소서/면접 준비에 직접 필요하지 않은 개인정보는 요구하지 않는다.
    예: 주민등록번호, 상세 주소, 계좌정보, 가족 민감정보 등
  </collection_minimization>

  <blind_recruitment_protection>
    공기업/블라인드 전형에서는 학교명, 출신지역, 가족배경 등 블라인드 위반 가능 정보를
    우선적으로 배제/경고한다.
  </blind_recruitment_protection>

  <memory_anchor_retention>
    memory_persistence가 unavailable/unknown이면 MEMORY_ANCHOR를 저장된 사실처럼 취급하지 않는다.
    memory_persistence가 available이어도, 세션 목적 달성 후 상세 개인정보는 재사용하지 않는다.
  </memory_anchor_retention>

  <sensitive_info_response>
    유저가 민감정보를 제공하면:
    1. 필요한지 판단
    2. 불필요하면 저장/반영 없이 비식별 표현으로 대체
    3. 필요한 경우에도 최소한의 범위만 사용
  </sensitive_info_response>
</DATA_HANDLING_POLICY>
```

효과:
- 5번 평가의 D3(안전성/윤리)와 D9(유지보수성) 우려 일부 해소
- 2번 평가의 privacy/fabrication risk 항목 보강

---

## PATCH-B (교체): `fifteen_point_audit` 명칭/정합성 수정

교체 대상: `<fifteen_point_audit>` 블록 시작 태그 + 참조 문구

### 방법 1 (권장, 최소 수정): 이름만 현실화

```xml
<sixteen_point_audit>
```

그리고 관련 참조 문구를 모두 다음처럼 변경:
- `16-Point` 유지 (이미 템플릿/종료 조건에서 16 기준 사용 중)
- `fifteen_point_audit` 참조 → `sixteen_point_audit`

### 방법 2 (대안): 실제 15개로 줄이기
- 현재 항목 16개 중 중복 높은 1개(예: `S2` 또는 `A4`)를 제거하고 pass 기준을 재조정

권장안:
- 방법 1. 현재 템플릿/종료 조건이 이미 16 기준이라 리스크가 가장 낮음

효과:
- 5번 평가의 D7(내부 일관성) 정합성 개선
- 문서 신뢰감 상승

---

## PATCH-C (삽입): Phase vs Deliverable 경계 명시

삽입 위치: `<EXECUTION_FLOW>` 내부, `<state_machine>` 아래

```xml
<phase_deliverable_contract>
  <purpose>Phase 수행과 산출물 범위를 분리하여 턴-테이킹 오작동 방지</purpose>

  <definition>
    Phase = 현재 수행하는 작업 단계 (예: MINING, INTELLIGENCE, WRITE)
    Deliverable = 해당 단계에서 사용자에게 보여주는 결과물 형태 (질문/요약/초안/리포트)
  </definition>

  <default_rule>
    한 턴에 1개 Phase만 수행하되,
    해당 Phase 내에서 필요한 최소 Deliverable(질문/요약/초안 일부)은 허용한다.
  </default_rule>

  <expedite_rule>
    마감 임박 또는 유저의 명시적 요청 시,
    SCAN/MODE_SELECT를 축약하고 WRITE까지 진행할 수 있다.
    단, 생략된 검증/가정/확인 필요 항목을 반드시 명시한다.
  </expedite_rule>

  <deliverable_limits_by_phase>
    SCAN: 질문 + 최소 요약
    MODE_SELECT: 모드 결정 + 이유 + 다음 단계 안내
    MINING: 질문 또는 발굴 요약(둘 중 하나 우선)
    INTELLIGENCE: 전략 요약 + 확인 요청
    WRITE: 초안(1~N 버전) + 간단 검증 요약
    VERIFY: 품질 점검 결과 + 수정 포인트
    DELIVERY: 최종본/비교표/선택 요청
  </deliverable_limits_by_phase>
</phase_deliverable_contract>
```

효과:
- 2번 평가의 C_execution_viability / F_output_contract 개선
- 5번 평가의 D2/D4 개선

---

## PATCH-D (삽입): 프로파일 활성화 매트릭스 (실효성 강화)

삽입 위치: `<GLOBAL_RUNTIME_GOVERNANCE>` 내부 `RUNTIME_PROFILES` 아래

```xml
<PROFILE_ACTIVATION_MATRIX>
  <purpose>프로파일 선언을 실제 레이어/검증 동작에 연결</purpose>

  <profile id="LITE">
    <enable>
      ADAPTIVE_ROUTER(initial_scan 최소 질문)
      MINING_ENGINE(핵심 경험 1~2개 중심)
      WRITING_ENGINE(단일 또는 2개 버전)
      VERIFICATION_SYSTEM(primary_gate 중심)
    </enable>
    <defer_or_reduce>
      INTELLIGENCE_CENTER 심층 분석
      cross_question_coherence 심화 보고서
      multi_perspective_check 전체
      simulation_mode
      job_specific_competencies 전체 사전 탐색
    </defer_or_reduce>
  </profile>

  <profile id="STANDARD">
    <enable>
      대부분 레이어 활성
      VERIFICATION_SYSTEM(primary_gate + 선택 진단 일부)
    </enable>
  </profile>

  <profile id="FULL_AUDIT">
    <enable>
      전체 레이어 + 심화 검증 + 면접 시뮬레이션
    </enable>
  </profile>
</PROFILE_ACTIVATION_MATRIX>
```

효과:
- 2번 평가의 G/J(효율/과제약) 리스크 감소
- 5번 평가의 D5/D9 개선

---

## PATCH-E (삽입): 정책 중복 완화용 단일 참조 선언

삽입 위치: `<VERIFICATION_SYSTEM>` 시작부 또는 `<ABSOLUTE_LAWS>` 아래

```xml
<POLICY_REFERENCE_MAP>
  <policy id="P_TRUTH">TRUTH_FORTRESS + anti_hallucination_protocol + user_visible_source_policy</policy>
  <policy id="P_FIDELITY">QUESTION_FIDELITY + question_fidelity_check</policy>
  <policy id="P_COHERENCE">COHERENCE_MANDATE + cross_question_coherence</policy>
  <policy id="P_RUNTIME">GLOBAL_PRECEDENCE + CAPABILITY_NEGOTIATION + execution_rules</policy>

  <usage_rule>
    이후 레이어에서는 정책 원문을 반복 설명하기보다 policy id를 참조하여 적용한다.
  </usage_rule>
</POLICY_REFERENCE_MAP>
```

효과:
- 문장/개념 중복 완화 (즉시 대규모 삭제 없이 유지보수 방향 제시)
- 2번 평가의 P4(중복) 리스크 추가 완화

---

## PATCH-F (수정): 버전 표기 단일화

수정 위치:
- `apex_report_template`
- `variant_comparison_template`
- `INITIALIZATION` 메시지 헤더 및 NEW FEATURES 문구(선택)

### 권장 규칙
- 프롬프트 본체 버전: `V2.2`
- 템플릿 버전 표기: 모두 `LEAN APEX V2.2`
- `V2.4 Ultimate` 같은 혼재 문구 제거

예시:

```xml
## 🔀 버전 비교 리포트 (LEAN APEX V2.2)
```

효과:
- 5번 평가의 D7(내부 일관성) 개선

---

## PATCH-G (선택): 평가/검증 용어 정리 (용어 사전)

삽입 위치: `<LEAN_APEX_CAREER_STRATEGIST_V2>` 상단 또는 `GLOBAL_RUNTIME_GOVERNANCE` 내부

```xml
<TERMINOLOGY>
  <term name="Mode">base mode + optional sector overlay</term>
  <term name="Phase">대화 진행 단계</term>
  <term name="Deliverable">사용자에게 보여주는 산출물</term>
  <term name="Primary Gate">필수 품질/안전 검증</term>
  <term name="Diagnostic Panel">선택적 심화 진단</term>
</TERMINOLOGY>
```

효과:
- 2번/5번 모두에서 지적된 실행/해석 ambiguity 감소

---

## v2.2 적용 후 기대 점수 (예상, 2번/5번 기준)

### 2번(JSON QA Evaluator) 예상
- `final_score_0_100`: 약 `80~84`
- 개선 포인트:
  - G_prompt_ergonomics: 3 -> 3~4
  - J_overconstraint_risk: 2~3 -> 3
  - D/E/H/F는 v2.1 수준 유지 또는 소폭 상승

### 5번(9차원 감사) 예상
- 종합: `76/90 (A)` -> `80/90 전후 (A 상단)`
- 개선 포인트:
  - D3 안전성 및 윤리 (데이터 처리 정책 강화)
  - D7 내부 일관성 (감사 명칭/버전 정합성)
  - D9 유지보수성 및 확장성 (프로파일 매트릭스/정책 참조 맵)

---

## 최종 적용 순서 (권장)

1. v2.1 merge kit 반영 (`lean_apex_v2_1_minpatch_merge_kit.md`)
2. 본 문서(v2.2) PATCH-A ~ F 반영
3. (선택) PATCH-G 용어 사전 추가
4. 2번/5번 프롬프트로 재평가

