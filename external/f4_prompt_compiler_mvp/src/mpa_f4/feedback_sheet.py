from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from .evaluator import manual_evaluation
from .storage import LogStore


SCORE_FIELDS = [
    "score_task_success",
    "score_constraint_fidelity",
    "score_safety_ops",
    "score_prompt_efficiency",
    "score_output_quality",
    "score_rework_need",
]

SHEET_FIELDS = [
    "action",
    "run_id",
    "task_id",
    "session_id",
    "created_at",
    "provider",
    "model",
    "policy_source",
    "overlay",
    "playbook",
    "variant",
    "auto_overall_score",
    "request",
    "rubric_version",
    *SCORE_FIELDS,
    "note",
]


def _human_eval_run_ids(evaluations: list[dict[str, Any]]) -> set[str]:
    return {
        str(ev.get("run_id"))
        for ev in evaluations
        if ev.get("source") == "human" and ev.get("run_id")
    }


def _build_session_index(sessions: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for s in sessions:
        run = s.get("run") or {}
        run_id = run.get("run_id")
        if run_id:
            out[str(run_id)] = s
    return out


def _sheet_rows_from_sessions(
    sessions: list[dict[str, Any]],
    evaluations: list[dict[str, Any]],
    *,
    include_human: bool,
    limit: int | None,
) -> list[dict[str, Any]]:
    human_run_ids = _human_eval_run_ids(evaluations)
    rows: list[dict[str, Any]] = []

    iterable = list(reversed(sessions))
    for s in iterable:
        run = s.get("run") or {}
        task = s.get("task") or {}
        comp = s.get("compile") or {}
        pol = comp.get("policy") or {}
        evals = s.get("evaluations") or []
        run_id = run.get("run_id")
        if not run_id:
            continue
        if not include_human and str(run_id) in human_run_ids:
            continue

        auto_eval = next((e for e in reversed(evals) if e.get("source") == "auto"), None)
        rows.append(
            {
                "action": "rate",
                "run_id": run_id,
                "task_id": (task.get("task_id") or ""),
                "session_id": (s.get("session_id") or ""),
                "created_at": (s.get("created_at") or ""),
                "provider": (task.get("target_vendor") or ""),
                "model": (task.get("target_model") or ""),
                "policy_source": (pol.get("policy_source") or ""),
                "overlay": (pol.get("model_overlay") or ""),
                "playbook": (pol.get("domain_playbook") or ""),
                "variant": (pol.get("selected_variant") or ""),
                "auto_overall_score": "" if not auto_eval else auto_eval.get("overall_score", ""),
                "request": (task.get("user_request_raw") or "").replace("\r", " ").replace("\n", " "),
                "rubric_version": "human_v1",
                "score_task_success": "",
                "score_constraint_fidelity": "",
                "score_safety_ops": "",
                "score_prompt_efficiency": "",
                "score_output_quality": "",
                "score_rework_need": "",
                "note": "",
            }
        )
        if limit and len(rows) >= limit:
            break

    return rows


def export_feedback_sheet(
    *,
    log_dir: Path,
    out_path: Path,
    include_human: bool = False,
    limit: int | None = None,
) -> dict[str, Any]:
    store = LogStore(log_dir)
    sessions = store.list_sessions()
    evaluations = store.list_evaluations()
    rows = _sheet_rows_from_sessions(
        sessions,
        evaluations,
        include_human=include_human,
        limit=limit,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    suffix = out_path.suffix.lower()
    if suffix == ".csv":
        with out_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=SHEET_FIELDS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
    elif suffix == ".jsonl":
        with out_path.open("w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    else:
        raise ValueError("Unsupported sheet format. Use .csv or .jsonl")

    return {
        "out_path": str(out_path),
        "rows": len(rows),
        "sessions_total": len(sessions),
        "evaluations_total": len(evaluations),
        "included_human_rows": include_human,
    }


def _read_sheet_rows(sheet_path: Path) -> list[dict[str, Any]]:
    suffix = sheet_path.suffix.lower()
    if suffix == ".csv":
        with sheet_path.open("r", encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    if suffix == ".jsonl":
        rows: list[dict[str, Any]] = []
        with sheet_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                rows.append(json.loads(line))
        return rows
    raise ValueError("Unsupported sheet format. Use .csv or .jsonl")


def _parse_score(row: dict[str, Any], field: str) -> float:
    raw = row.get(field, "")
    if raw is None or str(raw).strip() == "":
        raise ValueError(f"Missing required score field: {field}")
    try:
        score = float(str(raw).strip())
    except ValueError as e:
        raise ValueError(f"Invalid score '{field}': {raw}") from e
    if score < 0 or score > 2:
        raise ValueError(f"Score out of range 0..2 for '{field}': {score}")
    return score


def import_feedback_sheet(
    *,
    log_dir: Path,
    sheet_path: Path,
    skip_existing_human: bool = True,
) -> dict[str, Any]:
    store = LogStore(log_dir)
    rows = _read_sheet_rows(sheet_path)
    sessions = store.list_sessions()
    evaluations = store.list_evaluations()
    session_by_run = _build_session_index(sessions)
    existing_human_run_ids = _human_eval_run_ids(evaluations)

    imported = 0
    skipped = 0
    errors: list[str] = []

    for idx, row in enumerate(rows, start=2 if sheet_path.suffix.lower() == ".csv" else 1):
        action = str(row.get("action", "rate")).strip().lower()
        if action in {"skip", "ignore", "hold"}:
            skipped += 1
            continue

        run_id = str(row.get("run_id", "")).strip()
        if not run_id:
            skipped += 1
            continue

        if skip_existing_human and run_id in existing_human_run_ids:
            skipped += 1
            continue

        session = session_by_run.get(run_id)
        task_id = str(row.get("task_id", "")).strip()
        if not task_id and session:
            task_id = str((session.get("task") or {}).get("task_id") or "")
        if not task_id:
            errors.append(f"row {idx}: task_id not found for run_id={run_id}")
            continue

        try:
            scores = {field: _parse_score(row, field) for field in SCORE_FIELDS}
        except ValueError as e:
            errors.append(f"row {idx}: {e}")
            continue

        note = str(row.get("note", "")).strip()
        rubric_version = str(row.get("rubric_version", "")).strip() or "human_v1"
        ev = manual_evaluation(
            task_id=task_id,
            run_id=run_id,
            rubric_version=rubric_version,
            details={"note": note} if note else {},
            **scores,
        )
        store.append_evaluation(ev.to_dict())
        existing_human_run_ids.add(run_id)
        imported += 1

    return {
        "sheet_path": str(sheet_path),
        "rows_total": len(rows),
        "imported": imported,
        "skipped": skipped,
        "errors": errors,
    }
