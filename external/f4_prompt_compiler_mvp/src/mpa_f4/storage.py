from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Iterable


def append_jsonl(path: Path, obj: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        # Keep the CLI usable even if stats/log metadata files are manually edited or truncated.
        print(f"[warn] Failed to read JSON file '{path}': {e}. Using default.", file=sys.stderr)
        return default


class LogStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.sessions_path = root / "sessions.jsonl"
        self.evals_path = root / "evaluations.jsonl"
        self.policy_stats_path = root / "policy_stats.json"
        self.golden_memory_path = root / "golden_memory.jsonl"

    def append_session(self, session_obj: dict[str, Any]) -> None:
        append_jsonl(self.sessions_path, session_obj)

    def list_sessions(self) -> list[dict[str, Any]]:
        return read_jsonl(self.sessions_path)

    def append_evaluation(self, eval_obj: dict[str, Any]) -> None:
        append_jsonl(self.evals_path, eval_obj)

    def list_evaluations(self) -> list[dict[str, Any]]:
        return read_jsonl(self.evals_path)

    def save_policy_stats(self, stats: dict[str, Any]) -> None:
        write_json(self.policy_stats_path, stats)

    def load_policy_stats(self) -> dict[str, Any]:
        return read_json(self.policy_stats_path, default={})

    def load_case_memory(
        self,
        *,
        max_items: int = 64,
        min_overall_score: float = 8.5,
        manual_only: bool = True,
        include_golden: bool = True,
    ) -> list[dict[str, Any]]:
        """Build a lightweight case-memory table from session/eval logs.

        Intended for prompt-compilation hints (not raw training). Keeps only
        high-scoring successful runs with usable response text.
        """
        sessions = self.list_sessions()
        evals = self.list_evaluations()

        evals_by_run: dict[str, list[dict[str, Any]]] = {}
        for ev in evals:
            run_id = str(ev.get("run_id", "") or "")
            if not run_id:
                continue
            evals_by_run.setdefault(run_id, []).append(ev)

        def _pick_eval(run_id: str, session_obj: dict[str, Any]) -> dict[str, Any] | None:
            candidates = list(evals_by_run.get(run_id, []))
            if not candidates:
                candidates = list(session_obj.get("evaluations", []) or [])
            if not candidates:
                return None
            human = [e for e in candidates if e.get("source") == "human"]
            auto = [e for e in candidates if e.get("source") == "auto"]
            return (human or auto or candidates)[-1]

        out: list[dict[str, Any]] = []
        for sess in sessions:
            run = sess.get("run") or {}
            compile_obj = sess.get("compile") or {}
            task = sess.get("task") or {}
            if not run or run.get("status") != "success":
                continue
            if manual_only and run.get("provider") != "manual":
                continue

            run_id = str(run.get("run_id", "") or "")
            response_text = str(run.get("response_text", "") or "").strip()
            if not run_id or not response_text:
                continue

            picked = _pick_eval(run_id, sess)
            if not picked:
                continue
            try:
                overall = float(picked.get("overall_score", 0.0))
            except (TypeError, ValueError):
                overall = 0.0
            if overall < min_overall_score:
                continue

            decision = (compile_obj.get("decision") or {})
            policy = (compile_obj.get("policy") or {})
            out.append(
                {
                    "session_id": sess.get("session_id"),
                    "run_id": run_id,
                    "created_at": sess.get("created_at"),
                    "request": task.get("user_request_raw", ""),
                    "target_model_family": task.get("target_model_family", "GENERAL"),
                    "target_vendor": task.get("target_vendor", ""),
                    "target_model": task.get("target_model", ""),
                    "response_text": response_text,
                    "evaluation_source": picked.get("source", "auto"),
                    "overall_score": overall,
                    "intent_class": decision.get("intent_class", "OTHER"),
                    "domain_playbook": decision.get("domain_playbook", "general"),
                    "model_overlay": policy.get("model_overlay", "GENERAL"),
                    "selected_variant": policy.get("selected_variant", "minimal"),
                    "active_addendums": list(policy.get("active_addendums", []) or []),
                }
            )

        out.sort(
            key=lambda x: (
                float(x.get("overall_score", 0.0)),
                1 if x.get("evaluation_source") == "human" else 0,
                str(x.get("created_at") or ""),
            ),
            reverse=True,
        )
        if include_golden:
            out.extend(self.list_golden_memory())
            out.sort(
                key=lambda x: (
                    float(x.get("overall_score", 0.0)),
                    1 if x.get("evaluation_source") in {"golden", "human"} else 0,
                    str(x.get("created_at") or ""),
                ),
                reverse=True,
            )
        return out[: max(0, int(max_items))]

    def append_golden_memory(self, obj: dict[str, Any]) -> None:
        append_jsonl(self.golden_memory_path, obj)

    def list_golden_memory(self) -> list[dict[str, Any]]:
        return read_jsonl(self.golden_memory_path)

    def import_golden_jsonl(
        self,
        source_path: Path,
        *,
        default_score: float = 9.8,
        evaluation_source: str = "golden",
    ) -> dict[str, Any]:
        rows = read_jsonl(source_path)
        imported = 0
        skipped = 0
        errors: list[str] = []
        for idx, row in enumerate(rows, start=1):
            if not isinstance(row, dict):
                skipped += 1
                errors.append(f"line {idx}: not an object")
                continue
            request = str(row.get("request", "") or "").strip()
            response_text = str(
                row.get("response_text", "")
                or row.get("gold_prompt", "")
                or row.get("prompt", "")
            ).strip()
            domain = str(row.get("domain_playbook", "") or row.get("domain", "") or "general").strip() or "general"
            overlay = str(row.get("model_overlay", "") or row.get("target_model_family", "") or "GENERAL").strip() or "GENERAL"
            intent = str(row.get("intent_class", "") or "OTHER").strip() or "OTHER"
            if not request or not response_text:
                skipped += 1
                errors.append(f"line {idx}: missing request/response_text")
                continue
            try:
                score = float(row.get("overall_score", default_score))
            except (TypeError, ValueError):
                score = float(default_score)
            out = {
                "session_id": row.get("session_id"),
                "run_id": row.get("run_id") or f"golden_{idx}",
                "created_at": row.get("created_at"),
                "request": request,
                "target_model_family": str(row.get("target_model_family", "GENERAL") or "GENERAL"),
                "target_vendor": str(row.get("target_vendor", "golden") or "golden"),
                "target_model": str(row.get("target_model", "golden_reference") or "golden_reference"),
                "response_text": response_text,
                "evaluation_source": str(row.get("evaluation_source", evaluation_source) or evaluation_source),
                "overall_score": score,
                "intent_class": intent,
                "domain_playbook": domain,
                "model_overlay": overlay,
                "selected_variant": str(row.get("selected_variant", "golden") or "golden"),
                "active_addendums": list(row.get("active_addendums", []) or []),
                "tags": list(row.get("tags", []) or []),
            }
            self.append_golden_memory(out)
            imported += 1
        return {
            "source_path": str(source_path),
            "imported": imported,
            "skipped": skipped,
            "errors": errors,
        }

    def iter_all(self) -> Iterable[dict[str, Any]]:
        return self.list_sessions()
