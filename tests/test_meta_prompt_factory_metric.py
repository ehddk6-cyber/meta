import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from metrics import build_metric


class TestMetaPromptMetric(unittest.TestCase):
    def setUp(self):
        self.metric = build_metric()

    def test_high_score_for_structured_prompt(self):
        pred = SimpleNamespace(
            output=SimpleNamespace(
                optimized_system_prompt=(
                    "MISSION: ...\n"
                    "INPUT PROTOCOL: ...\n"
                    "RULES: no invention, DATA boundary, constraint binding\n"
                    "PROCEDURE: ...\n"
                    "SELF-CHECK: ...\n"
                    "OUTPUT FORMAT: ...\n"
                    "NEEDS_VERIFICATION when unknown\n"
                    "FAIL-FAST fallback policy ...\n"
                ),
                reasoning="이 프롬프트는 제약 준수, 안전 경계, 검증 루프를 포함해 운영 안정성이 높습니다. " * 3,
            )
        )
        score = self.metric(None, pred)
        self.assertGreaterEqual(score, 0.75)

    def test_low_score_for_short_placeholder_prompt(self):
        pred = SimpleNamespace(
            output=SimpleNamespace(
                optimized_system_prompt="헤드라인: {headlines}",
                reasoning="짧은 이유",
            )
        )
        score = self.metric(None, pred)
        self.assertLess(score, 0.5)

    def test_medium_score_when_sections_missing(self):
        pred = SimpleNamespace(
            output=SimpleNamespace(
                optimized_system_prompt="ROLE: helper\nOUTPUT FORMAT: text",
                reasoning="이유는 있음",
            )
        )
        score = self.metric(None, pred)
        self.assertGreater(score, 0.1)
        self.assertLess(score, 0.8)


if __name__ == "__main__":
    unittest.main()

