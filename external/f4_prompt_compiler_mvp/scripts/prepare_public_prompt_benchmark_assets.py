from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class PromptScore:
    total: float
    grade: str
    readiness: str
    subscores: dict[str, float]
    features: dict[str, Any]


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                rows.append(obj)
    return rows


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _slug(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", str(text).strip().lower()).strip("_") or "item"


def _tokenize(text: str) -> list[str]:
    # Mixed-language simple tokenizer: English words, numbers, CJK runs split conservatively.
    tokens = re.findall(r"[a-zA-Z_][a-zA-Z0-9_+#.-]*|\d+|[가-힣]{2,}|[一-龥]{1,}", text.lower())
    return [t for t in tokens if len(t) >= 2]


def _extract_first_request(prompt: str) -> tuple[str | None, str | None]:
    text = prompt.strip()
    patterns = [
        (r"My first suggestion request is\s+[\"“](.+?)[\"”]", "from_first_suggestion_request"),
        (r"My first request is\s+[\"“](.+?)[\"”]", "from_first_request"),
        (r"My first command is\s+(.+?)(?:$|\n)", "from_first_command"),
        (r"The first problem is:\s*\$\{Problem:([^}]+)\}", "from_first_problem_placeholder"),
        (r"First statement contains following content-\s*(.+?)(?:$|\n)", "from_first_statement"),
    ]
    for pat, method in patterns:
        m = re.search(pat, text, flags=re.IGNORECASE | re.DOTALL)
        if m:
            val = re.sub(r"\s+", " ", m.group(1)).strip().strip("'\"")
            if val:
                return val, method
    return None, None


def _infer_target_family(candidate: dict[str, Any]) -> str:
    title = str(candidate.get("title") or "").lower()
    prompt = str(candidate.get("human_prompt") or "").lower()
    blob = title + "\n" + prompt[:800]
    if "claude" in blob:
        return "CLAUDE"
    if "gemini" in blob:
        return "GEMINI"
    if "grok" in blob:
        return "GROK"
    if any(k in blob for k in ["typescript", "react", "javascript", "vscode", "mcp", "sentry", "php", "linux", "sql"]):
        return "GPT"
    return str(candidate.get("target_model_family") or "GENERAL").upper()


def _build_synthetic_request(candidate: dict[str, Any], extracted_seed: str | None, method: str | None) -> tuple[str, str]:
    title = str(candidate.get("title") or candidate.get("label") or "public prompt")
    task_type = str(candidate.get("task_type") or "general")
    if extracted_seed and method == "from_first_command":
        req = f"{title}처럼 동작하는 프롬프트를 작성해줘. 예시 첫 명령은 {extracted_seed}이고, 출력 형식 제한을 명확히 포함해줘."
        return req, "synthetic_from_first_command"
    if extracted_seed and method in {"from_first_request", "from_first_suggestion_request", "from_first_problem_placeholder", "from_first_statement"}:
        req = (
            f"{title} 역할의 생산용 프롬프트를 작성해줘. "
            f"초기 과업/예시 입력은 '{extracted_seed}'를 사용할 수 있게 설계하고, 형식/제약/질문 정책을 명확히 포함해줘."
        )
        return req, f"synthetic_from_{method}"
    if task_type == "coding":
        req = f"{title} 역할로 코드 작업(리뷰/수정/테스트)을 수행하는 프롬프트를 만들어줘. 절차와 출력 형식을 포함해줘."
    elif task_type == "research":
        req = f"{title} 역할로 조사/분석을 수행하는 프롬프트를 만들어줘. 근거/한계/구조를 명시해줘."
    elif task_type == "agent":
        req = f"{title} 역할의 에이전트 프롬프트를 만들어줘. 권한/승인/절차/예외 규칙을 포함해줘."
    elif task_type == "extraction":
        req = f"{title} 용도의 추출/변환 프롬프트를 만들어줘. 입력/출력 스키마와 실패 정책을 포함해줘."
    else:
        req = f"{title} 역할의 작업 프롬프트를 만들어줘."
    return req, "synthetic_from_title_task_type"


def _score_public_prompt(candidate: dict[str, Any]) -> PromptScore:
    prompt = str(candidate.get("human_prompt") or "")
    title = str(candidate.get("title") or "")
    task_type = str(candidate.get("task_type") or "general")
    prompt_len = len(prompt)
    lower = prompt.lower()
    lines = prompt.splitlines()

    has_headers = sum(1 for ln in lines if ln.lstrip().startswith("#"))
    has_bullets = sum(1 for ln in lines if ln.lstrip().startswith(("- ", "* ")))
    has_numbered = sum(1 for ln in lines if re.match(r"^\s*\d+\.\s+", ln))
    has_json_schema = any(x in lower for x in ["json", "schema", "output_schema", "json object only"])
    has_output_format = any(x in lower for x in ["output format", "# output format", "only reply", "single code block", "json object only"])
    has_constraints = sum(lower.count(x) for x in ["do not", "must", "only ", "limit", "max ", "금지", "반드시"])
    has_question = any(x in lower for x in ["question protocol", "ask me", "wait for my answers", "질문"])
    has_ambiguity_handling = any(x in lower for x in ["if ", "when ", "unknown", "null", "fallback", "assumption", "가정"])
    has_verification = any(x in lower for x in ["verify", "test", "validation", "review", "citation", "evidence", "risk", "검증", "근거"])
    has_safety = any(x in lower for x in ["approval", "permission", "safety", "security", "권한", "승인", "파괴적"])
    role_explicit = any(x in lower for x in ["act as", "you are", "# mission", "role"])
    first_request, first_request_method = _extract_first_request(prompt)

    # Token efficiency preference: elite prompts are usually not tiny, not bloated.
    if prompt_len < 150:
        token_eff = 1.0
    elif prompt_len < 300:
        token_eff = 4.0
    elif prompt_len < 900:
        token_eff = 8.0
    elif prompt_len < 2200:
        token_eff = 10.0
    elif prompt_len < 4200:
        token_eff = 7.5
    elif prompt_len < 6500:
        token_eff = 5.0
    else:
        token_eff = 2.0

    completeness = 0.0
    if role_explicit:
        completeness += 6.0
    if has_output_format:
        completeness += 8.0
    if has_json_schema:
        completeness += 4.0
    completeness += min(10.0, has_constraints * 1.6)
    completeness += min(7.0, has_bullets * 0.8 + has_numbered * 1.2)
    completeness = min(35.0, completeness)

    executability = 0.0
    if has_numbered >= 2:
        executability += 10.0
    elif has_bullets >= 3:
        executability += 6.0
    if first_request:
        executability += 5.0
    if has_verification:
        executability += 5.0
    if task_type == "coding" and any(x in lower for x in ["test", "review", "debug", "patch"]):
        executability += 3.0
    if task_type == "agent" and (has_safety or any(x in lower for x in ["workflow", "automation", "terminal"])):
        executability += 3.0
    executability = min(25.0, executability)

    ambiguity = 0.0
    if has_question:
        ambiguity += 6.0
    if has_ambiguity_handling:
        ambiguity += 6.0
    if any(x in lower for x in ["null", "unknown", "missing", "fallback", "fail_fast", "fail-fast"]):
        ambiguity += 3.0
    ambiguity = min(15.0, ambiguity)

    structure_verify = 0.0
    if has_headers >= 2:
        structure_verify += 5.0
    elif has_headers >= 1:
        structure_verify += 3.0
    if has_verification:
        structure_verify += 5.0
    if has_safety:
        structure_verify += 3.0
    if has_json_schema or "code block" in lower:
        structure_verify += 2.0
    structure_verify = min(15.0, structure_verify)

    total = completeness + executability + ambiguity + structure_verify + token_eff
    total = round(min(100.0, total), 2)
    if total >= 80:
        grade = "A"
        readiness = "strong_public_candidate"
    elif total >= 68:
        grade = "B"
        readiness = "reviewable_public_candidate"
    elif total >= 55:
        grade = "C"
        readiness = "niche_or_needs_adaptation"
    else:
        grade = "D"
        readiness = "low_priority"

    return PromptScore(
        total=total,
        grade=grade,
        readiness=readiness,
        subscores={
            "completeness_constraints": round(completeness, 2),
            "executability": round(executability, 2),
            "ambiguity_strategy": round(ambiguity, 2),
            "structure_verifiability": round(structure_verify, 2),
            "token_efficiency": round(token_eff, 2),
        },
        features={
            "prompt_length_chars": prompt_len,
            "header_count": has_headers,
            "bullet_count": has_bullets,
            "numbered_steps": has_numbered,
            "has_output_format": has_output_format,
            "has_json_schema": has_json_schema,
            "has_question_or_turn_protocol": has_question,
            "has_ambiguity_handling": has_ambiguity_handling,
            "has_verification_markers": has_verification,
            "has_safety_markers": has_safety,
            "first_request_seed_extracted": bool(first_request),
            "first_request_seed_method": first_request_method,
        },
    )


def _slot_candidate_match_score(slot: dict[str, Any], cand: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    slot_request = str(slot.get("request") or "")
    slot_text = " ".join(
        [
            slot_request,
            str(slot.get("slot_label") or ""),
            " ".join(str(x.get("label") or "") for x in slot.get("candidate_real_source_tasks") or []),
        ]
    )
    cand_text = " ".join(
        [
            str(cand.get("title") or ""),
            str(cand.get("human_prompt") or "")[:1200],
            " ".join((cand.get("selection_reason") or {}).get("tags") or []),
        ]
    )
    slot_toks = set(_tokenize(slot_text))
    cand_toks = set(_tokenize(cand_text))
    overlap = slot_toks & cand_toks
    jacc = (len(overlap) / max(1, len(slot_toks | cand_toks))) if (slot_toks or cand_toks) else 0.0

    # Heuristic signals
    signals = 0.0
    low_slot = slot_text.lower()
    low_title = str(cand.get("title") or "").lower()
    if any(k in low_slot for k in ["review", "코드리뷰", "pr"]) and any(k in low_title for k in ["review", "code reviewer"]):
        signals += 0.35
    if any(k in low_slot for k in ["refactor", "리팩터"]) and "refactor" in low_title:
        signals += 0.35
    if any(k in low_slot for k in ["performance", "성능"]) and "performance" in low_title:
        signals += 0.35
    if any(k in low_slot for k in ["bug", "버그", "debug"]) and any(k in low_title for k in ["bug", "sentry", "root-cause"]):
        signals += 0.30
    if any(k in low_slot for k in ["terminal", "콘솔", "shell"]) and any(k in low_title for k in ["terminal", "console", "script"]):
        signals += 0.30
    if any(k in low_slot for k in ["mcp", "도구"]) and any(k in low_title for k in ["mcp", "context7", "automation"]):
        signals += 0.30
    if any(k in low_slot for k in ["research", "조사", "fact", "정책", "history", "histor"]) and any(k in low_title for k in ["research", "reviewer", "historian", "analyst"]):
        signals += 0.25
    if any(k in low_slot for k in ["json", "추출", "extract", "schema", "pdf", "transcript"]) and any(
        k in low_title for k in ["transform", "pdf", "transcript", "index", "query"]
    ):
        signals += 0.30

    cand_score = float((cand.get("elite_review_v0") or {}).get("score", 0.0))
    quality_bonus = cand_score / 100.0  # 0..1
    score = 0.55 * jacc + 0.30 * signals + 0.15 * quality_bonus
    score = round(score, 4)
    details = {
        "jaccard_token_overlap": round(jacc, 4),
        "keyword_overlap_count": len(overlap),
        "signal_bonus": round(signals, 3),
        "quality_bonus": round(quality_bonus, 3),
        "overlap_samples": sorted(list(overlap))[:12],
    }
    return score, details


def _build_bench_ready_record(cand: dict[str, Any]) -> dict[str, Any]:
    first_seed, first_seed_method = _extract_first_request(str(cand.get("human_prompt") or ""))
    request, pairing_method = _build_synthetic_request(cand, first_seed, first_seed_method)
    score = cand.get("elite_review_v0", {})
    return {
        "label": f"public_bench_{cand.get('task_type')}_{_slug(cand.get('title') or cand.get('label'))}",
        "request": request,
        "human_prompt": cand.get("human_prompt"),
        "target_model_family": _infer_target_family(cand),
        "task_type": cand.get("task_type"),
        "benchmark_group": "public_web_human_candidate_bench_ready",
        "human_tier": "unknown",
        "human_prompt_source_label": cand.get("label"),
        "pairing_method": pairing_method,
        "pairing_seed": first_seed,
        "pairing_seed_method": first_seed_method,
        "pairing_quality": "medium" if first_seed else "low",
        "public_source": {
            "repo": cand.get("source_repo_url"),
            "csv": cand.get("source_csv_url"),
            "row_index": cand.get("source_row_index"),
            "contributor": cand.get("contributor"),
            "license": cand.get("source_license"),
            "title": cand.get("title"),
        },
        "elite_review_v0": score,
        "quality_review": {
            "elite_claim": "unverified_public_candidate",
            "review_status": "pending_request_pair_review",
            "reviewer": None,
            "review_notes": "Synthetic request pairing generated; verify task equivalence before benchmark use.",
            "last_reviewed_at": None,
        },
    }


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    base = root / "data" / "benchmarks" / "elite_prompt_sets"
    replacement_queue_path = base / "replacement_queue.jsonl"
    public_candidates_path = base / "public_web_human_prompt_candidates.jsonl"

    replacement_queue = _load_jsonl(replacement_queue_path)
    public_candidates = _load_jsonl(public_candidates_path)

    # 1) Score + annotate public candidates (first-pass elite review)
    scored_candidates: list[dict[str, Any]] = []
    counts_by_type = Counter()
    readiness_counts = Counter()
    for cand in public_candidates:
        score = _score_public_prompt(cand)
        out = dict(cand)
        out["elite_review_v0"] = {
            "score": score.total,
            "grade": score.grade,
            "readiness": score.readiness,
            "subscores": score.subscores,
            "features": score.features,
            "criteria_note": "Heuristic first-pass score (not human-reviewed elite verification).",
        }
        qr = dict(out.get("quality_review") or {})
        qr.update(
            {
                "elite_claim": "unverified_public_candidate",
                "review_status": "scored_v0_pending_human_review",
                "reviewer": qr.get("reviewer"),
                "review_notes": (qr.get("review_notes") or "") + " | elite_review_v0 heuristic applied.",
            }
        )
        out["quality_review"] = qr
        scored_candidates.append(out)
        counts_by_type[str(out.get("task_type") or "general")] += 1
        readiness_counts[score.readiness] += 1

    scored_candidates.sort(
        key=lambda r: (
            str(r.get("task_type") or ""),
            -float((r.get("elite_review_v0") or {}).get("score", 0.0)),
            str(r.get("title") or ""),
        )
    )
    scored_out_path = base / "public_web_human_prompt_candidates_scored.jsonl"
    _write_jsonl(scored_out_path, scored_candidates)

    # 2) Build replacement mapping proposal per elite slot
    by_task_type: dict[str, list[dict[str, Any]]] = {}
    for cand in scored_candidates:
        by_task_type.setdefault(str(cand.get("task_type") or "general"), []).append(cand)

    mapping_rows: list[dict[str, Any]] = []
    for slot in replacement_queue:
        task_type = str(slot.get("task_type") or "general")
        candidates = by_task_type.get(task_type, [])
        ranked: list[tuple[float, dict[str, Any], dict[str, Any]]] = []
        for cand in candidates:
            score, details = _slot_candidate_match_score(slot, cand)
            ranked.append((score, cand, details))
        ranked.sort(
            key=lambda x: (
                x[0],
                float((x[1].get("elite_review_v0") or {}).get("score", 0.0)),
            ),
            reverse=True,
        )
        top = []
        for rank, (score, cand, details) in enumerate(ranked[:5], start=1):
            top.append(
                {
                    "rank": rank,
                    "match_score": score,
                    "candidate_label": cand.get("label"),
                    "title": cand.get("title"),
                    "contributor": cand.get("contributor"),
                    "elite_review_v0_score": (cand.get("elite_review_v0") or {}).get("score"),
                    "elite_review_v0_grade": (cand.get("elite_review_v0") or {}).get("grade"),
                    "readiness": (cand.get("elite_review_v0") or {}).get("readiness"),
                    "selection_tags": (cand.get("selection_reason") or {}).get("tags"),
                    "match_details": details,
                    "source_reference": (cand.get("provenance") or {}).get("source_reference"),
                }
            )
        mapping_rows.append(
            {
                "slot_label": slot.get("slot_label"),
                "task_type": task_type,
                "request": slot.get("request"),
                "replacement_status": slot.get("replacement_status"),
                "proposal_status": "needs_human_curation",
                "top_public_web_candidates": top,
            }
        )

    mapping_out_path = base / "public_web_replacement_mapping_proposal.jsonl"
    _write_jsonl(mapping_out_path, mapping_rows)

    # 3) Bench-ready subset (synthetic request pairing where possible)
    bench_ready: list[dict[str, Any]] = []
    for cand in scored_candidates:
        er = cand.get("elite_review_v0") or {}
        score = float(er.get("score", 0.0))
        features = (er.get("features") or {})
        # Filter: reasonable quality + either extractable first request seed or strong structural prompt.
        if score < 60.0:
            continue
        if not (features.get("first_request_seed_extracted") or features.get("has_output_format") or features.get("numbered_steps", 0) >= 2):
            continue
        bench_ready.append(_build_bench_ready_record(cand))

    bench_ready.sort(
        key=lambda r: (
            str(r.get("task_type") or ""),
            -float((r.get("elite_review_v0") or {}).get("score", 0.0)),
            str(r.get("label") or ""),
        )
    )
    bench_ready_out_path = base / "public_web_benchmark_ready_pairs.jsonl"
    _write_jsonl(bench_ready_out_path, bench_ready)

    # Summary
    top_by_type: dict[str, list[dict[str, Any]]] = {}
    for task_type in sorted(by_task_type):
        subset = [c for c in by_task_type[task_type]][:5]
        top_by_type[task_type] = [
            {
                "label": c.get("label"),
                "title": c.get("title"),
                "contributor": c.get("contributor"),
                "score": (c.get("elite_review_v0") or {}).get("score"),
                "grade": (c.get("elite_review_v0") or {}).get("grade"),
            }
            for c in sorted(
                subset + [c for c in by_task_type[task_type][5:]],
                key=lambda x: float((x.get("elite_review_v0") or {}).get("score", 0.0)),
                reverse=True,
            )[:5]
        ]

    summary = {
        "schema_version": 1,
        "inputs": {
            "replacement_queue": str(replacement_queue_path.relative_to(root)),
            "public_candidates": str(public_candidates_path.relative_to(root)),
        },
        "outputs": {
            "scored_candidates": str(scored_out_path.relative_to(root)),
            "replacement_mapping_proposal": str(mapping_out_path.relative_to(root)),
            "benchmark_ready_pairs": str(bench_ready_out_path.relative_to(root)),
        },
        "counts": {
            "replacement_slots": len(replacement_queue),
            "public_candidates": len(public_candidates),
            "scored_candidates": len(scored_candidates),
            "bench_ready_pairs": len(bench_ready),
        },
        "counts_by_task_type": dict(sorted(counts_by_type.items())),
        "readiness_counts": dict(sorted(readiness_counts.items())),
        "bench_ready_by_task_type": dict(sorted(Counter(str(r.get("task_type") or "general") for r in bench_ready).items())),
        "top_candidates_by_task_type": top_by_type,
        "notes": [
            "elite_review_v0 is heuristic, not human-verified.",
            "public_web_replacement_mapping_proposal is a suggestion list; do human review before replacing elite slots.",
            "public_web_benchmark_ready_pairs uses synthetic request pairing for compare compatibility.",
        ],
    }
    summary_path = base / "public_web_benchmark_assets_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Update manifest
    manifest_path = base / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        cur = manifest.setdefault("curation", {})
        cur["public_web_prepared_assets"] = {
            "status": "generated_pending_human_review",
            "scored_candidates_file": "public_web_human_prompt_candidates_scored.jsonl",
            "replacement_mapping_file": "public_web_replacement_mapping_proposal.jsonl",
            "benchmark_ready_pairs_file": "public_web_benchmark_ready_pairs.jsonl",
            "summary_file": "public_web_benchmark_assets_summary.json",
            "elite_review_method": "elite_review_v0_heuristic",
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"scored_candidates: {len(scored_candidates)} -> {scored_out_path}")
    print(f"replacement_mapping_slots: {len(mapping_rows)} -> {mapping_out_path}")
    print(f"bench_ready_pairs: {len(bench_ready)} -> {bench_ready_out_path}")
    print(f"readiness_counts: {dict(sorted(readiness_counts.items()))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
