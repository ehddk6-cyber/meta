"""Batch runner: auto-run many tasks, train policy, show leaderboard.

Usage (CLI via mpa-f5 batch-run):
  mpa-f5 batch-run --tasks-file data/batch_tasks.jsonl --provider mock
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

from .compiler import F5PromptCompiler
from .dspy_eval import dspy_auto_evaluate_session
from .evaluator import auto_evaluate_session
from .models import RuntimeStatus, SessionRecord, TaskRequest, new_id, utc_now_iso
from .policy import train_policy_stats
from .providers import ProviderConfig, run_target_prompt
from .storage import LogStore


def _utf8_print(*args: Any, **kwargs: Any) -> None:
    """Print that forces UTF-8 on Windows."""
    import io
    if hasattr(sys.stdout, "buffer"):
        text = " ".join(str(a) for a in args) + kwargs.get("end", "\n")
        sys.stdout.buffer.write(text.encode("utf-8", errors="replace"))
        sys.stdout.buffer.flush()
    else:
        print(*args, **kwargs)


def run_batch(
    tasks_file: Path,
    provider: str = "mock",
    model: str = "mock-echo",
    base_url: str | None = None,
    api_key_env: str | None = None,
    auth_mode: str = "api_key",
    oauth_token_command: str = "",
    oauth_access_token: str = "",
    target_model_family: str = "GPT",
    log_dir: str = "data",
    auto_train: bool = True,
    delay_sec: float = 0.2,
    multi_agent: bool = True,
    multi_agent_candidates: int = 4,
    multi_agent_mode: str = "codex_team",
    f5_strict_contract: bool = True,
    forge_auto_mode: bool = True,
    router_mode: str = "hybrid_engine",
    enable_dspy_eval: bool = False,
    dspy_judge_model: str = "",
    dspy_api_base: str = "",
    dspy_api_key: str = "",
    dspy_timeout: int = 90,
    dspy_max_tokens: int = 500,
    dspy_temperature: float = 0.0,
    dspy_rubric_version: str = "dspy_auto_v1",
) -> list[dict]:
    """Run all tasks in tasks_file, save sessions, return summary list."""
    store = LogStore(Path(log_dir))
    compiler = F5PromptCompiler(
        learned_stats=store.load_policy_stats(),
        case_memory=store.load_case_memory(),
    )

    # Fix Ollama dummy key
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
    )

    tasks_raw: list[dict] = []
    with tasks_file.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                tasks_raw.append(json.loads(line))

    results: list[dict] = []
    total = len(tasks_raw)

    _utf8_print(f"\n{'='*60}")
    _utf8_print(f"[배치 실행] {total}개 태스크 | provider={provider} | model={model}")
    _utf8_print(f"{'='*60}\n")

    for idx, task_raw in enumerate(tasks_raw, start=1):
        request = task_raw.get("request", "")
        label = task_raw.get("label", f"task_{idx}")
        family = task_raw.get("target_model_family", target_model_family)

        _utf8_print(f"[{idx}/{total}] {label}")
        _utf8_print(f"  요청: {request[:60]}{'...' if len(request) > 60 else ''}")

        task = TaskRequest(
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
                "multi_agent": True,
                "multi_agent_candidates": max(2, min(8, int(multi_agent_candidates or 4))),
                "multi_agent_mode": str(multi_agent_mode or "codex_team"),
                "f5_strict_contract": bool(f5_strict_contract),
                "forge_auto_mode": bool(forge_auto_mode),
                "router_mode": str(router_mode or "hybrid_engine"),
            },
        )

        try:
            compile_obj = compiler.compile(task)
            selected = next(c for c in compile_obj.candidates if c.selected_final)

            run_obj = run_target_prompt(
                task_id=task.task_id,
                build_id=compile_obj.build_id,
                candidate_id=selected.candidate_id,
                prompt=compile_obj.final_prompt,
                config=cfg,
            )

            session = SessionRecord(
                session_id=new_id("sess"),
                created_at=utc_now_iso(),
                task=task,
                compile=compile_obj,
                run=run_obj,
            )
            auto_eval = auto_evaluate_session(session)
            session.evaluations.append(auto_eval)
            dspy_eval = None
            if enable_dspy_eval:
                if not str(dspy_judge_model).strip() or not str(dspy_api_base).strip():
                    _utf8_print("  -> WARN: DSPy auto-eval skipped (missing judge model/api base)")
                else:
                    try:
                        dspy_eval = dspy_auto_evaluate_session(
                            session,
                            judge_model=dspy_judge_model,
                            api_base=dspy_api_base,
                            api_key=dspy_api_key,
                            timeout=max(10, int(dspy_timeout or 90)),
                            max_tokens=max(128, int(dspy_max_tokens or 500)),
                            temperature=float(dspy_temperature or 0.0),
                            rubric_version=str(dspy_rubric_version or "dspy_auto_v1"),
                        )
                        session.evaluations.append(dspy_eval)
                    except Exception as e:  # noqa: BLE001
                        _utf8_print(f"  -> WARN: DSPy auto-eval failed: {e}")
            store.append_session(session.to_dict())
            store.append_evaluation(auto_eval.to_dict())
            if dspy_eval is not None:
                store.append_evaluation(dspy_eval.to_dict())

            result = {
                "label": label,
                "request": request,
                "status": run_obj.status,
                "variant": compile_obj.policy.selected_variant,
                "overlay": compile_obj.policy.model_overlay,
                "auto_score": auto_eval.overall_score,
                "prompt_len": len(compile_obj.final_prompt),
                "latency_ms": run_obj.latency_ms,
                "run_id": run_obj.run_id,
            }
            if dspy_eval is not None:
                result["dspy_score"] = dspy_eval.overall_score
            _utf8_print(f"  -> variant={result['variant']} score={result['auto_score']} status={result['status']}")
        except Exception as e:
            result = {
                "label": label,
                "request": request,
                "status": "error",
                "error": str(e),
                "auto_score": 0.0,
            }
            _utf8_print(f"  -> ERROR: {e}")

        results.append(result)
        if delay_sec > 0 and idx < total:
            time.sleep(delay_sec)

    # Auto-train policy
    if auto_train:
        _utf8_print(f"\n[정책 업데이트 중...]")
        sessions = store.list_sessions()
        evaluations = store.list_evaluations()
        stats = train_policy_stats(sessions, evaluations)
        store.save_policy_stats(stats)
        _utf8_print(f"[정책 업데이트 완료] 컨텍스트 {len(stats.get('contexts', {}))}개")

    # Leaderboard summary
    _utf8_print(f"\n{'='*60}")
    _utf8_print(f"[배치 결과 요약]")
    _utf8_print(f"{'='*60}")
    successful = [r for r in results if r.get("status") == "success"]
    if successful:
        avg_score = sum(r["auto_score"] for r in successful) / len(successful)
        best = max(successful, key=lambda r: r["auto_score"])
        worst = min(successful, key=lambda r: r["auto_score"])
        _utf8_print(f"성공: {len(successful)}/{total} | 평균 점수: {avg_score:.2f}/10")
        _utf8_print(f"최고: [{best['label']}] {best['auto_score']} (variant={best.get('variant')})")
        _utf8_print(f"최저: [{worst['label']}] {worst['auto_score']} (variant={worst.get('variant')})")

    _utf8_print(f"\n{'레이블':<25} {'점수':>6} {'variant':<15} {'상태':>8}")
    _utf8_print("-" * 60)
    for r in sorted(results, key=lambda x: x.get("auto_score", 0), reverse=True):
        score_str = f"{r.get('auto_score', 0.0):.2f}"
        variant = r.get("variant", "?")
        status = r.get("status", "?")
        _utf8_print(f"{r['label']:<25} {score_str:>6} {variant:<15} {status:>8}")

    return results
