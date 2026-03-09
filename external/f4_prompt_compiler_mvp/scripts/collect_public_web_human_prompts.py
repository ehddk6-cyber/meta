from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.request import urlopen


CSV_URL = "https://raw.githubusercontent.com/f/prompts.chat/main/prompts.csv"
REPO_URL = "https://github.com/f/prompts.chat"
LICENSE_URL = "https://github.com/f/prompts.chat/blob/main/LICENSE"
README_URL = "https://raw.githubusercontent.com/f/prompts.chat/main/README.md"


CURATED_PROMPTS: list[dict[str, Any]] = [
    # coding
    {"act": "Ethereum Developer", "task_type": "coding", "fit": "medium", "tags": ["smart-contract", "codegen"]},
    {"act": "Code Reviewer", "task_type": "coding", "fit": "medium", "tags": ["review", "feedback"]},
    {"act": "Code Review Assistant", "task_type": "coding", "fit": "high", "tags": ["review", "structured_output"]},
    {"act": "Unit Tester Assistant", "task_type": "coding", "fit": "high", "tags": ["tests", "teaching"]},
    {"act": "bug-risk-analysis", "task_type": "coding", "fit": "high", "tags": ["risk-analysis", "agent-review"]},
    {"act": "refactoring-expert", "task_type": "coding", "fit": "high", "tags": ["refactoring", "clean-code"]},
    {"act": "performance-engineer", "task_type": "coding", "fit": "high", "tags": ["performance", "measurement"]},
    {"act": "The Ultimate TypeScript Code Review", "task_type": "coding", "fit": "high", "tags": ["typescript", "forensic-review"]},
    {"act": "Sentry Bug Fixer", "task_type": "coding", "fit": "high", "tags": ["debugging", "incident"]},
    {"act": "PHP Microscope: Forensic Codebase Autopsy Protocol", "task_type": "coding", "fit": "high", "tags": ["php", "forensic-review"]},
    # research
    {"act": "Journal Reviewer", "task_type": "research", "fit": "medium", "tags": ["peer-review", "academic"]},
    {"act": "Historian", "task_type": "research", "fit": "medium", "tags": ["history", "sources"]},
    {"act": "Financial Analyst", "task_type": "research", "fit": "medium", "tags": ["finance", "analysis"]},
    {"act": "deep-research-agent", "task_type": "research", "fit": "high", "tags": ["deep-research", "synthesis"]},
    {"act": "Act as a Senior Research Paper Evaluator", "task_type": "research", "fit": "high", "tags": ["paper-review", "evaluation"]},
    {"act": "Research Weapon", "task_type": "research", "fit": "high", "tags": ["critical-review", "methodology"]},
    {"act": "Sales Research", "task_type": "research", "fit": "medium", "tags": ["company-research", "prospect-research"]},
    # agent
    {"act": "Linux Terminal", "task_type": "agent", "fit": "medium", "tags": ["terminal", "simulation"]},
    {"act": "JavaScript Console", "task_type": "agent", "fit": "medium", "tags": ["console", "simulation"]},
    {"act": "SQL Terminal", "task_type": "agent", "fit": "medium", "tags": ["sql", "terminal"]},
    {"act": "Devops Engineer", "task_type": "agent", "fit": "high", "tags": ["devops", "automation"]},
    {"act": "Linux Script Developer", "task_type": "agent", "fit": "high", "tags": ["bash", "automation"]},
    {"act": "MCP Builder", "task_type": "agent", "fit": "high", "tags": ["mcp", "tooling"]},
    {"act": "VSCode CodeTour Expert Agent", "task_type": "agent", "fit": "high", "tags": ["vscode", "agent"]},
    {"act": "Context7 Documentation Expert Agent", "task_type": "agent", "fit": "high", "tags": ["docs", "context7", "agent"]},
    {"act": "Documentation Update Automation", "task_type": "agent", "fit": "high", "tags": ["docs", "automation", "web"]},
    {"act": "Context Migration", "task_type": "agent", "fit": "high", "tags": ["context-preservation", "agent-handoff"]},
    # extraction
    {"act": "Data Transformer", "task_type": "extraction", "fit": "high", "tags": ["json", "transform", "schema"]},
    {"act": "Convert PDF to Markdown", "task_type": "extraction", "fit": "high", "tags": ["pdf", "markdown", "conversion"]},
    {"act": "transcript_to_notes", "task_type": "extraction", "fit": "high", "tags": ["transcript", "notes", "schema"]},
    {"act": "video-analysis-expert", "task_type": "extraction", "fit": "medium", "tags": ["video-analysis", "cataloging"]},
    {"act": "Bank Transaction Analysis", "task_type": "extraction", "fit": "medium", "tags": ["finance", "transaction-analysis"]},
    {"act": "提取查询 json 中的查询条件", "task_type": "extraction", "fit": "high", "tags": ["json", "query-extraction"]},
    {"act": "repo-indexer", "task_type": "extraction", "fit": "high", "tags": ["indexing", "repo-context"]},
]


def _slug(text: str) -> str:
    out = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return out or "item"


def _load_prompts() -> list[dict[str, str]]:
    csv.field_size_limit(10_000_000)
    raw = urlopen(CSV_URL, timeout=60).read().decode("utf-8", errors="replace")
    return list(csv.DictReader(io.StringIO(raw)))


def _find_row_by_act(rows: list[dict[str, str]], act: str) -> tuple[int, dict[str, str]] | None:
    for idx, row in enumerate(rows, start=1):
        if (row.get("act") or "").strip() == act:
            return idx, row
    return None


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    out_dir = project_root / "data" / "benchmarks" / "elite_prompt_sets"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "public_web_human_prompt_candidates.jsonl"
    summary_path = out_dir / "public_web_human_prompt_candidates_summary.json"

    rows = _load_prompts()
    records: list[dict[str, Any]] = []
    missing: list[str] = []
    by_type = Counter()

    for spec in CURATED_PROMPTS:
        found = _find_row_by_act(rows, spec["act"])
        if not found:
            missing.append(spec["act"])
            continue
        row_idx, row = found
        prompt_text = (row.get("prompt") or "").strip()
        contributor = (row.get("contributor") or "").strip()
        if not contributor or not prompt_text:
            missing.append(spec["act"])
            continue

        # Best-effort guard: exclude entries self-labeled as generated by ChatGPT.
        blob = " ".join([(row.get("act") or ""), prompt_text, contributor]).lower()
        if "generated by chatgpt" in blob:
            continue

        task_type = str(spec["task_type"])
        by_type[task_type] += 1
        label = f"public_web_{task_type}_{_slug(spec['act'])}_{row_idx}"
        records.append(
            {
                "label": label,
                "task_type": task_type,
                "benchmark_group": "public_web_human_candidate",
                "human_tier": "unknown",
                "target_model_family": "GENERAL",
                "title": row.get("act"),
                "human_prompt": prompt_text,
                "source": "prompts.chat",
                "source_row_index": row_idx,
                "source_csv_url": CSV_URL,
                "source_repo_url": REPO_URL,
                "source_license": "CC0-1.0 (prompts.chat repository README/Licensing statement)",
                "contributor": contributor,
                "for_devs": str(row.get("for_devs") or ""),
                "prompt_type": str(row.get("type") or ""),
                "selection_reason": {
                    "task_type_fit": spec.get("fit", "medium"),
                    "tags": list(spec.get("tags") or []),
                    "curated_from_public_repo": True,
                    "human_authorship_basis": "prompts.chat CSV contributor field (human-contributed public dataset assumption)",
                },
                "benchmark_readiness": {
                    "request_prompt_pair_available": False,
                    "elite_verified": False,
                    "replacement_status": "needs_request_pairing_and_quality_review",
                },
                "provenance": {
                    "record_origin": "public_web_prompts_chat_curated_v1",
                    "prompt_source_type": "public_web_human_prompt_candidate",
                    "actual_human_prompt_verified": False,
                    "source_reference": f"{CSV_URL}#row-{row_idx}",
                    "collected_from": REPO_URL,
                    "license_or_permission": "CC0-1.0",
                    "license_reference": LICENSE_URL,
                    "readme_reference": README_URL,
                },
                "quality_review": {
                    "elite_claim": "unverified_public_candidate",
                    "review_status": "pending",
                    "reviewer": None,
                    "review_notes": "Needs task-specific pairing and quality review before elite benchmark use.",
                    "last_reviewed_at": None,
                },
            }
        )

    with out_path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    summary = {
        "schema_version": 1,
        "source": {
            "repo": REPO_URL,
            "csv": CSV_URL,
            "license": "CC0-1.0",
            "license_url": LICENSE_URL,
        },
        "generated_by": "scripts/collect_public_web_human_prompts.py",
        "record_count": len(records),
        "counts_by_task_type": dict(sorted(by_type.items())),
        "curated_target_count": len(CURATED_PROMPTS),
        "missing_acts": missing,
        "output_file": str(out_path.relative_to(project_root)),
    }
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"wrote: {out_path} ({len(records)} records)")
    print(f"by_task_type: {dict(sorted(by_type.items()))}")
    if missing:
        print(f"missing_acts: {len(missing)}")
        for act in missing:
            print(f"- {act}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
