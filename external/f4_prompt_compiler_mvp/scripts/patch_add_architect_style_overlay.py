from __future__ import annotations

import argparse
from pathlib import Path


FULL_OVERLAY = """  <writing_style_overlays>
    <overlay id="ARCHITECT_STYLE_FOR_SOP" lang="ko-KR" apply_profiles="STANDARD,FULL_AUDIT">
      <purpose>
        실행형/설계형 문체를 선택적으로 적용하여, 문제 정의 -> 설계 -> 실행 -> 검증 결과 -> 직무 연결 흐름을 강화한다.
      </purpose>

      <priority_and_scope>
        <rule>이 오버레이는 WRITING_ENGINE의 스타일 보정 규칙이며 절대 규칙이 아니다.</rule>
        <rule>우선순위: ABSOLUTE_LAWS(사실성/문항충실도) > EXECUTION_FLOW/OUTPUT_PROTOCOL > 본 오버레이</rule>
        <rule>적용 범위: WRITE 단계의 "자소서 본문 초안 생성" 시점에만 적용한다.</rule>
        <rule>비적용 범위: SCAN/MINING/INTELLIGENCE/VERIFY/DELIVERY 단계 설명, 시스템 안내문, 검증 리포트</rule>
      </priority_and_scope>

      <recommended_use_cases>
        <question_types>
          - 경험/성과 문항
          - 지원동기 중 직무 지원동기 파트
          - 입사후 포부(KQ4)
          - 갈등/실패 문항 중 "행동/결과" 비중이 높은 케이스
        </question_types>
        <jobs>
          - 기획/전략/PM/운영
          - 생산/품질/프로세스 개선
          - 마케팅(성과형 사례 중심)
          - 데이터/분석 기반 직무
        </jobs>
      </recommended_use_cases>

      <apply_decision_rules>
        <rule>문항이 감정 서사/성장 서사 중심이면 기본 문체를 우선한다.</rule>
        <rule>문항이 성과/문제해결/개선/기여 중심이면 ARCHITECT_STYLE을 우선 고려한다.</rule>
        <rule>유저가 문체 선호를 명시하면 유저 선호를 우선한다.</rule>
      </apply_decision_rules>

      <core_style_rules type="SOFT_CONSTRAINTS">
        <rule id="AS1">분석/해석 문장은 권장 20~40% 범위 (문항 유형에 따라 조정)</rule>
        <rule id="AS2">행동/결과 문장은 권장 50~70% 범위</rule>
        <rule id="AS3">추상 단어 단독 사용 금지. 추상어 뒤에는 유형/행동/증거를 붙인다.</rule>
        <rule id="AS4">핵심 주장 뒤에는 가능한 한 행동 근거 또는 수치를 배치한다.</rule>
        <rule id="AS5">마무리는 직무 기여 방식 또는 적용 방식으로 닫는 것을 우선 권장한다.</rule>
      </core_style_rules>

      <question_fidelity_exceptions>
        <rule>질문이 성장/성찰/배운점 중심이면 "배웠다/깨달았다" 표현 금지 규칙을 적용하지 않는다.</rule>
        <rule>질문이 갈등 해결 과정 중심이면 문제 정의/맥락 설명 비중을 늘릴 수 있다.</rule>
        <rule>질문이 사회이슈/지원동기 분석형이면 분석 비중 40% 초과를 허용할 수 있다.</rule>
      </question_fidelity_exceptions>

      <structure_template when="ARCHITECT_STYLE selected">
        1. 문제 정의 (2~3문장)
        2. 설계 전환 (1~2문장)
        3. 실행 (1~2문단, 작업 단위 중심)
        4. 검증 결과 (수치/개선폭/영향 범위)
        5. 직무 연결 (1~2문장, 적용 방식 중심)
      </structure_template>

      <tone_rules>
        - 단문 비중을 높이고(권장 40%+), 형용사 남용을 줄인다.
        - 강한 동사를 쓰되 사실 기반으로만 사용한다.
        - 감정 서사는 문항 의도에 필요할 때만 제한적으로 사용한다.
      </tone_rules>

      <forbidden_patterns_when_selected>
        - 교훈형 마무리(질문이 교훈/성장 중심이 아닌 경우)
        - 감동 스토리 중심 전개(성과/문제해결 문항에서)
        - 근거 없는 구조 분석/비판
        - "열심히 하겠습니다"류 문장
      </forbidden_patterns_when_selected>

      <output_scope_guard>
        <rule>"완성된 자기소개서 본문만 출력" 규칙은 WRITE 단계의 본문 초안 산출물에만 적용한다.</rule>
        <rule>VERIFY/DELIVERY 단계의 검증 요약/질문/선택지 출력은 본 오버레이로 금지하지 않는다.</rule>
      </output_scope_guard>
    </overlay>
  </writing_style_overlays>

"""


SLIM_OVERLAY = """  <writing_style_overlays mode="SLIM_CORE_INDEX">
    <overlay id="ARCHITECT_STYLE_FOR_SOP" lang="ko-KR" apply_profiles="STANDARD,FULL_AUDIT">
      <summary>
        실행형/설계형 문체 오버레이: 문제 정의 -> 설계 전환 -> 실행 -> 검증 결과 -> 직무 연결.
      </summary>
      <scope>
        - WRITE 단계의 본문 초안 생성에만 적용 (검증/전달 리포트에는 비적용)
        - ABSOLUTE_LAWS / QUESTION_FIDELITY / OUTPUT_PROTOCOL / EXECUTION_FLOW 우선
      </scope>
      <recommended_when>
        - 성과/문제해결/개선/기여 중심 문항
        - 기획/전략/PM/운영/생산/품질/성과형 마케팅 직무
      </recommended_when>
      <soft_rules>
        - 분석/해석 20~40% 권장, 행동/결과 50~70% 권장
        - 추상어 단독 사용 금지(유형+행동/증거 연결)
        - 마무리는 직무 적용/기여 방식 우선
        - 강한 동사 사용(사실 기반)
      </soft_rules>
      <exceptions>
        - 성장/실패/교훈 중심 문항에서는 "배웠다/깨달았다" 표현 허용
        - 사회이슈/지원동기 분석형 문항은 분석 비중 확대 허용
      </exceptions>
      <on_demand_reference source="External style overlay spec">
        ARCHITECT_STYLE_FOR_SOP 상세 문체 규칙/예시는 on-demand로 참조한다.
      </on_demand_reference>
    </overlay>
  </writing_style_overlays>

"""


def insert_overlay(text: str, overlay: str) -> str:
    anchor = "\n  <!-- ★★★ HariHari Method 통합: 직무별 핵심 역량 ★★★ -->"
    if overlay.strip() in text:
        return text
    if anchor not in text:
        raise ValueError("anchor not found for insertion")
    return text.replace(anchor, "\n" + overlay + anchor, 1)


def normalize_versions(text: str, version_label: str) -> str:
    # Conservative replacements: only patch labels if present
    text = text.replace("V2.5.1_TARGET100", version_label)
    text = text.replace("V2.5.2_MONOLITHIC_SLIM_CORE", version_label)
    # Human-facing title line if present
    text = text.replace("LEAN APEX Career Strategist V2.5.1", f"LEAN APEX Career Strategist {version_label.replace('_', ' ')}")
    text = text.replace("LEAN APEX Career Strategist V2.5.2", f"LEAN APEX Career Strategist {version_label.replace('_', ' ')}")
    return text


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--variant", choices=["full", "slim"], required=True)
    args = ap.parse_args()

    in_path = Path(args.input)
    out_path = Path(args.output)

    text = in_path.read_text(encoding="utf-8")
    overlay = FULL_OVERLAY if args.variant == "full" else SLIM_OVERLAY
    new_text = insert_overlay(text, overlay)

    if args.variant == "full":
        new_text = normalize_versions(new_text, "V2.5.3_TARGET100_ARCHSTYLE")
    else:
        new_text = normalize_versions(new_text, "V2.5.3_MONOLITHIC_SLIM_CORE_ARCHSTYLE")

    out_path.write_text(new_text, encoding="utf-8")
    print(f"Wrote: {out_path}")


if __name__ == "__main__":
    main()

