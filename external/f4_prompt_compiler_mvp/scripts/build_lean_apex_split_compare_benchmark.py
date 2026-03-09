from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Iterable


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _writer_prompt(asset_dir: Path, version: str) -> str:
    filename = {
        "v1": "LEAN_APEX_WRITER_LITE_v1.txt",
        "v2": "LEAN_APEX_WRITER_LITE_v2.txt",
        "v2_1": "LEAN_APEX_WRITER_LITE_v2_1.txt",
        "v2_2": "LEAN_APEX_WRITER_LITE_v2_2.txt",
    }.get(version)
    if not filename:
        raise ValueError(f"Unsupported writer version: {version}")
    return _read(asset_dir / filename).strip()


def _monolithic_oneshot_prompt(monolithic: str, sample_data: str) -> str:
    return (
        f"{monolithic}\n\n"
        "[현재 단계: WRITE]\n"
        "사용자 요청: 아래 DATA를 바탕으로 자기소개서 완성본 4문항을 한 번에 작성하라. 추가 질문 없이 진행하고 미확인 사실은 [NEEDS_VERIFICATION]로 표시하라.\n\n"
        f"{sample_data}\n"
    )


def _common_row(label: str, request: str, human_prompt: str, notes: str, source: str, *, benchmark_group: str, human_tier: str) -> dict:
    return {
        "label": label,
        "request": request,
        "human_prompt": human_prompt,
        "notes": notes,
        "source": source,
        "task_type": "general",
        "benchmark_group": benchmark_group,
        "target_model_family": "GPT",
        "human_tier": human_tier,
    }


def _scenario_rows(
    root: Path,
    *,
    scenario_slug: str,
    request_file: str,
    data_file: str,
    writer_versions: Iterable[str],
    include_monolithic: bool,
    benchmark_group: str,
    label_prefix: str = "lean_apex",
) -> list[dict]:
    asset_dir = root / "data" / "lean_apex_split_prompts"
    bench_dir = root / "data" / "benchmarks" / "lean_apex_split_prompt_bench"
    monolithic = _read(root / "data" / "LEAN_APEX_CAREER_STRATEGIST_V2_5_3_MONOLITHIC_SLIM_CORE_ARCHSTYLE_FINAL.txt").strip()
    request = _read(bench_dir / request_file).strip()
    sample_data = _read(bench_dir / data_file).strip()

    rows: list[dict] = []
    for writer_version in writer_versions:
        writer = _writer_prompt(asset_dir, writer_version)
        writer_prompt = f"{writer}\n\n{sample_data}\n"
        rows.append(
            _common_row(
                label=f"{label_prefix}_writer_lite_{scenario_slug}_oneshot_{writer_version}",
                request=request,
                human_prompt=writer_prompt,
                notes=f"F4-aligned LEAN_APEX WRITER split asset ({writer_version}, one-shot)",
                source=f"data/lean_apex_split_prompts/LEAN_APEX_WRITER_LITE_{writer_version}.txt",
                benchmark_group=benchmark_group,
                human_tier=f"designed_split_writer_{writer_version}",
            )
        )

    if include_monolithic:
        rows.append(
            _common_row(
                label=f"{label_prefix}_monolithic_oneshot_misuse_baseline_{scenario_slug}",
                request=request,
                human_prompt=_monolithic_oneshot_prompt(monolithic, sample_data),
                notes="Monolithic LEAN_APEX used as one-shot writer baseline (expected overhead)",
                source="data/LEAN_APEX_CAREER_STRATEGIST_V2_5_3_MONOLITHIC_SLIM_CORE_ARCHSTYLE_FINAL.txt",
                benchmark_group=benchmark_group,
                human_tier="designed_monolithic_baseline",
            )
        )
    return rows


def build_rows(root: Path, suite: str) -> list[dict]:
    if suite == "base":
        # Backward-compatible labels used in earlier runs.
        asset_dir = root / "data" / "lean_apex_split_prompts"
        bench_dir = root / "data" / "benchmarks" / "lean_apex_split_prompt_bench"
        writer = _read(asset_dir / "LEAN_APEX_WRITER_LITE_v1.txt").strip()
        sample_data = _read(bench_dir / "cover_letter_data_sample.txt").strip()
        request = _read(bench_dir / "cover_letter_one_shot_request.txt").strip()
        monolithic = _read(root / "data" / "LEAN_APEX_CAREER_STRATEGIST_V2_5_3_MONOLITHIC_SLIM_CORE_ARCHSTYLE_FINAL.txt").strip()
        writer_prompt = f"{writer}\n\n{sample_data}\n"
        monolithic_oneshot_prompt = _monolithic_oneshot_prompt(monolithic, sample_data)
        common = {
            "task_type": "general",
            "benchmark_group": "lean_apex_split",
            "target_model_family": "GPT",
        }
        return [
            {
                **common,
                "label": "lean_apex_writer_lite_cover_letter_oneshot_v1",
                "human_tier": "designed_split_writer",
                "request": request,
                "human_prompt": writer_prompt,
                "notes": "F4-aligned LEAN_APEX WRITER split asset (one-shot)",
                "source": "data/lean_apex_split_prompts/LEAN_APEX_WRITER_LITE_v1.txt",
            },
            {
                **common,
                "label": "lean_apex_monolithic_oneshot_misuse_baseline_v253",
                "human_tier": "designed_monolithic_baseline",
                "request": request,
                "human_prompt": monolithic_oneshot_prompt,
                "notes": "Monolithic LEAN_APEX used as one-shot writer baseline (expected overhead)",
                "source": "data/LEAN_APEX_CAREER_STRATEGIST_V2_5_3_MONOLITHIC_SLIM_CORE_ARCHSTYLE_FINAL.txt",
            },
        ]

    if suite == "multidomain_v1":
        rows: list[dict] = []
        rows.extend(
            _scenario_rows(
                root,
                scenario_slug="marketing_growth",
                request_file="marketing_growth_one_shot_request.txt",
                data_file="marketing_growth_data_sample.txt",
                writer_versions=["v1"],
                include_monolithic=True,
                benchmark_group="lean_apex_split_multidomain",
            )
        )
        rows.extend(
            _scenario_rows(
                root,
                scenario_slug="service_planner",
                request_file="service_planner_one_shot_request.txt",
                data_file="service_planner_data_sample.txt",
                writer_versions=["v1"],
                include_monolithic=True,
                benchmark_group="lean_apex_split_multidomain",
            )
        )
        rows.extend(
            _scenario_rows(
                root,
                scenario_slug="public_it_ops",
                request_file="public_it_ops_one_shot_request.txt",
                data_file="public_it_ops_data_sample.txt",
                writer_versions=["v1"],
                include_monolithic=True,
                benchmark_group="lean_apex_split_multidomain",
            )
        )
        return rows

    if suite == "writer_v2_rematch":
        return _scenario_rows(
            root,
            scenario_slug="cover_letter_backend",
            request_file="cover_letter_one_shot_request.txt",
            data_file="cover_letter_data_sample.txt",
            writer_versions=["v1", "v2", "v2_1", "v2_2"],
            include_monolithic=True,
            benchmark_group="lean_apex_writer_v2_rematch",
        )

    if suite == "all":
        rows = []
        for sub in ("base", "multidomain_v1", "writer_v2_rematch"):
            rows.extend(build_rows(root, sub))
        dedup: dict[str, dict] = {}
        for row in rows:
            dedup[row["label"]] = row
        return list(dedup.values())

    raise ValueError(f"Unsupported suite: {suite}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build compare benchmark JSONL for LEAN_APEX split prompts")
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--output", required=True, help="Output JSONL path")
    parser.add_argument(
        "--suite",
        default="base",
        choices=["base", "multidomain_v1", "writer_v2_rematch", "all"],
        help="Benchmark suite to build",
    )
    args = parser.parse_args()

    root = Path(args.repo_root).resolve()
    out = Path(args.output).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    rows = build_rows(root, args.suite)
    with out.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"suite={args.suite}")
    print(f"wrote {len(rows)} rows -> {out}")
    for row in rows:
        print(f"- {row['label']}: human_prompt_chars={len(row['human_prompt'])}")


if __name__ == "__main__":
    main()
