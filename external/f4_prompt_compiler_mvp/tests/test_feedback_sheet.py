from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from mpa_f4.evaluator import manual_evaluation  # noqa: E402
from mpa_f4.feedback_sheet import export_feedback_sheet, import_feedback_sheet  # noqa: E402
from mpa_f4.storage import LogStore  # noqa: E402


def _session(run_id: str, task_id: str, session_id: str) -> dict:
    return {
        "session_id": session_id,
        "created_at": "2026-02-25T00:00:00+00:00",
        "task": {
            "task_id": task_id,
            "target_vendor": "mock",
            "target_model": "mock-echo",
            "user_request_raw": f"request for {run_id}",
        },
        "compile": {
            "policy": {
                "policy_source": "mixed",
                "model_overlay": "GPT",
                "domain_playbook": "research",
                "selected_variant": "robust",
            }
        },
        "run": {
            "run_id": run_id,
            "status": "success",
        },
        "evaluations": [
            {
                "source": "auto",
                "overall_score": 9.5,
            }
        ],
    }


class FeedbackSheetTests(unittest.TestCase):
    def test_export_excludes_runs_with_existing_human_eval(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = LogStore(root)
            store.append_session(_session("run_a", "task_a", "sess_a"))
            store.append_session(_session("run_b", "task_b", "sess_b"))
            store.append_evaluation(
                manual_evaluation(
                    task_id="task_a",
                    run_id="run_a",
                    score_task_success=2,
                    score_constraint_fidelity=2,
                    score_safety_ops=2,
                    score_prompt_efficiency=1.5,
                    score_output_quality=1.5,
                    score_rework_need=1.5,
                ).to_dict()
            )

            out_csv = root / "feedback_sheet.csv"
            result = export_feedback_sheet(log_dir=root, out_path=out_csv, limit=None, include_human=False)

            self.assertEqual(result["rows"], 1)
            with out_csv.open("r", encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["run_id"], "run_b")

    def test_import_csv_adds_human_eval_and_skips_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = LogStore(root)
            store.append_session(_session("run_x", "task_x", "sess_x"))

            sheet = root / "filled_feedback.csv"
            with sheet.open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=[
                        "action",
                        "run_id",
                        "task_id",
                        "rubric_version",
                        "score_task_success",
                        "score_constraint_fidelity",
                        "score_safety_ops",
                        "score_prompt_efficiency",
                        "score_output_quality",
                        "score_rework_need",
                        "note",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "action": "rate",
                        "run_id": "run_x",
                        "task_id": "",
                        "rubric_version": "human_v1",
                        "score_task_success": "2",
                        "score_constraint_fidelity": "1.5",
                        "score_safety_ops": "2",
                        "score_prompt_efficiency": "1.0",
                        "score_output_quality": "1.5",
                        "score_rework_need": "1.0",
                        "note": "test import",
                    }
                )

            result1 = import_feedback_sheet(log_dir=root, sheet_path=sheet)
            self.assertEqual(result1["imported"], 1)
            self.assertEqual(result1["skipped"], 0)
            self.assertEqual(result1["errors"], [])

            evals = store.list_evaluations()
            self.assertEqual(len(evals), 1)
            self.assertEqual(evals[0]["source"], "human")
            self.assertEqual(evals[0]["run_id"], "run_x")
            self.assertEqual((evals[0].get("details") or {}).get("note"), "test import")

            result2 = import_feedback_sheet(log_dir=root, sheet_path=sheet)
            self.assertEqual(result2["imported"], 0)
            self.assertEqual(result2["skipped"], 1)

    def test_import_jsonl_rejects_out_of_range_score(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = LogStore(root)
            store.append_session(_session("run_y", "task_y", "sess_y"))

            sheet = root / "bad_feedback.jsonl"
            sheet.write_text(
                json.dumps(
                    {
                        "run_id": "run_y",
                        "score_task_success": 3,
                        "score_constraint_fidelity": 2,
                        "score_safety_ops": 2,
                        "score_prompt_efficiency": 2,
                        "score_output_quality": 2,
                        "score_rework_need": 2,
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )

            result = import_feedback_sheet(log_dir=root, sheet_path=sheet)
            self.assertEqual(result["imported"], 0)
            self.assertEqual(len(result["errors"]), 1)
            self.assertIn("out of range", result["errors"][0])


if __name__ == "__main__":
    unittest.main()
