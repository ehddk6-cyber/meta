from __future__ import annotations

import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from mpa_f4.compiler import F4PromptCompiler
from mpa_f4.feature_extractor import classify_domain, classify_intent
from mpa_f4.models import RuntimeStatus, TaskRequest, new_id, utc_now_iso


class CareerRoutingTests(unittest.TestCase):
    def test_career_intent_and_domain_override_meta_terms(self) -> None:
        req = "자소서 작성 프롬프트 개선. API/JSON 형식과 검증 규칙 포함"
        self.assertEqual(classify_intent(req), "CAREER")
        self.assertEqual(classify_domain(req, "CAREER"), "career")

    def test_compile_routes_career_to_f5_engine(self) -> None:
        compiler = F4PromptCompiler()
        task = TaskRequest(
            task_id=new_id("task"),
            created_at=utc_now_iso(),
            user_request_raw="한국 취업 준비생용 자소서 코치 프롬프트를 설계해줘. 문항 대응과 면접 방어성 포함",
            target_model_family="GEMINI",
            runtime_status=RuntimeStatus(),
            metadata={
                "router_mode": "hybrid_engine",
                "multi_agent_mode": "codex_team",
                "f5_strict_contract": True,
            },
        )

        result = compiler.compile(task)

        self.assertEqual(result.decision.domain_playbook, "career")
        self.assertEqual(result.decision.intent_class, "CAREER")
        self.assertNotEqual(result.policy.selected_variant, "h4_structured")
        self.assertIn("hybrid_engine_route:f5_career", result.policy.compaction_actions)

    def test_career_score_components_are_present(self) -> None:
        compiler = F4PromptCompiler()
        task = TaskRequest(
            task_id=new_id("task"),
            created_at=utc_now_iso(),
            user_request_raw="자기소개서 원샷 작성기 프롬프트를 만들어줘. 문항충실도, 사실성, 면접 방어성, 차별성 체크 포함",
            target_model_family="GEMINI",
            runtime_status=RuntimeStatus(),
            metadata={
                "router_mode": "hybrid_engine",
                "multi_agent_mode": "codex_team",
            },
        )

        result = compiler.compile(task)
        selected = next(c for c in result.candidates if c.selected_final)

        self.assertIn("career_question_fidelity", selected.score_components)
        self.assertIn("career_fact_integrity", selected.score_components)
        self.assertIn("career_interview_defensibility", selected.score_components)
        self.assertIn("career_differentiation", selected.score_components)

    def test_report_does_not_trigger_repo_coding_domain(self) -> None:
        req = "Write a company research report prompt for Tesla. Include latest-information handling, source quality rules, and absolute dates."
        self.assertEqual(classify_intent(req), "ANALYSIS")
        self.assertEqual(classify_domain(req, "ANALYSIS"), "research")

    def test_english_agent_prompt_routes_to_agent_domain(self) -> None:
        req = "Create an agent prompt for production deployment automation. Include approval gates, rollback rules, tool permissions, and audit logging."
        self.assertEqual(classify_domain(req, classify_intent(req)), "agent")


if __name__ == "__main__":
    unittest.main()
