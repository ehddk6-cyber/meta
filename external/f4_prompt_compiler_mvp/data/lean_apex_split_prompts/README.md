# LEAN_APEX Split Prompts (F4-Derived)

이 폴더는 `LEAN_APEX_CAREER_STRATEGIST_V2.5.3`를 그대로 원샷 생성에 쓰지 않고,
우리 프로젝트(F4)의 설계 원칙으로 분해/증류한 파생 자산입니다.

구성:
- `LEAN_APEX_COACH_LITE_v1.txt`: 발굴/전략/문항 매핑/면접 브릿지용 (멀티턴 코칭)
- `LEAN_APEX_COACH_LITE_v2.txt`: 체인 실행용 handoff 마커 강제(`WRITER_HANDOFF_ONLY`) 강화 버전
- `LEAN_APEX_COACH_LITE_v2_1.txt`: handoff 사실대조/무추가 사실 가드 강화 버전
- `LEAN_APEX_WRITER_LITE_v1.txt`: 원샷 생성용 경량 실행 프롬프트
- `LEAN_APEX_WRITER_LITE_v2.txt`: v1 대비 Q4(성장/학습) 자기인식/개선 루프 강화 버전
- `LEAN_APEX_WRITER_LITE_v2_1.txt`: v2 대비 제출 안전성(분량/태그/스포일러) 패치 버전
- `LEAN_APEX_WRITER_LITE_v2_2.txt`: v2.1 대비 사실성(무추가 사실)·글자수 검증 강화 버전

핵심 의도:
- COACH와 WRITER를 분리해 운영 오버헤드와 생성 품질을 분리 관리
- LEAN_APEX의 강점(질문 충실도, 경험 분산, 면접 방어성)을 유지
- 원샷 생성에서는 규칙 밀도를 높이고 분기/모드 오버헤드를 줄임

버전 메모:
- COACH v1: 기본 코칭/발굴/전략 분리 버전
- COACH v2: WRITER 체인 연결용 handoff 마커/출력 계약 강화 버전
- COACH v2.1: handoff에 NO_INVENTION_GUARD 포함, DATA 외 신규 사실 추가 금지 강화
- WRITER v1: 기본 분리/증류 버전 (원샷 품질 + 경험 분산 강화)
- v2: 자기소개서 Q4(성장/학습)에서 자기인식/약점-개선 루프를 더 강하게 유도
- WRITER v2.1: 문항별 90~95% 분량 안전 마진, DRAFT 메타 태그 비노출, Q1 스포일러 최소화 규칙 추가
- WRITER v2.2: DATA 외 신규 사실 금지 강화, 글자수 목표 미충족 시 SELF-CHECK 실패 표기 강제, 최종 사실대조 단계 추가

벤치마크:
- `data/benchmarks/lean_apex_split_prompt_bench/` 및 `scripts/build_lean_apex_split_compare_benchmark.py` 참고
