from __future__ import annotations

import json
import os
import stat
from statistics import mean, pstdev
from pathlib import Path
from typing import Any

import streamlit as st

from .compare import run_comparison
from .compiler import F5PromptCompiler
from .dspy_eval import dspy_auto_evaluate_session
from .env_loader import load_persistent_env
from .evaluator import auto_evaluate_session, manual_evaluation
from .feedback_sheet import export_feedback_sheet, import_feedback_sheet
from .models import RunResult, RuntimeStatus, SessionRecord, TaskRequest, new_id, utc_now_iso
from .policy import train_policy_stats
from .providers import ProviderConfig, run_target_prompt
from .batch_runner import run_batch
from .storage import LogStore


AUTO_RUBRIC_OPTIONS = ["auto_v2", "auto_v2_metaheavy", "auto_v2_elite_meta", "auto_v1"]
HUMAN_RUBRIC_OPTIONS = ["human_v1"]
COMPARE_TASK_TYPE_OPTIONS = ["coding", "research", "agent", "extraction", "general"]
PROVIDER_OPTIONS = ["mock", "openai", "gemini", "openai_compatible", "openrouter", "ollama"]
PROVIDER_MODEL_OPTIONS = {
    "mock": ["mock-echo"],
    "openai": ["gpt-4o-mini", "gpt-4.1-mini", "gpt-4.1", "gpt-5-mini", "custom"],
    "gemini": ["gemini-3.1-flash-lite-preview", "gemini-2.5-flash", "gemini-2.5-pro", "custom"],
    "openai_compatible": ["custom"],
    "openrouter": [
        "openai/gpt-4o-mini",
        "google/gemini-3.1-flash-lite-preview",
        "google/gemini-2.5-flash",
        "google/gemini-2.5-pro",
        "custom",
    ],
    "ollama": ["llama3.2:3b", "llama3.1:8b", "custom"],
}


def _estimate_tokens_rough(text: str) -> int:
    return max(1, len(text) // 3) if text else 0


def _persistent_env_path() -> Path:
    return Path.home() / ".config" / "mpa_f4" / ".env"


def _upsert_env_key(key: str, value: str) -> Path:
    path = _persistent_env_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    if path.exists():
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except Exception:
            lines = []
    updated = False
    out_lines: list[str] = []
    for ln in lines:
        if ln.strip().startswith(f"{key}=") or ln.strip().startswith(f"export {key}="):
            out_lines.append(f'{key}="{value}"')
            updated = True
        else:
            out_lines.append(ln)
    if not updated:
        out_lines.append(f'{key}="{value}"')
    path.write_text("\n".join(out_lines).rstrip() + "\n", encoding="utf-8")
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    return path


def _render_model_selector(*, label: str, provider: str, key_prefix: str) -> str:
    provider_key = (provider or "mock").strip().lower()
    options = list(PROVIDER_MODEL_OPTIONS.get(provider_key, ["custom"]))
    if "custom" not in options:
        options.append("custom")

    choice_key = f"{key_prefix}_model_choice"
    custom_key = f"{key_prefix}_model_custom"

    current_choice = st.session_state.get(choice_key)
    if current_choice not in options:
        st.session_state[choice_key] = options[0]
    st.selectbox(label, options, key=choice_key)

    selected = str(st.session_state.get(choice_key) or "").strip()
    if selected == "custom":
        st.text_input(f"{label} (custom)", key=custom_key, placeholder="model id")
        return str(st.session_state.get(custom_key) or "").strip() or "mock-echo"
    return selected or "mock-echo"


def _store(log_dir: str) -> LogStore:
    return LogStore(Path(log_dir))


def _compiler_for(store: LogStore) -> F5PromptCompiler:
    return F5PromptCompiler(
        learned_stats=store.load_policy_stats(),
        case_memory=store.load_case_memory(),
    )


def _runtime_status_from_state() -> RuntimeStatus:
    allowed = {"yes", "no", "unknown"}
    return RuntimeStatus(
        web_access=st.session_state.get("web_access", "unknown") if st.session_state.get("web_access") in allowed else "unknown",
        tool_access=st.session_state.get("tool_access", "unknown") if st.session_state.get("tool_access") in allowed else "unknown",
        filesystem_access=st.session_state.get("filesystem_access", "unknown")
        if st.session_state.get("filesystem_access") in allowed
        else "unknown",
        code_execution=st.session_state.get("code_execution", "unknown")
        if st.session_state.get("code_execution") in allowed
        else "unknown",
        mcp_support=st.session_state.get("mcp_support", "unknown") if st.session_state.get("mcp_support") in allowed else "unknown",
        large_context=st.session_state.get("large_context", "unknown")
        if st.session_state.get("large_context") in allowed
        else "unknown",
    )


def _task_from_ui(request_text: str) -> TaskRequest:
    metadata: dict[str, Any] = {}
    audience = (st.session_state.get("audience") or "").strip()
    if audience:
        metadata["audience"] = audience

    metadata["multi_agent"] = True
    metadata["multi_agent_candidates"] = max(2, min(8, int(st.session_state.get("ui_multi_agent_candidates") or 4)))
    metadata["multi_agent_mode"] = str(st.session_state.get("ui_multi_agent_mode") or "codex_team")

    metadata_json = (st.session_state.get("metadata_json") or "").strip()
    if metadata_json:
        parsed = json.loads(metadata_json)
        if not isinstance(parsed, dict):
            raise ValueError("metadata_json must be a JSON object")
        metadata.update(parsed)

    return TaskRequest(
        task_id=new_id("task"),
        created_at=utc_now_iso(),
        user_request_raw=request_text,
        language=(st.session_state.get("language") or "auto").strip() or "auto",
        target_vendor=(st.session_state.get("target_vendor") or "codex-ui").strip() or "codex-ui",
        target_model=(st.session_state.get("target_model") or "codex-web").strip() or "codex-web",
        target_model_family=(st.session_state.get("target_model_family") or "GPT").strip() or "GPT",
        runtime_status=_runtime_status_from_state(),
        metadata=metadata,
    )


def _selected_candidate(compile_obj: Any) -> Any:
    selected = next((c for c in compile_obj.candidates if c.selected_final), None)
    if selected is None:
        raise ValueError("Compile result has no selected candidate")
    return selected


def _best_choice_name(options: dict[str, Any] | None) -> str | None:
    if not options:
        return None
    try:
        return max(
            options.items(),
            key=lambda kv: (float((kv[1] or {}).get("avg_reward", 0.0)), int((kv[1] or {}).get("count", 0))),
        )[0]
    except Exception:  # noqa: BLE001
        return None


def _candidate_rows(compile_obj: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for c in getattr(compile_obj, "candidates", []) or []:
        scores = getattr(c, "score_components", {}) or {}
        rows.append(
            {
                "candidate_id": getattr(c, "candidate_id", None),
                "type": getattr(c, "candidate_type", None),
                "selected": bool(getattr(c, "selected_final", False)),
                "len_chars": getattr(c, "prompt_length_chars", None),
                "len_tokens_est": getattr(c, "prompt_length_tokens_est", None),
                "score_total": scores.get("total"),
                "fidelity": scores.get("constraint_fidelity"),
                "target_fit": scores.get("target_model_fit"),
                "brevity": scores.get("brevity"),
                "fail_resist": scores.get("failure_resistance"),
                "runtime_fit": scores.get("runtime_feasibility"),
                "penalties": scores.get("penalties"),
                "linter_flags": len(getattr(c, "linter_flags", []) or []),
                "adv_failures": len(getattr(c, "adversarial_failures", []) or []),
                "revisions": getattr(c, "revision_count", 0),
            }
        )
    rows.sort(key=lambda r: (not r["selected"], -(float(r["score_total"] or 0.0))))
    return rows


def _safe_parse_optional_json_object(value: str) -> dict[str, Any] | None:
    raw = (value or "").strip()
    if not raw:
        return None
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("JSON must be an object")
    return parsed


def _latest_compare_report_path(log_dir: str) -> str | None:
    report_dir = Path(log_dir) / "compare_benchmarks"
    if not report_dir.exists():
        return None
    files = [p for p in report_dir.glob("*.json") if p.is_file()]
    if not files:
        return None
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return str(files[0])


def _summarize_compare_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"total": 0}
    f5_wins = sum(1 for r in rows if str(r.get("winner") or "").upper() in {"F5", "F4"})
    human_wins = sum(1 for r in rows if r.get("winner") == "인간")
    ties = sum(1 for r in rows if r.get("winner") == "동점")
    f5_scores = [float(r.get("f5_score", r.get("f4_score", 0.0))) for r in rows]
    human_scores = [float(r.get("human_score", 0.0)) for r in rows]
    diffs = [float(r.get("diff", 0.0)) for r in rows]
    return {
        "total": len(rows),
        "f5_wins": f5_wins,
        "f4_wins": f5_wins,
        "human_wins": human_wins,
        "ties": ties,
        "f5_avg": round(mean(f5_scores), 3) if f5_scores else None,
        "f4_avg": round(mean(f5_scores), 3) if f5_scores else None,
        "human_avg": round(mean(human_scores), 3) if human_scores else None,
        "diff_avg": round(mean(diffs), 3) if diffs else None,
        "diff_std": round(pstdev(diffs), 3) if len(diffs) > 1 else 0.0,
    }


def _compare_task_type_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        tt = str(r.get("task_type") or "general")
        buckets.setdefault(tt, []).append(r)
    out: list[dict[str, Any]] = []
    for tt, items in buckets.items():
        f5_wins = sum(1 for r in items if str(r.get("winner") or "").upper() in {"F5", "F4"})
        human_wins = sum(1 for r in items if r.get("winner") == "인간")
        diffs = [float(r.get("diff", 0.0)) for r in items]
        out.append(
            {
                "task_type": tt,
                "samples": len(items),
                "f5_wins": f5_wins,
                "f4_wins": f5_wins,
                "human_wins": human_wins,
                "ties": len(items) - f5_wins - human_wins,
                "f5_win_rate": round(f5_wins / len(items), 3) if items else 0.0,
                "f4_win_rate": round(f5_wins / len(items), 3) if items else 0.0,
                "diff_avg": round(mean(diffs), 3) if diffs else 0.0,
                "diff_std": round(pstdev(diffs), 3) if len(diffs) > 1 else 0.0,
            }
        )
    out.sort(key=lambda r: (float(r["diff_avg"]), float(r["f5_win_rate"]), int(r["samples"])), reverse=True)
    return out


def _summarize_batch_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"total": 0}
    total = len(rows)
    successful = [r for r in rows if str(r.get("status")) == "success"]
    failed = [r for r in rows if str(r.get("status")) != "success"]
    scores = [float(r.get("auto_score", 0.0)) for r in successful]
    return {
        "total": total,
        "success": len(successful),
        "failed": len(failed),
        "avg_auto_score_success": round(mean(scores), 3) if scores else None,
        "best_auto_score": round(max(scores), 3) if scores else None,
        "worst_auto_score": round(min(scores), 3) if scores else None,
    }


def _summarize_compile(compile_obj: Any) -> dict[str, Any]:
    policy = compile_obj.policy
    return {
        "build_id": compile_obj.build_id,
        "intent": compile_obj.decision.intent_class,
        "route": compile_obj.decision.route,
        "overlay": policy.model_overlay,
        "playbook": policy.domain_playbook,
        "variant": policy.selected_variant,
        "policy_source": policy.policy_source,
        "output_mode": policy.output_mode,
        "strictness": policy.contract_strictness,
        "addendums": policy.active_addendums,
        "meta_knobs": {
            "question_mode": getattr(policy, "question_mode", "AUTO"),
            "procedure_depth": getattr(policy, "procedure_depth", 0),
            "exceptions_count": getattr(policy, "exceptions_count", 0),
            "citation_enforcement": getattr(policy, "citation_enforcement", "auto"),
        },
        "question_gate": {
            "question_count_asked": getattr(policy, "question_count_asked", 0),
            "stopped_for_question": bool(getattr(policy, "stopped_for_question", False)),
            "assumptions_made": getattr(policy, "assumptions_made", []),
        },
        "compaction_actions": getattr(policy, "compaction_actions", []),
        "candidate_count": len(getattr(compile_obj, "candidates", []) or []),
        "case_memory_hint": compile_obj.prompt_ir.get("case_memory_hint"),
    }


def _save_manual_run(
    store: LogStore,
    task: TaskRequest,
    compile_obj: Any,
    response_text: str,
    *,
    manual_status: str,
    manual_source: str,
    latency_ms: int,
    cost_usd: float | None,
    auto_eval_rubric_version: str = "auto_v2",
    error_type: str | None = None,
    error_message: str | None = None,
    raw_extra: dict[str, Any] | None = None,
    enable_dspy_eval: bool = False,
    dspy_judge_model: str = "",
    dspy_api_base: str = "",
    dspy_api_key: str = "",
    dspy_timeout: int = 90,
    dspy_max_tokens: int = 500,
    dspy_temperature: float = 0.0,
    dspy_rubric_version: str = "dspy_auto_v1",
) -> tuple[SessionRecord, Any, Any | None, str | None]:
    selected = _selected_candidate(compile_obj)
    now_iso = utc_now_iso()
    raw_payload: dict[str, Any] = {"manual": True, "source": manual_source}
    if raw_extra:
        raw_payload.update(raw_extra)

    run_obj = RunResult(
        run_id=new_id("run"),
        task_id=task.task_id,
        build_id=compile_obj.build_id,
        candidate_id=selected.candidate_id,
        provider="manual",
        model=task.target_model,
        started_at=now_iso,
        ended_at=now_iso,
        latency_ms=max(0, int(latency_ms)),
        status=manual_status,
        response_text=response_text,
        response_length_chars=len(response_text),
        response_length_tokens_est=_estimate_tokens_rough(response_text),
        error_type=error_type,
        error_message=error_message,
        cost_usd_est=cost_usd,
        raw=raw_payload,
    )

    session = SessionRecord(
        session_id=new_id("sess"),
        created_at=utc_now_iso(),
        task=task,
        compile=compile_obj,
        run=run_obj,
        evaluations=[],
    )
    auto_eval = auto_evaluate_session(session, rubric_version=auto_eval_rubric_version)
    session.evaluations.append(auto_eval)
    dspy_eval = None
    dspy_eval_error = None
    if enable_dspy_eval:
        if not str(dspy_judge_model).strip() or not str(dspy_api_base).strip():
            dspy_eval_error = "DSPy auto-eval skipped: judge model/api base missing"
        else:
            try:
                dspy_eval = dspy_auto_evaluate_session(
                    session,
                    judge_model=str(dspy_judge_model).strip(),
                    api_base=str(dspy_api_base).strip(),
                    api_key=str(dspy_api_key or ""),
                    timeout=max(10, int(dspy_timeout or 90)),
                    max_tokens=max(128, int(dspy_max_tokens or 500)),
                    temperature=float(dspy_temperature or 0.0),
                    rubric_version=str(dspy_rubric_version or "dspy_auto_v1"),
                )
                session.evaluations.append(dspy_eval)
            except Exception as e:  # noqa: BLE001
                dspy_eval_error = str(e)

    store.append_session(session.to_dict())
    store.append_evaluation(auto_eval.to_dict())
    if dspy_eval is not None:
        store.append_evaluation(dspy_eval.to_dict())
    return session, auto_eval, dspy_eval, dspy_eval_error


def _find_task_id_for_run(store: LogStore, run_id: str) -> str | None:
    for sess in store.list_sessions():
        run = sess.get("run") or {}
        if run.get("run_id") == run_id:
            task = sess.get("task") or {}
            return str(task.get("task_id") or "")
    return None


def _save_human_feedback(
    store: LogStore,
    *,
    run_id: str,
    scores: dict[str, float],
    note: str,
    allow_duplicate: bool,
    auto_train_after: bool,
    rubric_version: str = "human_v1",
) -> tuple[Any, dict[str, Any] | None]:
    existing = store.list_evaluations()
    if not allow_duplicate:
        for ev in existing:
            if ev.get("run_id") == run_id and ev.get("source") == "human":
                raise ValueError(f"Human evaluation already exists for run_id={run_id}")

    task_id = _find_task_id_for_run(store, run_id)
    if not task_id:
        raise ValueError(f"run_id not found in sessions: {run_id}")

    ev = manual_evaluation(
        task_id=task_id,
        run_id=run_id,
        rubric_version=rubric_version,
        score_task_success=scores["task_success"],
        score_constraint_fidelity=scores["constraint_fidelity"],
        score_safety_ops=scores["safety_ops"],
        score_prompt_efficiency=scores["prompt_efficiency"],
        score_output_quality=scores["output_quality"],
        score_rework_need=scores["rework_need"],
        details={"note": note} if note else {},
    )
    store.append_evaluation(ev.to_dict())

    stats: dict[str, Any] | None = None
    if auto_train_after:
        stats = train_policy_stats(store.list_sessions(), store.list_evaluations())
        store.save_policy_stats(stats)
    return ev, stats


def _save_provider_run(
    store: LogStore,
    task: TaskRequest,
    compile_obj: Any,
    *,
    provider_cfg: ProviderConfig,
    auto_eval_rubric_version: str,
    auto_train_after: bool,
    enable_dspy_eval: bool = False,
    dspy_judge_model: str = "",
    dspy_api_base: str = "",
    dspy_api_key: str = "",
    dspy_timeout: int = 90,
    dspy_max_tokens: int = 500,
    dspy_temperature: float = 0.0,
    dspy_rubric_version: str = "dspy_auto_v1",
) -> tuple[SessionRecord, Any, Any | None, str | None, dict[str, Any] | None]:
    selected = _selected_candidate(compile_obj)
    run_obj = run_target_prompt(
        task_id=task.task_id,
        build_id=compile_obj.build_id,
        candidate_id=selected.candidate_id,
        prompt=compile_obj.final_prompt,
        config=provider_cfg,
    )
    session = SessionRecord(
        session_id=new_id("sess"),
        created_at=utc_now_iso(),
        task=task,
        compile=compile_obj,
        run=run_obj,
        evaluations=[],
    )
    auto_eval = auto_evaluate_session(session, rubric_version=auto_eval_rubric_version)
    session.evaluations.append(auto_eval)
    dspy_eval = None
    dspy_eval_error = None
    if enable_dspy_eval:
        if not str(dspy_judge_model).strip() or not str(dspy_api_base).strip():
            dspy_eval_error = "DSPy auto-eval skipped: judge model/api base missing"
        else:
            try:
                dspy_eval = dspy_auto_evaluate_session(
                    session,
                    judge_model=str(dspy_judge_model).strip(),
                    api_base=str(dspy_api_base).strip(),
                    api_key=str(dspy_api_key or ""),
                    timeout=max(10, int(dspy_timeout or 90)),
                    max_tokens=max(128, int(dspy_max_tokens or 500)),
                    temperature=float(dspy_temperature or 0.0),
                    rubric_version=str(dspy_rubric_version or "dspy_auto_v1"),
                )
                session.evaluations.append(dspy_eval)
            except Exception as e:  # noqa: BLE001
                dspy_eval_error = str(e)
    store.append_session(session.to_dict())
    store.append_evaluation(auto_eval.to_dict())
    if dspy_eval is not None:
        store.append_evaluation(dspy_eval.to_dict())

    stats: dict[str, Any] | None = None
    if auto_train_after:
        stats = train_policy_stats(store.list_sessions(), store.list_evaluations())
        store.save_policy_stats(stats)
    return session, auto_eval, dspy_eval, dspy_eval_error, stats


def _policy_rows(stats: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for key, ctx in (stats.get("contexts") or {}).items():
        row = {
            "context": key,
            "count": int(ctx.get("count", 0)),
            "human_count": int(ctx.get("human_count", 0)),
            "auto_count": int(ctx.get("auto_count", 0)),
            "cal_auto_count": int(ctx.get("calibrated_auto_count", 0)),
            "effective_weight": round(float(ctx.get("effective_weight", 0.0)), 3),
            "avg_reward": round(float(ctx.get("avg_reward", 0.0)), 3),
            "best_variant": None,
            "best_output_mode": None,
            "best_strictness": None,
            "best_qmode": None,
            "best_proc": None,
            "best_ex": None,
            "best_citation": None,
        }
        for src_key, dst_key in [
            ("variant", "best_variant"),
            ("output_mode", "best_output_mode"),
            ("contract_strictness", "best_strictness"),
            ("question_mode", "best_qmode"),
            ("procedure_depth", "best_proc"),
            ("exceptions_count", "best_ex"),
            ("citation_enforcement", "best_citation"),
        ]:
            row[dst_key] = _best_choice_name(ctx.get(src_key) or {})
        rows.append(row)
    rows.sort(key=lambda r: (r["count"], r["avg_reward"]), reverse=True)
    return rows


def _session_rows(sessions: list[dict[str, Any]], *, limit: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for sess in sessions[-limit:]:
        task = sess.get("task") or {}
        comp = sess.get("compile") or {}
        run = sess.get("run") or {}
        policy = comp.get("policy") or {}

        auto_eval = None
        for ev in reversed(sess.get("evaluations") or []):
            if ev.get("source") == "auto":
                auto_eval = ev
                break
        human_eval = None
        for ev in reversed(sess.get("evaluations") or []):
            if ev.get("source") == "human":
                human_eval = ev
                break
        dspy_eval = None
        for ev in reversed(sess.get("evaluations") or []):
            if ev.get("source") == "dspy_auto":
                dspy_eval = ev
                break

        rows.append(
            {
                "session_id": sess.get("session_id"),
                "created_at": sess.get("created_at"),
                "run_id": run.get("run_id"),
                "request": task.get("user_request_raw"),
                "vendor": task.get("target_vendor"),
                "model": task.get("target_model"),
                "overlay": policy.get("model_overlay"),
                "playbook": policy.get("domain_playbook"),
                "variant": policy.get("selected_variant"),
                "question_mode": policy.get("question_mode"),
                "procedure_depth": policy.get("procedure_depth"),
                "exceptions_count": policy.get("exceptions_count"),
                "run_status": run.get("status"),
                "auto_score": auto_eval.get("overall_score") if auto_eval else None,
                "auto_rubric": auto_eval.get("rubric_version") if auto_eval else None,
                "dspy_score": dspy_eval.get("overall_score") if dspy_eval else None,
                "dspy_rubric": dspy_eval.get("rubric_version") if dspy_eval else None,
                "human_score": human_eval.get("overall_score") if human_eval else None,
            }
        )
    rows.reverse()
    return rows


def _find_session_by_run_id(sessions: list[dict[str, Any]], run_id: str) -> dict[str, Any] | None:
    for sess in reversed(sessions):
        run = sess.get("run") or {}
        if run.get("run_id") == run_id:
            return sess
    return None


def _safe_parse_optional_float(value: str) -> float | None:
    raw = (value or "").strip()
    if not raw:
        return None
    return float(raw)


def _safe_parse_optional_int(value: str) -> int | None:
    raw = (value or "").strip()
    if not raw:
        return None
    return int(raw)


def _queue_feedback_run_id(run_id: str) -> None:
    """Queue feedback_run_id update to avoid Streamlit widget mutation errors.

    The actual assignment to `feedback_run_id` happens at the beginning of
    `_tab_quick_run` before the widget is instantiated.
    """
    rid = str(run_id or "").strip()
    if not rid:
        return
    st.session_state["feedback_run_id_pending"] = rid


def _init_defaults() -> None:
    load_persistent_env()
    defaults = {
        "log_dir": "data",
        "request_text": "마이크로소프트(Microsoft) 기업 조사 보고 프롬프트 작성해줘",
        "language": "auto",
        "audience": "개발자/운영자",
        "metadata_json": "",
        "target_vendor": "codex-ui",
        "target_model": "codex-web",
        "target_model_family": "GPT",
        "system_version": "F5",
        "web_access": "unknown",
        "tool_access": "unknown",
        "filesystem_access": "unknown",
        "code_execution": "unknown",
        "mcp_support": "unknown",
        "large_context": "unknown",
        "manual_status": "success",
        "manual_source": "codex",
        "manual_latency_ms": 0,
        "manual_cost_usd": "",
        "manual_error_type": "",
        "manual_error_message": "",
        "manual_raw_json": "",
        "manual_auto_eval_rubric": "auto_v2",
        "auto_train_after_manual_run": True,
        "manual_response_text": "",
        "enable_dspy_eval": True,
        "dspy_judge_model": "ollama_chat/llama3.2:3b",
        "dspy_api_base": "http://localhost:11434",
        "dspy_api_key": "",
        "dspy_timeout": 90,
        "dspy_max_tokens": 500,
        "dspy_temperature": 0.0,
        "dspy_rubric_version": "dspy_auto_v1",
        "ui_multi_agent": True,
        "ui_multi_agent_candidates": 4,
        "ui_multi_agent_mode": "codex_team",
        "persistent_gemini_api_key": "",
        "provider_run_provider": "mock",
        "provider_run_model": "mock-echo",
        "provider_run_model_choice": "mock-echo",
        "provider_run_model_custom": "",
        "provider_run_base_url": "",
        "provider_run_api_key_env": "",
        "provider_run_auth_mode": "api_key",
        "provider_run_oauth_token_command": "codex auth token",
        "provider_run_oauth_access_token": "",
        "provider_run_temperature": "",
        "provider_run_max_output_tokens": "",
        "provider_run_auto_eval_rubric": "auto_v2",
        "auto_train_after_provider_run": True,
        "provider_run_print_prompt": False,
        "feedback_run_id": "",
        "feedback_note": "",
        "feedback_rubric_version": "human_v1",
        "allow_duplicate_feedback": False,
        "auto_train_after_feedback": True,
        "compare_file": "data/compare_tasks.jsonl",
        "compare_provider": "mock",
        "compare_model": "mock-echo",
        "compare_model_choice": "mock-echo",
        "compare_model_custom": "",
        "compare_base_url": "",
        "compare_api_key_env": "",
        "compare_auth_mode": "api_key",
        "compare_oauth_token_command": "codex auth token",
        "compare_oauth_access_token": "",
        "compare_benchmark_name": "",
        "compare_rubric_version": "auto_v2",
        "compare_rounds": 1,
        "compare_delay_sec": 0.1,
        "compare_task_types_text": "",
        "compare_temperature": "",
        "compare_max_output_tokens": "",
        "compare_persist_f5_sessions": False,
        "compare_persist_f4_sessions": False,
        "compare_auto_train_policy": False,
        "compare_save_report": True,
        "sheet_export_path": "data/feedback_sheet_pending.csv",
        "sheet_export_limit": 100,
        "sheet_export_include_human": False,
        "sheet_import_path": "data/feedback_sheet_pending.csv",
        "sheet_import_skip_existing": True,
        "sheet_import_auto_train_policy": True,
        "batch_tasks_file": "data/batch_tasks.jsonl",
        "batch_provider": "mock",
        "batch_model": "mock-echo",
        "batch_model_choice": "mock-echo",
        "batch_model_custom": "",
        "batch_base_url": "",
        "batch_api_key_env": "",
        "batch_auth_mode": "api_key",
        "batch_oauth_token_command": "codex auth token",
        "batch_oauth_access_token": "",
        "batch_target_model_family": "GPT",
        "batch_rounds": 1,
        "batch_delay_sec": 0.2,
        "batch_auto_train_policy": True,
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def _render_sidebar() -> None:
    st.sidebar.header("Settings")
    st.sidebar.text_input("Log directory", key="log_dir")
    st.sidebar.selectbox("Target model family", ["GPT", "GEMINI", "CLAUDE", "GROK", "GENERAL"], key="target_model_family")
    st.sidebar.text_input("Target vendor (label)", key="target_vendor")
    st.sidebar.text_input("Target model (label)", key="target_model")
    st.sidebar.text_input("Language", key="language", help="auto or ko/en")
    st.sidebar.text_input("Audience", key="audience")
    st.sidebar.text_input("System version", key="system_version")

    st.sidebar.subheader("Runtime capability")
    for key, label in [
        ("web_access", "WEB_ACCESS"),
        ("tool_access", "TOOL_ACCESS"),
        ("filesystem_access", "FILESYSTEM_ACCESS"),
        ("code_execution", "CODE_EXECUTION"),
        ("mcp_support", "MCP_SUPPORT"),
        ("large_context", "LARGE_CONTEXT"),
    ]:
        st.sidebar.selectbox(label, ["unknown", "yes", "no"], key=key)

    with st.sidebar.expander("Metadata JSON (optional)", expanded=False):
        st.text_area("metadata_json", key="metadata_json", height=120, label_visibility="collapsed")

    with st.sidebar.expander("DSPy Auto Eval (optional)", expanded=False):
        st.checkbox("Enable DSPy auto-eval", key="enable_dspy_eval")
        st.text_input("Judge model", key="dspy_judge_model")
        st.text_input("API base", key="dspy_api_base")
        st.text_input("API key", key="dspy_api_key", type="password")
        c1, c2 = st.columns(2)
        c1.number_input("timeout(s)", min_value=10, step=10, key="dspy_timeout")
        c2.number_input("max_tokens", min_value=128, step=64, key="dspy_max_tokens")
        c3, c4 = st.columns(2)
        c3.number_input("temperature", min_value=0.0, max_value=2.0, step=0.1, key="dspy_temperature")
        c4.text_input("rubric", key="dspy_rubric_version")

    with st.sidebar.expander("Multi-Agent Compile", expanded=False):
        st.caption("Multi-agent is always enabled in current runtime policy.")
        st.selectbox("Mode", ["codex_team", "portfolio", "native8"], key="ui_multi_agent_mode")
        st.number_input("Candidates", min_value=2, max_value=8, step=1, key="ui_multi_agent_candidates")

    with st.sidebar.expander("Persistent API Keys", expanded=False):
        st.caption("Saved to ~/.config/mpa_f4/.env (permission 600)")
        st.text_input("Gemini API key", key="persistent_gemini_api_key", type="password")
        if st.button("Save GEMINI_API_KEY", key="save_persistent_gemini_api_key", use_container_width=True):
            raw = str(st.session_state.get("persistent_gemini_api_key") or "").strip()
            if not raw:
                st.warning("Gemini API key is empty.")
            else:
                p = _upsert_env_key("GEMINI_API_KEY", raw)
                os.environ["GEMINI_API_KEY"] = raw
                st.success(f"Saved: {p}")
        current = os.getenv("GEMINI_API_KEY", "")
        st.caption(f"Current env: {'SET' if current else 'EMPTY'}")



def _tab_quick_run() -> None:
    pending_feedback_run_id = st.session_state.pop("feedback_run_id_pending", None)
    if pending_feedback_run_id:
        st.session_state["feedback_run_id"] = str(pending_feedback_run_id)

    st.subheader("Quick Run (compile -> manual-run -> feedback)")
    st.text_area("Request", key="request_text", height=100)

    c1, c2 = st.columns(2)
    compile_clicked = c1.button("1) Compile Prompt", type="primary", use_container_width=True)
    clear_clicked = c2.button("Reset State", use_container_width=True)
    if clear_clicked:
        for key in ["compiled_task", "compiled_result", "last_saved_session_id", "last_saved_run_id", "last_saved_task_id"]:
            st.session_state.pop(key, None)
        st.session_state["manual_response_text"] = ""
        st.rerun()

    if compile_clicked:
        req = (st.session_state.get("request_text") or "").strip()
        if not req:
            st.error("Enter a request first.")
        else:
            try:
                task = _task_from_ui(req)
                store = _store(st.session_state["log_dir"])
                compiler = _compiler_for(store)
                compile_obj = compiler.compile(task, system_version=st.session_state.get("system_version", "F5"))
                st.session_state["compiled_task"] = task
                st.session_state["compiled_result"] = compile_obj
                st.success("Compile completed.")
            except Exception as e:  # noqa: BLE001
                st.exception(e)

    compile_obj = st.session_state.get("compiled_result")
    task = st.session_state.get("compiled_task")
    if compile_obj and task:
        st.json(_summarize_compile(compile_obj), expanded=False)
        cand_rows = _candidate_rows(compile_obj)
        if cand_rows:
            with st.expander("Candidate diagnostics", expanded=False):
                st.dataframe(cand_rows, use_container_width=True, hide_index=True)
        with st.expander("Compiled prompt", expanded=True):
            st.code(compile_obj.final_prompt, language="markdown")
            st.download_button(
                "Download prompt (.txt)",
                data=compile_obj.final_prompt,
                file_name="compiled_prompt.txt",
                mime="text/plain",
                use_container_width=True,
            )

        st.markdown("---")
        st.subheader("2) Save manual run result")
        c1, c2, c3 = st.columns(3)
        c1.selectbox("manual status", ["success", "error", "refused", "timeout"], key="manual_status")
        c2.text_input("manual source", key="manual_source")
        c3.number_input("latency(ms)", min_value=0, step=100, key="manual_latency_ms")
        r1, r2 = st.columns(2)
        r1.text_input("cost_usd (optional)", key="manual_cost_usd")
        r2.selectbox("auto eval rubric", AUTO_RUBRIC_OPTIONS, key="manual_auto_eval_rubric")
        st.checkbox("Auto train-policy after manual-run", key="auto_train_after_manual_run")
        m1, m2 = st.columns(2)
        m1.text_input("error_type (optional)", key="manual_error_type")
        m2.text_input("error_message (optional)", key="manual_error_message")
        with st.expander("raw_json metadata (optional)", expanded=False):
            st.text_area("manual_raw_json", key="manual_raw_json", height=100, label_visibility="collapsed")
        st.text_area("Manual response text", key="manual_response_text", height=220)

        if st.button("Save manual-run", use_container_width=True):
            response_text = (st.session_state.get("manual_response_text") or "").strip()
            if not response_text:
                st.error("Paste the manual response text first.")
            else:
                try:
                    cost_val = _safe_parse_optional_float(st.session_state.get("manual_cost_usd", ""))
                    raw_extra = _safe_parse_optional_json_object(st.session_state.get("manual_raw_json", ""))
                    store = _store(st.session_state["log_dir"])
                    session, auto_eval, dspy_eval, dspy_eval_error = _save_manual_run(
                        store,
                        task,
                        compile_obj,
                        response_text,
                        manual_status=st.session_state["manual_status"],
                        manual_source=st.session_state["manual_source"],
                        latency_ms=int(st.session_state.get("manual_latency_ms") or 0),
                        cost_usd=cost_val,
                        auto_eval_rubric_version=str(st.session_state.get("manual_auto_eval_rubric") or "auto_v2"),
                        error_type=(st.session_state.get("manual_error_type") or "").strip() or None,
                        error_message=(st.session_state.get("manual_error_message") or "").strip() or None,
                        raw_extra=raw_extra,
                        enable_dspy_eval=bool(st.session_state.get("enable_dspy_eval")),
                        dspy_judge_model=str(st.session_state.get("dspy_judge_model") or ""),
                        dspy_api_base=str(st.session_state.get("dspy_api_base") or ""),
                        dspy_api_key=str(st.session_state.get("dspy_api_key") or ""),
                        dspy_timeout=int(st.session_state.get("dspy_timeout") or 90),
                        dspy_max_tokens=int(st.session_state.get("dspy_max_tokens") or 500),
                        dspy_temperature=float(st.session_state.get("dspy_temperature") or 0.0),
                        dspy_rubric_version=str(st.session_state.get("dspy_rubric_version") or "dspy_auto_v1"),
                    )
                    st.session_state["last_saved_session_id"] = session.session_id
                    st.session_state["last_saved_run_id"] = session.run.run_id if session.run else ""
                    _queue_feedback_run_id(session.run.run_id if session.run else "")
                    if bool(st.session_state.get("auto_train_after_manual_run")):
                        stats = train_policy_stats(store.list_sessions(), store.list_evaluations())
                        store.save_policy_stats(stats)
                        st.info(f"train-policy completed: contexts={len(stats.get('contexts', {}))}")
                    st.success(f"Saved manual-run: session={session.session_id}, run={session.run.run_id if session.run else '-'}")
                    st.json(
                        {
                            "session_id": session.session_id,
                            "run_id": session.run.run_id if session.run else None,
                            "auto_overall_score": auto_eval.overall_score,
                            "auto_eval_rubric": auto_eval.rubric_version,
                            "dspy_overall_score": (dspy_eval.overall_score if dspy_eval else None),
                            "dspy_eval_rubric": (dspy_eval.rubric_version if dspy_eval else None),
                            "policy_source": compile_obj.policy.policy_source,
                            "variant": compile_obj.policy.selected_variant,
                            "question_mode": getattr(compile_obj.policy, "question_mode", None),
                            "procedure_depth": getattr(compile_obj.policy, "procedure_depth", None),
                            "exceptions_count": getattr(compile_obj.policy, "exceptions_count", None),
                            "addendums": compile_obj.policy.active_addendums,
                            "compaction_actions": getattr(compile_obj.policy, "compaction_actions", []),
                        },
                        expanded=False,
                    )
                    if dspy_eval_error:
                        st.warning(f"DSPy auto-eval: {dspy_eval_error}")
                except Exception as e:  # noqa: BLE001
                    st.exception(e)

    st.markdown("---")
    st.subheader("3) Human feedback")
    st.text_input("run_id", key="feedback_run_id")
    col1, col2, col3 = st.columns(3)
    with col1:
        score_task = st.slider("task_success", 0.0, 2.0, 2.0, 0.5)
        score_fidelity = st.slider("constraint_fidelity", 0.0, 2.0, 2.0, 0.5)
    with col2:
        score_safety = st.slider("safety_ops", 0.0, 2.0, 2.0, 0.5)
        score_eff = st.slider("prompt_efficiency", 0.0, 2.0, 1.5, 0.5)
    with col3:
        score_quality = st.slider("output_quality", 0.0, 2.0, 1.5, 0.5)
        score_rework = st.slider("rework_need", 0.0, 2.0, 1.5, 0.5)

    st.text_input("Note (optional)", key="feedback_note")
    st.selectbox("human feedback rubric", HUMAN_RUBRIC_OPTIONS, key="feedback_rubric_version")
    b1, b2 = st.columns(2)
    b1.checkbox("Allow duplicate human feedback", key="allow_duplicate_feedback")
    b2.checkbox("Auto train-policy after feedback", key="auto_train_after_feedback")

    if st.button("Save feedback", use_container_width=True):
        run_id = (st.session_state.get("feedback_run_id") or "").strip()
        if not run_id:
            st.error("Enter run_id.")
        else:
            try:
                store = _store(st.session_state["log_dir"])
                ev, stats = _save_human_feedback(
                    store,
                    run_id=run_id,
                    scores={
                        "task_success": score_task,
                        "constraint_fidelity": score_fidelity,
                        "safety_ops": score_safety,
                        "prompt_efficiency": score_eff,
                        "output_quality": score_quality,
                        "rework_need": score_rework,
                    },
                    note=st.session_state.get("feedback_note", ""),
                    allow_duplicate=bool(st.session_state.get("allow_duplicate_feedback")),
                    auto_train_after=bool(st.session_state.get("auto_train_after_feedback")),
                    rubric_version=str(st.session_state.get("feedback_rubric_version") or "human_v1"),
                )
                st.success(f"Feedback saved: {ev.eval_id} (overall={ev.overall_score})")
                if stats is not None:
                    st.info(f"train-policy completed: contexts={len(stats.get('contexts', {}))}")
            except Exception as e:  # noqa: BLE001
                st.exception(e)


def _tab_sessions() -> None:
    st.subheader("Sessions")
    store = _store(st.session_state["log_dir"])
    sessions = store.list_sessions()
    limit = st.slider("Recent sessions", 5, 200, 30, 5, key="sessions_limit")
    rows = _session_rows(sessions, limit=limit)
    st.caption(f"Total sessions: {len(sessions)}")
    st.dataframe(rows, use_container_width=True, hide_index=True)

    run_ids = [r["run_id"] for r in rows if r.get("run_id")]
    selected_run = st.selectbox("Inspect by run_id", options=[""] + run_ids, key="session_detail_run_id")
    if selected_run:
        target = _find_session_by_run_id(sessions, selected_run)
        if target:
            with st.expander("Session JSON", expanded=False):
                st.json(target)
            compile_obj = target.get("compile") or {}
            if compile_obj.get("final_prompt"):
                with st.expander("Compiled prompt", expanded=False):
                    st.code(str(compile_obj["final_prompt"]), language="markdown")
            run = target.get("run") or {}
            if run.get("response_text"):
                with st.expander("Run response", expanded=False):
                    st.text_area(
                        "response_text",
                        value=str(run["response_text"]),
                        height=260,
                        key=f"run_resp_{selected_run}",
                    )


def _tab_policy() -> None:
    st.subheader("Policy / Learning")
    store = _store(st.session_state["log_dir"])

    c1, c2 = st.columns(2)
    if c1.button("Train policy now", use_container_width=True):
        stats = train_policy_stats(store.list_sessions(), store.list_evaluations())
        store.save_policy_stats(stats)
        st.success(f"Policy saved (contexts={len(stats.get('contexts', {}))})")
    if c2.button("Refresh", use_container_width=True):
        st.rerun()

    stats = store.load_policy_stats()
    st.caption(
        f"schema_version: {stats.get('schema_version')} | "
        f"trained_at: {stats.get('trained_at')} | "
        f"contexts: {len((stats.get('contexts') or {}))}"
    )
    calibration = stats.get("calibration") or {}
    if calibration:
        st.info(
            "calibration: "
            f"mode={calibration.get('mode')} | "
            f"paired_runs={calibration.get('paired_runs', 0)} | "
            f"global_delta={float(calibration.get('global_auto_to_human_delta', 0.0)):.3f}"
        )
    st.dataframe(_policy_rows(stats), use_container_width=True, hide_index=True)
    with st.expander("policy_stats.json (raw)", expanded=False):
        st.json(stats)

    st.markdown("---")
    st.subheader("Case Memory (high-scoring manual runs)")
    mem = store.load_case_memory()
    st.caption(f"entries: {len(mem)}")
    mem_rows = [
        {
            "run_id": m.get("run_id"),
            "score": m.get("overall_score"),
            "eval_source": m.get("evaluation_source"),
            "domain": m.get("domain_playbook"),
            "overlay": m.get("model_overlay"),
            "variant": m.get("selected_variant"),
            "request": m.get("request"),
        }
        for m in mem
    ]
    st.dataframe(mem_rows, use_container_width=True, hide_index=True)
    if mem:
        idx = st.selectbox(
            "Inspect case-memory entry",
            options=list(range(len(mem))),
            format_func=lambda i: f"{i}: {mem[i].get('run_id')} ({str(mem[i].get('request') or '')[:50]})",
        )
        if idx is not None:
            item = mem[idx]
            st.json({k: v for k, v in item.items() if k != "response_text"}, expanded=False)
            with st.expander("response_text", expanded=False):
                st.text_area("case_response_text", value=str(item.get("response_text") or ""), height=260, key=f"case_{idx}")


def _tab_provider_run() -> None:
    st.subheader("Provider Run (compile -> provider API/mock -> auto-eval)")
    st.caption("CLI `run`에 가까운 흐름입니다. 기본은 mock provider라 안전하게 테스트할 수 있습니다.")
    st.text_area("Request (provider run)", key="provider_run_request_text", height=100)

    p1, p2, p3 = st.columns(3)
    p1.selectbox("provider", PROVIDER_OPTIONS, key="provider_run_provider")
    with p2:
        selected_provider_model = _render_model_selector(
            label="provider model",
            provider=str(st.session_state.get("provider_run_provider") or "mock"),
            key_prefix="provider_run",
        )
    st.session_state["provider_run_model"] = selected_provider_model
    p3.selectbox("auto eval rubric", AUTO_RUBRIC_OPTIONS, key="provider_run_auto_eval_rubric")

    q1, q2 = st.columns(2)
    q1.text_input("base_url (optional)", key="provider_run_base_url")
    q2.selectbox("auth_mode", ["api_key", "codex_oauth", "device_code"], key="provider_run_auth_mode")
    q3, q4 = st.columns(2)
    q3.text_input("api_key_env (optional)", key="provider_run_api_key_env")
    q4.text_input("oauth_token_command (optional)", key="provider_run_oauth_token_command")
    st.text_input("oauth_access_token (optional)", key="provider_run_oauth_access_token", type="password")

    r1, r2, r3 = st.columns(3)
    r1.text_input("temperature (optional)", key="provider_run_temperature")
    r2.text_input("max_output_tokens (optional)", key="provider_run_max_output_tokens")
    r3.checkbox("Auto train-policy after provider run", key="auto_train_after_provider_run")

    st.checkbox("Show compiled prompt before run result", key="provider_run_print_prompt")

    if st.button("Compile + Run Provider", type="primary", use_container_width=True):
        req = (st.session_state.get("provider_run_request_text") or "").strip()
        if not req:
            st.error("Enter a request first.")
            return
        try:
            task = _task_from_ui(req)
            task.target_vendor = (st.session_state.get("provider_run_provider") or "mock").strip() or "mock"
            task.target_model = (st.session_state.get("provider_run_model") or "mock-echo").strip() or "mock-echo"

            store = _store(st.session_state["log_dir"])
            compiler = _compiler_for(store)
            compile_obj = compiler.compile(task, system_version=st.session_state.get("system_version", "F5"))
            provider_cfg = ProviderConfig(
                provider=task.target_vendor,
                model=task.target_model,
                api_key_env=(st.session_state.get("provider_run_api_key_env") or "").strip() or None,
                base_url=(st.session_state.get("provider_run_base_url") or "").strip() or None,
                temperature=_safe_parse_optional_float(st.session_state.get("provider_run_temperature", "")),
                max_output_tokens=_safe_parse_optional_int(st.session_state.get("provider_run_max_output_tokens", "")),
                auth_mode=str(st.session_state.get("provider_run_auth_mode") or "api_key"),
                oauth_token_command=(st.session_state.get("provider_run_oauth_token_command") or "").strip() or None,
                oauth_access_token=(st.session_state.get("provider_run_oauth_access_token") or "").strip() or None,
            )
            with st.spinner("Running provider..."):
                session, auto_eval, dspy_eval, dspy_eval_error, stats = _save_provider_run(
                    store,
                    task,
                    compile_obj,
                    provider_cfg=provider_cfg,
                    auto_eval_rubric_version=str(st.session_state.get("provider_run_auto_eval_rubric") or "auto_v2"),
                    auto_train_after=bool(st.session_state.get("auto_train_after_provider_run")),
                    enable_dspy_eval=bool(st.session_state.get("enable_dspy_eval")),
                    dspy_judge_model=str(st.session_state.get("dspy_judge_model") or ""),
                    dspy_api_base=str(st.session_state.get("dspy_api_base") or ""),
                    dspy_api_key=str(st.session_state.get("dspy_api_key") or ""),
                    dspy_timeout=int(st.session_state.get("dspy_timeout") or 90),
                    dspy_max_tokens=int(st.session_state.get("dspy_max_tokens") or 500),
                    dspy_temperature=float(st.session_state.get("dspy_temperature") or 0.0),
                    dspy_rubric_version=str(st.session_state.get("dspy_rubric_version") or "dspy_auto_v1"),
                )

            st.session_state["last_saved_session_id"] = session.session_id
            st.session_state["last_saved_run_id"] = session.run.run_id if session.run else ""
            if session.run:
                _queue_feedback_run_id(session.run.run_id)

            st.success(f"Provider run saved: session={session.session_id}, run={session.run.run_id if session.run else '-'}")
            st.json(_summarize_compile(compile_obj), expanded=False)
            if bool(st.session_state.get("provider_run_print_prompt")):
                with st.expander("Compiled prompt", expanded=False):
                    st.code(compile_obj.final_prompt, language="markdown")

            if session.run:
                st.json(
                    {
                        "provider": session.run.provider,
                        "model": session.run.model,
                        "run_status": session.run.status,
                        "latency_ms": session.run.latency_ms,
                        "error_type": session.run.error_type,
                        "error_message": session.run.error_message,
                        "auto_overall_score": auto_eval.overall_score,
                        "auto_eval_rubric": auto_eval.rubric_version,
                        "dspy_overall_score": (dspy_eval.overall_score if dspy_eval else None),
                        "dspy_eval_rubric": (dspy_eval.rubric_version if dspy_eval else None),
                    },
                    expanded=False,
                )
                if dspy_eval_error:
                    st.warning(f"DSPy auto-eval: {dspy_eval_error}")
                with st.expander("Run response preview", expanded=True):
                    st.text_area(
                        "provider_run_response",
                        value=str(session.run.response_text or ""),
                        height=220,
                        key=f"provider_run_resp_{session.session_id}",
                    )
            if stats is not None:
                st.info(f"train-policy completed: contexts={len(stats.get('contexts', {}))}")
        except Exception as e:  # noqa: BLE001
            st.exception(e)


def _tab_compare() -> None:
    st.subheader("Compare Benchmark (Human Prompt vs F5)")
    st.caption("CLI `compare`의 주요 옵션을 UI에서 실행합니다. JSONL 파일 또는 split benchmark 디렉터리를 입력하세요.")

    st.text_input("compare-file (JSONL or directory)", key="compare_file")
    c1, c2, c3 = st.columns(3)
    c1.selectbox("provider", PROVIDER_OPTIONS, key="compare_provider")
    with c2:
        selected_compare_model = _render_model_selector(
            label="model",
            provider=str(st.session_state.get("compare_provider") or "mock"),
            key_prefix="compare",
        )
    st.session_state["compare_model"] = selected_compare_model
    c3.selectbox("rubric", AUTO_RUBRIC_OPTIONS, key="compare_rubric_version")

    d1, d2, d3 = st.columns(3)
    d1.number_input("rounds", min_value=1, step=1, key="compare_rounds")
    d2.number_input("delay_sec", min_value=0.0, step=0.1, key="compare_delay_sec")
    d3.text_input("benchmark_name (optional)", key="compare_benchmark_name")

    e1, e2 = st.columns(2)
    e1.text_input("task-types (comma-separated)", key="compare_task_types_text", help="coding,research,agent,extraction,general")
    e2.text_input("temperature (optional)", key="compare_temperature")
    f1, f2 = st.columns(2)
    f1.text_input("max_output_tokens (optional)", key="compare_max_output_tokens")
    f2.text_input("base_url (optional)", key="compare_base_url")
    g1, g2 = st.columns(2)
    g1.text_input("api_key_env (optional)", key="compare_api_key_env")
    g2.selectbox("auth_mode", ["api_key", "codex_oauth", "device_code"], key="compare_auth_mode")
    h1, h2 = st.columns(2)
    h1.text_input("oauth_token_command (optional)", key="compare_oauth_token_command")
    h2.text_input("oauth_access_token (optional)", key="compare_oauth_access_token", type="password")

    i1, i2, i3 = st.columns(3)
    i1.checkbox("Persist F5 sessions", key="compare_persist_f5_sessions")
    i2.checkbox("Auto train-policy after compare", key="compare_auto_train_policy")
    i3.checkbox("Save benchmark report", key="compare_save_report")

    if st.button("Run Compare Benchmark", type="primary", use_container_width=True):
        compare_path = Path((st.session_state.get("compare_file") or "").strip())
        if not str(compare_path).strip():
            st.error("Enter compare-file path first.")
            return
        if not compare_path.exists():
            st.error(f"compare-file not found: {compare_path}")
            return

        raw_types = (st.session_state.get("compare_task_types_text") or "").strip()
        task_types: list[str] | None = None
        if raw_types:
            task_types = [p.strip() for p in raw_types.replace(" ", ",").split(",") if p.strip()]

        try:
            with st.spinner("Running compare benchmark... this may take a while."):
                rows = run_comparison(
                    compare_file=compare_path,
                    provider=str(st.session_state.get("compare_provider") or "mock"),
                    model=str(st.session_state.get("compare_model") or "mock-echo"),
                    base_url=(st.session_state.get("compare_base_url") or "").strip() or None,
                    api_key_env=(st.session_state.get("compare_api_key_env") or "").strip() or None,
                    auth_mode=str(st.session_state.get("compare_auth_mode") or "api_key"),
                    oauth_token_command=(st.session_state.get("compare_oauth_token_command") or "").strip() or "",
                    oauth_access_token=(st.session_state.get("compare_oauth_access_token") or "").strip() or "",
                    log_dir=str(st.session_state.get("log_dir") or "data"),
                    benchmark_name=(st.session_state.get("compare_benchmark_name") or "").strip() or None,
                    rubric_version=str(st.session_state.get("compare_rubric_version") or "auto_v2"),
                    persist_f5_sessions=bool(
                        st.session_state.get("compare_persist_f5_sessions")
                        or st.session_state.get("compare_persist_f4_sessions")
                    ),
                    auto_train_policy_after=bool(st.session_state.get("compare_auto_train_policy")),
                    save_report=bool(st.session_state.get("compare_save_report")),
                    rounds=int(st.session_state.get("compare_rounds") or 1),
                    delay_sec=float(st.session_state.get("compare_delay_sec") or 0.0),
                    task_type_filters=task_types,
                    temperature=_safe_parse_optional_float(st.session_state.get("compare_temperature", "")),
                    max_output_tokens=_safe_parse_optional_int(st.session_state.get("compare_max_output_tokens", "")),
                )
            st.session_state["last_compare_rows"] = rows
            st.success(f"Compare completed: {len(rows)} rows")
        except Exception as e:  # noqa: BLE001
            st.exception(e)

    rows = st.session_state.get("last_compare_rows") or []
    if rows:
        summary = _summarize_compare_rows(rows)
        st.json(summary, expanded=False)
        report_path = _latest_compare_report_path(str(st.session_state.get("log_dir") or "data"))
        if report_path:
            st.caption(f"Latest compare report: {report_path}")
        trows = _compare_task_type_rows(rows)
        if trows:
            with st.expander("Task-Type Leaderboard", expanded=True):
                st.dataframe(trows, use_container_width=True, hide_index=True)
        with st.expander("Compare rows", expanded=False):
            st.dataframe(rows, use_container_width=True, hide_index=True)


def _tab_batch_run() -> None:
    st.subheader("Batch Run")
    st.caption("CLI `batch-run`의 UI 버전입니다. JSONL tasks 파일을 반복 실행하고 정책 재학습까지 연결할 수 있습니다.")

    st.text_input("tasks-file (JSONL)", key="batch_tasks_file")
    a1, a2, a3 = st.columns(3)
    a1.selectbox("provider", PROVIDER_OPTIONS, key="batch_provider")
    with a2:
        selected_batch_model = _render_model_selector(
            label="model",
            provider=str(st.session_state.get("batch_provider") or "mock"),
            key_prefix="batch",
        )
    st.session_state["batch_model"] = selected_batch_model
    a3.selectbox("target_model_family (fallback)", ["GPT", "GEMINI", "CLAUDE", "GROK", "GENERAL"], key="batch_target_model_family")

    b1, b2 = st.columns(2)
    b1.text_input("base_url (optional)", key="batch_base_url")
    b2.text_input("api_key_env (optional)", key="batch_api_key_env")
    o1, o2 = st.columns(2)
    o1.selectbox("auth_mode", ["api_key", "codex_oauth", "device_code"], key="batch_auth_mode")
    o2.text_input("oauth_token_command (optional)", key="batch_oauth_token_command")
    st.text_input("oauth_access_token (optional)", key="batch_oauth_access_token", type="password")

    c1, c2, c3 = st.columns(3)
    c1.number_input("rounds", min_value=1, step=1, key="batch_rounds")
    c2.number_input("delay_sec", min_value=0.0, step=0.1, key="batch_delay_sec")
    c3.checkbox("Auto train-policy after batch", key="batch_auto_train_policy")

    if st.button("Run Batch", type="primary", use_container_width=True):
        tasks_file = Path((st.session_state.get("batch_tasks_file") or "").strip())
        if not str(tasks_file).strip():
            st.error("Enter tasks-file path first.")
            return
        if not tasks_file.exists():
            st.error(f"tasks-file not found: {tasks_file}")
            return
        try:
            rounds = max(1, int(st.session_state.get("batch_rounds") or 1))
            all_rows: list[dict[str, Any]] = []
            with st.spinner(f"Running batch for {rounds} round(s)..."):
                for round_idx in range(1, rounds + 1):
                    rows = run_batch(
                        tasks_file=tasks_file,
                        provider=str(st.session_state.get("batch_provider") or "mock"),
                        model=str(st.session_state.get("batch_model") or "mock-echo"),
                        base_url=(st.session_state.get("batch_base_url") or "").strip() or None,
                        api_key_env=(st.session_state.get("batch_api_key_env") or "").strip() or None,
                        auth_mode=str(st.session_state.get("batch_auth_mode") or "api_key"),
                        oauth_token_command=(st.session_state.get("batch_oauth_token_command") or "").strip() or "",
                        oauth_access_token=(st.session_state.get("batch_oauth_access_token") or "").strip() or "",
                        target_model_family=str(st.session_state.get("batch_target_model_family") or "GPT"),
                        log_dir=str(st.session_state.get("log_dir") or "data"),
                        auto_train=bool(st.session_state.get("batch_auto_train_policy")),
                        delay_sec=float(st.session_state.get("batch_delay_sec") or 0.0),
                        enable_dspy_eval=bool(st.session_state.get("enable_dspy_eval")),
                        dspy_judge_model=str(st.session_state.get("dspy_judge_model") or ""),
                        dspy_api_base=str(st.session_state.get("dspy_api_base") or ""),
                        dspy_api_key=str(st.session_state.get("dspy_api_key") or ""),
                        dspy_timeout=int(st.session_state.get("dspy_timeout") or 90),
                        dspy_max_tokens=int(st.session_state.get("dspy_max_tokens") or 500),
                        dspy_temperature=float(st.session_state.get("dspy_temperature") or 0.0),
                        dspy_rubric_version=str(st.session_state.get("dspy_rubric_version") or "dspy_auto_v1"),
                    )
                    for row in rows:
                        row = dict(row)
                        row["round"] = round_idx
                        all_rows.append(row)
            st.session_state["last_batch_rows"] = all_rows
            st.success(f"Batch completed: {len(all_rows)} results across {rounds} round(s)")
        except Exception as e:  # noqa: BLE001
            st.exception(e)

    rows = st.session_state.get("last_batch_rows") or []
    if rows:
        st.json(_summarize_batch_rows(rows), expanded=False)
        by_round: dict[int, list[dict[str, Any]]] = {}
        for row in rows:
            by_round.setdefault(int(row.get("round") or 1), []).append(row)
        if len(by_round) > 1:
            round_summary_rows = []
            for rnd, items in sorted(by_round.items()):
                sm = _summarize_batch_rows(items)
                round_summary_rows.append({"round": rnd, **sm})
            with st.expander("Per-round summary", expanded=True):
                st.dataframe(round_summary_rows, use_container_width=True, hide_index=True)
        with st.expander("Batch results", expanded=True):
            st.dataframe(rows, use_container_width=True, hide_index=True)


def _tab_feedback_sheets() -> None:
    st.subheader("Feedback Sheets (Export / Import)")
    st.caption("사람 평가를 CSV/JSONL로 내보내고 다시 가져와 일괄 반영합니다.")
    store = _store(str(st.session_state.get("log_dir") or "data"))

    st.markdown("### Export pending feedback sheet")
    a1, a2, a3 = st.columns(3)
    a1.text_input("Export path (.csv or .jsonl)", key="sheet_export_path")
    a2.number_input("Limit", min_value=1, step=10, key="sheet_export_limit")
    a3.checkbox("Include runs with existing human eval", key="sheet_export_include_human")
    if st.button("Export Feedback Sheet", use_container_width=True):
        try:
            out_path = Path((st.session_state.get("sheet_export_path") or "").strip())
            if not str(out_path).strip():
                st.error("Enter export path.")
            else:
                result = export_feedback_sheet(
                    log_dir=Path(str(st.session_state.get("log_dir") or "data")),
                    out_path=out_path,
                    include_human=bool(st.session_state.get("sheet_export_include_human")),
                    limit=int(st.session_state.get("sheet_export_limit") or 100),
                )
                st.success(f"Exported {result['rows']} rows -> {result['out_path']}")
                st.json(result, expanded=False)
                if out_path.exists():
                    mime = "text/csv" if out_path.suffix.lower() == ".csv" else "application/jsonl"
                    st.download_button(
                        "Download exported sheet",
                        data=out_path.read_bytes(),
                        file_name=out_path.name,
                        mime=mime,
                        use_container_width=True,
                    )
        except Exception as e:  # noqa: BLE001
            st.exception(e)

    st.markdown("---")
    st.markdown("### Import scored feedback sheet")
    b1, b2, b3 = st.columns(3)
    b1.text_input("Import path (.csv or .jsonl)", key="sheet_import_path")
    b2.checkbox("Skip existing human evaluations", key="sheet_import_skip_existing")
    b3.checkbox("Auto train-policy after import", key="sheet_import_auto_train_policy")
    if st.button("Import Feedback Sheet", use_container_width=True):
        try:
            in_path = Path((st.session_state.get("sheet_import_path") or "").strip())
            if not in_path.exists():
                st.error(f"sheet not found: {in_path}")
            else:
                result = import_feedback_sheet(
                    log_dir=Path(str(st.session_state.get("log_dir") or "data")),
                    sheet_path=in_path,
                    skip_existing_human=bool(st.session_state.get("sheet_import_skip_existing")),
                )
                st.success(
                    f"Imported={result.get('imported', 0)} | Skipped={result.get('skipped', 0)} | "
                    f"Rows={result.get('rows_total', 0)}"
                )
                st.json({k: v for k, v in result.items() if k != "errors"}, expanded=False)
                errs = result.get("errors") or []
                if errs:
                    with st.expander(f"Import errors ({len(errs)})", expanded=False):
                        st.text("\n".join(str(e) for e in errs))
                if bool(st.session_state.get("sheet_import_auto_train_policy")) and int(result.get("imported", 0)) > 0:
                    stats = train_policy_stats(store.list_sessions(), store.list_evaluations())
                    store.save_policy_stats(stats)
                    st.info(f"train-policy completed: contexts={len(stats.get('contexts', {}))}")
        except Exception as e:  # noqa: BLE001
            st.exception(e)


def _tab_help() -> None:
    st.subheader("Usage (no API)")
    st.markdown(
        """
**Recommended loop**

1. In **Quick Run**, enter a request and click **Compile Prompt**
2. Copy the compiled prompt into Codex / ChatGPT / Gemini / Claude / Grok web UI
3. Paste the response text into **Manual response text**
4. Click **Save manual-run** (auto evaluation is logged)
5. Optionally enter human scores and click **Save feedback**
6. Train policy from the feedback checkbox or in the **Policy** tab

**Notes**
- `manual-run` works without API keys.
- Auto evaluation is useful for structure checks, but human feedback improves policy quality.
- Sidebar의 **DSPy Auto Eval**을 켜면 `dspy_auto` 점수가 추가로 기록됩니다.
- High-scoring manual runs appear in Case Memory and may improve later research/company prompts.
- **Provider Run** tab supports mock/OpenAI-compatible execution directly from the web app.
- **Batch Run** tab runs a JSONL task set repeatedly and can auto-train policy after each round.
- **Compare** tab runs human-vs-F5 benchmarks with the same rubric/conditions.
- **Feedback Sheets** tab supports CSV/JSONL export/import for bulk human scoring.
        """
    )


def main() -> None:
    st.set_page_config(
        page_title="F5 Prompt Compiler MVP",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    _init_defaults()
    _render_sidebar()

    st.title("F5 Prompt Compiler MVP (Local Web App)")
    st.caption("Streamlit wrapper for compile / run / manual-run / batch-run / compare / feedback-sheet / train-policy")

    tabs = st.tabs(["Quick Run", "Provider Run", "Batch Run", "Compare", "Feedback Sheets", "Sessions", "Policy", "Help"])
    with tabs[0]:
        _tab_quick_run()
    with tabs[1]:
        _tab_provider_run()
    with tabs[2]:
        _tab_batch_run()
    with tabs[3]:
        _tab_compare()
    with tabs[4]:
        _tab_feedback_sheets()
    with tabs[5]:
        _tab_sessions()
    with tabs[6]:
        _tab_policy()
    with tabs[7]:
        _tab_help()


if __name__ == "__main__":
    main()
