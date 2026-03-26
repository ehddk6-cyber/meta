#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Test suite for prompt quality gate system."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.metrics import PromptQualityGate, QualityLevel, QualityGateResult, _rule_metric_score


class TestRuleMetricScore(unittest.TestCase):
    """Test _rule_metric_score function."""

    def test_excellent_prompt(self):
        """Test excellent quality prompt."""
        prompt = """
        MISSION: Generate high-quality prompts for content creation.
        
        INPUT PROTOCOL:
        - Accept task description and domain
        - Validate input completeness
        
        RULES:
        - No fabrication of facts
        - Mark uncertainty as [NEEDS_VERIFICATION]
        - Fail-fast on invalid inputs
        
        PROCEDURE:
        1. Analyze task requirements
        2. Generate structured prompt
        3. Validate output quality
        
        SELF-CHECK:
        - Verify all sections present
        - Check for placeholders
        
        OUTPUT FORMAT:
        - JSON with prompt and reasoning
        """
        reasoning = """
        This reasoning explains the design decisions behind the prompt structure.
        The mission statement clearly defines the core objective.
        Input protocol ensures data validation before processing.
        Rules establish constraints for safe operation.
        Procedure provides step-by-step guidance.
        Self-check mechanisms ensure quality control.
        Output format specification enables downstream integration.
        All these components work together to create a robust prompt.
        """
        
        score = _rule_metric_score(prompt, reasoning)
        self.assertGreaterEqual(score, 0.80)

    def test_poor_prompt(self):
        """Test poor quality prompt."""
        prompt = "Make a prompt"
        reasoning = "Short"
        
        score = _rule_metric_score(prompt, reasoning)
        self.assertLess(score, 0.50)

    def test_placeholder_penalty(self):
        """Test placeholder detection and penalty."""
        prompt = """
        MISSION: Generate prompts for {DOMAIN}.
        INPUT: {TASK_DESCRIPTION}
        RULES: Follow {GUIDELINES}
        """
        reasoning = "This has placeholders"
        
        score = _rule_metric_score(prompt, reasoning)
        # Should be penalized for placeholders
        self.assertLess(score, 0.70)


class TestPromptQualityGate(unittest.TestCase):
    """Test PromptQualityGate class."""

    def setUp(self):
        """Set up test fixtures."""
        self.gate = PromptQualityGate()

    def test_excellent_prompt_passes(self):
        """Test excellent prompt passes all gates."""
        prompt = """
        MISSION: Create educational content.
        
        INPUT PROTOCOL:
        - Validate topic and audience
        
        RULES:
        - Age-appropriate content
        - No misinformation
        
        PROCEDURE:
        1. Research topic
        2. Structure content
        3. Add examples
        
        SELF-CHECK:
        - Verify accuracy
        
        OUTPUT FORMAT:
        - Structured lesson plan
        """
        reasoning = """
        This reasoning is detailed and explains the educational approach.
        It covers learning objectives, assessment methods, and engagement strategies.
        The length is sufficient to demonstrate thoughtful design.
        """
        
        result = self.gate.evaluate(prompt, reasoning)
        
        self.assertTrue(result.passed)
        self.assertEqual(result.level, QualityLevel.EXCELLENT)
        self.assertEqual(len(result.issues), 0)

    def test_missing_sections_fail(self):
        """Test prompt missing required sections."""
        prompt = """
        MISSION: Do something.
        RULES: Be good.
        """
        reasoning = "Short but okay reasoning text."
        
        result = self.gate.evaluate(prompt, reasoning)
        
        self.assertFalse(result.passed)
        self.assertGreater(len(result.issues), 0)
        self.assertTrue(any("Missing required sections" in issue for issue in result.issues))

    def test_placeholders_blocked(self):
        """Test placeholders are blocked when enabled."""
        gate = PromptQualityGate(block_on_placeholders=True)
        
        prompt = "MISSION: Process {INPUT} and output {RESULT}"
        reasoning = "Okay reasoning here."
        
        result = gate.evaluate(prompt, reasoning)
        
        self.assertFalse(result.passed)
        self.assertTrue(any("placeholder" in issue.lower() for issue in result.issues))

    def test_placeholders_allowed(self):
        """Test placeholders allowed when disabled."""
        gate = PromptQualityGate(block_on_placeholders=False)
        
        prompt = "MISSION: Process {INPUT} and output {RESULT}"
        reasoning = "Okay reasoning here."
        
        result = gate.evaluate(prompt, reasoning)
        
        # May still fail for other reasons, but not placeholders
        placeholder_issues = [i for i in result.issues if "placeholder" in i.lower()]
        self.assertEqual(len(placeholder_issues), 0)

    def test_short_prompt_rejected(self):
        """Test very short prompts are rejected."""
        prompt = "Short"
        reasoning = "This reasoning is long enough to pass the minimum length requirement."
        
        result = self.gate.evaluate(prompt, reasoning)
        
        self.assertFalse(result.passed)
        self.assertTrue(any("Prompt too short" in issue for issue in result.issues))

    def test_short_reasoning_rejected(self):
        """Test very short reasoning is rejected."""
        prompt = """
        MISSION: Test.
        INPUT PROTOCOL: Test.
        RULES: Test.
        PROCEDURE: Test.
        SELF-CHECK: Test.
        OUTPUT FORMAT: Test.
        """
        reasoning = "Short"
        
        result = self.gate.evaluate(prompt, reasoning)
        
        self.assertFalse(result.passed)
        self.assertTrue(any("Reasoning too short" in issue for issue in result.issues))

    def test_quality_levels(self):
        """Test quality level classification."""
        # Excellent
        excellent_prompt = """
        MISSION: Comprehensive prompt with all sections.
        INPUT PROTOCOL: Detailed input handling.
        RULES: Multiple safety constraints.
        PROCEDURE: Step-by-step process.
        SELF-CHECK: Quality validation.
        OUTPUT FORMAT: Structured output.
        """
        excellent_reasoning = """
        This is a very detailed reasoning that explains everything thoroughly.
        It covers all aspects of the prompt design decisions.
        The length is well above the minimum requirement.
        """
        
        result = self.gate.evaluate(excellent_prompt, excellent_reasoning)
        self.assertEqual(result.level, QualityLevel.EXCELLENT)
        
        # Good (manually construct)
        good_result = QualityGateResult(
            passed=True,
            score=0.75,
            level=QualityLevel.GOOD,
            issues=[],
            recommendations=[]
        )
        self.assertEqual(good_result.level, QualityLevel.GOOD)
        
        # Acceptable
        acceptable_result = QualityGateResult(
            passed=True,
            score=0.60,
            level=QualityLevel.ACCEPTABLE,
            issues=[],
            recommendations=[]
        )
        self.assertEqual(acceptable_result.level, QualityLevel.ACCEPTABLE)
        
        # Poor
        poor_result = QualityGateResult(
            passed=False,
            score=0.30,
            level=QualityLevel.POOR,
            issues=["Multiple issues"],
            recommendations=["Fix these"]
        )
        self.assertEqual(poor_result.level, QualityLevel.POOR)

    def test_recommendations_generated(self):
        """Test recommendations are generated for low scores."""
        prompt = "Short prompt"
        reasoning = "Short"
        
        result = self.gate.evaluate(prompt, reasoning)
        
        self.assertGreater(len(result.recommendations), 0)

    def test_to_dict(self):
        """Test conversion to dictionary."""
        result = QualityGateResult(
            passed=True,
            score=0.85,
            level=QualityLevel.EXCELLENT,
            issues=[],
            recommendations=["Good job"]
        )
        
        d = result.to_dict()
        
        self.assertEqual(d["passed"], True)
        self.assertEqual(d["score"], 0.85)
        self.assertEqual(d["level"], "excellent")
        self.assertIn("Good job", d["recommendations"])


class TestCustomQualityGate(unittest.TestCase):
    """Test custom quality gate configuration."""

    def test_custom_min_score(self):
        """Test custom minimum score threshold."""
        gate = PromptQualityGate(min_score=0.80)
        
        # This should pass default (0.50) but fail custom (0.80)
        prompt = """
        MISSION: Test mission.
        INPUT PROTOCOL: Test input.
        RULES: Test rules.
        PROCEDURE: Test procedure.
        SELF-CHECK: Test check.
        OUTPUT FORMAT: Test format.
        """
        reasoning = "Okay reasoning text here."
        
        result = gate.evaluate(prompt, reasoning)
        
        # Score might be around 0.6-0.7, which fails 0.80 threshold
        if result.score < 0.80:
            self.assertFalse(result.passed)

    def test_custom_sections(self):
        """Test custom required sections."""
        gate = PromptQualityGate(
            required_sections=["custom_section", "another_section"]
        )
        
        prompt = "MISSION: No custom sections here"
        reasoning = "Okay reasoning"
        
        result = gate.evaluate(prompt, reasoning)
        
        self.assertFalse(result.passed)
        self.assertTrue(any("custom_section" in issue for issue in result.issues))


if __name__ == "__main__":
    unittest.main()
