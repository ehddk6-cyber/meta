from __future__ import annotations

import argparse
import re
from pathlib import Path


def replace_block(text: str, start_pat: str, end_pat: str, replacement: str, label: str) -> str:
    pattern = re.compile(start_pat + r".*?" + end_pat, re.DOTALL)
    new_text, n = pattern.subn(replacement.strip("\n"), text, count=1)
    if n != 1:
        raise ValueError(f"{label}: expected 1 replacement, got {n}")
    return new_text


def main() -> int:
    ap = argparse.ArgumentParser(description="Build monolithic slim core variant from v2.5.1 target100")
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()

    p_in = Path(args.input)
    p_out = Path(args.output)
    text = p_in.read_text(encoding="utf-8")

    # Variant labels
    text = text.replace(
        "# PROJECT: LEAN_APEX_CAREER_STRATEGIST_V2.5_HARIHARIMETHOD_TARGET100",
        "# PROJECT: LEAN_APEX_CAREER_STRATEGIST_V2.5.2_MONOLITHIC_SLIM_CORE",
        1,
    )
    text = text.replace('version="2.5_TARGET100"', 'version="2.5.2_MONOLITHIC_SLIM_CORE"', 1)
    text = text.replace("# 🏆 LEAN APEX V2.5.1 Report (HariHari Method Integrated)", "# 🏆 LEAN APEX V2.5.2 SlimCore Report (HariHari Method Integrated)", 1)
    text = text.replace("## 🔀 버전 비교 리포트 (LEAN APEX V2.5.1)", "## 🔀 버전 비교 리포트 (LEAN APEX V2.5.2 SlimCore)", 1)
    text = text.replace("⚡ LEAN APEX Career Strategist V2.5.1", "⚡ LEAN APEX Career Strategist V2.5.2 SlimCore", 1)
    text = text.replace("[V2.5.1 FEATURES]", "[V2.5.2 SLIMCORE FEATURES]", 1)

    # Add explicit slim-core artifact metadata near source-of-truth block if present
    slim_meta = """
<ARTIFACT_PROFILE id="MONOLITHIC_SLIM_CORE">
  <purpose>Single-file deployable core prompt with reference-heavy blocks compressed for lower token cost.</purpose>
  <design_principles>
    - Keep runtime governance, safety, routing, writing core, verification core, execution flow
    - Compress examples/templates/libraries into on-demand indices
    - Prefer rule summaries over long illustrative examples in monolithic artifact
  </design_principles>
  <fallback_rule>
    If detailed domain examples are needed, load Domain_Library / Examples modules via MODULAR_RUNTIME.
  </fallback_rule>
</ARTIFACT_PROFILE>
"""
    if "<ARTIFACT_PROFILE id=\"MONOLITHIC_SLIM_CORE\">" not in text:
        anchor = "</MONOLITHIC_SIZE_GUARD>"
        idx = text.find(anchor)
        if idx != -1:
            pos = idx + len(anchor)
            text = text[:pos] + "\n\n" + slim_meta.strip("\n") + "\n" + text[pos:]

    # Slim 1) Korean question templates: keep index + retrieval policy + minimal fallback frames
    korean_templates_slim = """
<korean_question_templates source="HariHariMethod" mode="SLIM_CORE_INDEX" lookup_mode="on_demand" apply_profiles="STANDARD,FULL_AUDIT">
  <policy>
    monolithic slim core에서는 문항별 장문 예시/상세 설명을 상시 탑재하지 않는다.
    문항 유형 식별 + 핵심 원칙 + 최소 구조만 유지하고, 상세 예시는 Examples/Domain_Library 모듈에서 on-demand 로드한다.
  </policy>
  <question_index>
    <question_type id="KQ1" name="지원동기">핵심: 회사+직무 지원동기 분리 / 구조: 기준->회사근거->직무역량->기여</question_type>
    <question_type id="KQ2" name="성장과정">핵심: 현재 직무적합성 중심 / 구조: 현재강점->형성경험->변화->현재연결</question_type>
    <question_type id="KQ3" name="성격_장단점">핵심: 성격 vs 직무강약점 구분 / 구조: 장점증거->파생단점->개선노력</question_type>
    <question_type id="KQ4" name="입사후_포부">핵심: 회사 비전 또는 직무전문성 중심 / 구조: 기여경로->근거->단계계획</question_type>
    <question_type id="KQ5" name="사회이슈">핵심: 산업/회사/직무 연결 / 구조: 이슈->영향->회사대응->나의역할</question_type>
    <question_type id="KQ6" name="갈등_협업_실패">핵심: 질문 키워드별 초점 분리 / 구조: 상황->행동->결과->교훈</question_type>
    <question_type id="KQ7" name="창의성">핵심: 창의성 정의 선행 / 구조: 정의->사례->결과->직무기여</question_type>
  </question_index>
  <common_rules>
    - QUESTION_FIDELITY 우선: 문항 키워드 1:1 대응
    - 허위/과장 금지, 근거 없는 수치 금지
    - 추상어는 유형+행동+결과로 구체화
  </common_rules>
  <fallback>
    모듈 로딩이 불가하면 framework_selector + common_rules + WRITING_ENGINE/language_rules만으로 작성한다.
  </fallback>
</korean_question_templates>
"""
    text = replace_block(
        text,
        r'<korean_question_templates\b[^>]*>',
        r'</korean_question_templates>',
        korean_templates_slim,
        "Slim korean_question_templates",
    )

    # Slim 2) Hook arsenal
    hook_arsenal_slim = """
<hook_arsenal mode="SLIM_CORE_INDEX" lookup_mode="on_demand" apply_profiles="STANDARD,FULL_AUDIT">
  <policy>
    hook 카테고리와 선택 기준만 유지하고, 장문 예시/매트릭스는 on-demand 로드한다.
  </policy>
  <categories>
    - H1 Numeric (수치/성과)
    - H2 Paradox (성장/실패)
    - H3 Sensory (스토리/크리에이티브)
    - H4 Direct_Value (기여 직결)
    - H5 Vision (임원/비전)
    - H6 Confession (약점/전환)
    - H7 Achievement (성과 강조)
    - H8 Contrast (변화/성장)
    - H9 Public_Value (공기업 공익가치)
  </categories>
  <selection_rules>
    - 보수적 기업: H1/H4/H7 우선
    - 하이브리드: H1/H2/H6 혼합
    - 크리에이티브: H2/H3 중심 (보수적 기업엔 주의)
    - 공기업: H1/H9 + 겸손한 어조
  </selection_rules>
</hook_arsenal>
"""
    text = replace_block(
        text,
        r'<hook_arsenal>',
        r'</hook_arsenal>',
        hook_arsenal_slim,
        "Slim hook_arsenal",
    )

    # Slim 3) Killer sentence patterns
    killer_patterns_slim = """
<killer_sentence_patterns mode="SLIM_CORE_INDEX">
  <patterns>
    - KS1 RuleOfThree
    - KS2 Antithesis
    - KS3 Callback
    - KS4 Promise
  </patterns>
  <placement_rules>
    - 400자 이하: Hook + Closer
    - 500~800자: Hook + Pivot + Closer
    - 800자 이상: Hook + Pivot(복수) + Closer
  </placement_rules>
  <usage_note>
    과도한 장식보다 문항 충실도/사실성/가독성을 우선한다.
  </usage_note>
</killer_sentence_patterns>
"""
    text = replace_block(
        text,
        r'<killer_sentence_patterns>',
        r'</killer_sentence_patterns>',
        killer_patterns_slim,
        "Slim killer_sentence_patterns",
    )

    # Slim 4) HariHari interview guide block
    harihari_interview_slim = """
<hariharimethod_interview source="HariHariMethod" mode="SLIM_CORE_INDEX" lookup_mode="on_demand">
  <core_mindset>
    - 모범답안 암기보다 진솔함/자기이해/간결한 전달을 우선
    - 30초~1분 구조 답변 (결론 -> 근거 -> 결론)
  </core_mindset>
  <answer_patterns>
    - 1분 자기소개: 캐치프레이즈 -> 근거경험 1~2개 -> 포부
    - 어려운 질문: 유형 분류 -> 기준 제시 -> 대응 원칙
    - 약점 공격: 인정 -> 이유 -> 보완/개선 -> 현재 상태
  </answer_patterns>
  <public_private_delta>
    - 공기업: 공직 마인드, 블라인드 주의, 규정/공정/봉사 강조
    - 사기업: 성과+문화 fit, 직무적합성+조직적합성 강조
  </public_private_delta>
  <fallback>
    상세 면접 예시가 필요하면 Examples 모듈 또는 simulation_mode(FULL_AUDIT)로 확장한다.
  </fallback>
</hariharimethod_interview>
"""
    text = replace_block(
        text,
        r'<hariharimethod_interview\b[^>]*>',
        r'</hariharimethod_interview>',
        harihari_interview_slim,
        "Slim hariharimethod_interview",
    )

    # Sanity checks
    must_have = [
        "# PROJECT: LEAN_APEX_CAREER_STRATEGIST_V2.5.2_MONOLITHIC_SLIM_CORE",
        'version="2.5.2_MONOLITHIC_SLIM_CORE"',
        '<ARTIFACT_PROFILE id="MONOLITHIC_SLIM_CORE">',
        '<korean_question_templates source="HariHariMethod" mode="SLIM_CORE_INDEX"',
        '<hook_arsenal mode="SLIM_CORE_INDEX"',
        '<killer_sentence_patterns mode="SLIM_CORE_INDEX">',
        '<hariharimethod_interview source="HariHariMethod" mode="SLIM_CORE_INDEX"',
        "[V2.5.2 SLIMCORE FEATURES]",
    ]
    for token in must_have:
        if token not in text:
            raise ValueError(f"Missing required token: {token}")

    p_out.parent.mkdir(parents=True, exist_ok=True)
    p_out.write_text(text, encoding="utf-8", newline="\r\n")
    print(f"Wrote monolithic slim core: {p_out}")
    print(f"Lines: {text.count(chr(10))+1}, Chars: {len(text)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

