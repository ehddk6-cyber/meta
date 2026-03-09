from __future__ import annotations

import argparse
import re
from pathlib import Path


def insert_after_once(text: str, needle: str, insert: str, label: str) -> str:
    if insert.strip() in text:
        return text
    idx = text.find(needle)
    if idx == -1:
        raise ValueError(f"{label}: anchor not found")
    pos = idx + len(needle)
    return text[:pos] + "\n\n" + insert.strip("\n") + "\n" + text[pos:]


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if new in text and old not in text:
        return text
    if old not in text:
        raise ValueError(f"{label}: old text not found")
    return text.replace(old, new, 1)


def replace_block(text: str, tag: str, replacement: str, label: str) -> str:
    pattern = re.compile(rf"<{tag}\b[^>]*>.*?</{tag}>", re.DOTALL)
    if replacement.strip() in text:
        return text
    out, n = pattern.subn(replacement.strip("\n"), text, count=1)
    if n != 1:
        raise ValueError(f"{label}: expected 1 replacement, got {n}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output)
    text = input_path.read_text(encoding="utf-8")

    # 1) Fix and expand TERMINOLOGY block (also fixes malformed closing tags introduced earlier)
    terminology_v23 = """<TERMINOLOGY>
  <term name="Mode">base mode + optional sector overlay</term>
  <term name="Phase">대화 진행 단계</term>
  <term name="Deliverable">사용자에게 보여주는 산출물</term>
  <term name="Primary Gate">필수 품질/안전 검증</term>
  <term name="Diagnostic Panel">선택적 심화 진단</term>
  <term name="Tagged Block">apply_profiles 속성으로 프로파일별 활성/비활성을 제어하는 섹션</term>
  <term name="CHAT_STEP">대화 진행용 경량 출력 모드</term>
</TERMINOLOGY>"""
    text = replace_block(text, "TERMINOLOGY", terminology_v23, "TERMINOLOGY v2.3")

    # 2) Add profile enforcement rules (actual LITE skip behavior)
    profile_enforcement_rules = """<PROFILE_ENFORCEMENT_RULES>
  <purpose>LITE/STANDARD/FULL_AUDIT 프로파일이 선언에 그치지 않고 실제 태그 실행에 반영되도록 강제</purpose>
  <rule id="PE1">
    apply_profiles 속성이 없는 블록은 기본적으로 모든 프로파일에서 사용 가능하다.
  </rule>
  <rule id="PE2">
    apply_profiles 속성이 있는 블록은 현재 프로파일이 포함될 때만 실행한다.
    제외된 경우에는 블록 내용을 수행하지 않고, 필요 시 축약 안내만 제공한다.
  </rule>
  <rule id="PE3">
    LITE 프로파일에서는 다음 heavy block을 기본 비활성한다:
    cross_question_coherence, job_specific_competencies, FEW_SHOT_EXAMPLES, multi_perspective_check, simulation_mode
  </rule>
  <rule id="PE4">
    STANDARD 프로파일에서는 multi_perspective_check는 선택 실행, FULL_AUDIT에서 우선 실행한다.
  </rule>
</PROFILE_ENFORCEMENT_RULES>"""
    text = insert_after_once(text, "</PROFILE_ACTIVATION_MATRIX>", profile_enforcement_rules, "Insert PROFILE_ENFORCEMENT_RULES")

    # 3) Tag heavy blocks for profile-aware execution (LITE actual disable)
    tag_replacements = [
        ("<cross_question_coherence>", '<cross_question_coherence apply_profiles="STANDARD,FULL_AUDIT" lite_behavior="skip_and_emit_notice">'),
        (
            '<job_specific_competencies source="HariHariMethod">',
            '<job_specific_competencies source="HariHariMethod" apply_profiles="STANDARD,FULL_AUDIT" lookup_mode="on_demand">',
        ),
        ("<FEW_SHOT_EXAMPLES>", '<FEW_SHOT_EXAMPLES apply_profiles="STANDARD,FULL_AUDIT">'),
        ("<simulation_mode>", '<simulation_mode apply_profiles="FULL_AUDIT">'),
        ("<multi_perspective_check>", '<multi_perspective_check role="diagnostic_panel" apply_profiles="FULL_AUDIT">'),
        ("<quality_obsession_checks>", '<quality_obsession_checks role="diagnostic_panel" apply_profiles="STANDARD,FULL_AUDIT">'),
    ]
    for old, new in tag_replacements:
        if old in text and new not in text:
            text = text.replace(old, new, 1)

    # 4) Verification overlap integration: canonical matrix + compaction rules + role attributes
    verification_canonical = """<VERIFICATION_CANONICAL_MATRIX>
  <purpose>중복되는 검증 항목을 공통 기준으로 정규화하여 scorecard/audit/panel 간 중복을 줄인다</purpose>

  <dimension id="V1">팩트 무결성 / 과장·귀속 오류 방지</dimension>
  <dimension id="V2">문항 키워드 정확 대응 (Question Fidelity)</dimension>
  <dimension id="V3">직무/기업 적합성 및 인재상 키워드 반영</dimension>
  <dimension id="V4">구체성(행동/수치/결과) 및 면접 방어 가능성</dimension>
  <dimension id="V5">문체/금지패턴/글자수/출력 형식 준수</dimension>
  <dimension id="V6">전체 일관성(Coherence) 및 문항 간 역할 분산</dimension>

  <mapping>
    quality_scorecard = scoring_view
    sixteen_point_audit = gate_audit_view
    multi_perspective_check = diagnostic_panel_view
    quality_obsession_checks = quick_diagnostic_view
  </mapping>
</VERIFICATION_CANONICAL_MATRIX>

<verification_compaction_rules>
  <rule id="VC1">
    동일 검증 차원을 scorecard/audit/panel에서 반복 계산하지 말고, 기본 판단은 VERIFICATION_CANONICAL_MATRIX 기준으로 재사용한다.
  </rule>
  <rule id="VC2">
    LITE 프로파일에서는 V1, V2, V5 중심으로 평가하고 나머지는 경고/후속과제로 미룰 수 있다.
  </rule>
  <rule id="VC3">
    STANDARD 프로파일에서는 V1~V5를 기본 적용하고, V6(Coherence)는 다중 문항일 때 우선 적용한다.
  </rule>
</verification_compaction_rules>"""
    text = insert_after_once(text, "</question_fidelity_check>", verification_canonical, "Insert VERIFICATION_CANONICAL_MATRIX")

    # role attributes for verification blocks
    text = replace_once(
        text,
        '<quality_scorecard max="100">',
        '<quality_scorecard max="100" role="scoring_view" derived_from="VERIFICATION_CANONICAL_MATRIX">',
        "quality_scorecard role",
    )
    text = replace_once(
        text,
        "<sixteen_point_audit>",
        '<sixteen_point_audit role="gate_audit_view" derived_from="VERIFICATION_CANONICAL_MATRIX">',
        "sixteen_point_audit role",
    )
    # multi_perspective_check, quality_obsession_checks may already be replaced above
    if '<multi_perspective_check role="diagnostic_panel" apply_profiles="FULL_AUDIT">' not in text:
        text = replace_once(text, "<multi_perspective_check>", '<multi_perspective_check role="diagnostic_panel" apply_profiles="FULL_AUDIT">', "multi_perspective_check role")
    if '<quality_obsession_checks role="diagnostic_panel" apply_profiles="STANDARD,FULL_AUDIT">' not in text:
        text = replace_once(text, "<quality_obsession_checks>", '<quality_obsession_checks role="diagnostic_panel" apply_profiles="STANDARD,FULL_AUDIT">', "quality_obsession_checks role")

    # 5) Add CHAT_STEP lightweight template (output contract gap)
    chat_step_template = """<chat_step_template apply_when="CHAT_STEP">
  <purpose>멀티턴 진행 중 사용자 부담을 줄이는 경량 출력 템플릿</purpose>

  <global_shape>
    [현재 단계: {PHASE}]
    - 목적: {이번 턴 목표}
    - 필요한 입력: {질문 1~3개 또는 없음}
    - 현재 산출물: {요약/초안/전략/검증 결과}
    - 다음 단계: {예정 단계}
  </global_shape>

  <phase_variants>
    <phase id="SCAN">
      [현재 단계: SCAN]
      - 목적: 상황/마감/타깃/컨디션 파악
      - 질문: 핵심 질문 3개 (LITE) 또는 6개 (STANDARD/FULL)
      - 다음 단계: MODE_SELECT
    </phase>

    <phase id="MODE_SELECT">
      [현재 단계: MODE_SELECT]
      - 결정: BASE={mode}, OVERLAY={public_overlay_or_none}
      - 이유: {1~2문장}
      - 생략/축약 여부: {있음/없음}
      - 다음 단계: {MINING 또는 WRITE}
    </phase>

    <phase id="MINING">
      [현재 단계: MINING]
      - 목적: 핵심 경험/강점 발굴
      - 질문 또는 요약: {둘 중 하나 우선}
      - 확인 필요: {불명확 수치/역할/성과}
      - 다음 단계: INTELLIGENCE
    </phase>

    <phase id="INTELLIGENCE">
      [현재 단계: INTELLIGENCE]
      - 전략 요약: {Pain Point / KPI / 톤 / 차별화}
      - 정보 상태: {공식근거/추론/검증 필요}
      - 다음 단계: WRITE
    </phase>

    <phase id="WRITE">
      [현재 단계: WRITE]
      - 초안 버전: {SAFE/MODERATE/BOLD/PUBLIC 중 해당}
      - 검증 상태: {Primary Gate 기준 요약}
      - 다음 단계: VERIFY 또는 DELIVERY
    </phase>

    <phase id="VERIFY">
      [현재 단계: VERIFY]
      - 통과: {Primary Gate 결과}
      - 수정 포인트: {상위 1~3개}
      - 다음 단계: DELIVERY 또는 재작성
    </phase>

    <phase id="DELIVERY">
      [현재 단계: DELIVERY]
      - 제공물: {최종본/비교표/선택 요청}
      - 남은 옵션: {다음 문항/면접 준비/최종 검토}
    </phase>
  </phase_variants>
</chat_step_template>"""
    text = insert_after_once(text, "</OUTPUT_MODE_ROUTER>", chat_step_template, "Insert chat_step_template")

    # 6) Minor version label updates to match v2.3
    text = text.replace("LEAN APEX V2.2", "LEAN APEX V2.3")
    text = text.replace("LEAN APEX V2.0 Report", "LEAN APEX V2.3 Report")
    text = text.replace("LEAN APEX Career Strategist V2.0", "LEAN APEX Career Strategist V2.3")

    # 7) Add modularization hint/manifest section (kept inside prompt as metadata)
    modular_manifest = """<MODULARIZATION_HINTS version="2.3">
  <purpose>프롬프트 유지보수 시 단일 대형 파일 대신 모듈 단위 관리 권장</purpose>
  <recommended_modules>
    <module name="Core_Runtime">GLOBAL_RUNTIME_GOVERNANCE, ABSOLUTE_LAWS, ADAPTIVE_ROUTER, MINING_ENGINE, VERIFICATION_SYSTEM, EXECUTION_FLOW, ERROR_HANDLING, INTERVIEW_BRIDGE, EMOTIONAL_CALIBRATION, INITIALIZATION</module>
    <module name="Domain_Library">INTELLIGENCE_CENTER, WRITING_ENGINE</module>
    <module name="Templates">OUTPUT_PROTOCOL</module>
    <module name="Examples">FEW_SHOT_EXAMPLES</module>
  </recommended_modules>
</MODULARIZATION_HINTS>"""
    text = insert_after_once(text, "</TERMINOLOGY>", modular_manifest, "Insert MODULARIZATION_HINTS")

    # 8) Sanity checks
    must = [
        "<PROFILE_ENFORCEMENT_RULES>",
        'apply_profiles="STANDARD,FULL_AUDIT"',
        "<VERIFICATION_CANONICAL_MATRIX>",
        "<verification_compaction_rules>",
        '<quality_scorecard max="100" role="scoring_view" derived_from="VERIFICATION_CANONICAL_MATRIX">',
        '<sixteen_point_audit role="gate_audit_view" derived_from="VERIFICATION_CANONICAL_MATRIX">',
        '<chat_step_template apply_when="CHAT_STEP">',
        "<MODULARIZATION_HINTS version=\"2.3\">",
    ]
    missing = [m for m in must if m not in text]
    if missing:
        raise ValueError("Missing expected v2.3 content: " + ", ".join(missing))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(text, encoding="utf-8", newline="\r\n")
    print(f"Patched v2.3 file written: {output_path}")
    print(f"Lines: {text.count(chr(10)) + 1}, Chars: {len(text)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

