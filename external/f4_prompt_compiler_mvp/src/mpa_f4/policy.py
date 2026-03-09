from __future__ import annotations

from dataclasses import dataclass
import re
from statistics import mean
from typing import Any

from .models import DecisionContext, PolicyAction, utc_now_iso


@dataclass
class LearnedPolicySuggestion:
    variant: str | None = None
    output_mode: str | None = None
    contract_strictness: str | None = None
    question_mode: str | None = None
    procedure_depth: int | None = None
    exceptions_count: int | None = None
    confidence: float = 0.0
    source_key: str | None = None


def _bucket(num: int) -> str:
    if num <= 1:
        return "low"
    if num == 2:
        return "med"
    return "high"


def _clip01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _coerce_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_reward_from_eval(ev: dict[str, Any] | None) -> float | None:
    if not ev:
        return None
    try:
        return _clip01(float(ev.get("overall_score", 0.0)) / 10.0)
    except (TypeError, ValueError):
        return None


def _latest_eval_by_source(evs: list[dict[str, Any]], source: str) -> dict[str, Any] | None:
    items = [e for e in evs if str(e.get("source")) == source]
    return items[-1] if items else None


def _latest_eval_by_sources(evs: list[dict[str, Any]], sources: list[str]) -> dict[str, Any] | None:
    source_set = {str(s) for s in sources}
    items = [e for e in evs if str(e.get("source")) in source_set]
    return items[-1] if items else None


def _auto_eval_weight(rubric_version: str) -> float:
    rv = str(rubric_version or "").lower()
    if rv.startswith("dspy_auto"):
        return 0.75
    if rv.startswith("auto_v2"):
        return 0.6
    if rv.startswith("auto_v1"):
        return 0.4
    return 0.5


def context_key(decision: DecisionContext, model_family: str) -> str:
    return "|".join(
        [
            model_family,
            decision.intent_class,
            decision.domain_playbook,
            f"r:{_bucket(decision.risk_score)}",
            f"c:{_bucket(decision.complexity_score)}",
            f"u:{_bucket(decision.uncertainty_score)}",
        ]
    )


def default_variant_candidates(decision: DecisionContext) -> list[str]:
    if decision.domain_playbook == "career":
        # Career writing/coaching quality is usually better with robust scaffolding.
        return ["robust", "minimal", "model_fit_lean"]
    variants = ["minimal", "robust"]
    if decision.domain_playbook in {"extraction", "coding"} or decision.detected_terms.get("has_json"):
        variants.append("schema_strict")
    variants.append("model_fit_lean")
    return variants[:4]


def rule_based_action(decision: DecisionContext, model_family: str, system_version: str = "F5") -> PolicyAction:
    overlay = model_family if model_family in {"GPT", "GEMINI", "CLAUDE", "GROK"} else "GENERAL"
    output_mode = "STRUCTURED_4BLOCK"
    strictness = "balanced"
    max_addendums = 2
    addendums: list[str] = []
    auto_downshift = False
    compaction: list[str] = []
    prompting_mode = "PORTABLE"

    if decision.domain_playbook in {"agent"}:
        addendums.append("AGENT_SECURITY_INSERTS")
    if decision.domain_playbook == "career":
        addendums.append("CAREER_QUALITY_GATES")
    if decision.long_context_flag:
        addendums.append("LONG_CONTEXT_HANDLING")
    if decision.domain_playbook == "research" or decision.freshness_sensitivity == "required" or decision.detected_terms.get("has_citation_request"):
        addendums.append("FACTUAL_RESEARCH_ENFORCEMENT")
    if decision.domain_playbook == "extraction" or decision.detected_terms.get("has_json"):
        addendums.append("EXTRACTION_SPEC")
    if decision.risk_score >= 3 or decision.uncertainty_score >= 2:
        addendums.append("QUALITY_GATES")
    if decision.domain_playbook == "agent" and "mcp" in decision.route.lower():
        addendums.append("MCP_TOOL_ORCHESTRATION")

    # Overlay defaults
    if overlay == "GPT":
        output_mode = "RAW_PROMPT"
        strictness = "balanced"
        if decision.route in {"A1", "A2", "A3", "H2"} and decision.domain_playbook in {"coding", "agent", "extraction"}:
            prompting_mode = "MINIMAL_CODEX"
        if decision.long_context_flag or decision.complexity_score >= 2:
            auto_downshift = True
            max_addendums = 1
            compaction.extend(["examples_off", "procedure_3_5_steps"])
    elif overlay == "GEMINI":
        output_mode = "STRUCTURED_4BLOCK"
        strictness = "strict"
        max_addendums = 3
    elif overlay == "CLAUDE":
        output_mode = "STRUCTURED_4BLOCK"
        strictness = "balanced"
    elif overlay == "GROK":
        output_mode = "RAW_PROMPT"
        strictness = "loose"
        max_addendums = 1 if decision.complexity_score >= 2 else 2
    else:
        output_mode = "STRUCTURED_4BLOCK"
        strictness = "balanced"

    if decision.domain_playbook == "career":
        output_mode = "STRUCTURED_4BLOCK"
        strictness = "strict"
        max_addendums = max(max_addendums, 3)

    # Prune addendums by priority
    priority = {
        "AGENT_SECURITY_INSERTS": 100,
        "FACTUAL_RESEARCH_ENFORCEMENT": 90,
        "CAREER_QUALITY_GATES": 85,
        "LONG_CONTEXT_HANDLING": 80,
        "QUALITY_GATES": 70,
        "EXTRACTION_SPEC": 60,
        "MCP_TOOL_ORCHESTRATION": 60,
    }
    uniq = []
    for a in addendums:
        if a not in uniq:
            uniq.append(a)
    uniq.sort(key=lambda x: priority.get(x, 0), reverse=True)
    active_addendums = uniq[:max_addendums]

    variants = default_variant_candidates(decision)

    return PolicyAction(
        system_version=system_version,
        policy_source="rule_based",
        prompting_mode=prompting_mode,
        output_mode=output_mode,
        contract_strictness=strictness,
        model_overlay=overlay,
        domain_playbook=decision.domain_playbook,
        active_addendums=active_addendums,
        max_active_addendums=max_addendums,
        variant_candidates=variants,
        selected_variant="minimal",
        auto_downshift_applied=auto_downshift,
        compaction_actions=compaction,
        question_mode="AUTO",
        procedure_depth=0,
        exceptions_count=0,
        citation_enforcement="on" if "FACTUAL_RESEARCH_ENFORCEMENT" in active_addendums else "auto",
        assumptions_made=list(decision.assumptions),
    )


def get_learned_suggestion(stats: dict[str, Any], decision: DecisionContext, model_family: str) -> LearnedPolicySuggestion:
    if not stats:
        return LearnedPolicySuggestion()
    key = context_key(decision, model_family)
    table = stats.get("contexts", {}).get(key)
    if not table:
        return LearnedPolicySuggestion()

    # Require enough support.
    total_n = table.get("count", 0)
    effective_weight = table.get("effective_weight")
    try:
        eff = float(effective_weight) if effective_weight is not None else float(total_n)
    except (TypeError, ValueError):
        eff = float(total_n)
    if total_n < 5 or eff < 3.0:
        return LearnedPolicySuggestion(confidence=0.0, source_key=key)

    def best_choice(name: str) -> str | None:
        choices = table.get(name, {})
        if not choices:
            return None
        ranked = sorted(
            choices.items(),
            key=lambda kv: (kv[1].get("avg_reward", 0.0), kv[1].get("count", 0)),
            reverse=True,
        )
        return ranked[0][0]

    def best_choice_int(name: str, *, min_value: int = 0, max_value: int = 99) -> int | None:
        raw = best_choice(name)
        if raw is None:
            return None
        try:
            parsed = int(str(raw))
        except (TypeError, ValueError):
            return None
        if parsed < min_value or parsed > max_value:
            return None
        return parsed

    confidence = min(1.0, total_n / 20.0)
    return LearnedPolicySuggestion(
        variant=best_choice("variant"),
        output_mode=best_choice("output_mode"),
        contract_strictness=best_choice("contract_strictness"),
        question_mode=best_choice("question_mode"),
        procedure_depth=best_choice_int("procedure_depth", min_value=1, max_value=20),
        exceptions_count=best_choice_int("exceptions_count", min_value=0, max_value=20),
        confidence=confidence,
        source_key=key,
    )


def apply_learned_suggestion(base: PolicyAction, suggestion: LearnedPolicySuggestion) -> PolicyAction:
    if suggestion.confidence <= 0:
        return base
    action = PolicyAction(**base.to_dict())
    action.policy_source = "mixed"
    if suggestion.variant and suggestion.variant in action.variant_candidates:
        action.selected_variant = suggestion.variant
    if suggestion.output_mode in {"RAW_PROMPT", "STRUCTURED_4BLOCK", "SIGNATURE_ONLY"}:
        action.output_mode = suggestion.output_mode
    if suggestion.contract_strictness in {"strict", "balanced", "loose"}:
        action.contract_strictness = suggestion.contract_strictness
    if suggestion.question_mode in {"AUTO", "STOP_AND_ASK", "ASSUME_AND_PROCEED"}:
        action.question_mode = suggestion.question_mode
    if suggestion.procedure_depth and suggestion.procedure_depth > 0:
        action.procedure_depth = int(suggestion.procedure_depth)
    if suggestion.exceptions_count is not None and suggestion.exceptions_count >= 0:
        action.exceptions_count = int(suggestion.exceptions_count)
    return action


def _section_lines(prompt: str, header: str) -> list[str]:
    lines = (prompt or "").splitlines()
    collected: list[str] = []
    in_section = False
    for line in lines:
        if line.strip() == header:
            in_section = True
            continue
        if in_section and line.startswith("# "):
            break
        if in_section and line.startswith("## "):
            break
        if in_section and line.strip() == "</instructions>":
            break
        if in_section:
            collected.append(line)
    return collected


def _count_numbered_steps(lines: list[str]) -> int:
    count = 0
    for ln in lines:
        if re.match(r"^\s*\d+\.\s+", ln):
            count += 1
    return count


def _count_bullets(lines: list[str]) -> int:
    count = 0
    for ln in lines:
        if ln.lstrip().startswith("- "):
            count += 1
    return count


def _extract_prompt_knobs(session: dict[str, Any], policy: dict[str, Any], compile_obj: dict[str, Any]) -> dict[str, Any]:
    # Prefer explicit policy fields when present; fall back to prompt parsing for backward compatibility.
    prompt = str(compile_obj.get("final_prompt", "") or "")
    prompt_ir = compile_obj.get("prompt_ir") or {}
    qpol = (prompt_ir.get("question_policy") or {})

    question_mode = str(policy.get("question_mode") or "").strip() or None
    if not question_mode:
        qmode_ir = str(qpol.get("mode") or "").strip()
        if qmode_ir:
            question_mode = qmode_ir
    if not question_mode:
        m = re.search(r"MODE:\s*(STOP_AND_ASK|ASSUME_AND_PROCEED|AUTO)", prompt)
        question_mode = m.group(1) if m else "AUTO"

    procedure_depth = policy.get("procedure_depth")
    procedure_depth_int = _coerce_int(procedure_depth, 0)
    if procedure_depth_int <= 0:
        procedure_depth_int = _count_numbered_steps(_section_lines(prompt, "# PROCEDURE"))
    if procedure_depth_int <= 0:
        procedure_depth_int = len((prompt_ir.get("procedure_steps") or []) or [])
    procedure_depth_int = max(0, procedure_depth_int)

    exceptions_count = policy.get("exceptions_count")
    exceptions_count_int = _coerce_int(exceptions_count, 0)
    if exceptions_count_int <= 0:
        exceptions_count_int = _count_bullets(_section_lines(prompt, "# EXCEPTIONS"))
    exceptions_count_int = max(0, exceptions_count_int)

    citation_enforcement = str(policy.get("citation_enforcement") or "").strip().lower()
    if citation_enforcement not in {"on", "off", "auto"}:
        citation_enforcement = "on" if ("[CITATION:" in prompt or "FACTUAL_RESEARCH_ENFORCEMENT" in str(policy.get("active_addendums", []))) else "auto"

    return {
        "question_mode": question_mode if question_mode in {"AUTO", "STOP_AND_ASK", "ASSUME_AND_PROCEED"} else "AUTO",
        "procedure_depth": procedure_depth_int,
        "exceptions_count": exceptions_count_int,
        "citation_enforcement": citation_enforcement,
    }


def train_policy_stats(sessions: list[dict[str, Any]], evaluations: list[dict[str, Any]]) -> dict[str, Any]:
    evals_by_run: dict[str, list[dict[str, Any]]] = {}
    for ev in evaluations:
        evals_by_run.setdefault(ev.get("run_id", ""), []).append(ev)

    sessions_by_run: dict[str, dict[str, Any]] = {}
    for sess in sessions:
        run = sess.get("run") or {}
        run_id = run.get("run_id")
        if run_id:
            sessions_by_run[str(run_id)] = sess

    # Human+auto calibration (bias correction for auto-only rewards).
    global_deltas: list[float] = []
    context_delta_acc: dict[str, list[float]] = {}
    rubric_delta_acc: dict[str, list[float]] = {}
    paired_run_count = 0
    for run_id, evs in evals_by_run.items():
        human_ev = _latest_eval_by_source(evs, "human")
        auto_ev = _latest_eval_by_sources(evs, ["dspy_auto", "auto"])
        human_reward = _safe_reward_from_eval(human_ev)
        auto_reward = _safe_reward_from_eval(auto_ev)
        if human_reward is None or auto_reward is None:
            continue
        delta = human_reward - auto_reward
        global_deltas.append(delta)
        paired_run_count += 1
        sess = sessions_by_run.get(str(run_id))
        if sess:
            comp = sess.get("compile", {}) or {}
            pol = comp.get("policy", {}) or {}
            dec = comp.get("decision", {}) or {}
            try:
                ctx_key = "|".join(
                    [
                        str(pol.get("model_overlay", "GENERAL")),
                        str(dec.get("intent_class", "OTHER")),
                        str(dec.get("domain_playbook", "general")),
                        f"r:{_bucket(_coerce_int(dec.get('risk_score', 0), 0))}",
                        f"c:{_bucket(_coerce_int(dec.get('complexity_score', 0), 0))}",
                        f"u:{_bucket(_coerce_int(dec.get('uncertainty_score', 0), 0))}",
                    ]
                )
                context_delta_acc.setdefault(ctx_key, []).append(delta)
            except (TypeError, ValueError):
                pass
        rv = str((auto_ev or {}).get("rubric_version", "") or "auto")
        rubric_delta_acc.setdefault(rv, []).append(delta)

    global_bias = mean(global_deltas) if global_deltas else 0.0
    context_bias = {k: mean(v) for k, v in context_delta_acc.items() if v}
    context_bias_count = {k: len(v) for k, v in context_delta_acc.items()}
    rubric_bias = {k: mean(v) for k, v in rubric_delta_acc.items() if v}
    rubric_bias_count = {k: len(v) for k, v in rubric_delta_acc.items()}

    context_acc: dict[str, dict[str, Any]] = {}
    for session in sessions:
        run = session.get("run") or {}
        if not run or run.get("status") is None:
            continue
        run_id = run.get("run_id")
        compile_obj = session.get("compile", {})
        policy = compile_obj.get("policy", {})
        decision = compile_obj.get("decision", {})
        if not run_id or not policy or not decision:
            continue

        # Use best available evaluation (human preferred, else auto).
        evs = evals_by_run.get(run_id, [])
        if not evs:
            evs = session.get("evaluations", [])
        if not evs:
            continue
        human = [e for e in evs if e.get("source") == "human"]
        auto = [e for e in evs if e.get("source") in {"auto", "dspy_auto"}]
        picked = (human or auto)[-1]

        model_family = policy.get("model_overlay", "GENERAL")
        key = "|".join(
            [
                model_family,
                decision.get("intent_class", "OTHER"),
                decision.get("domain_playbook", "general"),
                f"r:{_bucket(_coerce_int(decision.get('risk_score', 0), 0))}",
                f"c:{_bucket(_coerce_int(decision.get('complexity_score', 0), 0))}",
                f"u:{_bucket(_coerce_int(decision.get('uncertainty_score', 0), 0))}",
            ]
        )
        reward = _safe_reward_from_eval(picked)
        if reward is None:
            continue
        source = str(picked.get("source", "auto"))
        reward_weight = 1.0
        calibration_applied = 0.0
        if source in {"auto", "dspy_auto"}:
            rv = str(picked.get("rubric_version", "") or "auto")
            reward_weight = _auto_eval_weight(rv)
            delta = None
            if context_bias_count.get(key, 0) >= 2:
                delta = context_bias.get(key)
            elif rv in rubric_bias and rubric_bias_count.get(rv, 0) >= 2:
                delta = rubric_bias.get(rv)
            elif paired_run_count >= 2:
                delta = global_bias
            if delta is not None:
                reward = _clip01(reward + float(delta))
                calibration_applied = float(delta)

        bucket = context_acc.setdefault(
            key,
            {
                "count": 0,
                "rewards": [],
                "weight_sum": 0.0,
                "weighted_reward_sum": 0.0,
                "human_count": 0,
                "auto_count": 0,
                "dspy_auto_count": 0,
                "calibrated_auto_count": 0,
                "variant": {},
                "output_mode": {},
                "contract_strictness": {},
                "question_mode": {},
                "procedure_depth": {},
                "exceptions_count": {},
                "citation_enforcement": {},
            },
        )
        bucket["count"] += 1
        bucket["rewards"].append(reward)
        bucket["weight_sum"] += reward_weight
        bucket["weighted_reward_sum"] += reward * reward_weight
        if source == "human":
            bucket["human_count"] += 1
        elif source in {"auto", "dspy_auto"}:
            bucket["auto_count"] += 1
            if source == "dspy_auto":
                bucket["dspy_auto_count"] += 1
            if calibration_applied != 0.0:
                bucket["calibrated_auto_count"] += 1

        def upd(group: str, value: str) -> None:
            g = bucket[group].setdefault(
                value,
                {
                    "count": 0,
                    "rewards": [],
                    "weight_sum": 0.0,
                    "weighted_reward_sum": 0.0,
                    "human_count": 0,
                    "auto_count": 0,
                    "dspy_auto_count": 0,
                },
            )
            g["count"] += 1
            g["rewards"].append(reward)
            g["weight_sum"] += reward_weight
            g["weighted_reward_sum"] += reward * reward_weight
            if source == "human":
                g["human_count"] += 1
            elif source in {"auto", "dspy_auto"}:
                g["auto_count"] += 1
                if source == "dspy_auto":
                    g["dspy_auto_count"] += 1

        upd("variant", policy.get("selected_variant", "minimal"))
        upd("output_mode", policy.get("output_mode", "STRUCTURED_4BLOCK"))
        upd("contract_strictness", policy.get("contract_strictness", "balanced"))
        knobs = _extract_prompt_knobs(session, policy, compile_obj)
        upd("question_mode", knobs.get("question_mode", "AUTO"))
        upd("procedure_depth", str(_coerce_int(knobs.get("procedure_depth", 0), 0)))
        upd("exceptions_count", str(_coerce_int(knobs.get("exceptions_count", 0), 0)))
        upd("citation_enforcement", knobs.get("citation_enforcement", "auto"))

    # Finalize stats.
    contexts: dict[str, Any] = {}
    for key, bucket in context_acc.items():
        weight_sum = float(bucket.get("weight_sum", 0.0) or 0.0)
        weighted_reward_sum = float(bucket.get("weighted_reward_sum", 0.0) or 0.0)
        out = {
            "count": bucket["count"],
            "effective_weight": round(weight_sum, 4),
            "avg_reward": (weighted_reward_sum / weight_sum) if weight_sum > 0 else (mean(bucket["rewards"]) if bucket["rewards"] else 0.0),
            "human_count": bucket.get("human_count", 0),
            "auto_count": bucket.get("auto_count", 0),
            "dspy_auto_count": bucket.get("dspy_auto_count", 0),
            "calibrated_auto_count": bucket.get("calibrated_auto_count", 0),
        }
        for group in [
            "variant",
            "output_mode",
            "contract_strictness",
            "question_mode",
            "procedure_depth",
            "exceptions_count",
            "citation_enforcement",
        ]:
            out[group] = {}
            for value, g in bucket[group].items():
                gw = float(g.get("weight_sum", 0.0) or 0.0)
                gwr = float(g.get("weighted_reward_sum", 0.0) or 0.0)
                out[group][value] = {
                    "count": g["count"],
                    "effective_weight": round(gw, 4),
                    "avg_reward": (gwr / gw) if gw > 0 else (mean(g["rewards"]) if g["rewards"] else 0.0),
                    "human_count": g.get("human_count", 0),
                    "auto_count": g.get("auto_count", 0),
                    "dspy_auto_count": g.get("dspy_auto_count", 0),
                }
        contexts[key] = out

    return {
        "schema_version": 3,
        "trained_at": utc_now_iso(),
        "calibration": {
            "mode": "human_mixed_auto_bias_correction_v1",
            "paired_runs": paired_run_count,
            "global_auto_to_human_delta": round(global_bias, 4) if global_deltas else 0.0,
            "context_bias_contexts": len(context_bias),
            "rubric_bias": {k: round(v, 4) for k, v in rubric_bias.items()},
            "source_weights": {
                "human": 1.0,
                "dspy_auto_v1": _auto_eval_weight("dspy_auto_v1"),
                "auto_v2": _auto_eval_weight("auto_v2"),
                "auto_v1": _auto_eval_weight("auto_v1"),
                "auto_other": _auto_eval_weight("auto"),
            },
        },
        "contexts": contexts,
    }
