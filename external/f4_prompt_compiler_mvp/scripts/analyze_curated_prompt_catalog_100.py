from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any


LEVEL_SCORE = {"초급": 1.0, "중급": 2.0, "고급": 3.0}
SOURCE_SCORE = {
    "official_docs": 3.2,
    "official_site": 3.0,
    "paper": 3.0,
    "blog": 2.4,
    "official_forum": 2.2,
    "github": 2.0,
    "github_issue": 1.7,
    "gist": 1.6,
}
TEXT_COMPARE_TASK_TYPES = {"coding", "research", "agent", "extraction"}


@dataclass
class RoleDecision:
    role: str
    confidence: str
    reason: str


def _numeric_id(pid: str) -> int:
    m = re.search(r"(\d+)$", pid or "")
    return int(m.group(1)) if m else 0


def _load_csv(path: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        try:
            header = next(reader)
        except StopIteration:
            return rows
        expected = list(header)
        prefix_count = 9  # id..date are stable in this dataset
        for raw in reader:
            if not raw:
                continue
            if len(raw) < len(expected):
                raw = raw + [""] * (len(expected) - len(raw))
            if len(raw) == len(expected):
                rows.append(dict(zip(expected, raw)))
                continue
            # Some rows include extra commas inside strengths/weaknesses prose.
            # Reconstruct by keeping the first 9 columns fixed and right-aligning the last 4.
            prefix = raw[:prefix_count]
            tail = raw[prefix_count:]
            if len(tail) < 4:
                tail = tail + [""] * (4 - len(tail))
            strengths = ",".join(tail[:-3]).strip()
            weaknesses = tail[-3].strip()
            level = tail[-2].strip()
            tags = tail[-1].strip()
            values = prefix + [strengths, weaknesses, level, tags]
            rows.append(dict(zip(expected, values)))
    return rows


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _parse_tags(row: dict[str, str]) -> list[str]:
    raw = (row.get("tags") or "").strip()
    return [t.strip().lower() for t in raw.split(";") if t.strip()]


def _category_lower(row: dict[str, str]) -> str:
    return (row.get("category") or "").strip().lower()


def _prompt_lower(row: dict[str, str]) -> str:
    return (row.get("prompt_text") or "").strip().lower()


def _infer_modality(row: dict[str, str]) -> str:
    cat = _category_lower(row)
    tags = _parse_tags(row)
    text = _prompt_lower(row)
    if "이미지" in cat:
        return "image"
    if any(t in {"image", "midjourney", "sd"} for t in tags):
        return "image"
    if any(x in text for x in ["--ar ", "stable diffusion", "dall-e", "midjourney"]):
        return "image"
    return "text"


def _infer_catalog_task_type(row: dict[str, str], modality: str) -> tuple[str, str, str]:
    cat = _category_lower(row)
    tags = set(_parse_tags(row))
    text = _prompt_lower(row)

    if modality == "image":
        return "image", "high", "image-category-or-tags"

    if "리서치/에이전트" in cat:
        return "research", "high", "explicit research-agent hybrid category routed to research"

    if "메타/개선" in cat or "프롬프트 패치" in cat or "metaprompt" in tags or "meta" in tags:
        return "meta", "high", "meta-category-or-tags"

    if (
        "에이전트" in cat
        or "에이전트/계획" in cat
        or "에이전트/지속" in cat
        or "에이전트/도구" in cat
        or "코딩/에이전트" in cat
        or "도구/리테일" in cat
        or "도구/" in cat
        or any(t in tags for t in {"agent", "tools", "workflow", "autonomy", "codex", "cli", "tooling"})
    ):
        return "agent", "high", "agent/tools workflow patterns"

    if (
        "구조화" in cat
        or "정보추출" in cat
        or "분류/리뷰" in cat
        or "가드레일/판정" in cat
        or "평가/루브릭" in cat
        or "llm-as-judge" in cat
        or any(t in tags for t in {"json", "extraction", "schema", "classification", "judge", "rubric", "groundedness"})
    ):
        return "extraction", "high", "extraction/judge/json patterns"

    if (
        "리서치" in cat
        or "rag" in cat
        or "근거답변" in cat
        or "팩트체크" in cat
        or "증거 판정" in cat
        or "문서 qa" in cat
        or any(t in tags for t in {"rag", "research", "citations", "fact-check", "grounding", "bedrock"})
    ):
        return "research", "high", "research/rag/factuality patterns"

    if (
        "코딩" in cat
        or "문서/수식" in cat
        or any(t in tags for t in {"pytest", "python", "unit-test", "web", "html", "frontend", "code"})
    ):
        return "coding", "medium", "coding/category or tags"

    if any(t in tags for t in {"translation", "dialogue", "tutor", "creative", "story", "humor", "wellbeing"}):
        return "general", "medium", "general creative/education tags"

    if "q: [x]. a: let’s think step by step." in text or "let's think step by step" in text:
        return "reasoning_trigger", "high", "cot trigger phrase"

    return "general", "low", "fallback"


def _starts_like_json_example(text: str) -> bool:
    stripped = text.strip()
    return stripped.startswith("{") or stripped.startswith("[{") or stripped.startswith("[")


def _decide_record_role(row: dict[str, str], modality: str) -> RoleDecision:
    text = (row.get("prompt_text") or "").strip()
    lower = text.lower()
    tags = set(_parse_tags(row))
    rep = (row.get("rep") or "").strip().upper()
    category = _category_lower(row)

    if modality == "image":
        if rep == "Y":
            return RoleDecision("core_prompt", "high", "image exemplar marked representative")
        return RoleDecision("example_prompt_variant", "high", "image prompt variant in same bundle")

    if _starts_like_json_example(text):
        return RoleDecision("example_output", "high", "starts with JSON-like structure")

    if lower.startswith("output format:") or lower.startswith("return only json"):
        return RoleDecision("format_contract_fragment", "high", "explicit output format / json-only contract")

    if any(lower.startswith(prefix) for prefix in ("user:", "human:")) and ("<context>" in lower or "{text}" in lower or "content:" in lower):
        return RoleDecision("input_wrapper_or_template", "high", "explicit user/human input wrapper")

    if lower.startswith("core mission:") or lower.startswith("persona:") or lower.startswith("factuality and accuracy:"):
        return RoleDecision("policy_fragment", "high", "named policy section fragment")

    if lower.startswith("autonomy & planning:") or lower.startswith("behavioral priorities:"):
        return RoleDecision("policy_fragment", "high", "operational policy fragment")

    if "fixed_responses[" in lower:
        return RoleDecision("example_input", "high", "fixed conversation test case")

    if "begin of current prompt" in lower or "my first request is" in lower or "i've been feeling" in lower or "let's create a story" in lower:
        return RoleDecision("example_input", "medium", "explicit example user request/seed")

    if lower.startswith("determine if ") and "respond json" in lower:
        if rep == "Y":
            return RoleDecision("core_prompt", "high", "complete judge prompt with output contract")
        return RoleDecision("supporting_instruction_fragment", "medium", "judge criteria likely bundled")

    if lower.startswith("in some circumstances") and "prompt injection" in lower:
        return RoleDecision("warning_or_policy_note", "high", "warning note rather than full task prompt")

    if rep == "Y":
        if any(lower.startswith(prefix) for prefix in ("you are ", "your task is", "imagine you are", "i want you to act as", "instructions:")):
            return RoleDecision("core_prompt", "high", "representative row and full role/task framing")
        if len(text) >= 80:
            return RoleDecision("core_prompt", "medium", "representative row with sufficient length")
        return RoleDecision("template_stub", "low", "representative but very short")

    if "example" in tags or "input" in tags or "template" in tags or "topic" in tags:
        if "json" in tags and _starts_like_json_example(text):
            return RoleDecision("example_output", "high", "json example tag and payload")
        return RoleDecision("example_input", "medium", "example/template/input tag")

    if lower.startswith("when ") or lower.startswith("if ") or lower.startswith("in addition to"):
        return RoleDecision("supporting_instruction_fragment", "medium", "incremental instruction extension")

    if lower.startswith("human: {userquestion}") or "assistant:" in lower:
        return RoleDecision("format_or_completion_wrapper", "medium", "completion wrapper format")

    if len(text) < 80:
        return RoleDecision("template_stub", "low", "short fragment likely not standalone")

    if category in {"역할 프롬프트", "번역"}:
        return RoleDecision("example_input", "low", "category suggests bundle example/variant")

    return RoleDecision("supporting_instruction_fragment", "low", "default non-representative fragment")


def _has_output_contract(text: str) -> bool:
    lower = text.lower()
    return any(
        s in lower
        for s in [
            "return only json",
            "respond json",
            "output format",
            "reply only with code",
            "single block",
            "follow formatting exactly",
            "answer only using the provided context",
            "answer only using the provided context",
            "only using the provided context",
            "return valid json only",
        ]
    )


def _has_grounding_or_verification(text: str) -> bool:
    lower = text.lower()
    return any(
        s in lower
        for s in [
            "citation",
            "source",
            "grounded",
            "verify",
            "fact-check",
            "support",
            "provided context",
            "do not guess",
            "never invent facts",
        ]
    )


def _has_tool_or_agent_ops(text: str) -> bool:
    lower = text.lower()
    return any(s in lower for s in ["tool", "tools", "terminal", "run commands", "agent", "approve", "permission", "workflow"])


def _standalone_assessment(row: dict[str, str], role: str, modality: str, task_type: str) -> tuple[bool, str]:
    text = (row.get("prompt_text") or "").strip()
    rep = (row.get("rep") or "").strip().upper()

    if modality == "image":
        return True, "image prompts are usually standalone but separate modality"

    if role in {"core_prompt"}:
        if len(text) < 40:
            return False, "too short for standalone text prompt"
        return True, "full role/task framing present"

    if role in {"example_prompt_variant"}:
        return True, "standalone variant prompt"

    if role in {"supporting_instruction_fragment", "policy_fragment", "format_contract_fragment", "warning_or_policy_note"}:
        return False, "fragment intended to be bundled"

    if role in {"example_input", "example_output", "input_wrapper_or_template"}:
        return False, "example/template component requires pairing"

    if role in {"template_stub", "format_or_completion_wrapper"}:
        return False, "wrapper or stub without sufficient task context"

    if rep == "Y" and task_type in TEXT_COMPARE_TASK_TYPES and len(text) >= 80:
        return True, "fallback representative heuristic"

    return False, "default conservative classification"


def _benchmark_track(row: dict[str, str], role: str, modality: str, task_type: str, standalone: bool) -> tuple[bool, str]:
    if modality != "text":
        return False, "not_for_text_compare_modality"
    if task_type not in TEXT_COMPARE_TASK_TYPES:
        return False, "out_of_scope_task_type"
    if role in {"warning_or_policy_note"}:
        return False, "reference_note_only"
    if standalone:
        return True, "standalone_compare_candidate"
    return False, "bundle_required_or_fragment"


def _row_quality_score(row: dict[str, Any]) -> float:
    text = str(row.get("prompt_text") or "")
    level = str(row.get("level") or "")
    source_type = str(row.get("source_type") or "")
    role = str(row.get("record_role") or "")
    rep = str(row.get("rep") or "")
    modality = str(row.get("modality") or "text")
    tags = set(t.lower() for t in row.get("tags_list", []))

    score = 0.0
    score += LEVEL_SCORE.get(level, 1.0) * 3.0
    score += SOURCE_SCORE.get(source_type, 1.4)
    score += 2.0 if rep == "Y" else 0.2
    score += min(2.5, len(text) / 220.0)
    if role == "core_prompt":
        score += 2.5
    elif role in {"policy_fragment", "format_contract_fragment"}:
        score += 1.8
    elif role in {"example_input", "example_output"}:
        score += 0.9
    elif "warning" in role:
        score += 0.6
    if _has_output_contract(text):
        score += 2.4
    if _has_grounding_or_verification(text):
        score += 2.0
    if _has_tool_or_agent_ops(text):
        score += 1.5
    if any(t in tags for t in {"json", "schema", "citations", "grounding", "agent", "tools", "pytest"}):
        score += 1.3
    if modality == "image":
        score -= 1.2
    if "..." in text:
        score -= 0.3  # many rows are abridged fragments
    return round(score, 2)


def _annotate_rows(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows:
        rec = dict(row)
        rec["tags_list"] = _parse_tags(row)
        rec["modality"] = _infer_modality(row)
        task_type, task_conf, task_reason = _infer_catalog_task_type(row, rec["modality"])
        rec["catalog_task_type"] = task_type
        rec["catalog_task_type_confidence"] = task_conf
        rec["catalog_task_type_reason"] = task_reason
        role_decision = _decide_record_role(row, rec["modality"])
        rec["record_role"] = role_decision.role
        rec["record_role_confidence"] = role_decision.confidence
        rec["record_role_reason"] = role_decision.reason
        standalone, standalone_reason = _standalone_assessment(row, role_decision.role, rec["modality"], task_type)
        rec["standalone_usable"] = standalone
        rec["standalone_reason"] = standalone_reason
        benchmark_ready, benchmark_track = _benchmark_track(row, role_decision.role, rec["modality"], task_type, standalone)
        rec["benchmark_ready"] = benchmark_ready
        rec["benchmark_track"] = benchmark_track
        rec["has_output_contract"] = _has_output_contract(rec["prompt_text"])
        rec["has_grounding_or_verification"] = _has_grounding_or_verification(rec["prompt_text"])
        rec["has_tool_or_agent_ops"] = _has_tool_or_agent_ops(rec["prompt_text"])
        rec["row_quality_score"] = 0.0  # set after full annotation for role fields
        out.append(rec)

    for rec in out:
        rec["row_quality_score"] = _row_quality_score(rec)
    return out


def _group_rows(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["group_id"])].append(row)
    for gid in grouped:
        grouped[gid].sort(key=lambda r: _numeric_id(str(r["id"])))
    return dict(sorted(grouped.items(), key=lambda kv: kv[0]))


def _bundle_task_type(rows: list[dict[str, Any]]) -> tuple[str, str]:
    rep_rows = [r for r in rows if str(r.get("rep")) == "Y"]
    candidates = rep_rows or rows
    counts = Counter(r["catalog_task_type"] for r in candidates if r["catalog_task_type"] != "general")
    if counts:
        total = sum(counts.values())
        task, top_count = counts.most_common(1)[0]
        if len(counts) >= 2 and (top_count / max(1, total)) < 0.7:
            return "mixed", "multi-domain_representative_rows"
        return task, "from_representative_rows"
    counts_all = Counter(r["catalog_task_type"] for r in rows)
    task, _ = counts_all.most_common(1)[0]
    return task, "from_all_rows_fallback"


def _bundle_modality(rows: list[dict[str, Any]]) -> str:
    modals = {r["modality"] for r in rows}
    if len(modals) == 1:
        return next(iter(modals))
    return "mixed"


def _guess_bundle_name(rows: list[dict[str, Any]]) -> str:
    reps = [r for r in rows if str(r.get("rep")) == "Y"]
    base = reps[0] if reps else rows[0]
    text = str(base.get("prompt_text") or "").strip()
    first = re.sub(r"\s+", " ", text)[:90]
    if len(first) >= 20:
        return first
    return f"{base.get('category', 'bundle')} ({base.get('id')})"


def _build_bundle_templates(grouped: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    bundles: list[dict[str, Any]] = []
    for gid, rows in grouped.items():
        task_type, task_source = _bundle_task_type(rows)
        modality = _bundle_modality(rows)
        reps = [r for r in rows if str(r.get("rep")) == "Y"]
        core_rows = [r for r in rows if r["record_role"] == "core_prompt"] or reps
        format_rows = [r for r in rows if r["record_role"] in {"format_contract_fragment", "format_or_completion_wrapper"}]
        policy_rows = [r for r in rows if r["record_role"] in {"policy_fragment", "warning_or_policy_note"}]
        input_rows = [r for r in rows if r["record_role"] == "example_input" or r["record_role"] == "input_wrapper_or_template"]
        example_output_rows = [r for r in rows if r["record_role"] == "example_output"]
        misc_rows = [
            r
            for r in rows
            if r not in core_rows and r not in format_rows and r not in policy_rows and r not in input_rows and r not in example_output_rows
        ]

        bundle_compare_ready = False
        blocking_gaps: list[str] = []
        if modality != "text":
            blocking_gaps.append("non_text_modality_bundle")
        if task_type not in TEXT_COMPARE_TASK_TYPES:
            blocking_gaps.append("task_type_outside_f4_compare_focus")
        if not core_rows:
            blocking_gaps.append("no_core_prompt_row")
        if modality == "text" and task_type in TEXT_COMPARE_TASK_TYPES and core_rows:
            bundle_compare_ready = True

        assembly_order: list[dict[str, Any]] = []
        if core_rows:
            assembly_order.append({"slot": "core_prompt", "pids": [r["id"] for r in core_rows]})
        if policy_rows:
            assembly_order.append({"slot": "policy_fragments", "pids": [r["id"] for r in policy_rows]})
        if format_rows:
            assembly_order.append({"slot": "output_contract_fragments", "pids": [r["id"] for r in format_rows]})
        if input_rows:
            assembly_order.append({"slot": "example_input_or_user_template", "pids": [r["id"] for r in input_rows]})
        if example_output_rows:
            assembly_order.append({"slot": "example_output", "pids": [r["id"] for r in example_output_rows]})
        if misc_rows:
            assembly_order.append({"slot": "supporting_misc", "pids": [r["id"] for r in misc_rows]})

        compare_request_strategy = "direct_standalone" if len(rows) == 1 and rows[0]["standalone_usable"] else "bundle_assembly_required"
        if bundle_compare_ready and input_rows and not format_rows and task_type in {"research", "extraction"}:
            compare_request_strategy = "assemble_system_plus_input_example"
        elif bundle_compare_ready and policy_rows and format_rows:
            compare_request_strategy = "assemble_core_plus_policy_plus_contract"

        bundles.append(
            {
                "group_id": gid,
                "bundle_name": _guess_bundle_name(rows),
                "row_count": len(rows),
                "pids": [r["id"] for r in rows],
                "representative_pids": [r["id"] for r in reps],
                "bundle_modality": modality,
                "bundle_task_type": task_type,
                "bundle_task_type_source": task_source,
                "bundle_compare_ready": bundle_compare_ready,
                "compare_request_strategy": compare_request_strategy,
                "blocking_gaps": blocking_gaps,
                "assembly_order": assembly_order,
                "template_slots": {
                    "core_prompt": [r["id"] for r in core_rows],
                    "policy_fragments": [r["id"] for r in policy_rows],
                    "output_contract_fragments": [r["id"] for r in format_rows],
                    "example_input_or_user_template": [r["id"] for r in input_rows],
                    "example_output": [r["id"] for r in example_output_rows],
                    "supporting_misc": [r["id"] for r in misc_rows],
                },
                "bundle_quality_score": round(sum(float(r["row_quality_score"]) for r in rows) / max(1, len(rows)), 2),
                "notes": {
                    "recommended_for_f4_learning": modality == "text" and task_type in TEXT_COMPARE_TASK_TYPES,
                    "contains_output_contract": any(r["has_output_contract"] for r in rows),
                    "contains_grounding_or_verification": any(r["has_grounding_or_verification"] for r in rows),
                    "contains_tool_or_agent_ops": any(r["has_tool_or_agent_ops"] for r in rows),
                },
            }
        )
    return bundles


def _task_specific_relevance(target_type: str, row: dict[str, Any]) -> tuple[float, list[str], str]:
    score = 0.0
    reasons: list[str] = []
    task = str(row["catalog_task_type"])
    category = str(row.get("category") or "")
    tags = set(row.get("tags_list", []))
    text = str(row.get("prompt_text") or "")
    lower = text.lower()
    role = str(row.get("record_role") or "")
    match_bucket = "weak"

    if task == target_type:
        score += 10.0
        reasons.append("task_type match")
        match_bucket = "exact"
    elif target_type == "research" and task == "extraction" and any(t in tags for t in {"judge", "rubric", "grounding"}):
        score += 6.0
        reasons.append("research-adjacent judge/grounding pattern")
        match_bucket = "adjacent"
    elif target_type == "agent" and task == "coding" and any(t in tags for t in {"tools", "agent", "codex", "cli"}):
        score += 6.0
        reasons.append("coding-agent overlap")
        match_bucket = "adjacent"
    elif target_type == "extraction" and task == "research" and any(t in tags for t in {"rag", "citations", "grounding"}):
        score += 4.0
        reasons.append("retrieval/grounding pattern useful for extraction QA")
        match_bucket = "adjacent"
    elif target_type == "coding" and task == "agent" and any(t in tags for t in {"coding", "tools"}):
        score += 4.0
        reasons.append("agentic coding workflow pattern")
        match_bucket = "adjacent"

    if role == "core_prompt":
        score += 4.0
        reasons.append("core prompt")
    elif role in {"policy_fragment", "format_contract_fragment"}:
        score += 3.0
        reasons.append("reusable fragment for bundling")
    elif role in {"example_input", "example_output", "input_wrapper_or_template"}:
        score += 1.5
        reasons.append("example/template support")

    if row["has_output_contract"]:
        score += 3.0
        reasons.append("output contract")
    if row["has_grounding_or_verification"]:
        score += 3.0
        reasons.append("grounding/verification")
    if row["has_tool_or_agent_ops"] and target_type == "agent":
        score += 3.0
        reasons.append("tool/agent ops guidance")
    if any(s in lower for s in ["strict json", "return only json", "schema"]) and target_type == "extraction":
        score += 3.0
        reasons.append("strict structured output")
    if any(s in lower for s in ["citation", "source", "provided context"]) and target_type == "research":
        score += 3.0
        reasons.append("citation/context grounding")
    if any(s in lower for s in ["pytest", "code block", "unit test", "developer"]) and target_type == "coding":
        score += 2.5
        reasons.append("coding execution/output spec")

    if "이미지" in category or row["modality"] == "image":
        score -= 20.0
    if row["benchmark_track"] == "out_of_scope_task_type":
        score -= 2.0

    score += float(row.get("row_quality_score") or 0.0)
    return score, reasons, match_bucket


def _build_subset_recommendations(rows: list[dict[str, Any]], bundles: list[dict[str, Any]]) -> dict[str, Any]:
    rows_by_id = {str(r["id"]): r for r in rows}
    bundle_by_group = {str(b["group_id"]): b for b in bundles}
    result: dict[str, Any] = {
        "schema_version": 1,
        "selection_goal": "F4 learning subsets for coding/research/agent/extraction (P-ID based)",
        "task_types": {},
    }

    for target in ["coding", "research", "agent", "extraction"]:
        scored: list[tuple[float, dict[str, Any], list[str], str]] = []
        for row in rows:
            if row["modality"] != "text":
                continue
            score, reasons, match_bucket = _task_specific_relevance(target, row)
            if match_bucket == "weak":
                continue
            if score <= 0:
                continue
            scored.append((score, row, reasons, match_bucket))
        scored.sort(key=lambda x: (-x[0], _numeric_id(str(x[1]["id"]))))

        selected: list[dict[str, Any]] = []
        used_groups: Counter[str] = Counter()
        exact_scored = [item for item in scored if item[3] == "exact"]
        adjacent_scored = [item for item in scored if item[3] == "adjacent"]

        def _take(items: list[tuple[float, dict[str, Any], list[str], str]], limit: int) -> None:
            for score, row, reasons, match_bucket in items:
                if len(selected) >= limit:
                    break
                gid = str(row["group_id"])
                role = str(row["record_role"])
                bundle = bundle_by_group.get(gid, {})
                max_per_group = 6 if bundle.get("bundle_task_type") == "mixed" else 4
                if used_groups[gid] >= max_per_group:
                    continue
                if any(sel["id"] == row["id"] for sel in selected):
                    continue
                if used_groups[gid] >= 1 and role in {"example_input", "example_output"} and len(selected) < 8:
                    continue
                selected.append(
                    {
                        "id": row["id"],
                        "group_id": gid,
                        "score": round(score, 2),
                        "category": row["category"],
                        "record_role": role,
                        "rep": row["rep"],
                        "source_type": row["source_type"],
                        "level": row["level"],
                        "catalog_task_type": row["catalog_task_type"],
                        "bundle_task_type": bundle.get("bundle_task_type"),
                        "bundle_compare_ready": bundle.get("bundle_compare_ready"),
                        "why": reasons[:4] + [f"match:{match_bucket}"],
                    }
                )
                used_groups[gid] += 1

        # Exact match rows first, then adjacent rows only as fill.
        _take(exact_scored, 12)
        _take(adjacent_scored, 12)

        # Add bundle priorities for this task type.
        bundle_candidates = []
        for bundle in bundles:
            if bundle["bundle_modality"] != "text":
                continue
            bundle_score = float(bundle["bundle_quality_score"])
            if bundle["bundle_task_type"] == target:
                bundle_score += 10.0
            elif bundle["bundle_task_type"] == "mixed":
                bundle_score += 3.0
            if target == "research" and bundle["notes"].get("contains_grounding_or_verification"):
                bundle_score += 2.0
            if target == "agent" and bundle["notes"].get("contains_tool_or_agent_ops"):
                bundle_score += 2.5
            if target == "extraction" and bundle["notes"].get("contains_output_contract"):
                bundle_score += 2.0
            if target == "coding" and any(pid in {"P038", "P058", "P059"} for pid in bundle["pids"]):
                bundle_score += 2.0
            if bundle_score < 8.0:
                continue
            bundle_candidates.append(
                {
                    "group_id": bundle["group_id"],
                    "bundle_task_type": bundle["bundle_task_type"],
                    "bundle_compare_ready": bundle["bundle_compare_ready"],
                    "score": round(bundle_score, 2),
                    "pids": bundle["pids"],
                    "compare_request_strategy": bundle["compare_request_strategy"],
                }
            )
        bundle_candidates.sort(key=lambda x: (-x["score"], x["group_id"]))

        result["task_types"][target] = {
            "recommended_pids": [item["id"] for item in selected],
            "recommended_rows": selected,
            "priority_bundles": bundle_candidates[:6],
        }

    # Small “core pack” handoff for quick start.
    result["quick_start_core_pack"] = {
        "coding": ["P038", "P058", "P059", "P060", "P034", "P039"],
        "research": ["P007", "P008", "P009", "P040", "P043", "P054", "P055"],
        "agent": ["P032", "P033", "P058", "P059", "P060", "P095", "P099"],
        "extraction": ["P012", "P014", "P051", "P053", "P064", "P067", "P071"],
    }
    # Remove IDs that may not exist / duplicates while preserving order.
    for key, ids in list(result["quick_start_core_pack"].items()):
        seen: set[str] = set()
        filtered: list[str] = []
        for pid in ids:
            if pid in rows_by_id and pid not in seen:
                filtered.append(pid)
                seen.add(pid)
        result["quick_start_core_pack"][key] = filtered
    return result


def _write_labeling_rules_md(path: Path) -> None:
    text = """# Curated 100 Prompt Catalog: Auto Labeling Rules (v1)

이 문서는 `curated_100_prompts.csv`에 적용한 자동 라벨링 규칙을 요약합니다.

## 1) `record_role` 분류 규칙 (요약)

- `core_prompt`
  - `rep=Y` 이고 `You are ...`, `Your task is ...`, `INSTRUCTIONS:` 등 완결된 역할/과업 문장이 있는 경우
  - 예외적으로 `rep=Y` + 충분한 길이(대략 80자+)이면 core로 승격
- `policy_fragment`
  - `CORE MISSION:`, `PERSONA:`, `FACTUALITY AND ACCURACY:`, `AUTONOMY & PLANNING:` 등 섹션 조각
- `format_contract_fragment`
  - `Output Format:`, `Return only JSON`, JSON-only 응답 계약 문구
- `example_input`
  - `User: ...`, `Human: ...`, `fixed_responses[...]`, `My first request is ...`, 입력 예시/테스트 케이스
- `example_output`
  - JSON/배열/객체 형태로 시작하는 출력 예시
- `warning_or_policy_note`
  - 경고/주의 문구 중심(예: prompt injection 경고)으로 완결 프롬프트가 아닌 항목
- `template_stub` / `format_or_completion_wrapper`
  - 매우 짧은 래퍼/턴 포맷/스텁

## 2) `standalone_usable` 규칙

- `true`
  - `core_prompt` (텍스트 길이 너무 짧지 않은 경우)
  - 이미지 프롬프트(텍스트 compare용은 아니지만 standalone로 간주)
- `false`
  - fragment / policy note / format-only / example input-output / wrapper / stub

## 3) `benchmark_ready` (row-level) 규칙

- `true` (`standalone_compare_candidate`)
  - `modality=text`
  - `catalog_task_type ∈ {coding, research, agent, extraction}`
  - `standalone_usable=true`
  - 경고 노트 단독 항목이 아님
- `false`
  - 이미지 모달리티
  - F4 compare focus 밖 task type
  - fragment/example라서 `bundle_required_or_fragment`

## 4) `group_id` 번들 재구성 템플릿 규칙

- `rep=Y` 또는 `core_prompt`를 중심으로 bundle core slot 구성
- 나머지를 역할별 슬롯으로 배치:
  - `policy_fragments`
  - `output_contract_fragments`
  - `example_input_or_user_template`
  - `example_output`
  - `supporting_misc`
- text + F4 focus task + core 존재 시 `bundle_compare_ready=true`

## 5) F4 학습용 추천(P-ID) 점수 기준 (요약)

- task_type 일치/인접성
- `core_prompt` / fragment 재사용성
- output contract / grounding / tool-op 패턴 존재
- source_type / level / row 품질 점수
- group 다양성 유지 (한 group 과집중 방지)
"""
    path.write_text(text, encoding="utf-8")


def _write_bundle_templates_md(path: Path, bundles: list[dict[str, Any]]) -> None:
    lines: list[str] = [
        "# Group Bundle Reconstruction Templates (compare-oriented)",
        "",
        "각 `group_id`를 대표 프롬프트 + 보조 조각들로 재구성하는 템플릿입니다.",
        "",
    ]
    for bundle in bundles:
        lines.append(f"## {bundle['group_id']} ({bundle['bundle_task_type']}, {bundle['bundle_modality']})")
        lines.append(f"- PIDs: {', '.join(bundle['pids'])}")
        lines.append(f"- Compare ready: {bundle['bundle_compare_ready']}")
        lines.append(f"- Strategy: {bundle['compare_request_strategy']}")
        if bundle["blocking_gaps"]:
            lines.append(f"- Blocking gaps: {', '.join(bundle['blocking_gaps'])}")
        lines.append("- Template slots:")
        for slot, pids in bundle["template_slots"].items():
            if not pids:
                continue
            lines.append(f"  - {slot}: {', '.join(pids)}")
        lines.append("")
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def _write_subset_md(path: Path, subset: dict[str, Any]) -> None:
    lines: list[str] = [
        "# F4 Learning Subset Recommendations (P-ID based)",
        "",
        "F4 학습/비교에 우선 투입할 P-ID 추천 목록입니다.",
        "",
    ]
    for task_type, payload in subset["task_types"].items():
        lines.append(f"## {task_type}")
        lines.append(f"- Recommended PIDs: {', '.join(payload['recommended_pids'])}")
        lines.append("- Top rows:")
        for row in payload["recommended_rows"][:6]:
            why = "; ".join(row["why"])
            lines.append(
                f"  - {row['id']} ({row['group_id']}, {row['record_role']}, score={row['score']}): {why}"
            )
        lines.append("- Priority bundles:")
        for bundle in payload["priority_bundles"][:4]:
            lines.append(
                f"  - {bundle['group_id']} ({bundle['bundle_task_type']}, score={bundle['score']}): {', '.join(bundle['pids'])}"
            )
        lines.append("")
    q = subset.get("quick_start_core_pack", {})
    if q:
        lines.append("## Quick Start Core Pack")
        for task_type, ids in q.items():
            lines.append(f"- {task_type}: {', '.join(ids)}")
        lines.append("")
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def _build_summary(rows: list[dict[str, Any]], bundles: list[dict[str, Any]], subsets: dict[str, Any]) -> dict[str, Any]:
    row_counts = {
        "by_category": dict(Counter(r["category"] for r in rows).most_common()),
        "by_catalog_task_type": dict(Counter(r["catalog_task_type"] for r in rows).most_common()),
        "by_record_role": dict(Counter(r["record_role"] for r in rows).most_common()),
        "by_modality": dict(Counter(r["modality"] for r in rows).most_common()),
        "standalone_usable": dict(Counter(str(r["standalone_usable"]).lower() for r in rows).most_common()),
        "benchmark_ready_rows": dict(Counter(str(r["benchmark_ready"]).lower() for r in rows).most_common()),
        "benchmark_track": dict(Counter(r["benchmark_track"] for r in rows).most_common()),
    }
    bundle_counts = {
        "total_groups": len(bundles),
        "compare_ready_bundles": sum(1 for b in bundles if b["bundle_compare_ready"]),
        "by_bundle_task_type": dict(Counter(b["bundle_task_type"] for b in bundles).most_common()),
        "by_modality": dict(Counter(b["bundle_modality"] for b in bundles).most_common()),
    }
    top_rows = sorted(rows, key=lambda r: (-float(r["row_quality_score"]), _numeric_id(str(r["id"]))))[:15]
    return {
        "schema_version": 1,
        "input_records": len(rows),
        "row_counts": row_counts,
        "bundle_counts": bundle_counts,
        "top_rows_by_quality": [
            {
                "id": r["id"],
                "group_id": r["group_id"],
                "score": r["row_quality_score"],
                "category": r["category"],
                "record_role": r["record_role"],
                "catalog_task_type": r["catalog_task_type"],
            }
            for r in top_rows
        ],
        "quick_start_core_pack": subsets.get("quick_start_core_pack", {}),
    }


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    data_dir = project_root / "data" / "benchmarks" / "prompt_catalog_100"
    input_csv = data_dir / "curated_100_prompts.csv"
    if not input_csv.exists():
        raise SystemExit(f"missing input csv: {input_csv}")

    rows = _load_csv(input_csv)
    annotated = _annotate_rows(rows)
    grouped = _group_rows(annotated)
    bundles = _build_bundle_templates(grouped)
    subsets = _build_subset_recommendations(annotated, bundles)
    summary = _build_summary(annotated, bundles, subsets)

    # Outputs
    labeled_jsonl = data_dir / "curated_100_prompts_labeled.jsonl"
    labeled_csv = data_dir / "curated_100_prompts_labeled.csv"
    bundle_json = data_dir / "group_bundle_templates_compare.json"
    bundle_md = data_dir / "group_bundle_templates_compare.md"
    subset_json = data_dir / "f4_learning_subset_recommendations.json"
    subset_md = data_dir / "f4_learning_subset_recommendations.md"
    rules_md = data_dir / "auto_labeling_rules.md"
    summary_json = data_dir / "analysis_summary.json"

    _write_jsonl(labeled_jsonl, annotated)

    csv_fieldnames = [
        "id",
        "group_id",
        "rep",
        "category",
        "author",
        "source_type",
        "date",
        "catalog_task_type",
        "catalog_task_type_confidence",
        "record_role",
        "record_role_confidence",
        "standalone_usable",
        "benchmark_ready",
        "benchmark_track",
        "modality",
        "level",
        "row_quality_score",
        "tags",
        "has_output_contract",
        "has_grounding_or_verification",
        "has_tool_or_agent_ops",
        "record_role_reason",
        "standalone_reason",
        "prompt_text",
    ]
    with labeled_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fieldnames)
        writer.writeheader()
        for row in annotated:
            out = {k: row.get(k, "") for k in csv_fieldnames}
            writer.writerow(out)

    bundle_json.write_text(json.dumps({"schema_version": 1, "bundles": bundles}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    subset_json.write_text(json.dumps(subsets, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _write_labeling_rules_md(rules_md)
    _write_bundle_templates_md(bundle_md, bundles)
    _write_subset_md(subset_md, subsets)

    print(f"input_rows={len(annotated)} groups={len(bundles)}")
    print(f"labeled_jsonl={labeled_jsonl.relative_to(project_root)}")
    print(f"bundle_json={bundle_json.relative_to(project_root)}")
    print(f"subset_json={subset_json.relative_to(project_root)}")
    print(f"summary_json={summary_json.relative_to(project_root)}")
    print("quick_start_core_pack:")
    for k, ids in subsets.get("quick_start_core_pack", {}).items():
        print(f"- {k}: {', '.join(ids)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
