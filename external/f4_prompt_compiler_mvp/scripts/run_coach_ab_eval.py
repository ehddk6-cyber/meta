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


def _run(label: str, prompt: str, config: ProviderConfig) -> dict[str, Any]:
    result = run_target_prompt(
        task_id=new_id("task"),
        build_id=new_id("build"),
        candidate_id=f"cand_{label}",
        prompt=prompt,
        config=config,
    )
    return result.to_dict()


def _resolve_writer_prompt(asset_dir: Path, writer_default: str | None) -> tuple[str, str]:
    """
    Resolve writer prompt from manifest writer_default.
    Supported examples:
    - LEAN_APEX_WRITER_LITE_v2_1
    - LEAN_APEX_WRITER_LITE_v2
    - v2_1 / v2 / v1
    """
    key = (writer_default or "LEAN_APEX_WRITER_LITE_v2_2").strip().lower()
    filename_by_key = {
        "lean_apex_writer_lite_v1": "LEAN_APEX_WRITER_LITE_v1.txt",
        "lean_apex_writer_lite_v2": "LEAN_APEX_WRITER_LITE_v2.txt",
        "lean_apex_writer_lite_v2_1": "LEAN_APEX_WRITER_LITE_v2_1.txt",
        "lean_apex_writer_lite_v2_2": "LEAN_APEX_WRITER_LITE_v2_2.txt",
        "v1": "LEAN_APEX_WRITER_LITE_v1.txt",
        "v2": "LEAN_APEX_WRITER_LITE_v2.txt",
        "v2_1": "LEAN_APEX_WRITER_LITE_v2_1.txt",
        "v2_2": "LEAN_APEX_WRITER_LITE_v2_2.txt",
    }
    filename = filename_by_key.get(key, "LEAN_APEX_WRITER_LITE_v2_2.txt")
    path = asset_dir / filename
    return _read(path).strip(), filename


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
    lines = _extract_data_lines(data_text)
    company = _find_line(lines, "- 지원 회사:")
    job = _find_line(lines, "- 지원 직무:")
    level = _find_line(lines, "- 지원 경력 단계:")
    limits = _find_line(lines, "- 글자수/분량 제한:")
    style = _find_line(lines, "- 톤/스타일 요구(있으면):")
    research = _find_line(lines, "- 회사/직무 조사 메모(있으면):")

    question_block = _collect_block(lines, "- 자소서 문항(그대로):", ["- 글자수/분량 제한:"])
    exp_block = _collect_block(lines, "- 핵심 경험 1~3개(프로젝트/인턴/대외활동/연구/업무):", ["- 보유 기술/역량 키워드(최대 10개):"])

    return "\n".join(
        [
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
            "- Q1: 지원동기/기여 -> 경험A + 경험B 요약 (도메인/운영/가치 연결)",
            "- Q2: 역량/경험 -> 경험A 상세 (핵심 기술/문제해결/수치 검증)",
            "- Q3: 협업/갈등 -> 경험C 상세 (갈등 원인 구조화/합의/결과)",
            "- Q4: 성장/학습 -> 경험B 상세 우선 (한계 인식 -> 개선 루프 -> 현재 학습)",
            "",
            "## 5) 핵심 톤/스타일",
            style,
            "",
            "## 6) 금지/주의 사항",
            "- 허위/과장/팀성과의 개인 귀속 금지",
            "- 수치는 사용자 제공 값만 사용",
            "- 미확인 사실은 [NEEDS_VERIFICATION] 또는 조건형으로 표기",
            "- 문항 간 동일 경험 반복 최소화 (재사용 시 관점 분리)",
            "",
            "## 7) [NEEDS_VERIFICATION] 목록",
            "- 공식 확인 전 가정 정보",
            "- 정량 미측정 성과는 정성 표현 처리",
            research,
            "",
            "## 8) 면접 방어 주의 포인트",
            "- 수치/측정 근거 설명 가능성",
            "- 본인 역할/행동/결과 분리",
            "- 반대 의견/초기 저항이 있으면 필요한 범위에서 서술",
            "",
            "## 9) WRITER 실행 지침 요약",
            "- 4블록 구조 + 두괄식 + STAR/R-STAR + 수치/행동 중심",
            "- 문항 키워드 1:1 대응 + 경험 분산 유지",
            "- Q4는 자기인식(이전 한계) + 개선 루프 + 현재 진행형 학습 포함",
            "",
            "## 10) 원본 DATA (참조용)",
            data_text.strip(),
        ]
    ).strip()


def _build_coach_prompt_coach_lite(coach_prompt: str, data_text: str) -> str:
    return (
        f"{coach_prompt}\n\n"
        "[사용자 요청]\n"
        "FAST_COACH 모드로 진행하세요. WRITER_HANDOFF_ONLY 모드로 동작하세요. 추가 질문 없이 바로 WRITER_HANDOFF 단계까지 진행하세요.\n"
        "출력은 반드시 아래 마커 블록만 반환하세요. 다른 설명/인사/메타 설명 금지.\n"
        f"{HANDOFF_BEGIN}\n"
        "- 회사/직무/경력단계\n"
        "- 문항 원문 + 글자수 제한\n"
        "- 경험 A/B/C 정리 (STAR 기반)\n"
        "- 문항별 경험 배분표\n"
        "- 핵심 톤/스타일\n"
        "- 금지/주의 사항\n"
        "- [NEEDS_VERIFICATION] 목록\n"
        "- 면접 방어 주의 포인트\n"
        "- WRITER 실행 지침 요약\n"
        f"{HANDOFF_END}\n\n"
        "아래는 DATA입니다.\n\n"
        f"{data_text}\n"
    )


def _build_coach_prompt_monolithic(monolithic_prompt: str, data_text: str) -> str:
    return (
        f"{monolithic_prompt}\n\n"
        "[현재 단계: DELIVERY]\n"
        "사용자 요청: 아래 DATA를 바탕으로 원샷 작성이 아니라 WRITER에게 넘길 HANDOFF만 만들어라.\n"
        "추가 질문 없이 진행하고, 미확인 사실은 [NEEDS_VERIFICATION]로 표시하라.\n"
        "반드시 아래 마커 사이에만 출력하고, 마커 밖 텍스트는 출력하지 마라.\n"
        f"{HANDOFF_BEGIN}\n"
        "WRITER_HANDOFF\n"
        "## 1) 기본 식별 정보\n"
        "## 2) 문항 원문\n"
        "## 3) 경험 A/B/C 정리 (STAR 기반, 개인 기여 분리)\n"
        "## 4) 문항별 경험 배분표 (중복 최소화)\n"
        "## 5) 핵심 톤/스타일\n"
        "## 6) 금지/주의 사항\n"
        "## 7) [NEEDS_VERIFICATION] 목록\n"
        "## 8) 면접 방어 주의 포인트\n"
        "## 9) WRITER 실행 지침 요약\n"
        f"{HANDOFF_END}\n\n"
        "[DATA]\n"
        f"{data_text}\n"
    )


def _build_writer_prompt(writer_prompt: str, handoff_or_data: str) -> str:
    return f"{writer_prompt}\n\n{handoff_or_data.strip()}\n"


def _build_judge_prompt(data_text: str, output_a: str, output_b: str) -> str:
    return (
        "아래는 동일 DATA에 대해 두 코치(A/B)가 만든 handoff를 같은 writer에 넣어 생성된 자기소개서 결과물이다.\n"
        "평가 기준은 다음 8개다: 문항 충실도, 사실성/과장방지, 경험 분산, 직무-기여 연결, 문장 가독성, 자기인식(성장문항), 면접 방어성, 전체 일관성.\n"
        "각 기준별로 A/B 중 우세를 짧게 적고, 최종 승자(A 또는 B)를 선택하라. 동점이면 이유를 설명하라.\n"
        "A/B 각각의 약점도 2개씩 적어라.\n\n"
        "[원본 DATA 요약]\n"
        f"{data_text}\n\n"
        "[A 결과 = COACH_LITE_v2 -> WRITER]\n"
        f"{output_a}\n\n"
        "[B 결과 = Monolithic LEAN_APEX(coach mode) -> WRITER]\n"
        f"{output_b}\n"
    )


def _signal_summary(text: str) -> dict[str, Any]:
    checks = {
        "has_assumptions": "ASSUMPTIONS" in text,
        "has_outline": "OUTLINE" in text,
        "has_draft": "DRAFT ANSWERS" in text,
        "has_self_check": "SELF-CHECK" in text,
        "has_needs_verification": "NEEDS_VERIFICATION" in text,
        "chars": len(text),
    }
    checks["marker_score"] = sum(int(bool(v)) for k, v in checks.items() if k.startswith("has_"))
    return checks


def _scenario_output_dir(base: Path, scenario_id: str) -> Path:
    out = base / scenario_id
    out.mkdir(parents=True, exist_ok=True)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="A/B compare COACH_LITE v2 vs monolithic LEAN_APEX using common WRITER")
    parser.add_argument("--repo-root", default=".")
    parser.add_argument(
        "--scenario-manifest",
        default="data/benchmarks/lean_apex_split_prompt_bench/coach_ab_scenarios_v1.json",
        help="Relative path from repo root to scenario manifest JSON",
    )
    parser.add_argument("--output-dir", required=True, help="Directory to write scenario artifacts and summary")
    parser.add_argument("--coach-provider", default="mock")
    parser.add_argument("--coach-model", default="mock-echo")
    parser.add_argument("--writer-provider", default=None, help="Defaults to coach-provider")
    parser.add_argument("--writer-model", default=None, help="Defaults to coach-model")
    parser.add_argument("--judge-provider", default=None, help="Optional. If set, runs judge model on A/B outputs")
    parser.add_argument("--judge-model", default=None)
    parser.add_argument("--api-key-env", default=None)
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--temperature", type=float, default=None)
    parser.add_argument("--max-output-tokens", type=int, default=None)
    parser.add_argument(
        "--handoff-fallback-mode",
        default="synthesize",
        choices=["synthesize", "raw_data"],
        help="When coach output misses handoff marker, synthesize handoff from DATA or pass raw DATA to writer",
    )
    args = parser.parse_args()

    root = Path(args.repo_root).resolve()
    out_root = Path(args.output_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    manifest = json.loads(_read((root / args.scenario_manifest).resolve()))
    scenarios = manifest["scenarios"]
    writer_default = manifest.get("writer_default")

    asset_dir = root / "data" / "lean_apex_split_prompts"
    coach_filename = "LEAN_APEX_COACH_LITE_v2_1.txt" if (asset_dir / "LEAN_APEX_COACH_LITE_v2_1.txt").exists() else "LEAN_APEX_COACH_LITE_v2.txt"
    coach_lite_v2 = _read(asset_dir / coach_filename).strip()
    writer_prompt, writer_prompt_file = _resolve_writer_prompt(asset_dir, writer_default)
    monolithic = _read(root / "data" / "LEAN_APEX_CAREER_STRATEGIST_V2_5_3_MONOLITHIC_SLIM_CORE_ARCHSTYLE_FINAL.txt").strip()

    coach_cfg = ProviderConfig(
        provider=args.coach_provider,
        model=args.coach_model,
        api_key_env=args.api_key_env,
        base_url=args.base_url,
        temperature=args.temperature,
        max_output_tokens=args.max_output_tokens,
    )
    writer_cfg = ProviderConfig(
        provider=args.writer_provider or args.coach_provider,
        model=args.writer_model or args.coach_model,
        api_key_env=args.api_key_env,
        base_url=args.base_url,
        temperature=args.temperature,
        max_output_tokens=args.max_output_tokens,
    )
    judge_cfg = None
    if args.judge_provider and args.judge_model:
        judge_cfg = ProviderConfig(
            provider=args.judge_provider,
            model=args.judge_model,
            api_key_env=args.api_key_env,
            base_url=args.base_url,
            temperature=args.temperature,
            max_output_tokens=args.max_output_tokens,
        )

    summary: dict[str, Any] = {
        "schema_version": 1,
        "scenario_manifest": str((root / args.scenario_manifest).resolve()),
        "coach_provider": coach_cfg.provider,
        "coach_model": coach_cfg.model,
        "coach_prompt_file": coach_filename,
        "writer_provider": writer_cfg.provider,
        "writer_model": writer_cfg.model,
        "writer_prompt_file": writer_prompt_file,
        "judge_provider": None if not judge_cfg else judge_cfg.provider,
        "judge_model": None if not judge_cfg else judge_cfg.model,
        "handoff_fallback_mode": args.handoff_fallback_mode,
        "results": [],
    }

    for sc in scenarios:
        scenario_id = sc["id"]
        bench_dir = root / "data" / "benchmarks" / "lean_apex_split_prompt_bench"
        data_text = _read(bench_dir / sc["data_file"]).strip()
        request_text = _read(bench_dir / sc["request_file"]).strip()
        out_dir = _scenario_output_dir(out_root, scenario_id)

        coach_a_prompt = _build_coach_prompt_coach_lite(coach_lite_v2, data_text)
        coach_b_prompt = _build_coach_prompt_monolithic(monolithic, data_text)
        _write(out_dir / "coach_A_prompt_coach_lite_v2.txt", coach_a_prompt)
        _write(out_dir / "coach_B_prompt_monolithic.txt", coach_b_prompt)

        coach_a_run = _run(f"{scenario_id}_coachA", coach_a_prompt, coach_cfg)
        coach_b_run = _run(f"{scenario_id}_coachB", coach_b_prompt, coach_cfg)
        coach_a_out = coach_a_run.get("response_text", "")
        coach_b_out = coach_b_run.get("response_text", "")
        _write(out_dir / "coach_A_output.txt", coach_a_out)
        _write(out_dir / "coach_B_output.txt", coach_b_out)

        handoff_a, handoff_a_status = _extract_handoff(coach_a_out)
        handoff_b, handoff_b_status = _extract_handoff(coach_b_out)

        fallback_applied_a = None
        fallback_applied_b = None
        if handoff_a is None:
            if args.handoff_fallback_mode == "synthesize":
                handoff_a = _synthesize_handoff_from_data(data_text)
                handoff_a_status = "synthesized_from_data"
                fallback_applied_a = "synthesize"
            else:
                fallback_applied_a = "raw_data"
        if handoff_b is None:
            if args.handoff_fallback_mode == "synthesize":
                handoff_b = _synthesize_handoff_from_data(data_text)
                handoff_b_status = "synthesized_from_data"
                fallback_applied_b = "synthesize"
            else:
                fallback_applied_b = "raw_data"

        payload_a = handoff_a or data_text
        payload_b = handoff_b or data_text
        _write(out_dir / "handoff_A.txt", payload_a)
        _write(out_dir / "handoff_B.txt", payload_b)

        writer_a_prompt = _build_writer_prompt(writer_prompt, payload_a)
        writer_b_prompt = _build_writer_prompt(writer_prompt, payload_b)
        _write(out_dir / "writer_A_prompt.txt", writer_a_prompt)
        _write(out_dir / "writer_B_prompt.txt", writer_b_prompt)

        writer_a_run = _run(f"{scenario_id}_writerA", writer_a_prompt, writer_cfg)
        writer_b_run = _run(f"{scenario_id}_writerB", writer_b_prompt, writer_cfg)
        writer_a_out = writer_a_run.get("response_text", "")
        writer_b_out = writer_b_run.get("response_text", "")
        _write(out_dir / "writer_A_output.txt", writer_a_out)
        _write(out_dir / "writer_B_output.txt", writer_b_out)

        judge_prompt = _build_judge_prompt(data_text, writer_a_out, writer_b_out)
        _write(out_dir / "judge_prompt_AB.txt", judge_prompt)

        judge_run = None
        if judge_cfg is not None:
            judge_run = _run(f"{scenario_id}_judge", judge_prompt, judge_cfg)
            _write(out_dir / "judge_output.txt", judge_run.get("response_text", ""))

        summary["results"].append(
            {
                "scenario": sc,
                "request_file": str(bench_dir / sc["request_file"]),
                "data_file": str(bench_dir / sc["data_file"]),
                "coach_A": {
                    "name": "COACH_LITE_v2",
                    "run": coach_a_run,
                    "handoff_status": handoff_a_status,
                    "fallback_applied": fallback_applied_a,
                    "signal": _signal_summary(coach_a_out),
                },
                "coach_B": {
                    "name": "Monolithic_LEAN_APEX_as_coach",
                    "run": coach_b_run,
                    "handoff_status": handoff_b_status,
                    "fallback_applied": fallback_applied_b,
                    "signal": _signal_summary(coach_b_out),
                },
                "writer_A": {
                    "name": "WRITER_LITE_v2 via coach_A handoff",
                    "run": writer_a_run,
                    "signal": _signal_summary(writer_a_out),
                },
                "writer_B": {
                    "name": "WRITER_LITE_v2 via coach_B handoff",
                    "run": writer_b_run,
                    "signal": _signal_summary(writer_b_out),
                },
                "judge": None if judge_run is None else judge_run,
                "artifacts_dir": str(out_dir),
            }
        )

    summary_path = out_root / "coach_ab_eval_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"saved summary -> {summary_path}")
    print(f"scenarios={len(summary['results'])}")
    for row in summary["results"]:
        sid = row["scenario"]["id"]
        print(
            f"- {sid}: coachA_handoff={row['coach_A']['handoff_status']} coachB_handoff={row['coach_B']['handoff_status']} "
            f"writerA={row['writer_A']['run']['status']} writerB={row['writer_B']['run']['status']}"
        )


if __name__ == "__main__":
    main()
