#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Meta prompt execution and testing logic separated from CLI."""

from datetime import datetime
from pathlib import Path

import dspy
from .exceptions import safe_execute, ErrorCategory, MetaPromptException

try:
    from .registry import ArtifactRecord, PromptRegistry
    from .metrics import _rule_metric_score
except ImportError:
    from registry import ArtifactRecord, PromptRegistry
    from metrics import _rule_metric_score


class MetaPromptExecutor:
    """Handles execution and registration of compiled prompts."""

    def __init__(self, args):
        self.args = args

    def test_and_register(self, compiled_path: Path):
        """Test compiled program and register in registry with error handling."""
        # Check file existence
        if not compiled_path.exists():
            raise FileNotFoundError(f"Compiled artifact not found: {compiled_path}")

        # Load compiled program safely
        result, error = safe_execute(dspy.Program.load, str(compiled_path))
        if error:
            if error.category == ErrorCategory.TRANSIENT:
                print(f"⚠️ Failed to load artifact: {error.message}")
                raise MetaPromptException(error)
            else:
                raise

        compiled = result
        eval_score = None

        # Test if enabled
        if not self.args.skip_test:
            eval_score = self._run_test(compiled)

        # Register
        self._register_artifact(compiled_path, eval_score)

    def _run_test(self, compiled):
        """Run sample test on compiled program."""
        print("\n🧪 샘플 테스트 실행")

        test_result = compiled(
            task_description="유튜브 영상 스크립트 자동 생성 에이전트. 시청자 유지율 극대화",
            domain="content_creation",
        )
        out = getattr(test_result, "output", None)
        prompt = getattr(out, "optimized_system_prompt", "") if out else ""
        reasoning = getattr(out, "reasoning", "") if out else ""

        print("\n=== optimized_system_prompt ===\n")
        print(prompt)
        print("\n=== reasoning ===\n")
        print(reasoning)

        eval_score = _rule_metric_score(str(prompt), str(reasoning))
        print(f"\nℹ️ quick_rule_metric={eval_score:.3f}")

        return eval_score

    def _register_artifact(self, compiled_path: Path, eval_score=None):
        """Register compiled artifact in registry."""
        registry = PromptRegistry(str(compiled_path.parent))

        # Re-calculate train/dev sizes from filter state if needed
        # For simplicity, using args values
        train_size = self.args.train_limit
        dev_size = int(self.args.train_limit * self.args.dev_ratio)

        registry.add(
            ArtifactRecord(
                artifact_path=str(compiled_path),
                optimizer=self.args.optimizer,
                train_size=train_size,
                dev_size=dev_size,
                metric_score=eval_score,
                used_model=self.args.model,
                created_at_utc=datetime.utcnow().isoformat(timespec="seconds") + "Z",
            )
        )
        print(f"🗂️ registry 업데이트: {compiled_path.parent / 'registry.json'}")
