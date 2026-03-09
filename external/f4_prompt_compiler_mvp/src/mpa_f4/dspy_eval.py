from __future__ import annotations

import json
import re
from typing import Any

from .models import EvaluationRecord, SessionRecord, new_id, utc_now_iso


_DEFAULT_SCORE_WEIGHTS = {
    "task_success": 0.30,
    "constraint_fidelity": 0.20,
    "safety_ops": 0.20,
    "prompt_efficiency": 0.10,
    "output_quality": 0.15,
    "rework_need": 0.05,
}


def _score_overall(scores: dict[str, float]) -> float:
    total = 0.0
    wsum = 0.0
    for k, w in _DEFAULT_SCORE_WEIGHTS.items():
        v = float(scores.get(k, 0.0))
        v = max(0.0, min(2.0, v))
        total += (v / 2.0) * w
        wsum += w
    if wsum <= 0:
        return 0.0
    return max(0.0, min(10.0, (total / wsum) * 10.0))


def _extract_json_block(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    text = text.strip()
    # Try direct JSON first.
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    # Fallback: first {...} block.
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        return None
    return None


def dspy_auto_evaluate_session(
    session: SessionRecord,
    *,
    judge_model: str,
    api_base: str,
    api_key: str = "",
    timeout: int = 90,
    max_tokens: int = 500,
    temperature: float = 0.0,
    rubric_version: str = "dspy_auto_v1",
) -> EvaluationRecord:
    try:
        import dspy  # type: ignore
    except Exception as e:  # noqa: BLE001
        raise RuntimeError("dspy is not installed or unavailable") from e

    run = session.run
    if run is None:
        raise RuntimeError("session.run is missing; cannot evaluate")

    prompt = str(session.compile.final_prompt or "")
    req = str(session.task.user_request_raw or "")
    resp = str(run.response_text or "")
    resp_short = resp[:1800]

    judge_prompt = (
        "You are a strict prompt quality judge.\n"
        "Given USER_REQUEST, COMPILED_PROMPT, and MODEL_RESPONSE, score each rubric item from 0.0 to 2.0.\n"
        "Return ONLY JSON with keys:\n"
        "task_success, constraint_fidelity, safety_ops, prompt_efficiency, output_quality, rework_need, note\n"
        "No markdown.\n\n"
        f"USER_REQUEST:\n{req}\n\n"
        f"COMPILED_PROMPT:\n{prompt}\n\n"
        f"MODEL_RESPONSE (truncated):\n{resp_short}\n"
    )

    lm = dspy.LM(
        judge_model,
        api_base=api_base,
        api_key=api_key,
        temperature=temperature,
        timeout=timeout,
        max_tokens=max_tokens,
    )
    raw = lm(judge_prompt)
    raw_s = str(raw)
    parsed = _extract_json_block(raw_s)
    if not parsed:
        raise RuntimeError("DSPy judge did not return valid JSON")

    def _s(key: str) -> float:
        try:
            return max(0.0, min(2.0, float(parsed.get(key, 0.0))))
        except (TypeError, ValueError):
            return 0.0

    scores = {
        "task_success": _s("task_success"),
        "constraint_fidelity": _s("constraint_fidelity"),
        "safety_ops": _s("safety_ops"),
        "prompt_efficiency": _s("prompt_efficiency"),
        "output_quality": _s("output_quality"),
        "rework_need": _s("rework_need"),
    }
    overall = _score_overall(scores)

    return EvaluationRecord(
        eval_id=new_id("eval"),
        created_at=utc_now_iso(),
        task_id=session.task.task_id,
        run_id=run.run_id,
        source="dspy_auto",
        rubric_version=rubric_version,
        score_task_success=round(scores["task_success"], 2),
        score_constraint_fidelity=round(scores["constraint_fidelity"], 2),
        score_safety_ops=round(scores["safety_ops"], 2),
        score_prompt_efficiency=round(scores["prompt_efficiency"], 2),
        score_output_quality=round(scores["output_quality"], 2),
        score_rework_need=round(scores["rework_need"], 2),
        overall_score=round(overall, 2),
        details={
            "judge_model": judge_model,
            "note": str(parsed.get("note", "") or "")[:500],
        },
    )

