from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

# Force UTF-8 output on Windows (CP949 incompatibility)
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from .compiler import F5PromptCompiler
from .dspy_eval import dspy_auto_evaluate_session
from .env_loader import load_persistent_env
from .evaluator import auto_evaluate_session, manual_evaluation
from .feedback_sheet import export_feedback_sheet, import_feedback_sheet
from .models import RunResult, RuntimeStatus, SessionRecord, TaskRequest, new_id, utc_now_iso
from .providers import ProviderConfig, run_target_prompt
from .policy import train_policy_stats
from .storage import LogStore


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _maybe_auto_train_policy(store: LogStore, enabled: bool) -> dict[str, Any] | None:
    if not enabled:
        return None
    stats = train_policy_stats(store.list_sessions(), store.list_evaluations())
    store.save_policy_stats(stats)
    return stats


def _maybe_dspy_eval(
    session: SessionRecord,
    args: argparse.Namespace,
    *,
    context_label: str,
) -> tuple[Any | None, str | None]:
    if not bool(getattr(args, "enable_dspy_eval", False)):
        return None, None
    judge_model = str(getattr(args, "dspy_judge_model", "") or "").strip()
    api_base = str(getattr(args, "dspy_api_base", "") or "").strip()
    if not judge_model or not api_base:
        return None, f"[WARN] DSPy auto-eval skipped ({context_label}): missing --dspy-judge-model or --dspy-api-base"
    try:
        ev = dspy_auto_evaluate_session(
            session,
            judge_model=judge_model,
            api_base=api_base,
            api_key=str(getattr(args, "dspy_api_key", "") or ""),
            timeout=max(10, int(getattr(args, "dspy_timeout", 90) or 90)),
            max_tokens=max(128, int(getattr(args, "dspy_max_tokens", 500) or 500)),
            temperature=float(getattr(args, "dspy_temperature", 0.0) or 0.0),
            rubric_version=str(getattr(args, "dspy_rubric_version", "dspy_auto_v1") or "dspy_auto_v1"),
        )
        return ev, None
    except Exception as e:  # noqa: BLE001
        return None, f"[WARN] DSPy auto-eval failed ({context_label}): {e}"


def _selected_candidate_or_exit(compile_obj):
    selected = next((c for c in compile_obj.candidates if c.selected_final), None)
    if selected is None:
        raise SystemExit("Compile result is invalid: no selected candidate found")
    return selected


def _read_request_text(args: argparse.Namespace) -> str:
    if args.request:
        return args.request
    if args.request_file:
        return Path(args.request_file).read_text(encoding="utf-8")
    raise SystemExit("Provide --request or --request-file")


def _read_manual_response_text(args: argparse.Namespace) -> str:
    has_inline = bool(getattr(args, "response", None))
    has_file = bool(getattr(args, "response_file", None))
    if has_inline and has_file:
        raise SystemExit("Provide only one of --response or --response-file")
    if has_inline:
        return str(args.response).lstrip("\ufeff")
    if has_file:
        return Path(args.response_file).read_text(encoding="utf-8-sig")
    raise SystemExit("Provide --response or --response-file for manual-run")


def _estimate_tokens_rough(text: str) -> int:
    return max(1, len(text) // 3) if text else 0


def _runtime_from_args(args: argparse.Namespace) -> RuntimeStatus:
    return RuntimeStatus(
        web_access=args.web_access,
        tool_access=args.tool_access,
        filesystem_access=args.filesystem_access,
        code_execution=args.code_execution,
        mcp_support=args.mcp_support,
        large_context=args.large_context,
    )


def _task_from_args(args: argparse.Namespace) -> TaskRequest:
    req = _read_request_text(args)
    metadata: dict[str, Any] = {}
    if args.audience:
        metadata["audience"] = args.audience
    if args.metadata_json:
        try:
            parsed = json.loads(args.metadata_json)
        except json.JSONDecodeError as e:
            raise SystemExit(f"Invalid --metadata-json: {e.msg} (pos {e.pos})") from e
        if not isinstance(parsed, dict):
            raise SystemExit("Invalid --metadata-json: expected a JSON object")
        metadata.update(parsed)
    # Always-on multi-agent policy (CLI flags are treated as tuning knobs only).
    metadata["multi_agent"] = True
    metadata["multi_agent_candidates"] = max(2, min(8, int(getattr(args, "multi_agent_candidates", 4) or 4)))
    metadata["multi_agent_mode"] = str(getattr(args, "multi_agent_mode", "codex_team") or "codex_team")
    metadata["f5_strict_contract"] = bool(getattr(args, "f5_strict_contract", False))
    metadata["forge_auto_mode"] = bool(getattr(args, "forge_auto_mode", True))
    metadata["router_mode"] = str(getattr(args, "router_mode", "hybrid_engine") or "hybrid_engine")
    return TaskRequest(
        task_id=new_id("task"),
        created_at=utc_now_iso(),
        user_request_raw=req,
        language=args.language,
        target_vendor=args.target_vendor,
        target_model=args.target_model,
        target_model_family=args.target_model_family,
        runtime_status=_runtime_from_args(args),
        metadata=metadata,
    )


def _render_meta_output(compile_obj, output_mode: str) -> str:
    if output_mode == "RAW_PROMPT":
        return compile_obj.final_prompt
    if output_mode == "SIGNATURE_ONLY":
        return compile_obj.final_prompt

    policy = compile_obj.policy
    lines = []
    lines.append("PLAN_SUMMARY:")
    lines.append(f"- intent={compile_obj.decision.intent_class}, route={compile_obj.decision.route}")
    lines.append(f"- overlay={policy.model_overlay}, playbook={policy.domain_playbook}")
    lines.append(f"- mode={policy.prompting_mode}, output_mode={policy.output_mode}, strictness={policy.contract_strictness}")
    lines.append(
        f"- meta_knobs: question_mode={getattr(policy, 'question_mode', 'AUTO')}, "
        f"procedure_depth={getattr(policy, 'procedure_depth', 0)}, "
        f"exceptions_count={getattr(policy, 'exceptions_count', 0)}"
    )
    lines.append(f"- addendums={policy.active_addendums or ['None']}")
    lines.append(f"- variants={policy.variant_candidates}, selected={policy.selected_variant}")
    lines.append(f"- scores: risk={compile_obj.decision.risk_score}, complexity={compile_obj.decision.complexity_score}, uncertainty={compile_obj.decision.uncertainty_score}")
    lines.append("")
    lines.append("INTERMEDIATE_ARTIFACT:")
    lines.append("None")
    lines.append("")
    lines.append("PROMPT:")
    lines.append(compile_obj.final_prompt)
    lines.append("")
    lines.append("OPTIONAL:")
    lines.append("None")
    return "\n".join(lines)


def _resolve_meta_output_mode(args: argparse.Namespace, compile_obj) -> str:
    if getattr(args, "meta_output_mode", None):
        return str(args.meta_output_mode)

    policy_mode = str(getattr(compile_obj.policy, "output_mode", "STRUCTURED_4BLOCK") or "STRUCTURED_4BLOCK")
    prefer_raw = os.getenv("MPA_F5_COMPILE_PREFER_RAW_PROMPT", "1").strip().lower() not in {"0", "false", "no"}
    if prefer_raw and policy_mode == "STRUCTURED_4BLOCK":
        return "RAW_PROMPT"
    return policy_mode


def cmd_compile(args: argparse.Namespace) -> int:
    store = LogStore(Path(args.log_dir))
    compiler = F5PromptCompiler(
        learned_stats=store.load_policy_stats(),
        case_memory=store.load_case_memory(),
    )
    task = _task_from_args(args)
    compile_obj = compiler.compile(task, system_version=args.system_version)
    if args.json:
        print(json.dumps(compile_obj.to_dict(), ensure_ascii=False, indent=2))
    else:
        meta_output_mode = _resolve_meta_output_mode(args, compile_obj)
        print(_render_meta_output(compile_obj, meta_output_mode))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    store = LogStore(Path(args.log_dir))
    compiler = F5PromptCompiler(
        learned_stats=store.load_policy_stats(),
        case_memory=store.load_case_memory(),
    )
    task = _task_from_args(args)
    compile_obj = compiler.compile(task, system_version=args.system_version)

    selected = _selected_candidate_or_exit(compile_obj)
    provider_cfg = ProviderConfig(
        provider=args.provider,
        model=args.target_model,
        api_key_env=args.api_key_env,
        base_url=args.base_url,
        temperature=args.temperature,
        max_output_tokens=args.max_output_tokens,
        auth_mode=getattr(args, "auth_mode", None),
        oauth_token_command=getattr(args, "oauth_token_command", None),
        oauth_access_token=getattr(args, "oauth_access_token", None),
    )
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
    auto_eval = auto_evaluate_session(session)
    session.evaluations.append(auto_eval)
    dspy_eval, dspy_err = _maybe_dspy_eval(session, args, context_label="run")
    if dspy_eval is not None:
        session.evaluations.append(dspy_eval)

    store.append_session(session.to_dict())
    store.append_evaluation(auto_eval.to_dict())
    if dspy_eval is not None:
        store.append_evaluation(dspy_eval.to_dict())
    trained_stats = _maybe_auto_train_policy(store, enabled=not getattr(args, "no_auto_train_policy", False))

    if args.print_prompt:
        print("=== COMPILED PROMPT ===")
        print(compile_obj.final_prompt)
        print("")
    print("=== RUN SUMMARY ===")
    print(f"session_id: {session.session_id}")
    print(f"task_id: {task.task_id}")
    print(f"build_id: {compile_obj.build_id}")
    print(f"run_id: {run_obj.run_id}")
    print(f"policy_source: {compile_obj.policy.policy_source}")
    print(f"overlay/playbook: {compile_obj.policy.model_overlay}/{compile_obj.policy.domain_playbook}")
    print(f"selected_variant: {compile_obj.policy.selected_variant}")
    print(
        f"meta_knobs: question_mode={compile_obj.policy.question_mode}, "
        f"procedure_depth={compile_obj.policy.procedure_depth}, "
        f"exceptions_count={compile_obj.policy.exceptions_count}"
    )
    print(f"active_addendums: {compile_obj.policy.active_addendums}")
    print(f"run_status: {run_obj.status}")
    print(f"latency_ms: {run_obj.latency_ms}")
    print(f"auto_overall_score: {auto_eval.overall_score}")
    print(f"auto_eval_rubric: {auto_eval.rubric_version}")
    if dspy_eval is not None:
        print(f"dspy_overall_score: {dspy_eval.overall_score}")
        print(f"dspy_eval_rubric: {dspy_eval.rubric_version}")
    elif dspy_err:
        print(dspy_err)
    if trained_stats is not None:
        print(f"auto_train_policy: contexts={len(trained_stats.get('contexts', {}))}")
    if run_obj.status != "success":
        print(f"error: {run_obj.error_type}: {run_obj.error_message}")
    else:
        preview = (run_obj.response_text or "")[:400]
        print("response_preview:")
        print(preview)
    return 0


def cmd_manual_run(args: argparse.Namespace) -> int:
    store = LogStore(Path(args.log_dir))
    compiler = F5PromptCompiler(
        learned_stats=store.load_policy_stats(),
        case_memory=store.load_case_memory(),
    )
    task = _task_from_args(args)
    compile_obj = compiler.compile(task, system_version=args.system_version)
    selected = _selected_candidate_or_exit(compile_obj)

    response_text = _read_manual_response_text(args)
    raw_payload: dict[str, Any] = {"manual": True, "source": getattr(args, "manual_source", "ui")}
    if args.raw_json:
        try:
            parsed = json.loads(args.raw_json)
        except json.JSONDecodeError as e:
            raise SystemExit(f"Invalid --raw-json: {e.msg} (pos {e.pos})") from e
        if isinstance(parsed, dict):
            raw_payload.update(parsed)
        else:
            raw_payload["raw_json_value"] = parsed

    now_iso = utc_now_iso()
    run_obj = RunResult(
        run_id=new_id("run"),
        task_id=task.task_id,
        build_id=compile_obj.build_id,
        candidate_id=selected.candidate_id,
        provider="manual",
        model=args.target_model,
        started_at=now_iso,
        ended_at=now_iso,
        latency_ms=max(0, int(args.latency_ms or 0)),
        status=args.manual_status,
        response_text=response_text,
        response_length_chars=len(response_text),
        response_length_tokens_est=_estimate_tokens_rough(response_text),
        error_type=args.error_type,
        error_message=args.error_message,
        cost_usd_est=args.cost_usd,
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
    auto_eval = auto_evaluate_session(session)
    session.evaluations.append(auto_eval)
    dspy_eval, dspy_err = _maybe_dspy_eval(session, args, context_label="manual-run")
    if dspy_eval is not None:
        session.evaluations.append(dspy_eval)

    store.append_session(session.to_dict())
    store.append_evaluation(auto_eval.to_dict())
    if dspy_eval is not None:
        store.append_evaluation(dspy_eval.to_dict())
    trained_stats = _maybe_auto_train_policy(store, enabled=not getattr(args, "no_auto_train_policy", False))

    if args.print_prompt:
        print("=== COMPILED PROMPT ===")
        print(compile_obj.final_prompt)
        print("")
    if args.print_response:
        print("=== MANUAL RESPONSE (FULL) ===")
        print(response_text)
        print("")

    print("=== MANUAL RUN SUMMARY ===")
    print(f"session_id: {session.session_id}")
    print(f"task_id: {task.task_id}")
    print(f"build_id: {compile_obj.build_id}")
    print(f"run_id: {run_obj.run_id}")
    print(f"policy_source: {compile_obj.policy.policy_source}")
    print(f"overlay/playbook: {compile_obj.policy.model_overlay}/{compile_obj.policy.domain_playbook}")
    print(f"selected_variant: {compile_obj.policy.selected_variant}")
    print(
        f"meta_knobs: question_mode={compile_obj.policy.question_mode}, "
        f"procedure_depth={compile_obj.policy.procedure_depth}, "
        f"exceptions_count={compile_obj.policy.exceptions_count}"
    )
    print(f"active_addendums: {compile_obj.policy.active_addendums}")
    print(f"run_status: {run_obj.status} (manual)")
    print(f"manual_source: {raw_payload.get('source')}")
    print(f"latency_ms: {run_obj.latency_ms}")
    print(f"auto_overall_score: {auto_eval.overall_score}")
    print(f"auto_eval_rubric: {auto_eval.rubric_version}")
    if dspy_eval is not None:
        print(f"dspy_overall_score: {dspy_eval.overall_score}")
        print(f"dspy_eval_rubric: {dspy_eval.rubric_version}")
    elif dspy_err:
        print(dspy_err)
    if trained_stats is not None:
        print(f"auto_train_policy: contexts={len(trained_stats.get('contexts', {}))}")
    preview = (run_obj.response_text or "")[:400]
    if preview:
        print("response_preview:")
        print(preview)
    if run_obj.error_type or run_obj.error_message:
        print(f"error_meta: {run_obj.error_type}: {run_obj.error_message}")
    return 0


def _find_session_by_run_id(store: LogStore, run_id: str) -> tuple[dict[str, Any] | None, str | None]:
    for s in reversed(store.list_sessions()):
        run = s.get("run") or {}
        if run.get("run_id") == run_id:
            task_id = (s.get("task") or {}).get("task_id")
            return s, task_id
    return None, None


def cmd_feedback(args: argparse.Namespace) -> int:
    store = LogStore(Path(args.log_dir))
    session, task_id = _find_session_by_run_id(store, args.run_id)
    if not session:
        raise SystemExit(f"run_id not found: {args.run_id}")

    ev = manual_evaluation(
        task_id=task_id or "",
        run_id=args.run_id,
        score_task_success=args.score_task_success,
        score_constraint_fidelity=args.score_constraint_fidelity,
        score_safety_ops=args.score_safety_ops,
        score_prompt_efficiency=args.score_prompt_efficiency,
        score_output_quality=args.score_output_quality,
        score_rework_need=args.score_rework_need,
        rubric_version=args.rubric_version,
        details={"note": args.note} if args.note else {},
    )
    store.append_evaluation(ev.to_dict())
    trained_stats = _maybe_auto_train_policy(store, enabled=not getattr(args, "no_auto_train_policy", False))
    print(f"saved human evaluation: {ev.eval_id} overall={ev.overall_score}")
    if trained_stats is not None:
        print(f"auto_train_policy: contexts={len(trained_stats.get('contexts', {}))}")
    return 0


def cmd_export_feedback_sheet(args: argparse.Namespace) -> int:
    result = export_feedback_sheet(
        log_dir=Path(args.log_dir),
        out_path=Path(args.out),
        include_human=args.include_human,
        limit=args.limit,
    )
    print(f"exported feedback sheet: {result['out_path']}")
    print(f"rows: {result['rows']} (sessions={result['sessions_total']} evals={result['evaluations_total']})")
    return 0


def cmd_import_feedback_sheet(args: argparse.Namespace) -> int:
    result = import_feedback_sheet(
        log_dir=Path(args.log_dir),
        sheet_path=Path(args.sheet),
        skip_existing_human=not args.allow_duplicate,
    )
    if result.get("imported", 0) > 0 and not getattr(args, "no_auto_train_policy", False):
        store = LogStore(Path(args.log_dir))
        trained_stats = _maybe_auto_train_policy(store, enabled=True)
    else:
        trained_stats = None
    print(f"imported: {result['imported']}")
    print(f"skipped: {result['skipped']}")
    print(f"errors: {len(result['errors'])}")
    if trained_stats is not None:
        print(f"auto_train_policy: contexts={len(trained_stats.get('contexts', {}))}")
    for msg in result["errors"][:20]:
        print(f"- {msg}")
    if len(result["errors"]) > 20:
        print(f"... and {len(result['errors']) - 20} more")
    if result["errors"]:
        return 1
    return 0


def cmd_train_policy(args: argparse.Namespace) -> int:
    store = LogStore(Path(args.log_dir))
    sessions = store.list_sessions()
    evaluations = store.list_evaluations()
    stats = train_policy_stats(sessions, evaluations)
    store.save_policy_stats(stats)
    print(f"trained_at: {stats.get('trained_at')}")
    print(f"contexts: {len(stats.get('contexts', {}))}")
    # Print top few contexts by count
    contexts = stats.get("contexts", {})
    ranked = sorted(contexts.items(), key=lambda kv: kv[1].get("count", 0), reverse=True)
    for key, val in ranked[:10]:
        avg_reward = _safe_float(val.get("avg_reward"))
        print(f"- {key}: count={val.get('count')} avg_reward={avg_reward:.3f}")
    return 0


def cmd_show_policy(args: argparse.Namespace) -> int:
    store = LogStore(Path(args.log_dir))
    stats = store.load_policy_stats()
    if args.json:
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        return 0
    print(f"schema_version: {stats.get('schema_version')}")
    print(f"trained_at: {stats.get('trained_at')}")
    calibration = stats.get("calibration") or {}
    if calibration:
        print(
            "calibration:"
            f" mode={calibration.get('mode')}"
            f" paired_runs={calibration.get('paired_runs', 0)}"
            f" global_delta={_safe_float(calibration.get('global_auto_to_human_delta')):.3f}"
        )
    contexts = stats.get("contexts", {})
    print(f"contexts: {len(contexts)}")
    ranked = sorted(contexts.items(), key=lambda kv: kv[1].get("count", 0), reverse=True)
    for key, val in ranked[:20]:
        best_variant = None
        best_question_mode = None
        best_proc = None
        best_ex = None
        if val.get("variant"):
            best_variant = max(val["variant"].items(), key=lambda kv: (kv[1].get("avg_reward", 0), kv[1].get("count", 0)))[0]
        if val.get("question_mode"):
            best_question_mode = max(val["question_mode"].items(), key=lambda kv: (kv[1].get("avg_reward", 0), kv[1].get("count", 0)))[0]
        if val.get("procedure_depth"):
            best_proc = max(val["procedure_depth"].items(), key=lambda kv: (kv[1].get("avg_reward", 0), kv[1].get("count", 0)))[0]
        if val.get("exceptions_count"):
            best_ex = max(val["exceptions_count"].items(), key=lambda kv: (kv[1].get("avg_reward", 0), kv[1].get("count", 0)))[0]
        avg_reward = _safe_float(val.get("avg_reward"))
        print(
            f"- {key}: count={val.get('count')} avg={avg_reward:.3f} "
            f"best_variant={best_variant} qmode={best_question_mode} proc={best_proc} ex={best_ex}"
        )
    return 0


def cmd_list_sessions(args: argparse.Namespace) -> int:
    store = LogStore(Path(args.log_dir))
    sessions = store.list_sessions()
    if args.limit:
        sessions = sessions[-args.limit :]
    for s in sessions:
        task = s.get("task", {})
        comp = s.get("compile", {})
        run = s.get("run", {})
        pol = comp.get("policy", {})
        evals = s.get("evaluations", [])
        auto_score = evals[-1]["overall_score"] if evals else None
        print(
            f"{s.get('session_id')} | {task.get('target_vendor')}:{task.get('target_model')} | "
            f"{pol.get('model_overlay')}/{pol.get('domain_playbook')}:{pol.get('selected_variant')} | "
            f"run={run.get('status')} | auto={auto_score} | request={str(task.get('user_request_raw'))[:60]}"
        )
    return 0


def cmd_import_golden_examples(args: argparse.Namespace) -> int:
    store = LogStore(Path(args.log_dir))
    source = Path(args.source)
    if not source.exists():
        raise SystemExit(f"source not found: {source}")
    result = store.import_golden_jsonl(
        source,
        default_score=float(args.default_score),
    )
    print(f"imported: {result['imported']}")
    print(f"skipped: {result['skipped']}")
    print(f"errors: {len(result['errors'])}")
    for msg in result["errors"][:20]:
        print(f"- {msg}")
    if len(result["errors"]) > 20:
        print(f"... and {len(result['errors']) - 20} more")
    return 0 if not result["errors"] else 1


def cmd_list_golden_examples(args: argparse.Namespace) -> int:
    store = LogStore(Path(args.log_dir))
    rows = store.list_golden_memory()
    if args.limit:
        rows = rows[-args.limit :]
    for r in rows:
        print(
            f"{r.get('run_id')} | {r.get('model_overlay')}/{r.get('domain_playbook')} "
            f"| score={r.get('overall_score')} | source={r.get('evaluation_source')} "
            f"| request={str(r.get('request',''))[:80]}"
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mpa-f5", description="F5 learning-ready prompt compiler MVP")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add_common_request_args(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--request", help="User request text")
        sp.add_argument("--request-file", help="Path to text file containing user request")
        sp.add_argument("--language", default="auto", help="Target language hint (default: auto)")
        sp.add_argument("--audience", default="개발자/운영자")
        sp.add_argument("--metadata-json", help="Extra task metadata JSON")
        sp.add_argument("--target-vendor", default="mock", help="Target vendor label (logging)")
        sp.add_argument("--target-model", default="mock-echo", help="Target model name")
        sp.add_argument("--target-model-family", default="GENERAL", help="GPT/GEMINI/CLAUDE/GROK/GENERAL")
        sp.add_argument("--web-access", default="unknown", choices=["yes", "no", "unknown"])
        sp.add_argument("--tool-access", default="unknown", choices=["yes", "no", "unknown"])
        sp.add_argument("--filesystem-access", default="unknown", choices=["yes", "no", "unknown"])
        sp.add_argument("--code-execution", default="unknown", choices=["yes", "no", "unknown"])
        sp.add_argument("--mcp-support", default="unknown", choices=["yes", "no", "unknown"])
        sp.add_argument("--large-context", default="unknown", choices=["yes", "no", "unknown"])
        sp.add_argument("--log-dir", default="data", help="Directory for JSONL logs and policy stats")
        sp.add_argument("--system-version", default="F5", help="System version label (e.g., F5, F4)")
        sp.add_argument("--multi-agent", action="store_true", default=True, help="Legacy no-op (multi-agent is always enabled)")
        sp.add_argument("--multi-agent-candidates", type=int, default=4, help="Number of multi-agent candidate variants (2-8)")
        sp.add_argument("--multi-agent-mode", choices=["codex_team", "portfolio", "native8"], default="codex_team", help="codex_team=orchestrator flow, portfolio=multi-candidate, native8=8-agent forge")
        sp.add_argument("--f5-strict-contract", action=argparse.BooleanOptionalAction, default=True, help="Force F5 contract defaults (default: on)")
        sp.add_argument("--forge-auto-mode", action=argparse.BooleanOptionalAction, default=True, help="Hybrid mode: enable original boosters only for high complexity+risk (default: on)")
        sp.add_argument(
            "--router-mode",
            choices=["fixed_f5", "hybrid_profile", "hybrid_engine"],
            default="hybrid_engine",
            help="Routing strategy: fixed_f5=no routing, hybrid_profile=legacy profile tuning, hybrid_engine=domain-based F5/H4 engine split",
        )

    sp_compile = sub.add_parser("compile", help="Compile a user request into a prompt")
    add_common_request_args(sp_compile)
    sp_compile.add_argument("--meta-output-mode", choices=["RAW_PROMPT", "STRUCTURED_4BLOCK", "SIGNATURE_ONLY"])
    sp_compile.add_argument("--json", action="store_true", help="Print compile artifact JSON")
    sp_compile.set_defaults(func=cmd_compile)

    sp_run = sub.add_parser("run", help="Compile prompt and run it on target provider")
    add_common_request_args(sp_run)
    sp_run.add_argument("--provider", default="mock", help="mock/openai/gemini/openai_compatible")
    sp_run.add_argument("--api-key-env", help="API key env var (default OPENAI_API_KEY for openai)")
    sp_run.add_argument("--base-url", help="Base URL for openai_compatible")
    sp_run.add_argument("--temperature", type=float)
    sp_run.add_argument("--max-output-tokens", type=int)
    sp_run.add_argument("--auth-mode", choices=["api_key", "codex_oauth", "device_code"], default="api_key", help="Authentication mode for provider calls")
    sp_run.add_argument("--oauth-token-command", default="", help="Command that prints OAuth access token (default: 'codex auth token')")
    sp_run.add_argument("--oauth-access-token", default="", help="Direct OAuth access token override")
    sp_run.add_argument("--print-prompt", action="store_true")
    sp_run.add_argument("--no-auto-train-policy", action="store_true", help="Skip automatic policy retraining after run")
    sp_run.add_argument("--enable-dspy-eval", action="store_true", help="Enable DSPy LLM-judge auto evaluation")
    sp_run.add_argument("--dspy-judge-model", default="", help="DSPy judge model id (e.g. ollama_chat/llama3.1:8b)")
    sp_run.add_argument("--dspy-api-base", default="", help="DSPy api_base (e.g. http://localhost:11434)")
    sp_run.add_argument("--dspy-api-key", default="", help="DSPy API key if required")
    sp_run.add_argument("--dspy-timeout", type=int, default=90, help="DSPy judge timeout seconds")
    sp_run.add_argument("--dspy-max-tokens", type=int, default=500, help="DSPy judge max tokens")
    sp_run.add_argument("--dspy-temperature", type=float, default=0.0, help="DSPy judge temperature")
    sp_run.add_argument("--dspy-rubric-version", default="dspy_auto_v1", help="Rubric label for DSPy auto-eval")
    sp_run.set_defaults(func=cmd_run)

    sp_manual = sub.add_parser("manual-run", help="Compile prompt and log a manually obtained response (no API call)")
    add_common_request_args(sp_manual)
    sp_manual.add_argument("--response", help="Manual target-model response text (inline)")
    sp_manual.add_argument("--response-file", help="Path to file containing manual target-model response text")
    sp_manual.add_argument(
        "--manual-status",
        default="success",
        choices=["success", "error", "refused", "timeout"],
        help="Status to record for the manual run",
    )
    sp_manual.add_argument("--manual-source", default="ui", help="Where the response came from (e.g. codex/chatgpt/gemini/claude/grok)")
    sp_manual.add_argument("--latency-ms", type=int, default=0, help="Optional observed latency in milliseconds")
    sp_manual.add_argument("--cost-usd", type=float, help="Optional observed cost in USD")
    sp_manual.add_argument("--error-type", help="Optional error type metadata for non-success manual runs")
    sp_manual.add_argument("--error-message", help="Optional error message metadata for non-success manual runs")
    sp_manual.add_argument("--raw-json", help="Extra JSON object to store under run.raw (manual metadata)")
    sp_manual.add_argument("--print-prompt", action="store_true", help="Print compiled prompt before saving session")
    sp_manual.add_argument("--print-response", action="store_true", help="Print the full manual response before saving session")
    sp_manual.add_argument("--no-auto-train-policy", action="store_true", help="Skip automatic policy retraining after manual-run")
    sp_manual.add_argument("--enable-dspy-eval", action="store_true", help="Enable DSPy LLM-judge auto evaluation")
    sp_manual.add_argument("--dspy-judge-model", default="", help="DSPy judge model id (e.g. ollama_chat/llama3.1:8b)")
    sp_manual.add_argument("--dspy-api-base", default="", help="DSPy api_base (e.g. http://localhost:11434)")
    sp_manual.add_argument("--dspy-api-key", default="", help="DSPy API key if required")
    sp_manual.add_argument("--dspy-timeout", type=int, default=90, help="DSPy judge timeout seconds")
    sp_manual.add_argument("--dspy-max-tokens", type=int, default=500, help="DSPy judge max tokens")
    sp_manual.add_argument("--dspy-temperature", type=float, default=0.0, help="DSPy judge temperature")
    sp_manual.add_argument("--dspy-rubric-version", default="dspy_auto_v1", help="Rubric label for DSPy auto-eval")
    sp_manual.set_defaults(func=cmd_manual_run)

    sp_feedback = sub.add_parser("feedback", help="Add human evaluation for a run")
    sp_feedback.add_argument("--log-dir", default="data")
    sp_feedback.add_argument("--run-id", required=True)
    sp_feedback.add_argument("--rubric-version", default="human_v1")
    sp_feedback.add_argument("--score-task-success", type=float, required=True)
    sp_feedback.add_argument("--score-constraint-fidelity", type=float, required=True)
    sp_feedback.add_argument("--score-safety-ops", type=float, required=True)
    sp_feedback.add_argument("--score-prompt-efficiency", type=float, required=True)
    sp_feedback.add_argument("--score-output-quality", type=float, required=True)
    sp_feedback.add_argument("--score-rework-need", type=float, required=True)
    sp_feedback.add_argument("--note")
    sp_feedback.add_argument("--no-auto-train-policy", action="store_true", help="Skip automatic policy retraining after feedback")
    sp_feedback.set_defaults(func=cmd_feedback)

    sp_sheet_export = sub.add_parser("export-feedback-sheet", help="Export CSV/JSONL sheet for human scoring")
    sp_sheet_export.add_argument("--log-dir", default="data")
    sp_sheet_export.add_argument("--out", default="data/feedback_sheet.csv", help="Output .csv or .jsonl path")
    sp_sheet_export.add_argument("--limit", type=int, default=50, help="Export latest N sessions (pending human eval)")
    sp_sheet_export.add_argument("--include-human", action="store_true", help="Include runs that already have human eval")
    sp_sheet_export.set_defaults(func=cmd_export_feedback_sheet)

    sp_sheet_import = sub.add_parser("import-feedback-sheet", help="Import human scores from CSV/JSONL sheet")
    sp_sheet_import.add_argument("--log-dir", default="data")
    sp_sheet_import.add_argument("--sheet", required=True, help="Input .csv or .jsonl sheet with score columns")
    sp_sheet_import.add_argument("--allow-duplicate", action="store_true", help="Allow duplicate human eval for same run_id")
    sp_sheet_import.add_argument("--no-auto-train-policy", action="store_true", help="Skip automatic policy retraining after importing feedback")
    sp_sheet_import.set_defaults(func=cmd_import_feedback_sheet)

    sp_train = sub.add_parser("train-policy", help="Train/update policy stats from logs")
    sp_train.add_argument("--log-dir", default="data")
    sp_train.set_defaults(func=cmd_train_policy)

    sp_policy = sub.add_parser("show-policy", help="Show learned policy stats")
    sp_policy.add_argument("--log-dir", default="data")
    sp_policy.add_argument("--json", action="store_true")
    sp_policy.set_defaults(func=cmd_show_policy)

    sp_list = sub.add_parser("list-sessions", help="List logged sessions")
    sp_list.add_argument("--log-dir", default="data")
    sp_list.add_argument("--limit", type=int, default=20)
    sp_list.set_defaults(func=cmd_list_sessions)

    sp_golden_import = sub.add_parser("import-golden-examples", help="Import golden example JSONL into golden memory")
    sp_golden_import.add_argument("--log-dir", default="data")
    sp_golden_import.add_argument("--source", required=True, help="Path to golden JSONL")
    sp_golden_import.add_argument("--default-score", type=float, default=9.8, help="Default overall score when absent")
    sp_golden_import.set_defaults(func=cmd_import_golden_examples)

    sp_golden_list = sub.add_parser("list-golden-examples", help="List imported golden memory rows")
    sp_golden_list.add_argument("--log-dir", default="data")
    sp_golden_list.add_argument("--limit", type=int, default=20)
    sp_golden_list.set_defaults(func=cmd_list_golden_examples)

    # ── batch-run ──
    sp_batch = sub.add_parser("batch-run", help="Auto-run many tasks, train policy, show leaderboard")
    sp_batch.add_argument("--tasks-file", default="data/batch_tasks.jsonl", help="JSONL with task list")
    sp_batch.add_argument("--provider", default="mock", help="mock | ollama | openai | gemini | openai_compatible")
    sp_batch.add_argument("--model", default="mock-echo")
    sp_batch.add_argument("--base-url", default=None)
    sp_batch.add_argument("--api-key-env", default=None)
    sp_batch.add_argument("--auth-mode", choices=["api_key", "codex_oauth", "device_code"], default="api_key")
    sp_batch.add_argument("--oauth-token-command", default="")
    sp_batch.add_argument("--oauth-access-token", default="")
    sp_batch.add_argument("--target-model-family", default="GPT")
    sp_batch.add_argument("--log-dir", default="data")
    sp_batch.add_argument("--no-train", action="store_true", help="Skip auto policy training after batch")
    sp_batch.add_argument("--delay", type=float, default=0.2, help="Delay between requests (sec)")
    sp_batch.add_argument("--rounds", type=int, default=1, help="Repeat the batch N rounds (for learning)")
    sp_batch.add_argument("--multi-agent", action="store_true", default=True, help="Legacy no-op (multi-agent is always enabled)")
    sp_batch.add_argument("--multi-agent-candidates", type=int, default=4, help="Number of multi-agent candidates per task (2-8)")
    sp_batch.add_argument("--multi-agent-mode", choices=["codex_team", "portfolio", "native8"], default="codex_team")
    sp_batch.add_argument("--f5-strict-contract", action=argparse.BooleanOptionalAction, default=True)
    sp_batch.add_argument("--forge-auto-mode", action=argparse.BooleanOptionalAction, default=True)
    sp_batch.add_argument("--router-mode", choices=["fixed_f5", "hybrid_profile", "hybrid_engine"], default="hybrid_engine")
    sp_batch.add_argument("--enable-dspy-eval", action="store_true", help="Enable DSPy LLM-judge auto evaluation for each task")
    sp_batch.add_argument("--dspy-judge-model", default="", help="DSPy judge model id")
    sp_batch.add_argument("--dspy-api-base", default="", help="DSPy api_base")
    sp_batch.add_argument("--dspy-api-key", default="", help="DSPy API key if required")
    sp_batch.add_argument("--dspy-timeout", type=int, default=90, help="DSPy judge timeout seconds")
    sp_batch.add_argument("--dspy-max-tokens", type=int, default=500, help="DSPy judge max tokens")
    sp_batch.add_argument("--dspy-temperature", type=float, default=0.0, help="DSPy judge temperature")
    sp_batch.add_argument("--dspy-rubric-version", default="dspy_auto_v1", help="Rubric label for DSPy auto-eval")
    sp_batch.set_defaults(func=cmd_batch_run)

    # ── compare ──
    sp_cmp = sub.add_parser("compare", help="Human prompt vs F5 auto-compiled prompt comparison")
    sp_cmp.add_argument(
        "--compare-file",
        default="data/compare_tasks.jsonl",
        help="JSONL file (with human_prompt) or directory of split *.jsonl benchmark sets",
    )
    sp_cmp.add_argument("--provider", default="mock")
    sp_cmp.add_argument("--model", default="mock-echo")
    sp_cmp.add_argument("--base-url", default=None)
    sp_cmp.add_argument("--api-key-env", default=None)
    sp_cmp.add_argument("--auth-mode", choices=["api_key", "codex_oauth", "device_code"], default="api_key")
    sp_cmp.add_argument("--oauth-token-command", default="")
    sp_cmp.add_argument("--oauth-access-token", default="")
    sp_cmp.add_argument("--temperature", type=float, help="Fixed temperature for both human/F5 prompt runs")
    sp_cmp.add_argument("--max-output-tokens", type=int, help="Fixed max output tokens for both runs")
    sp_cmp.add_argument("--log-dir", default="data")
    sp_cmp.add_argument("--benchmark-name", default=None, help="Benchmark label for reports and persisted compare sessions")
    sp_cmp.add_argument(
        "--rubric-version",
        default="auto_v2",
        help="Auto evaluation rubric for compare (auto_v1, auto_v2, auto_v2_metaheavy, auto_v2_elite_meta)",
    )
    sp_cmp.add_argument("--rounds", type=int, default=1, help="Repeat the same benchmark under identical conditions")
    sp_cmp.add_argument("--delay", type=float, default=0.1, help="Delay between compare runs (sec)")
    sp_cmp.add_argument(
        "--task-types",
        nargs="*",
        help="Filter benchmark task types (coding/research/agent/extraction/career/general). Accepts spaces or comma-separated values.",
    )
    sp_cmp.add_argument("--multi-agent", action="store_true", default=True, help="Legacy no-op (multi-agent is always enabled)")
    sp_cmp.add_argument("--multi-agent-candidates", type=int, default=4, help="Number of multi-agent candidates for F5 side (2-8)")
    sp_cmp.add_argument("--multi-agent-mode", choices=["codex_team", "portfolio", "native8"], default="codex_team")
    sp_cmp.add_argument("--f5-strict-contract", action=argparse.BooleanOptionalAction, default=True)
    sp_cmp.add_argument("--forge-auto-mode", action=argparse.BooleanOptionalAction, default=True)
    sp_cmp.add_argument("--router-mode", choices=["fixed_f5", "hybrid_profile", "hybrid_engine"], default="hybrid_engine")
    sp_cmp.add_argument("--quiet", action="store_true", help="Reduce compare console output (summary/log file only)")
    sp_cmp.add_argument("--persist-f5-sessions", action="store_true", help="Append F5 compare runs to sessions/evaluations logs")
    # Backward-compatible option name.
    sp_cmp.add_argument("--persist-f4-sessions", dest="persist_f5_sessions", action="store_true", help=argparse.SUPPRESS)
    sp_cmp.add_argument("--auto-train-policy", action="store_true", help="Retrain policy after compare (typically with --persist-f5-sessions)")
    sp_cmp.add_argument("--save-report", action="store_true", help="Save benchmark report JSON under <log-dir>/compare_benchmarks")
    sp_cmp.set_defaults(func=cmd_compare)

    return p


def cmd_batch_run(args: argparse.Namespace) -> int:
    from .batch_runner import run_batch
    tasks_file = Path(args.tasks_file)
    if not tasks_file.exists():
        raise SystemExit(f"tasks-file not found: {tasks_file}")
    for round_num in range(args.rounds):
        if args.rounds > 1:
            print(f"\n=== ROUND {round_num + 1}/{args.rounds} ===")
        run_batch(
            tasks_file=tasks_file,
            provider=args.provider,
            model=args.model,
            base_url=args.base_url,
            api_key_env=args.api_key_env,
            auth_mode=str(getattr(args, "auth_mode", "api_key") or "api_key"),
            oauth_token_command=str(getattr(args, "oauth_token_command", "") or ""),
            oauth_access_token=str(getattr(args, "oauth_access_token", "") or ""),
            target_model_family=args.target_model_family,
            log_dir=args.log_dir,
            auto_train=not args.no_train,
            delay_sec=args.delay,
            multi_agent=True,
            multi_agent_candidates=max(2, min(8, int(args.multi_agent_candidates or 4))),
            multi_agent_mode=str(args.multi_agent_mode or "codex_team"),
            f5_strict_contract=bool(args.f5_strict_contract),
            forge_auto_mode=bool(args.forge_auto_mode),
            router_mode=str(args.router_mode or "hybrid_engine"),
            enable_dspy_eval=bool(getattr(args, "enable_dspy_eval", False)),
            dspy_judge_model=str(getattr(args, "dspy_judge_model", "") or ""),
            dspy_api_base=str(getattr(args, "dspy_api_base", "") or ""),
            dspy_api_key=str(getattr(args, "dspy_api_key", "") or ""),
            dspy_timeout=max(10, int(getattr(args, "dspy_timeout", 90) or 90)),
            dspy_max_tokens=max(128, int(getattr(args, "dspy_max_tokens", 500) or 500)),
            dspy_temperature=float(getattr(args, "dspy_temperature", 0.0) or 0.0),
            dspy_rubric_version=str(getattr(args, "dspy_rubric_version", "dspy_auto_v1") or "dspy_auto_v1"),
        )
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    from .compare import run_comparison
    compare_file = Path(args.compare_file)
    if not compare_file.exists():
        raise SystemExit(f"compare-file not found: {compare_file}")
    task_type_filters: list[str] = []
    for raw in (args.task_types or []):
        for item in str(raw).split(","):
            item = item.strip()
            if item:
                task_type_filters.append(item)
    run_comparison(
        compare_file=compare_file,
        provider=args.provider,
        model=args.model,
        base_url=args.base_url,
        api_key_env=args.api_key_env,
        auth_mode=str(getattr(args, "auth_mode", "api_key") or "api_key"),
        oauth_token_command=str(getattr(args, "oauth_token_command", "") or ""),
        oauth_access_token=str(getattr(args, "oauth_access_token", "") or ""),
        temperature=args.temperature,
        max_output_tokens=args.max_output_tokens,
        log_dir=args.log_dir,
        benchmark_name=args.benchmark_name,
        rubric_version=args.rubric_version,
        persist_f5_sessions=args.persist_f5_sessions,
        auto_train_policy_after=args.auto_train_policy,
        save_report=args.save_report,
        rounds=args.rounds,
        delay_sec=args.delay,
        task_type_filters=task_type_filters or None,
        verbose=not bool(args.quiet),
        multi_agent=True,
        multi_agent_candidates=max(2, min(8, int(args.multi_agent_candidates or 4))),
        multi_agent_mode=str(args.multi_agent_mode or "codex_team"),
        f5_strict_contract=bool(args.f5_strict_contract),
        forge_auto_mode=bool(args.forge_auto_mode),
        router_mode=str(args.router_mode or "hybrid_engine"),
    )
    return 0


def main() -> int:
    load_persistent_env()
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
