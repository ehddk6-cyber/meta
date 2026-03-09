from __future__ import annotations

import difflib
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


DEFAULT_SOURCE_DIR = Path("/mnt/c/Users/ehddk/Downloads/--main")
JSON_RECOVERY_TARGETS = [
    "글쓰기용프롬프트/고양이 글쓰기 프롬프트 ver.2",
    "글쓰기용프롬프트/실험용 11",
    "글쓰기용프롬프트/프롬프트 실험용 12",
]

TEXT_F4_HIGH_DOMAINS = {"writing", "research", "agent_sim", "planning_chain", "meta_prompt"}
SUBSET_DOMAIN_MAP = {
    "writing": {"writing", "meta_prompt"},
    "research": {"research"},
    "agent": {"agent_sim", "planning_chain", "meta_prompt"},
}


def _slug(text: str) -> str:
    out = re.sub(r"[^a-zA-Z0-9._-]+", "_", text.strip())
    out = out.strip("._-")
    if out:
        return out
    digest = hashlib.sha1(text.encode("utf-8", errors="replace")).hexdigest()[:12]
    return f"item_{digest}"


def _safe_rel(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except Exception:
        return str(path)


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _include_source_file(rel: str) -> bool:
    name = Path(rel).name
    if name.startswith("__analysis_"):
        return False
    return True


def _first_nonempty_lines(text: str, n: int = 2) -> list[str]:
    out: list[str] = []
    for ln in text.splitlines():
        s = ln.strip()
        if not s:
            continue
        out.append(s)
        if len(out) >= n:
            break
    return out


def _infer_modality(rel: str, text: str) -> str:
    low = rel.lower()
    t = text.lower()
    if rel in {"README.md", "menu"}:
        return "infra"
    if "그림생성 ai프롬프트" in rel or "영상프롬프트" in rel or "움직이는 영상만들기" in rel:
        return "image_video_prompt"
    if "텍스트렌더링최적화" in rel:
        return "image_text_rendering"
    if "<!doctype html>" in t[:200]:
        return "html_demo"
    return "text_prompt"


def _infer_domain(rel: str, text: str) -> str:
    t = text.lower()
    if rel in {"README.md", "menu"}:
        return "infra"
    if "메타 프롬프트" in rel:
        return "meta_prompt"
    if "프롬프트 체인" in rel:
        return "planning_chain"
    if "면접봇" in rel:
        return "agent_sim"
    if "딥리서치" in rel or any(k in t for k in ["리뷰 논문", "특허", "표준", "공신력있는 자료", "인용해서"]):
        return "research"
    if "텍스트렌더링최적화" in rel:
        return "image_text_rendering"
    if "그림생성 ai프롬프트" in rel:
        return "image_prompt"
    if "영상프롬프트" in rel or "움직이는 영상만들기" in rel:
        return "video_prompt"
    if "글쓰기용프롬프트" in rel or "퇴고용 프롬프트" in rel:
        return "writing"
    return "general"


def _detect_record_kind(rel: str, text: str, modality: str) -> tuple[str, str]:
    s = text.lstrip()
    low = text.lower()
    if modality == "infra":
        if rel == "menu":
            return "demo_html_page", "repository menu/demo page"
        return "metadata", "repository metadata"
    if modality == "html_demo":
        return "demo_html_page", "HTML UI demo not a prompt"
    if rel.endswith("활용 예시") or "EX)글에 나온 보고서 조사 결과" in rel:
        return "output_example", "example result/output artifact"
    if "EX)사용 프롬프트" in rel:
        return "usage_example_prompt", "example conversation/prompt usage"
    if s.startswith("{") or s.startswith('"'):
        return "structured_prompt_spec", "JSON/JSON-fragment style prompt spec"
    if any(low.startswith(prefix) for prefix in ["# ", "당신은 ", "you are ", "create "]):
        return "prompt_text", "prompt-like instructional text"
    return "prompt_fragment", "free-form prompt fragment or notes"


def _flags(text: str) -> dict[str, bool]:
    low = text.lower()
    return {
        "has_steps": bool(re.search(r"(^|\n)\s*\d+[).]\s", text)),
        "has_headers": text.count("#") >= 2,
        "mentions_output_contract": bool(re.search(r"출력|output|json|schema|형식", text, re.I)),
        "mentions_verification": bool(re.search(r"검증|평가|신뢰|인용|환각|verify|citation|evidence", text, re.I)),
        "mentions_questioning": bool(re.search(r"질문|question|clarif", text, re.I)),
        "mentions_tools_or_agent": bool(re.search(r"tool|terminal|command|agent|승인|권한", low)),
        "mentions_cot": bool(re.search(r"cot|chain.?of.?thought|step by step", low)),
        "example_like": bool(re.search(r"예시|example|chatgpt의 말|나의 말", text, re.I)),
        "json_like": text.lstrip().startswith("{") or text.lstrip().startswith('"'),
    }


def _score_file(rel: str, text: str, domain: str, modality: str, record_kind: str, flags: dict[str, bool]) -> tuple[float, float]:
    chars = len(text)
    overall = 0.0
    f4 = 0.0

    if domain in {"writing", "research", "planning_chain", "meta_prompt", "agent_sim"}:
        overall += 3.0
    if domain in {"image_prompt", "video_prompt", "image_text_rendering"}:
        overall += 1.5
    if flags["has_steps"]:
        overall += 1.4
        f4 += 0.7
    if flags["has_headers"]:
        overall += 0.8
    if flags["mentions_output_contract"]:
        overall += 1.1
        f4 += 1.0
    if flags["mentions_verification"]:
        overall += 1.2
        f4 += 1.0
    if flags["mentions_questioning"]:
        overall += 1.0
        f4 += 0.8
    if flags["mentions_tools_or_agent"] and domain in {"agent_sim", "planning_chain", "meta_prompt"}:
        overall += 0.8
        f4 += 0.8
    if flags["mentions_cot"]:
        overall -= 0.8
        f4 -= 0.7
    if record_kind == "output_example":
        overall -= 1.8
        f4 -= 1.3
    if record_kind == "usage_example_prompt":
        overall -= 0.6
        f4 -= 0.3
    if modality in {"infra", "html_demo"}:
        overall = -5.0
        f4 = -5.0
    if modality in {"image_video_prompt", "image_text_rendering"}:
        f4 -= 1.5
    else:
        f4 += 2.0
    if domain in TEXT_F4_HIGH_DOMAINS:
        f4 += 2.0
    if flags["json_like"]:
        f4 += 0.5
    if chars < 250:
        overall -= 1.2
        f4 -= 0.8
    if chars > 12_000:
        overall -= 0.3
    return round(overall, 2), round(f4, 2)


def _bucket(score: float) -> str:
    if score >= 6.0:
        return "상"
    if score >= 3.5:
        return "중"
    return "하"


def _apply_decision(record: dict[str, Any]) -> tuple[str, str]:
    modality = record["modality"]
    f4_bucket = record["f4_bucket"]
    domain = record["domain"]
    record_kind = record["record_kind"]
    parse_status = record.get("json_parse_status")

    if modality in {"infra", "html_demo"}:
        return "exclude_non_prompt_asset", "readme/menu/html demo is not a prompt asset"
    if modality in {"image_video_prompt", "image_text_rendering"}:
        if domain == "image_text_rendering":
            return "separate_playbook_candidate", "valuable as image/text rendering playbook, not F4 core text benchmark"
        return "separate_playbook_candidate", "valuable as image/video prompt track, separate from F4 text core"
    if record_kind == "output_example":
        return "reference_example_only", "example output for QA/reference, not direct prompt import"
    if parse_status == "invalid_json_fragment" and f4_bucket in {"상", "중"}:
        return "salvage_and_normalize", "high-value content but format is broken/fragmented"
    if domain in TEXT_F4_HIGH_DOMAINS and f4_bucket == "상":
        return "adopt_pattern_candidate", "high F4 applicability for playbook/pattern extraction"
    if domain in TEXT_F4_HIGH_DOMAINS and f4_bucket == "중":
        return "reference_pattern_candidate", "moderate F4 applicability after trimming/rewriting"
    return "archive_reference", "keep as human prompt reference library"


def _json_error_meta(text: str) -> dict[str, Any]:
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as e:
        lines = text.splitlines()
        line_no = max(1, e.lineno)
        start = max(1, line_no - 2)
        end = min(len(lines), line_no + 2)
        snippet = [
            {
                "line": i,
                "text": lines[i - 1],
                "marker": " <--" if i == line_no else "",
            }
            for i in range(start, end + 1)
        ]
        return {
            "status": "invalid_json_fragment",
            "error": e.msg,
            "line": e.lineno,
            "col": e.colno,
            "pos": e.pos,
            "snippet": snippet,
        }
    except Exception as e:  # pragma: no cover - defensive only
        return {"status": "invalid_json_fragment", "error": str(e)}
    else:
        return {
            "status": "valid_json",
            "top_level_type": type(obj).__name__,
            "top_level_keys": list(obj.keys())[:20] if isinstance(obj, dict) else None,
        }


def _split_top_level_sequence(text: str) -> list[str]:
    parts: list[str] = []
    in_str = False
    esc = False
    depth = 0
    start = 0
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
            continue
        if ch == "{":
            depth += 1
            continue
        if ch == "}":
            depth = max(0, depth - 1)
            continue
        if ch == "," and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    parts.append(text[start:])
    return [p for p in (part.strip() for part in parts) if p]


def _parse_json_fragment(fragment: str) -> tuple[dict[str, Any] | None, str]:
    frag = fragment.strip()
    if not frag:
        return None, "empty"
    candidates = [frag]
    if not frag.startswith("{") and re.match(r'^"[^"\\]+"\s*:', frag):
        candidates.append("{" + frag + "}")
    for idx, cand in enumerate(candidates):
        try:
            obj = json.loads(cand)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return obj, "wrapped_key_value" if idx == 1 else "direct"
    return None, "parse_failed"


def _find_valid_suffix_objects(text: str) -> list[dict[str, Any]]:
    lines = text.splitlines()
    hits: list[dict[str, Any]] = []
    for i in range(len(lines)):
        if not lines[i].lstrip().startswith("{"):
            continue
        suffix = "\n".join(lines[i:])
        try:
            obj = json.loads(suffix)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            hits.append(
                {
                    "start_line": i + 1,
                    "end_line": len(lines),
                    "object": obj,
                    "top_level_keys": list(obj.keys())[:20],
                    "chars": len(suffix),
                }
            )
    hits.sort(key=lambda x: (x["start_line"], -x["chars"]))
    return hits


def _recover_json_fragments(path: Path, rel: str, text: str, out_dir: Path) -> dict[str, Any]:
    slug = _slug(rel.replace("/", "__"))
    recovery_dir = out_dir / "recovery"
    recovery_dir.mkdir(parents=True, exist_ok=True)

    direct = _json_error_meta(text)
    result: dict[str, Any] = {
        "source_path": rel,
        "direct_parse": direct,
        "recovered": False,
        "strategy": None,
        "outputs": [],
        "notes": [],
    }

    # Strategy A: top-level sequence split (works for JSON fragments like 실험용11/12)
    parts = _split_top_level_sequence(text)
    parsed_parts: list[dict[str, Any]] = []
    part_meta: list[dict[str, Any]] = []
    if len(parts) >= 2:
        for idx, part in enumerate(parts, start=1):
            obj, how = _parse_json_fragment(part)
            part_meta.append(
                {
                    "index": idx,
                    "parse_mode": how,
                    "chars": len(part),
                    "preview": " ".join(_first_nonempty_lines(part, 1))[:160],
                    "parsed": obj is not None,
                    "top_level_keys": list(obj.keys())[:20] if isinstance(obj, dict) else None,
                }
            )
            if obj is not None:
                parsed_parts.append(obj)
        if parsed_parts:
            frag_path = recovery_dir / f"{slug}.fragment_recovery.json"
            frag_payload = {
                "source_path": rel,
                "fragment_count": len(parts),
                "fragment_analysis": part_meta,
                "parsed_fragments": parsed_parts,
            }
            frag_path.write_text(json.dumps(frag_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            result["outputs"].append(str(frag_path))
            result["notes"].append("top-level sequence split recovered one or more JSON fragments")

            primary = next((obj for obj in parsed_parts if isinstance(obj, dict) and "system_role" in obj), parsed_parts[0])
            primary_path = recovery_dir / f"{slug}.recovered_primary.json"
            primary_path.write_text(json.dumps(primary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            result["outputs"].append(str(primary_path))

            diff_path = recovery_dir / f"{slug}.recovery_diff.txt"
            diff_lines = list(
                difflib.unified_diff(
                    text.splitlines(),
                    json.dumps(primary, ensure_ascii=False, indent=2).splitlines(),
                    fromfile=f"original/{rel}",
                    tofile=f"recovered_primary/{rel}",
                    n=3,
                    lineterm="",
                )
            )
            diff_path.write_text("\n".join(diff_lines[:400]) + ("\n" if diff_lines else ""), encoding="utf-8")
            result["outputs"].append(str(diff_path))
            result["recovered"] = True
            result["strategy"] = "top_level_fragment_split"
            result["fragment_analysis"] = part_meta
            result["recovered_primary_keys"] = list(primary.keys())[:30] if isinstance(primary, dict) else None
            return result

    # Strategy B: find valid JSON suffix objects (works for broken files with appended object)
    suffix_hits = _find_valid_suffix_objects(text)
    if suffix_hits:
        suffix_info = max(suffix_hits, key=lambda x: x["chars"])
        obj = suffix_info["object"]
        suffix_path = recovery_dir / f"{slug}.recovered_suffix_object.json"
        suffix_path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        result["outputs"].append(str(suffix_path))
        result["recovered"] = True
        result["strategy"] = "suffix_object_salvage"
        result["suffix_object_start_line"] = suffix_info["start_line"]
        result["recovered_primary_keys"] = list(obj.keys())[:30]
        if direct.get("status") == "invalid_json_fragment":
            result["notes"].append("original root object remains broken; recovered only appended valid suffix object")
            if direct.get("snippet"):
                result["break_snippet"] = direct["snippet"]
        # Also write a compact diff/snippet report for human review
        snippet_path = recovery_dir / f"{slug}.break_snippet.md"
        snippet_lines = [
            f"# Recovery Snippet: {rel}",
            "",
            f"- Strategy: suffix_object_salvage",
            f"- Recovered suffix starts at line: {suffix_info['start_line']}",
            f"- Recovered keys: {', '.join(suffix_info['top_level_keys']) if suffix_info['top_level_keys'] else '(none)'}",
            "",
            "## Direct Parse Error",
            f"- {direct.get('error')} (line {direct.get('line')}, col {direct.get('col')})" if direct.get("error") else "- unknown",
            "",
            "## Break Context",
            "```text",
        ]
        for item in direct.get("snippet", []):
            snippet_lines.append(f"{item['line']:>4}: {item['text']}{item.get('marker','')}")
        snippet_lines.extend(["```", ""])
        snippet_path.write_text("\n".join(snippet_lines), encoding="utf-8")
        result["outputs"].append(str(snippet_path))
        return result

    result["notes"].append("no automated recovery succeeded")
    return result


def _analyze_source_dir(source_dir: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in sorted(p for p in source_dir.rglob("*") if p.is_file()):
        rel = _safe_rel(path, source_dir)
        if not _include_source_file(rel):
            continue
        text = _read_text(path)
        modality = _infer_modality(rel, text)
        domain = _infer_domain(rel, text)
        record_kind, record_reason = _detect_record_kind(rel, text, modality)
        flags = _flags(text)
        overall_score, f4_score = _score_file(rel, text, domain, modality, record_kind, flags)
        json_meta = None
        if flags["json_like"] or record_kind == "structured_prompt_spec":
            json_meta = _json_error_meta(text)
        record: dict[str, Any] = {
            "label": f"main_local_{_slug(rel)}",
            "source_path": rel,
            "source_abs_path": str(path),
            "source_group": "--main",
            "human_authorship_assumption": "user-provided local human prompt collection",
            "domain": domain,
            "modality": modality,
            "record_kind": record_kind,
            "record_kind_reason": record_reason,
            "chars": len(text),
            "lines": len(text.splitlines()),
            "preview": " | ".join(_first_nonempty_lines(text, 2))[:240],
            "overall_score": overall_score,
            "overall_bucket": _bucket(overall_score),
            "f4_score": f4_score,
            "f4_bucket": _bucket(f4_score),
            "flags": flags,
            "prompt_text": text,
        }
        if json_meta is not None:
            record["json_parse_status"] = json_meta["status"]
            record["json_parse_meta"] = json_meta
        else:
            record["json_parse_status"] = "not_applicable"
        decision, decision_reason = _apply_decision(record)
        record["apply_value_decision"] = decision
        record["apply_value_reason"] = decision_reason
        records.append(record)
    return records


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _strip_text_for_index(record: dict[str, Any]) -> dict[str, Any]:
    copy = dict(record)
    if "prompt_text" in copy:
        copy["prompt_text_chars"] = len(copy["prompt_text"])
        del copy["prompt_text"]
    return copy


def _make_subsets(records: list[dict[str, Any]], out_dir: Path) -> dict[str, Any]:
    subsets_dir = out_dir / "subsets"
    subsets_dir.mkdir(parents=True, exist_ok=True)
    index: dict[str, Any] = {"schema_version": 1, "subsets": {}}

    for subset_name, domains in SUBSET_DOMAIN_MAP.items():
        subset_rows: list[dict[str, Any]] = []
        for r in records:
            if r["modality"] != "text_prompt":
                continue
            if r["domain"] not in domains:
                continue
            if r["apply_value_decision"] not in {"adopt_pattern_candidate", "reference_pattern_candidate", "salvage_and_normalize"}:
                continue
            rec = dict(r)
            rec["subset_name"] = subset_name
            rec["subset_match_reason"] = f"domain={r['domain']} in {sorted(domains)}; decision={r['apply_value_decision']}"
            subset_rows.append(rec)
        subset_rows.sort(key=lambda x: (-float(x["f4_score"]), -float(x["overall_score"]), x["source_path"]))

        full_path = subsets_dir / f"{subset_name}.jsonl"
        idx_path = subsets_dir / f"{subset_name}.index.json"
        _write_jsonl(full_path, subset_rows)
        idx_payload = {
            "subset": subset_name,
            "record_count": len(subset_rows),
            "top_records": [_strip_text_for_index(x) for x in subset_rows[:20]],
        }
        idx_path.write_text(json.dumps(idx_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        index["subsets"][subset_name] = {
            "record_count": len(subset_rows),
            "jsonl": str(full_path),
            "index_json": str(idx_path),
            "top_paths": [x["source_path"] for x in subset_rows[:10]],
        }

    # Convenience: strict high-value only subset across all F4-relevant text domains.
    strict_rows = [
        dict(r, subset_name="f4_strict_high_value")
        for r in records
        if r["modality"] == "text_prompt"
        and r["domain"] in TEXT_F4_HIGH_DOMAINS
        and r["apply_value_decision"] in {"adopt_pattern_candidate", "salvage_and_normalize"}
    ]
    strict_rows.sort(key=lambda x: (-float(x["f4_score"]), -float(x["overall_score"]), x["source_path"]))
    strict_path = subsets_dir / "f4_strict_high_value.jsonl"
    _write_jsonl(strict_path, strict_rows)
    index["subsets"]["f4_strict_high_value"] = {
        "record_count": len(strict_rows),
        "jsonl": str(strict_path),
        "top_paths": [x["source_path"] for x in strict_rows[:10]],
    }

    index_path = subsets_dir / "index.json"
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return index


def _write_summary(records: list[dict[str, Any]], recovery_results: list[dict[str, Any]], subset_index: dict[str, Any], out_dir: Path, source_dir: Path) -> dict[str, Any]:
    summary = {
        "schema_version": 1,
        "source_dir": str(source_dir),
        "record_count": len(records),
        "counts": {
            "by_domain": dict(Counter(r["domain"] for r in records).most_common()),
            "by_modality": dict(Counter(r["modality"] for r in records).most_common()),
            "by_record_kind": dict(Counter(r["record_kind"] for r in records).most_common()),
            "by_apply_value_decision": dict(Counter(r["apply_value_decision"] for r in records).most_common()),
            "by_f4_bucket": dict(Counter(r["f4_bucket"] for r in records).most_common()),
        },
        "top_f4_candidates": [
            {
                "source_path": r["source_path"],
                "domain": r["domain"],
                "f4_score": r["f4_score"],
                "decision": r["apply_value_decision"],
            }
            for r in sorted(records, key=lambda x: (-float(x["f4_score"]), -float(x["overall_score"]), x["source_path"]))[:20]
        ],
        "subset_index": subset_index,
        "json_recovery": {
            "target_count": len(recovery_results),
            "recovered_count": sum(1 for r in recovery_results if r.get("recovered")),
            "items": recovery_results,
        },
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def _write_recovery_report_md(recovery_results: list[dict[str, Any]], out_dir: Path) -> Path:
    md = out_dir / "recovery" / "recovery_report.md"
    md.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = [
        "# JSON Recovery Report (--main prompt files)",
        "",
        "깨진 JSON/JSON-fragment 파일에 대해 자동 복구를 시도한 결과입니다.",
        "",
    ]
    for item in recovery_results:
        lines.append(f"## {item['source_path']}")
        lines.append(f"- Direct parse: {item.get('direct_parse', {}).get('status')}")
        if item.get("direct_parse", {}).get("error"):
            dp = item["direct_parse"]
            lines.append(f"- Error: {dp.get('error')} (line {dp.get('line')}, col {dp.get('col')})")
        lines.append(f"- Recovered: {item.get('recovered')}")
        lines.append(f"- Strategy: {item.get('strategy')}")
        if item.get("recovered_primary_keys"):
            lines.append(f"- Recovered top-level keys: {', '.join(item['recovered_primary_keys'])}")
        if item.get("suffix_object_start_line"):
            lines.append(f"- Suffix object start line: {item['suffix_object_start_line']}")
        if item.get("notes"):
            for note in item["notes"]:
                lines.append(f"- Note: {note}")
        if item.get("outputs"):
            lines.append("- Outputs:")
            for p in item["outputs"]:
                lines.append(f"  - {p}")
        if item.get("break_snippet"):
            lines.append("- Break context:")
            lines.append("```text")
            for s in item["break_snippet"]:
                marker = s.get("marker") or ""
                lines.append(f"{s['line']:>4}: {s['text']}{marker}")
            lines.append("```")
        lines.append("")
    md.write_text("\n".join(lines), encoding="utf-8")
    return md


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    source_dir = DEFAULT_SOURCE_DIR
    out_dir = project_root / "data" / "benchmarks" / "main_local_human_prompts"
    out_dir.mkdir(parents=True, exist_ok=True)

    if not source_dir.exists():
        raise SystemExit(f"missing source dir: {source_dir}")

    records = _analyze_source_dir(source_dir)
    # Write full normalized catalog and a lighter index.
    _write_jsonl(out_dir / "normalized_catalog.jsonl", records)
    _write_jsonl(out_dir / "normalized_catalog.index.jsonl", [_strip_text_for_index(r) for r in records])

    # JSON recovery for known broken structured prompt files.
    recovery_results: list[dict[str, Any]] = []
    for rel in JSON_RECOVERY_TARGETS:
        path = source_dir / rel
        if not path.exists():
            recovery_results.append(
                {
                    "source_path": rel,
                    "direct_parse": {"status": "missing"},
                    "recovered": False,
                    "strategy": None,
                    "outputs": [],
                    "notes": ["source file missing"],
                }
            )
            continue
        recovery_results.append(_recover_json_fragments(path, rel, _read_text(path), out_dir))

    (out_dir / "recovery" / "recovery_report.json").write_text(
        json.dumps({"schema_version": 1, "items": recovery_results}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    _write_recovery_report_md(recovery_results, out_dir)

    subset_index = _make_subsets(records, out_dir)
    summary = _write_summary(records, recovery_results, subset_index, out_dir, source_dir)

    print(f"source={source_dir}")
    print(f"records={len(records)}")
    print(f"out_dir={out_dir}")
    print("by_apply_value_decision:")
    for k, v in summary["counts"]["by_apply_value_decision"].items():
        print(f"- {k}: {v}")
    print("subsets:")
    for name, meta in subset_index["subsets"].items():
        print(f"- {name}: {meta['record_count']}")
    print("json_recovery:")
    for item in recovery_results:
        print(f"- {item['source_path']}: recovered={item.get('recovered')} strategy={item.get('strategy')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
