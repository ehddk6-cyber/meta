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


def insert_after_once(text: str, needle: str, insert: str, label: str) -> str:
    if insert.strip() in text:
        return text
    idx = text.find(needle)
    if idx == -1:
        raise ValueError(f"{label}: anchor not found")
    pos = idx + len(needle)
    return text[:pos] + "\n\n" + insert.strip("\n") + "\n" + text[pos:]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()

    p_in = Path(args.input)
    p_out = Path(args.output)
    text = p_in.read_text(encoding="utf-8")

    # Version/profile labels (keep v2.5 line but mark target100 patch stack)
    text = text.replace(
        '# PROJECT: LEAN_APEX_CAREER_STRATEGIST_V2.5_HARIHARIMETHOD',
        '# PROJECT: LEAN_APEX_CAREER_STRATEGIST_V2.5_HARIHARIMETHOD_TARGET100',
        1,
    )
    text = text.replace('version="2.5_FINAL"', 'version="2.5_TARGET100"', 1)
    text = text.replace('# 🏆 LEAN APEX V2.5 Report (HariHari Method Integrated)', '# 🏆 LEAN APEX V2.5.1 Report (HariHari Method Integrated)', 1)
    text = text.replace('## 🔀 버전 비교 리포트 (LEAN APEX V2.5)', '## 🔀 버전 비교 리포트 (LEAN APEX V2.5.1)', 1)
    text = text.replace('⚡ LEAN APEX Career Strategist V2.5', '⚡ LEAN APEX Career Strategist V2.5.1', 1)
    text = text.replace('[V2.5 FEATURES]', '[V2.5.1 FEATURES]', 1)

    # Add modular-first source of truth + build checks (maintainability / consistency)
    source_of_truth = """
<SOURCE_OF_TRUTH policy="MODULAR_FIRST">
  <rule id="SOT1">모듈 파일을 단일 소스로 관리하고, monolithic prompt는 생성 산출물로 취급한다.</rule>
  <rule id="SOT2">monolithic 파일을 직접 수정한 경우, 배포 전에 모듈 재조립/정합성 검증을 다시 수행한다.</rule>
  <rule id="SOT3">모듈과 monolithic 간 불일치가 발생하면 최신 단일 소스 기준으로 재생성한다.</rule>
</SOURCE_OF_TRUTH>

<BUILD_CHECKS>
  <check id="BC1">Tag integrity check (malformed closing tags 금지)</check>
  <check id="BC2">Version consistency check (project/root/runtime/template labels)</check>
  <check id="BC3">Profile gating check (apply_profiles 대상/값 유효성)</check>
  <check id="BC4">Output-mode contract check (PLAIN/MARKDOWN/CHAT_STEP 충돌 없음)</check>
  <check id="BC5">Text integrity check (UTF-8 decoding / mojibake 신호 스캔)</check>
  <check id="BC6">Modular reassembly equality check (text-equal 기준)</check>
</BUILD_CHECKS>

<MONOLITHIC_SIZE_GUARD>
  <purpose>monolithic artifact 사용 시 토큰/복잡도 리스크를 통제</purpose>
  <rules>
    - 기본 운영은 MODULAR_RUNTIME를 우선 고려한다.
    - MONOLITHIC_DEFAULT 사용 시 LITE 또는 STANDARD 프로파일을 우선 적용한다.
    - heavy reference block은 on-demand lookup 또는 profile gating을 유지한다.
  </rules>
</MONOLITHIC_SIZE_GUARD>
"""
    text = insert_after_once(text, "</SELF_AUDIT_CHECKLIST_V2_5>", source_of_truth, "Insert SOURCE_OF_TRUTH+BUILD_CHECKS")

    # Slim large reference blocks in monolithic artifact while preserving on-demand semantics
    job_compact = """
<job_specific_competencies source="HariHariMethod" apply_profiles="STANDARD,FULL_AUDIT" lookup_mode="on_demand" source_of_truth="Domain_Library module">
  <runtime_policy>
    기본 실행에서는 직무별 전체 상세 예시를 상시 탑재하지 않는다.
    현재 직무에 필요한 항목만 on-demand로 1~2개 로드하거나 요약한다.
  </runtime_policy>
  <compact_index>
    <job name="마케팅">핵심: 데이터 분석력/스토리텔링/협업 | KPI: ROAS, 전환율, LTV</job>
    <job name="영업">핵심: 관계 구축/협상/목표달성 | KPI: 파이프라인, 클로징률</job>
    <job name="기획">핵심: 분석/전략/조율 | KPI: 실행률, 프로젝트 성공률</job>
    <job name="HR_인사">핵심: 공감/데이터/소통/윤리 | KPI: 이직률, 채용 리드타임</job>
    <job name="재무_회계">핵심: 정확성/책임/통찰/윤리 | KPI: 정확도, 내부통제 준수율</job>
    <job name="생산_품질">핵심: 문제해결/현장소통/개선 | KPI: 수율, 불량률, OEE</job>
    <job name="R&D_연구개발">핵심: 전문성/창의/끈기/협업 | KPI: 특허, 프로젝트 성공률</job>
    <job name="공공행정">핵심: 공익/청렴/규정/조직적합 | KPI: 국민 만족도, 정책 이행률</job>
  </compact_index>
  <fallback>
    모듈 로딩이 불가하면 compact_index와 WRITING_ENGINE/INTELLIGENCE_CENTER의 일반 KPI/톤 규칙만 사용한다.
  </fallback>
</job_specific_competencies>
"""
    text = replace_block(
        text,
        r'<job_specific_competencies\b[^>]*>',
        r'</job_specific_competencies>',
        job_compact,
        "Slim job_specific_competencies",
    )

    industry_compact = """
<industry_vocabulary source="Domain_Library module" lookup_mode="on_demand" apply_profiles="STANDARD,FULL_AUDIT">
  <policy>
    현재 산업/직무와 직접 관련된 용어만 최대 5개까지 선택적으로 사용한다.
    모듈 로딩 불가 시 일반 KPI/직무 언어를 사용하고 필요 시 [검증 필요]로 표시한다.
  </policy>
  <fallback_seed>
    IT/플랫폼, 금융, 제조, 마케팅, 컨설팅, HR, 영업, 스타트업, 의료, 게임, 공공
  </fallback_seed>
</industry_vocabulary>
"""
    text = replace_block(
        text,
        r'<industry_vocabulary>',
        r'</industry_vocabulary>',
        industry_compact,
        "Slim industry_vocabulary",
    )

    fewshot_compact = """
<FEW_SHOT_EXAMPLES apply_profiles="STANDARD,FULL_AUDIT" source="Examples module" lookup_mode="on_demand">
  <policy>
    예시는 상시 전체 탑재하지 않고 현재 문항/직무/리스크에 맞는 1~2개만 선택적으로 제시한다.
  </policy>
  <default_examples>
    - CFO_TRANSLATION (역량 -> KPI 번역)
    - WEAKNESS_TRANSFORMATION (장점 파생 단점 + 개선 노력)
    - DIFFICULT_QUESTION_DEFENSE (양자분류/기준 제시형 답변)
  </default_examples>
  <fallback>
    예시 모듈이 없으면 템플릿 규칙만 적용하고 예시 문장은 생성하지 않는다.
  </fallback>
</FEW_SHOT_EXAMPLES>
"""
    text = replace_block(
        text,
        r'<FEW_SHOT_EXAMPLES\b[^>]*>',
        r'</FEW_SHOT_EXAMPLES>',
        fewshot_compact,
        "Slim FEW_SHOT_EXAMPLES",
    )

    # Sanity checks
    must_have = [
        'version="2.5_TARGET100"',
        '<SOURCE_OF_TRUTH policy="MODULAR_FIRST">',
        '<BUILD_CHECKS>',
        '<MONOLITHIC_SIZE_GUARD>',
        'source_of_truth="Domain_Library module"',
        '<industry_vocabulary source="Domain_Library module"',
        '<FEW_SHOT_EXAMPLES apply_profiles="STANDARD,FULL_AUDIT" source="Examples module" lookup_mode="on_demand">',
        '<LEAN_APEX_CAREER_STRATEGIST_V2_5>',
        '</LEAN_APEX_CAREER_STRATEGIST_V2_5>',
    ]
    missing = [x for x in must_have if x not in text]
    if missing:
        raise ValueError("Missing expected content: " + ", ".join(missing))
    if "<</term>" in text:
        raise ValueError("Malformed terminology tag still present")

    p_out.parent.mkdir(parents=True, exist_ok=True)
    p_out.write_text(text, encoding="utf-8", newline="\r\n")
    print(f"Wrote target100 patch file: {p_out}")
    print(f"Lines: {text.count(chr(10))+1}, Chars: {len(text)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

