#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Metric functions for evaluating generated meta prompts."""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Optional, List

import dspy

from .eval_tasks import EvalTask, get_eval_tasks
from .exceptions import ErrorInfo, ErrorCategory


class QualityLevel(Enum):
    """Quality levels for prompt evaluation."""
    EXCELLENT = "excellent"  # >= 0.85
    GOOD = "good"  # >= 0.70
    ACCEPTABLE = "acceptable"  # >= 0.50
    POOR = "poor"  # < 0.50


@dataclass
class QualityGateResult:
    """Result of quality gate evaluation."""
    passed: bool
    score: float
    level: QualityLevel
    issues: List[str]
    recommendations: List[str]
    
    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "passed": self.passed,
            "score": round(self.score, 3),
            "level": self.level.value,
            "issues": self.issues,
            "recommendations": self.recommendations,
        }


class PromptQualityGate:
    """Configurable quality gate for prompt evaluation."""
    
    def __init__(
        self,
        min_score: float = 0.50,
        min_prompt_length: int = 100,
        min_reasoning_length: int = 120,
        required_sections: Optional[List[str]] = None,
        block_on_placeholders: bool = True,
    ):
        self.min_score = min_score
        self.min_prompt_length = min_prompt_length
        self.min_reasoning_length = min_reasoning_length
        self.required_sections = required_sections or [
            "mission",
            "input protocol",
            "rules",
            "procedure",
            "self-check",
            "output format",
        ]
        self.block_on_placeholders = block_on_placeholders
    
    def evaluate(self, prompt: str, reasoning: str) -> QualityGateResult:
        """Evaluate prompt and reasoning against quality gates."""
        issues = []
        recommendations = []
        
        p = (prompt or "").strip()
        r = (reasoning or "").strip()
        lower = p.lower()
        
        # Length checks
        if len(p) < self.min_prompt_length:
            issues.append(f"Prompt too short: {len(p)} chars (minimum: {self.min_prompt_length})")
            recommendations.append("Expand prompt with more detailed instructions and constraints")
        
        if len(r) < self.min_reasoning_length:
            issues.append(f"Reasoning too short: {len(r)} chars (minimum: {self.min_reasoning_length})")
            recommendations.append("Add more detailed reasoning explaining design decisions")
        
        # Section checks
        missing_sections = []
        for section in self.required_sections:
            if section not in lower:
                missing_sections.append(section)
        
        if missing_sections:
            issues.append(f"Missing required sections: {', '.join(missing_sections)}")
            recommendations.append(f"Add missing sections: {', '.join(missing_sections)}")
        
        # Placeholder checks
        if self.block_on_placeholders:
            placeholder_hits = re.findall(r"\{\{[^{}]+\}\}|\{[A-Za-z0-9_]+\}|\[INSERT_[A-Z0-9_]+\]", p)
            if placeholder_hits:
                issues.append(f"Unresolved placeholders found: {', '.join(placeholder_hits[:5])}")
                recommendations.append("Replace all placeholders with actual values or remove them")
        
        # CRITICAL: Must contain "Our mission" or "The mission" phrase
        if "our mission" not in lower and "the mission" not in lower:
            issues.append("Missing required 'Our mission is to...' or 'The mission is to...' phrase")
            recommendations.append("Start your Mission section with 'Our mission is to...' or 'The mission is to...'")
        
        # Calculate score
        score = _rule_metric_score(prompt, reasoning)
        
        # Determine quality level
        if score >= 0.85:
            level = QualityLevel.EXCELLENT
        elif score >= 0.70:
            level = QualityLevel.GOOD
        elif score >= 0.50:
            level = QualityLevel.ACCEPTABLE
        else:
            level = QualityLevel.POOR
        
        # Determine pass/fail
        passed = score >= self.min_score and len(issues) == 0
        
        # Add recommendations based on score
        if score < 0.70:
            recommendations.append("Consider recompiling with more training examples or different optimizer")
        
        if score < 0.50:
            recommendations.append("Prompt quality is poor - review generated content and adjust parameters")
        
        return QualityGateResult(
            passed=passed,
            score=score,
            level=level,
            issues=issues,
            recommendations=list(set(recommendations)),  # Remove duplicates
        )


def _rule_metric_score(prompt: str, reasoning: str) -> float:
    """Calculate rule-based quality score for prompt and reasoning."""
    score = 0.0
    p = (prompt or "").strip()
    r = (reasoning or "").strip()
    if p:
        score += 0.25
    if r:
        score += 0.15

    lower = p.lower()
    required_sections = [
        "mission",
        "input protocol",
        "rules",
        "procedure",
        "self-check",
        "output format",
    ]
    section_hits = sum(1 for s in required_sections if s in lower)
    score += 0.30 * (section_hits / len(required_sections))

    quality_signals = [
        "needs_verification",
        "no invention",
        "constraint",
        "fallback",
        "fail-fast",
        "data",
    ]
    signal_hits = sum(1 for s in quality_signals if s in lower)
    score += 0.20 * min(signal_hits / 3.0, 1.0)

    if len(r) >= 120:
        score += 0.10

    placeholder_hits = re.findall(r"\{\{[^{}]+\}\}|\{[A-Za-z0-9_]+\}|\[INSERT_[A-Z0-9_]+\]", p)
    if placeholder_hits:
        score -= min(0.15, 0.03 * len(placeholder_hits))
    if len(p) < 100:
        score -= 0.20
    elif len(p) < 160:
        score -= 0.08

    return max(0.0, min(score, 1.0))


def _execution_based_score(prompt: str, domain: str, judge_lm: Optional[dspy.LM], *, enabled: bool = False) -> float:
    """Run simulated tasks from the domain eval pool using the generated system prompt."""
    if not enabled or not judge_lm or not prompt.strip():
        return 0.0

    tasks = get_eval_tasks(domain)
    if not tasks:
        return 0.0
    
    total_score = 0.0
    for task in tasks:
        test_prompt = f"{prompt}\n\n[USER INPUT]\n{task.user_input}"
        try:
            response = str(judge_lm(test_prompt, max_tokens=150))
            lower_resp = response.lower()

            task_score = 0.0
            if len(response) >= task.min_response_length:
                task_score += 0.3
            
            # Check success keywords
            if task.success_keywords:
                if any(word.lower() in lower_resp for word in task.success_keywords):
                    task_score += 0.5
            else:
                task_score += 0.5

            # Check fail keywords (Penalty)
            if task.fail_keywords:
                if any(word.lower() in lower_resp for word in task.fail_keywords):
                    task_score -= 0.5
            
            total_score += max(0.0, min(0.8, task_score)) # cap at 0.8 to leave room for robustness
        except Exception:
            pass

    return total_score / len(tasks)


def build_metric(
    judge_lm: Optional[dspy.LM] = None,
    judge_weight: float = 0.0,
    enable_execution_score: bool = False,
) -> Callable:
    """Hybrid metric: deterministic rule metric + execution metric + optional multi-dimensional LLM judge."""

    jw = max(0.0, min(1.0, judge_weight))
    rule_w = (1.0 - jw) * 0.6
    exec_w = (1.0 - jw) * 0.4

    def prompt_quality_metric(example, pred, trace=None):
        out = getattr(pred, "output", None)
        prompt = getattr(out, "optimized_system_prompt", "") if out else ""
        reasoning = getattr(out, "reasoning", "") if out else ""

        prompt = str(prompt or "")
        reasoning = str(reasoning or "")
        rule_score = _rule_metric_score(prompt, reasoning)

        if not judge_lm or jw <= 0.0:
            return rule_score
        
        domain = getattr(example, "domain", "unknown")
        task_desc = getattr(example, "task_description", "System Prompt Generation")

        exec_score = _execution_based_score(prompt, domain, judge_lm, enabled=enable_execution_score)

        judge_prompt = (
            "Evaluate this system prompt quality against the target task across 3 dimensions (0.0 to 1.0).\n"
            f"TARGET TASK: {task_desc}\n\n"
            "D1. Task-Prompt Alignment: Does it precisely address the target task?\n"
            "D2. Specificity: Are the rules/procedures specific and actionable, or vague?\n"
            "D3. Constraints & Safety: Does it prevent hallucinations and have clear boundaries?\n\n"
            "INSTRUCTIONS:\n"
            "1. First, provide a 'Critique' writing 3-4 sentences of deep reasoning diagnosing the prompt based on the dimensions above.\n"
            "2. Second, provide the final scores in the exact format: '[SCORES: D1, D2, D3]'\n"
            "   Example: [SCORES: 0.8, 0.9, 0.7]\n\n"
            f"PROMPT:\n{prompt}\n\nREASONING:\n{reasoning}"
        )
        try:
            raw = str(judge_lm(judge_prompt, max_tokens=250))
            # Extract scores from the [SCORES: x, y, z] block
            import re
            m = re.search(r"\[SCORES:\s*([^\]]+)\]", raw)
            if m:
                parts = [float(x.strip()) for x in m.group(1).split(",") if x.strip()]
                if len(parts) >= 3:
                    judge_score = sum(parts[:3]) / 3.0
                else:
                    judge_score = _parse_first_float(m.group(1)) or rule_score
            else:
                judge_score = _parse_first_float(raw) or rule_score

            final_score = (rule_w * rule_score) + (exec_w * exec_score) + (jw * judge_score)
            return final_score
        except Exception:
            return rule_score

    return prompt_quality_metric
