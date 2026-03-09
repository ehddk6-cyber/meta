from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from mpa_f4.models import new_id
from mpa_f4.providers import ProviderConfig, run_target_prompt


HANDOFF_BEGIN = "[WRITER_HANDOFF_BEGIN]"
HANDOFF_END = "[WRITER_HANDOFF_END]"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _extract_handoff(text: str) -> tuple[str | None, str]:
    m = re.search(re.escape(HANDOFF_BEGIN) + r"\s*(.*?)\s*" + re.escape(HANDOFF_END), text, flags=re.S)
    if not m:
        return None, "marker_not_found"
    content = m.group(1).strip()
    if not content:
        return None, "empty_handoff_block"
    return content, "extracted_marker_block"


def _extract_data_lines(data_text: str) -> list[str]:
    return [line.rstrip() for line in data_text.splitlines() if line.strip()]


def _find_line(lines: list[str], prefix: str) -> str:
    for line in lines:
        if line.strip().startswith(prefix):
            return line.strip()
    return f"{prefix} UNKNOWN"


def _collect_block(lines: list[str], start_prefix: str, stop_prefixes: list[str]) -> list[str]:
    out: list[str] = []
    capturing = False
    for line in lines:
        s = line.strip()
        if s.startswith(start_prefix):
            capturing = True
            out.append(s)
            continue
        if capturing and any(s.startswith(p) for p in stop_prefixes):
            break
        if capturing:
            out.append(s)
    return out


def _synthesize_handoff_from_data(data_text: str) -> str:
    """Build a chain-friendly WRITER handoff when provider mock cannot emit one."""
    lines = _extract_data_lines(data_text)
    company = _find_line(lines, "- 지원 회사:")
    job = _find_line(lines, "- 지원 직무:")
    level = _find_line(lines, "- 지원 경력 단계:")
    limits = _find_line(lines, "- 글자수/분량 제한:")
    skills = _find_line(lines, "- 보유 기술/역량 키워드(최대 10개):")
    research = _find_line(lines, "- 회사/직무 조사 메모(있으면):")
    style = _find_line(lines, "- 톤/스타일 요구(있으면):")

    question_block = _collect_block(
        lines,
        "- 자소서 문항(그대로):",
        ["- 글자수/분량 제한:"],
    )
    exp_block = _collect_block(
        lines,
        "- 핵심 경험 1~3개(프로젝트/인턴/대외활동/연구/업무):",
        ["- 보유 기술/역량 키워드(최대 10개):"],
    )

    # Simple heuristic question mapping for 4 common essay prompts.
    handoff = [
        "WRITER_HANDOFF",
        "",
        "## 1) 기본 식별 정보",
        company,
        job,
        level,
        limits,
        "",
        "## 2) 문항 원문",
        *question_block,
        "",
        "## 3) 경험 A/B/C 정리 (원문 보존 + STAR 분해 지시)",
        *exp_block,
        "",
        "## 4) 문항별 경험 배분표 (권장)",
        "- Q1(지원동기/기여): 경험A + 경험B 요약 참조 (도메인/운영 안정성 연결)",
        "- Q2(역량/경험): 경험A 상세 (기술적 문제해결/수치 검증)",
        "- Q3(협업/갈등): 경험C 상세 (갈등 원인 구조화/프로세스 개선)",
        "- Q4(성장/학습): 경험B 상세 우선 (한계 인식 -> 개선 루프 -> 현재 학습)",
        "",
        "## 5) 핵심 톤/스타일",
        style,
        "",
        "## 6) 금지/주의 사항",
        "- 허위/과장/팀성과의 개인 귀속 금지",
        "- 수치는 사용자 제공 값만 사용",
        "- 미확인 사실은 [NEEDS_VERIFICATION] 또는 조건형으로 표기",
        "- 문항 간 동일 경험 반복은 최소화 (재사용 시 관점 분리)",
        "",
        "## 7) [NEEDS_VERIFICATION] 목록",
        "- 회사/직무 조사 메모 중 공식 확인 전 가정 항목",
        "- 정량 미측정 성과(예: 체감상 감소) 표현",
        research,
        "",
        "## 8) 면접 방어 주의 포인트",
        "- 수치 측정 근거 설명 가능하도록 서술",
        "- 본인 역할/행동/결과를 분리해 작성",
        "- 반대 의견/초기 저항이 있었으면 필요한 범위에서 포함",
        "",
        "## 9) WRITER 실행 지침 요약",
        "- 4블록 구조: ASSUMPTIONS & MISSING FACTS / OUTLINE / DRAFT ANSWERS / SELF-CHECK",
        "- 두괄식 + STAR/R-STAR + 수치/행동 중심 + 문항 키워드 1:1 대응",
        "- Q4는 자기인식(이전 한계) + 개선 루프 + 현재 진행형 학습 포함",
        "",
        "## 10) 원본 DATA (참조용)",
        data_text.strip(),
    ]
    return "\n".join(handoff).strip()


def _build_coach_prompt(coach_prompt: str, data_text: str) -> str:
    return (
        f"{coach_prompt}\n\n"
        "[사용자 요청]\n"
        "FAST_COACH 모드로 진행하세요. 추가 질문 없이 바로 WRITER_HANDOFF 단계까지 진행하세요.\n"
        "WRITER_HANDOFF_ONLY 모드로 동작하세요.\n"
        "출력은 반드시 아래 블록만 반환하세요. 다른 설명/인사/메타 설명 금지.\n"
        f"{HANDOFF_BEGIN}\n"
        "- 지원 회사/직무/경력단계\n"
        "- 문항 원문 + 글자수 제한\n"
        "- 경험 A/B/C 정리 (STAR 기반, 본인 역할/행동/결과 분리)\n"
        "- 문항별 경험 배분표 (중복 최소화)\n"
        "- 핵심 톤/스타일\n"
        "- 금지/주의 사항\n"
        "- [NEEDS_VERIFICATION] 목록\n"
        "- 면접 방어 주의 포인트 (있으면)\n"
        "- WRITER 실행 지침 요약 (두괄식/STAR/수치 원칙/질문 충실도/경험 분산)\n"
        f"{HANDOFF_END}\n\n"
        "아래는 DATA입니다.\n\n"
        f"{data_text}\n"
    )


def _build_writer_prompt(writer_prompt: str, payload: str) -> str:
    return f"{writer_prompt}\n\n{payload.strip()}\n"


def _cover_letter_signal_summary(text: str) -> dict[str, Any]:
    checks = {
        "has_assumptions_block": "ASSUMPTIONS" in text,
        "has_outline_block": "OUTLINE" in text,
        "has_draft_answers_block": "DRAFT ANSWERS" in text,
        "has_self_check_block": "SELF-CHECK" in text,
        "mentions_needs_verification": "NEEDS_VERIFICATION" in text,
    }
    checks["marker_score"] = sum(1 for v in checks.values() if v is True)
    checks["chars"] = len(text)
    return checks


def _run(label: str, prompt: str, config: ProviderConfig) -> dict[str, Any]:
    result = run_target_prompt(
        task_id=new_id("task"),
        build_id=new_id("build"),
        candidate_id=f"cand_{label}",
        prompt=prompt,
        config=config,
    )
    return result.to_dict()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run LEAN_APEX COACH->HANDOFF->WRITER chain and direct-writer baseline")
    parser.add_argument("--repo-root", default=".")
    parser.add_argument(
        "--data-file",
        default="data/benchmarks/lean_apex_split_prompt_bench/cover_letter_data_sample.txt",
        help="Relative path from repo root to [DATA] sample file",
    )
    parser.add_argument("--output-dir", required=True, help="Directory to save prompts/outputs/report")
    parser.add_argument("--coach-version", default="v1", choices=["v1", "v2"])
    parser.add_argument("--writer-version", default="v1", choices=["v1", "v2"])
    parser.add_argument(
        "--handoff-fallback-mode",
        default="raw_data",
        choices=["raw_data", "synthesize"],
        help="When coach output has no handoff markers, use original DATA or synthesize a handoff.",
    )
    parser.add_argument("--provider", default="mock")
    parser.add_argument("--model", default="mock-echo")
    parser.add_argument("--api-key-env", default=None)
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--temperature", type=float, default=None)
    parser.add_argument("--max-output-tokens", type=int, default=None)
    args = parser.parse_args()

    root = Path(args.repo_root).resolve()
    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    asset_dir = root / "data" / "lean_apex_split_prompts"
    coach_prompt = _read(asset_dir / f"LEAN_APEX_COACH_LITE_{args.coach_version}.txt").strip()
    writer_prompt = _read(asset_dir / f"LEAN_APEX_WRITER_LITE_{args.writer_version}.txt").strip()
    data_text = _read((root / args.data_file).resolve()).strip()

    provider_config = ProviderConfig(
        provider=args.provider,
        model=args.model,
        api_key_env=args.api_key_env,
        base_url=args.base_url,
        temperature=args.temperature,
        max_output_tokens=args.max_output_tokens,
    )

    coach_stage_prompt = _build_coach_prompt(coach_prompt, data_text)
    direct_stage_prompt = _build_writer_prompt(writer_prompt, data_text)

    coach_run = _run("coach_stage", coach_stage_prompt, provider_config)
    coach_output = coach_run.get("response_text", "")
    handoff_text, handoff_status = _extract_handoff(coach_output)
    handoff_fallback_used = handoff_text is None
    handoff_fallback_mode_applied = None
    if handoff_text is None:
        if args.handoff_fallback_mode == "synthesize":
            handoff_text = _synthesize_handoff_from_data(data_text)
            handoff_status = "synthesized_from_data"
            handoff_fallback_mode_applied = "synthesize"
        else:
            handoff_fallback_mode_applied = "raw_data"
    writer_input_payload = handoff_text or data_text

    chain_stage_prompt = _build_writer_prompt(writer_prompt, writer_input_payload)
    chain_run = _run("writer_chain_stage", chain_stage_prompt, provider_config)
    direct_run = _run("writer_direct_stage", direct_stage_prompt, provider_config)

    _write(out_dir / "coach_stage_prompt.txt", coach_stage_prompt)
    _write(out_dir / "coach_stage_output.txt", coach_output)
    _write(out_dir / "writer_direct_prompt.txt", direct_stage_prompt)
    _write(out_dir / "writer_direct_output.txt", direct_run.get("response_text", ""))
    _write(out_dir / "writer_chain_prompt.txt", chain_stage_prompt)
    _write(out_dir / "writer_chain_output.txt", chain_run.get("response_text", ""))
    if handoff_text:
        _write(out_dir / "writer_handoff_extracted.txt", handoff_text)

    judge_prompt = (
        "다음 두 개의 자기소개서 결과를 비교 평가하라. 기준: 문항 충실도, 사실성, 경험 분산, 직무-기여 연결, 문장 가독성, 면접 방어성.\n"
        "A와 B 각각의 강점/약점을 적고 최종 승자를 1명 선택하라.\n\n"
        "[A = direct writer output]\n"
        f"{direct_run.get('response_text', '')}\n\n"
        "[B = coach->handoff->writer chain output]\n"
        f"{chain_run.get('response_text', '')}\n"
    )
    _write(out_dir / "manual_judge_prompt.txt", judge_prompt)

    if handoff_status == "synthesized_from_data":
        handoff_input_type = "synthesized_handoff"
    elif handoff_fallback_used:
        handoff_input_type = "original_data"
    else:
        handoff_input_type = "coach_handoff"

    report = {
        "provider": args.provider,
        "model": args.model,
        "coach_version": args.coach_version,
        "writer_version": args.writer_version,
        "data_file": str((root / args.data_file).resolve()),
        "handoff_status": handoff_status,
        "handoff_fallback_used": handoff_fallback_used,
        "handoff_fallback_mode_requested": args.handoff_fallback_mode,
        "handoff_fallback_mode_applied": handoff_fallback_mode_applied,
        "handoff_input_type_for_writer": handoff_input_type,
        "coach": {
            "run": coach_run,
            "signal": _cover_letter_signal_summary(coach_output),
        },
        "direct_writer": {
            "run": direct_run,
            "signal": _cover_letter_signal_summary(direct_run.get("response_text", "")),
        },
        "chain_writer": {
            "run": chain_run,
            "signal": _cover_letter_signal_summary(chain_run.get("response_text", "")),
        },
        "comparison": {
            "direct_chars": len(direct_run.get("response_text", "")),
            "chain_chars": len(chain_run.get("response_text", "")),
            "direct_marker_score": _cover_letter_signal_summary(direct_run.get("response_text", "")).get("marker_score"),
            "chain_marker_score": _cover_letter_signal_summary(chain_run.get("response_text", "")).get("marker_score"),
            "note": "mock provider에서는 품질 비교가 아니라 체인 흐름/파일 산출 확인용으로 해석",
        },
    }

    report_path = out_dir / "chain_vs_direct_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"saved report -> {report_path}")
    print(f"handoff_status={handoff_status} fallback={handoff_fallback_used}")
    print(
        "direct_status={d} chain_status={c}".format(
            d=direct_run.get("status"),
            c=chain_run.get("status"),
        )
    )


if __name__ == "__main__":
    main()
