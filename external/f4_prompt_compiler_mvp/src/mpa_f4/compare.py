"""Human vs F5 benchmark comparison loop.

Scores human-written prompts against F5 auto-compiled prompts using the same auto rubric,
optionally persists F5 comparison sessions/evals and retrains policy stats from the benchmark.
"""
from __future__ import annotations

import json
from statistics import mean, pstdev
import sys
import time
from pathlib import Path
from typing import Any

from .compiler import F5PromptCompiler
from .evaluator import auto_evaluate_session
from .models import (
    CompileResult,
    EvaluationRecord,
    PromptCandidate,
    RunResult,
    RuntimeStatus,
    SessionRecord,
    TaskRequest,
    new_id,
    utc_now_iso,
)
from .policy import train_policy_stats
from .providers import ProviderConfig, run_target_prompt
from .storage import LogStore, write_json


def _utf8_print(*args: Any, **kwargs: Any) -> None:
    if hasattr(sys.stdout, "buffer"):
        text = " ".join(str(a) for a in args) + kwargs.get("end", "\n")
        sys.stdout.buffer.write(text.encode("utf-8", errors="replace"))
        sys.stdout.buffer.flush()
    else:
        print(*args, **kwargs)


def _effective_benchmark_rubric(rubric_version: str) -> str:
    rv = str(rubric_version or "auto_v2").strip().lower()
    if rv in {"auto_v2", "auto_v2_balanced", "auto_v2_meta", "auto_v2_metaheavy", "auto_v2_elite", "auto_v2_elite_meta", "auto_v2_prompt_elite"}:
        return "auto_v2_benchmark"
    return rubric_version or "auto_v2_benchmark"


def _score_prompt(
    prompt: str,
    task: TaskRequest,
    cfg: ProviderConfig,
    compiler_compile_obj: CompileResult | None = None,
    *,
    rubric_version: str = "auto_v2",
) -> tuple[SessionRecord, EvaluationRecord]:
    """Run a prompt and auto-evaluate it. If compile_obj is None, create a minimal one."""
    run_obj = run_target_prompt(
        task_id=task.task_id,
        build_id=compiler_compile_obj.build_id if compiler_compile_obj else new_id("build"),
        candidate_id=new_id("cand"),
        prompt=prompt,
        config=cfg,
    )

    if compiler_compile_obj is None:
        # Build a minimal CompileResult so auto_evaluate_session can score the human prompt.
        from .feature_extractor import extract_decision_context
        from .policy import rule_based_action

        decision = extract_decision_context(task.user_request_raw, task.runtime_status)
        policy = rule_based_action(decision, model_family=task.target_model_family)
        policy.selected_variant = "human"
        policy.policy_source = "benchmark_human"

        cand = PromptCandidate(
            candidate_id=new_id("cand"),
            candidate_type="human",
            selected_final=True,
            prompt_text=prompt,
            prompt_length_chars=len(prompt),
            prompt_length_tokens_est=max(1, len(prompt) // 3),
        )
        compile_obj = CompileResult(
            build_id=new_id("build"),
            built_at=utc_now_iso(),
            task_id=task.task_id,
            decision=decision,
            policy=policy,
            candidates=[cand],
            selected_candidate_id=cand.candidate_id,
            final_prompt=prompt,
            prompt_ir={},
        )
    else:
        compile_obj = compiler_compile_obj

    session = SessionRecord(
        session_id=new_id("sess"),
        created_at=utc_now_iso(),
        task=task,
        compile=compile_obj,
        run=run_obj,
    )
    eval_record = auto_evaluate_session(session, rubric_version=rubric_version)
    session.evaluations.append(eval_record)
    return session, eval_record


def _score_bar(score: float, max_score: float = 10.0, width: int = 20) -> str:
    filled = int(round(score / max_score * width))
    return "[" + "#" * filled + "-" * (width - filled) + f"] {score:.2f}/10"


def _is_elite_human_tier(raw: Any) -> bool:
    value = str(raw or "").strip().lower().replace(" ", "").replace("%", "pct")
    return value in {"elite", "top0.1", "top0.1pct", "top_0.1", "top_0.1pct", "0.1pct", "top-tier"}


def _normalize_task_type(raw: Any) -> str:
    value = str(raw or "").strip().lower()
    aliases = {
        "code": "coding",
        "coding": "coding",
        "dev": "coding",
        "research": "research",
        "analysis": "research",
        "agent": "agent",
        "automation": "agent",
        "extract": "extraction",
        "extraction": "extraction",
        "career": "career",
        "resume": "career",
        "cover_letter": "career",
        "cover-letter": "career",
        "job": "career",
        "job_application": "career",
        "job-application": "career",
        "자소서": "career",
        "자기소개서": "career",
        "면접": "career",
    }
    return aliases.get(value, value or "general")


def _is_f5_winner(row: dict[str, Any]) -> bool:
    return str(row.get("winner") or "").upper() in {"F5", "F4"}


def _score_f5(row: dict[str, Any]) -> float:
    return float(row.get("f5_score", row.get("f4_score", 0.0)))


def _winner_reason(row: dict[str, Any]) -> str:
    winner = str(row.get("winner") or "")
    diff = float(row.get("diff", 0.0))
    judge_total = row.get("f5_judge_total")
    critic_risk = row.get("f5_critic_risk")
    strictness = row.get("f5_strictness")
    mode = row.get("f5_multi_agent_mode")
    auto_mode = row.get("f5_forge_auto_mode")
    router_mode = row.get("f5_router_mode")
    if winner in {"F5", "F4"}:
        return (
            f"F5 won by diff={diff:+.2f}; "
            f"judge_total={judge_total}; critic_risk={critic_risk}; "
            f"strictness={strictness}; mode={mode}; forge_auto={auto_mode}; router={router_mode}"
        )
    if winner == "인간":
        return (
            f"Human won by diff={diff:+.2f}; "
            f"F5 mode={mode}, strictness={strictness}, forge_auto={auto_mode}, router={router_mode}"
        )
    return f"Tie within threshold; diff={diff:+.2f}; F5 mode={mode}, forge_auto={auto_mode}, router={router_mode}"


def _load_compare_tasks(compare_source: Path, task_type_filters: set[str] | None = None) -> list[dict[str, Any]]:
    """Load compare tasks from a JSONL file or a directory of split JSONL files."""
    rows: list[dict[str, Any]] = []

    def _load_file(path: Path, inferred_task_type: str | None = None) -> None:
        if not path.exists() or path.suffix.lower() != ".jsonl":
            return
        with path.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                if not isinstance(obj, dict):
                    continue
                task_type = _normalize_task_type(obj.get("task_type") or inferred_task_type or obj.get("benchmark_group"))
                obj["task_type"] = task_type
                obj["_benchmark_source_file"] = str(path)
                if task_type_filters and task_type not in task_type_filters:
                    continue
                rows.append(obj)

    if compare_source.is_dir():
        for path in sorted(compare_source.glob("*.jsonl")):
            inferred = _normalize_task_type(path.stem)
            _load_file(path, inferred_task_type=inferred)
    else:
        _load_file(compare_source, inferred_task_type=None)

    return rows


def _conditions_signature(
    *,
    provider: str,
    model: str,
    base_url: str | None,
    rubric_version: str,
    temperature: float | None,
    max_output_tokens: int | None,
) -> str:
    return "|".join(
        [
            f"provider={provider}",
            f"model={model}",
            f"base_url={base_url or ''}",
            f"rubric={rubric_version}",
            f"temp={'' if temperature is None else temperature}",
            f"max_out={'' if max_output_tokens is None else max_output_tokens}",
        ]
    )


def _task_type_leaderboards(
    comparisons: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    task_type_rows: dict[str, list[dict[str, Any]]] = {}
    for c in comparisons:
        task_type_rows.setdefault(str(c.get("task_type") or "general"), []).append(c)

    task_type_summary: dict[str, Any] = {}
    leaderboard: list[dict[str, Any]] = []
    elite_leaderboard: list[dict[str, Any]] = []

    for task_type, rows in task_type_rows.items():
        tt_total = len(rows)
        if tt_total <= 0:
            continue
        tt_f5 = sum(1 for c in rows if _is_f5_winner(c))
        tt_human = sum(1 for c in rows if c.get("winner") == "인간")
        tt_tie = tt_total - tt_f5 - tt_human
        f5_avg = sum(_score_f5(c) for c in rows) / tt_total
        human_avg = sum(float(c.get("human_score", 0.0)) for c in rows) / tt_total
        diffs = [float(c.get("diff", 0.0)) for c in rows]
        diff_avg = mean(diffs) if diffs else 0.0
        diff_std = pstdev(diffs) if len(diffs) > 1 else 0.0
        elite_rows = [c for c in rows if c.get("human_tier_is_elite")]

        task_type_summary[task_type] = {
            "total": tt_total,
            "f5_wins": tt_f5,
            "f4_wins": tt_f5,
            "human_wins": tt_human,
            "ties": tt_tie,
            "f5_avg": round(f5_avg, 3),
            "f4_avg": round(f5_avg, 3),
            "human_avg": round(human_avg, 3),
            "diff_avg": round(diff_avg, 3),
            "diff_std": round(diff_std, 3),
            "f5_win_rate": round(tt_f5 / tt_total, 3) if tt_total else None,
            "f4_win_rate": round(tt_f5 / tt_total, 3) if tt_total else None,
            "elite_samples": len(elite_rows),
        }
        leaderboard.append(
            {
                "task_type": task_type,
                "samples": tt_total,
                "f5_wins": tt_f5,
                "f4_wins": tt_f5,
                "human_wins": tt_human,
                "ties": tt_tie,
                "f5_win_rate": round(tt_f5 / tt_total, 3) if tt_total else 0.0,
                "f4_win_rate": round(tt_f5 / tt_total, 3) if tt_total else 0.0,
                "f5_avg": round(f5_avg, 3),
                "f4_avg": round(f5_avg, 3),
                "human_avg": round(human_avg, 3),
                "diff_avg": round(diff_avg, 3),
                "diff_std": round(diff_std, 3),
            }
        )

        if elite_rows:
            elite_total = len(elite_rows)
            elite_f5 = sum(1 for c in elite_rows if _is_f5_winner(c))
            elite_human = sum(1 for c in elite_rows if c.get("winner") == "인간")
            elite_tie = elite_total - elite_f5 - elite_human
            elite_diffs = [float(c.get("diff", 0.0)) for c in elite_rows]
            elite_leaderboard.append(
                {
                    "task_type": task_type,
                    "samples": elite_total,
                    "f5_wins": elite_f5,
                    "f4_wins": elite_f5,
                    "human_wins": elite_human,
                    "ties": elite_tie,
                    "f5_win_rate": round(elite_f5 / elite_total, 3) if elite_total else 0.0,
                    "f4_win_rate": round(elite_f5 / elite_total, 3) if elite_total else 0.0,
                    "diff_avg": round(mean(elite_diffs), 3) if elite_diffs else 0.0,
                    "diff_std": round(pstdev(elite_diffs), 3) if len(elite_diffs) > 1 else 0.0,
                }
            )

    leaderboard.sort(
        key=lambda r: (
            float(r.get("diff_avg", 0.0)),
            float(r.get("f5_win_rate", r.get("f4_win_rate", 0.0))),
            -float(r.get("diff_std", 0.0)),
            int(r.get("samples", 0)),
        ),
        reverse=True,
    )
    for i, row in enumerate(leaderboard, start=1):
        row["rank"] = i

    elite_leaderboard.sort(
        key=lambda r: (
            float(r.get("diff_avg", 0.0)),
            float(r.get("f5_win_rate", r.get("f4_win_rate", 0.0))),
            -float(r.get("diff_std", 0.0)),
            int(r.get("samples", 0)),
        ),
        reverse=True,
    )
    for i, row in enumerate(elite_leaderboard, start=1):
        row["rank"] = i

    return task_type_summary, leaderboard, elite_leaderboard


def _build_benchmark_report(
    *,
    benchmark_name: str,
    compare_file: Path,
    provider: str,
    model: str,
    base_url: str | None,
    rubric_version: str,
    effective_rubric_version: str,
    rounds: int,
    temperature: float | None,
    max_output_tokens: int | None,
    comparisons: list[dict[str, Any]],
    persisted_f5_sessions: int,
    auto_train_stats: dict[str, Any] | None,
) -> dict[str, Any]:
    total = len(comparisons)
    f5_wins = sum(1 for c in comparisons if _is_f5_winner(c))
    human_wins = sum(1 for c in comparisons if c.get("winner") == "인간")
    ties = sum(1 for c in comparisons if c.get("winner") == "동점")
    elite_rows = [c for c in comparisons if c.get("human_tier_is_elite")]
    elite_total = len(elite_rows)
    elite_f5_wins = sum(1 for c in elite_rows if _is_f5_winner(c))
    elite_human_wins = sum(1 for c in elite_rows if c.get("winner") == "인간")
    elite_ties = sum(1 for c in elite_rows if c.get("winner") == "동점")
    f5_avg = (sum(_score_f5(c) for c in comparisons) / total) if total else 0.0
    human_avg = (sum(float(c.get("human_score", 0.0)) for c in comparisons) / total) if total else 0.0
    elite_f5_avg = (sum(_score_f5(c) for c in elite_rows) / elite_total) if elite_total else 0.0
    elite_human_avg = (sum(float(c.get("human_score", 0.0)) for c in elite_rows) / elite_total) if elite_total else 0.0
    task_type_summary, task_type_leaderboard, task_type_leaderboard_elite = _task_type_leaderboards(comparisons)

    per_label: dict[str, list[dict[str, Any]]] = {}
    for row in comparisons:
        per_label.setdefault(str(row.get("label") or "unknown"), []).append(row)
    per_label_aggregate = []
    for label, rows in sorted(per_label.items()):
        f5_scores = [_score_f5(r) for r in rows]
        human_scores = [float(r.get("human_score", 0.0)) for r in rows]
        diffs = [float(r.get("diff", 0.0)) for r in rows]
        per_label_aggregate.append(
            {
                "label": label,
                "task_type": str(rows[0].get("task_type") or "general"),
                "samples": len(rows),
                "f5_avg": round(mean(f5_scores), 3),
                "f4_avg": round(mean(f5_scores), 3),
                "human_avg": round(mean(human_scores), 3),
                "diff_avg": round(mean(diffs), 3),
                "diff_std": round(pstdev(diffs), 3) if len(diffs) > 1 else 0.0,
                "f5_wins": sum(1 for r in rows if _is_f5_winner(r)),
                "f4_wins": sum(1 for r in rows if _is_f5_winner(r)),
                "human_wins": sum(1 for r in rows if r.get("winner") == "인간"),
                "ties": sum(1 for r in rows if r.get("winner") == "동점"),
                "winner_reason_example": _winner_reason(rows[0]) if rows else "",
            }
        )

    winner_reason_breakdown: dict[str, int] = {}
    for row in comparisons:
        reason = _winner_reason(row)
        winner_reason_breakdown[reason] = int(winner_reason_breakdown.get(reason, 0)) + 1

    return {
        "schema_version": 1,
        "generated_at": utc_now_iso(),
        "benchmark_name": benchmark_name,
        "compare_file": str(compare_file),
        "provider": provider,
        "model": model,
        "conditions": {
            "provider": provider,
            "model": model,
            "base_url": base_url,
            "requested_rubric_version": rubric_version,
            "effective_rubric_version": effective_rubric_version,
            "rubric_version": effective_rubric_version,
            "rounds": rounds,
            "temperature": temperature,
            "max_output_tokens": max_output_tokens,
            "conditions_signature": _conditions_signature(
                provider=provider,
                model=model,
                base_url=base_url,
                rubric_version=effective_rubric_version,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
            ),
        },
        "summary": {
            "total": total,
            "f5_wins": f5_wins,
            "f4_wins": f5_wins,
            "human_wins": human_wins,
            "ties": ties,
            "f5_avg": round(f5_avg, 3),
            "f4_avg": round(f5_avg, 3),
            "human_avg": round(human_avg, 3),
            "persisted_f5_sessions": persisted_f5_sessions,
            "persisted_f4_sessions": persisted_f5_sessions,
            "winner_reason_breakdown": winner_reason_breakdown,
        },
        "elite_human_benchmark": {
            "total": elite_total,
            "f5_wins": elite_f5_wins,
            "f4_wins": elite_f5_wins,
            "human_wins": elite_human_wins,
            "ties": elite_ties,
            "f5_avg": round(elite_f5_avg, 3),
            "f4_avg": round(elite_f5_avg, 3),
            "human_avg": round(elite_human_avg, 3),
            "f5_win_rate": round((elite_f5_wins / elite_total), 3) if elite_total else None,
            "f4_win_rate": round((elite_f5_wins / elite_total), 3) if elite_total else None,
        },
        "auto_train_policy": None
        if auto_train_stats is None
        else {
            "contexts": len(auto_train_stats.get("contexts", {})),
            "trained_at": auto_train_stats.get("trained_at"),
            "schema_version": auto_train_stats.get("schema_version"),
        },
        "task_type_summary": task_type_summary,
        "task_type_leaderboard": task_type_leaderboard,
        "task_type_leaderboard_elite": task_type_leaderboard_elite,
        "per_label_aggregate": per_label_aggregate,
        "comparisons": comparisons,
    }


def _save_benchmark_report(log_dir: str, benchmark_name: str, report: dict[str, Any]) -> str:
    safe_name = "".join(ch if ch.isalnum() or ch in "-._" else "_" for ch in (benchmark_name or "benchmark")).strip("._")
    if not safe_name:
        safe_name = "benchmark"
    out_dir = Path(log_dir) / "compare_benchmarks"
    out_path = out_dir / f"{utc_now_iso().replace(':', '-').replace('.', '-')}_{safe_name}.json"
    write_json(out_path, report)
    return str(out_path)


def run_comparison(
    compare_file: Path,
    provider: str = "mock",
    model: str = "mock-echo",
    base_url: str | None = None,
    api_key_env: str | None = None,
    auth_mode: str = "api_key",
    oauth_token_command: str = "",
    oauth_access_token: str = "",
    log_dir: str = "data",
    *,
    benchmark_name: str | None = None,
    rubric_version: str = "auto_v2",
    persist_f5_sessions: bool = False,
    persist_f4_sessions: bool | None = None,
    auto_train_policy_after: bool = False,
    save_report: bool = False,
    rounds: int = 1,
    delay_sec: float = 0.1,
    task_type_filters: list[str] | None = None,
    temperature: float | None = None,
    max_output_tokens: int | None = None,
    verbose: bool = True,
    multi_agent: bool = True,
    multi_agent_candidates: int = 4,
    multi_agent_mode: str = "codex_team",
    f5_strict_contract: bool = True,
    forge_auto_mode: bool = True,
    router_mode: str = "hybrid_engine",
) -> list[dict]:
    """Compare F5 vs human prompts for each task in compare_file."""
    import os

    if provider == "ollama" and not os.environ.get(api_key_env or "OPENAI_API_KEY"):
        os.environ["OPENAI_API_KEY"] = "ollama"

    effective_provider = "openai_compatible" if provider == "ollama" else provider
    effective_base_url = base_url or ("http://localhost:11434/v1" if provider == "ollama" else None)

    cfg = ProviderConfig(
        provider=effective_provider,
        model=model,
        base_url=effective_base_url,
        api_key_env=api_key_env,
        auth_mode=auth_mode,
        oauth_token_command=oauth_token_command or None,
        oauth_access_token=oauth_access_token or None,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
    )

    store = LogStore(Path(log_dir))
    compiler = F5PromptCompiler(
        learned_stats=store.load_policy_stats(),
        case_memory=store.load_case_memory(),
    )
    persist_sessions = bool(persist_f5_sessions or persist_f4_sessions)

    task_type_filter_set = {_normalize_task_type(x) for x in (task_type_filters or []) if str(x).strip()}
    tasks_raw = _load_compare_tasks(compare_file, task_type_filters=task_type_filter_set or None)

    comparisons: list[dict] = []
    f5_wins = 0
    human_wins = 0
    ties = 0
    persisted_sessions = 0
    effective_rubric_version = _effective_benchmark_rubric(rubric_version)

    bench_name = (benchmark_name or compare_file.stem or "human_vs_f5_benchmark").strip()
    emit = _utf8_print if verbose else (lambda *args, **kwargs: None)

    emit(f"\n{'='*60}")
    emit(
        f"[인간 vs F5 비교] {len(tasks_raw)}개 태스크 | provider={provider} | model={model} | "
        f"rubric={effective_rubric_version} | rounds={max(1, int(rounds))}"
    )
    emit(f"[benchmark] {bench_name}")
    if task_type_filter_set:
        emit(f"[task_types] {sorted(task_type_filter_set)}")
    emit(f"{'='*60}\n")

    rounds = max(1, int(rounds or 1))
    cond_sig = _conditions_signature(
        provider=provider,
        model=model,
        base_url=effective_base_url,
        rubric_version=effective_rubric_version,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
    )
    for round_idx in range(1, rounds + 1):
        if rounds > 1:
            emit(f"\n--- ROUND {round_idx}/{rounds} (same conditions) ---")
        for idx, task_raw in enumerate(tasks_raw, start=1):
            request = task_raw.get("request", "")
            label = task_raw.get("label", f"task_{idx}")
            human_prompt = task_raw.get("human_prompt", "")
            family = task_raw.get("target_model_family", "GPT")
            human_tier = task_raw.get("human_tier") or task_raw.get("benchmark_tier") or ""
            benchmark_group = task_raw.get("benchmark_group") or task_raw.get("group") or ""
            task_type = _normalize_task_type(task_raw.get("task_type") or benchmark_group)

            if not human_prompt:
                emit(f"[{idx}] {label} - human_prompt 없음, 건너뜀")
                continue

            emit(f"[R{round_idx} {idx}/{len(tasks_raw)}] {label} [{task_type}]")
            emit(f"  요청: {request[:55]}{'...' if len(request) > 55 else ''}")

            task_f5 = TaskRequest(
                task_id=new_id("task"),
                created_at=utc_now_iso(),
                user_request_raw=request,
                language="auto",
                target_vendor=provider,
                target_model=model,
                target_model_family=family,
                runtime_status=RuntimeStatus(),
                metadata={
                    "label": label,
                    "mode": "f5",
                    "mode_legacy": "f4",
                    "benchmark_name": bench_name,
                    "benchmark_group": benchmark_group,
                    "task_type": task_type,
                    "human_tier": human_tier,
                    "compare_round": round_idx,
                    "conditions_signature": cond_sig,
                    "multi_agent": True,
                    "multi_agent_candidates": max(2, min(8, int(multi_agent_candidates or 4))),
                    "multi_agent_mode": str(multi_agent_mode or "codex_team"),
                    "f5_strict_contract": bool(f5_strict_contract),
                    "forge_auto_mode": bool(forge_auto_mode),
                    "router_mode": str(router_mode or "hybrid_engine"),
                },
            )
            task_human = TaskRequest(
                task_id=new_id("task"),
                created_at=utc_now_iso(),
                user_request_raw=request,
                language="auto",
                target_vendor=provider,
                target_model=model,
                target_model_family=family,
                runtime_status=RuntimeStatus(),
                metadata={
                    "label": label,
                    "mode": "human",
                    "benchmark_name": bench_name,
                    "task_type": task_type,
                    "compare_round": round_idx,
                    "conditions_signature": cond_sig,
                },
            )

            # F5 auto-compile
            compile_obj = compiler.compile(task_f5)
            f5_session, f5_eval = _score_prompt(
                compile_obj.final_prompt,
                task_f5,
                cfg,
                compile_obj,
                rubric_version=effective_rubric_version,
            )
            f5_selected = next((c for c in compile_obj.candidates if c.selected_final), None)

            # Human prompt
            human_session, human_eval = _score_prompt(
                human_prompt,
                task_human,
                cfg,
                None,
                rubric_version=effective_rubric_version,
            )

            if persist_sessions:
                store.append_session(f5_session.to_dict())
                store.append_evaluation(f5_eval.to_dict())
                persisted_sessions += 1

            # Winner
            f5_score = f5_eval.overall_score
            human_score = human_eval.overall_score
            if f5_score > human_score + 0.01:
                winner = "F5"
                f5_wins += 1
            elif human_score > f5_score + 0.01:
                winner = "인간"
                human_wins += 1
            else:
                winner = "동점"
                ties += 1

            diff = f5_score - human_score
            diff_str = f"+{diff:.2f}" if diff >= 0 else f"{diff:.2f}"
            elite_flag = _is_elite_human_tier(human_tier)
            elite_badge = " [ELITE]" if elite_flag else ""

            emit(f"  F5    {_score_bar(f5_score)}  variant={compile_obj.policy.selected_variant}")
            emit(f"  인간  {_score_bar(human_score)}  (직접 작성){elite_badge}")
            emit(f"  >> 승자: {winner} (차이: {diff_str})")
            emit()

            comparisons.append(
                {
                    "round": round_idx,
                    "label": label,
                    "task_type": task_type,
                    "benchmark_name": bench_name,
                    "benchmark_group": benchmark_group,
                    "human_tier": human_tier,
                    "human_tier_is_elite": elite_flag,
                    "conditions_signature": cond_sig,
                    "f5_score": f5_score,
                    "f4_score": f5_score,
                    "human_score": human_score,
                    "winner": winner,
                    "diff": round(diff, 2),
                    "f5_variant": compile_obj.policy.selected_variant,
                    "f4_variant": compile_obj.policy.selected_variant,
                    "f5_multi_agent_mode": str(task_f5.metadata.get("multi_agent_mode", "portfolio")),
                    "f5_forge_auto_mode": bool(task_f5.metadata.get("forge_auto_mode", True)),
                    "f5_router_mode": str(task_f5.metadata.get("router_mode", "hybrid_engine")),
                    "f5_output_mode": compile_obj.policy.output_mode,
                    "f4_output_mode": compile_obj.policy.output_mode,
                    "f5_strictness": compile_obj.policy.contract_strictness,
                    "f4_strictness": compile_obj.policy.contract_strictness,
                    "f5_question_mode": compile_obj.policy.question_mode,
                    "f4_question_mode": compile_obj.policy.question_mode,
                    "f5_procedure_depth": compile_obj.policy.procedure_depth,
                    "f4_procedure_depth": compile_obj.policy.procedure_depth,
                    "f5_exceptions_count": compile_obj.policy.exceptions_count,
                    "f4_exceptions_count": compile_obj.policy.exceptions_count,
                    "f5_prompt_len": len(compile_obj.final_prompt),
                    "f4_prompt_len": len(compile_obj.final_prompt),
                    "human_prompt_len": len(human_prompt),
                    "f5_eval_rubric": f5_eval.rubric_version,
                    "f4_eval_rubric": f5_eval.rubric_version,
                    "human_eval_rubric": human_eval.rubric_version,
                    "f5_judge_total": None if f5_selected is None else f5_selected.score_components.get("judge_total", f5_selected.score_components.get("total")),
                    "f5_total_score_component": None if f5_selected is None else f5_selected.score_components.get("total"),
                    "f5_critic_risk": None if f5_selected is None else f5_selected.score_components.get("critic_risk"),
                    "f5_run_status": f5_session.run.status if f5_session.run else None,
                    "f4_run_status": f5_session.run.status if f5_session.run else None,
                    "human_run_status": human_session.run.status if human_session.run else None,
                    "f5_run_id": f5_session.run.run_id if f5_session.run else None,
                    "f4_run_id": f5_session.run.run_id if f5_session.run else None,
                    "source_file": task_raw.get("_benchmark_source_file"),
                    "winner_reason": "",
                }
            )
            comparisons[-1]["winner_reason"] = _winner_reason(comparisons[-1])

            if delay_sec > 0:
                time.sleep(delay_sec)

    auto_train_stats: dict[str, Any] | None = None
    if auto_train_policy_after and persisted_sessions:
        emit("[compare] 정책 재학습 중...")
        auto_train_stats = train_policy_stats(store.list_sessions(), store.list_evaluations())
        store.save_policy_stats(auto_train_stats)
        emit(f"[compare] 정책 재학습 완료: contexts={len(auto_train_stats.get('contexts', {}))}")

    report_path = None
    if save_report:
        report = _build_benchmark_report(
            benchmark_name=bench_name,
            compare_file=compare_file,
            provider=provider,
            model=model,
            base_url=effective_base_url,
            rubric_version=rubric_version,
            effective_rubric_version=effective_rubric_version,
            rounds=rounds,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            comparisons=comparisons,
            persisted_f5_sessions=persisted_sessions,
            auto_train_stats=auto_train_stats,
        )
        report_path = _save_benchmark_report(log_dir, bench_name, report)

    # Final scoreboard
    total = f5_wins + human_wins + ties
    emit(f"{'='*60}")
    emit("[최종 결과]")
    emit(f"  F5 승리:  {f5_wins}/{total}")
    emit(f"  인간 승리: {human_wins}/{total}")
    emit(f"  동점:     {ties}/{total}")

    elite_rows = [c for c in comparisons if c.get("human_tier_is_elite")]
    if elite_rows:
        elite_total = len(elite_rows)
        elite_f5 = sum(1 for c in elite_rows if _is_f5_winner(c))
        elite_human = sum(1 for c in elite_rows if c["winner"] == "인간")
        elite_tie = elite_total - elite_f5 - elite_human
        emit(f"\n  [ELITE 벤치마크] F5={elite_f5}/{elite_total}, 인간={elite_human}/{elite_total}, 동점={elite_tie}")

    if total > 0:
        f5_avg = sum(_score_f5(c) for c in comparisons) / total
        human_avg = sum(c["human_score"] for c in comparisons) / total
        emit(f"\n  F5 평균 점수:   {f5_avg:.2f}")
        emit(f"  인간 평균 점수: {human_avg:.2f}")
        overall_winner = "F5" if f5_avg > human_avg else ("인간" if human_avg > f5_avg else "동점")
        emit(f"\n  >>> 종합 승자: {overall_winner} <<<")
        if rounds > 1:
            diffs = [float(c.get("diff", 0.0)) for c in comparisons]
            emit(f"  반복 비교 diff 평균/표준편차: {mean(diffs):.2f} / {pstdev(diffs) if len(diffs) > 1 else 0.0:.2f}")

        task_type_summary, task_type_leaderboard, elite_task_type_leaderboard = _task_type_leaderboards(comparisons)
        if task_type_leaderboard:
            emit("\n  [Task-Type Leaderboard] (avg diff 기준)")
            for row in task_type_leaderboard[:10]:
                emit(
                    "   "
                    f"#{row['rank']} {row['task_type']}: "
                    f"diff={float(row.get('diff_avg', 0.0)):+.2f} "
                    f"(std={float(row.get('diff_std', 0.0)):.2f}) | "
                    f"F5 win rate={float(row.get('f5_win_rate', row.get('f4_win_rate', 0.0))):.2f} | "
                    f"samples={int(row.get('samples', 0))}"
                )
        if elite_task_type_leaderboard:
            emit("\n  [ELITE Task-Type Leaderboard] (avg diff 기준)")
            for row in elite_task_type_leaderboard[:10]:
                emit(
                    "   "
                    f"#{row['rank']} {row['task_type']}: "
                    f"diff={float(row.get('diff_avg', 0.0)):+.2f} "
                    f"(std={float(row.get('diff_std', 0.0)):.2f}) | "
                    f"F5 win rate={float(row.get('f5_win_rate', row.get('f4_win_rate', 0.0))):.2f} | "
                    f"samples={int(row.get('samples', 0))}"
                )

    if persisted_sessions:
        emit(f"\n  비교 로그 저장(F5): {persisted_sessions} sessions/evals -> {log_dir}")
    if report_path:
        emit(f"  벤치마크 리포트: {report_path}")

    emit(f"{'='*60}\n")
    return comparisons
