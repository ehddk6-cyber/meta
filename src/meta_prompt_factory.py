#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI orchestrator for DSPy meta-prompt compilation."""

import argparse
import time
from datetime import datetime
from pathlib import Path

import dspy

try:
    from .signatures import MetaPromptGenerator
    from .metrics import _rule_metric_score, build_metric
    from .registry import ArtifactRecord, PromptRegistry
    from .lm_utils import make_lm, ollama_ready, uses_local_ollama, default_api_base, default_api_key, default_model, DEFAULT_ARTIFACTS_DIR
    from .optimizers import CompileConfig, build_optimizer, compile_once
    from .golden_examples import get_train_dev_split, trainset_stats
except ImportError:
    from signatures import MetaPromptGenerator
    from metrics import _rule_metric_score, build_metric
    from registry import ArtifactRecord, PromptRegistry
    from lm_utils import make_lm, ollama_ready, uses_local_ollama, default_api_base, default_api_key, default_model, DEFAULT_ARTIFACTS_DIR
    from optimizers import CompileConfig, build_optimizer, compile_once
    from golden_examples import get_train_dev_split, trainset_stats

# Re-export for backward compatibility
__all__ = [
    "MetaPromptGenerator", "ArtifactRecord", "PromptRegistry",
    "_rule_metric_score", "build_metric", "make_lm",
    "build_optimizer", "compile_once", "CompileConfig",
]


def parse_args():
    p = argparse.ArgumentParser(description="Compile a DSPy meta-prompt generator")
    p.add_argument("--model", default=default_model())
    p.add_argument("--api-base", default=default_api_base())
    p.add_argument("--api-key", default=default_api_key())
    p.add_argument("--temperature", type=float, default=0.0)
    p.add_argument("--lm-timeout", type=int, default=120)
    p.add_argument("--lm-max-tokens", type=int, default=800)
    p.add_argument("--compile-retries", type=int, default=2)

    p.add_argument("--optimizer", default="mipro", choices=["mipro", "gepa", "bt"])
    p.add_argument("--train-limit", type=int, default=40)
    p.add_argument("--dev-ratio", type=float, default=0.25)
    p.add_argument("--seed", type=int, default=42)

    p.add_argument("--auto", default="light", choices=["none", "light", "medium", "heavy"])
    p.add_argument("--num-candidates", type=int, default=10)
    p.add_argument("--num-trials", type=int, default=None)
    p.add_argument("--max-bootstrapped-demos", type=int, default=5)
    p.add_argument("--max-labeled-demos", type=int, default=20)
    p.add_argument("--num-threads", type=int, default=4)
    p.add_argument("--max-errors", type=int, default=10)

    p.add_argument("--reflection-model", default="")
    p.add_argument("--reflection-temperature", type=float, default=0.7)
    p.add_argument("--reflection-minibatch-size", type=int, default=3)
    p.add_argument("--gepa-max-full-evals", type=int, default=None)
    p.add_argument("--gepa-max-metric-calls", type=int, default=None)

    p.add_argument("--bt-strategy", default="p -> w -> p")
    p.add_argument("--bt-valset-ratio", type=float, default=0.1)

    p.add_argument("--enable-judge", action="store_true")
    p.add_argument("--judge-model", default="")
    p.add_argument("--judge-weight", type=float, default=0.35)
    p.add_argument("--enable-execution-score", action="store_true", help="Enable execution-based metric (extra LLM calls)")

    p.add_argument("--multi-stage", action="store_true", help="Use Generate->Critique->Refine 3-stage pipeline instead of single-pass")
    p.add_argument("--filter-golden", action="store_true", help="Filter out low-quality golden examples before training using the metric")

    # Quality Gate options
    p.add_argument("--quality-min-score", type=float, default=0.70, help="Minimum quality score threshold (default: 0.70 - 강화됨)")
    p.add_argument("--quality-min-prompt-len", type=int, default=150, help="Minimum prompt length (default: 150 - 강화됨)")
    p.add_argument("--quality-min-reasoning-len", type=int, default=150, help="Minimum reasoning length (default: 150 - 강화됨)")
    p.add_argument("--quality-block-placeholders", action="store_true", default=True, help="Block prompts with unresolved placeholders (default: True)")
    p.add_argument("--quality-strict", action="store_true", default=True, help="Fail compilation if quality gate fails (default: True - 강화됨)")
    p.add_argument("--quality-must-contain-mission", action="store_true", default=True, help="Require 'Our mission' or 'The mission' phrase (default: True)")

    p.add_argument("--agentic", action="store_true", help="Create prompts specifically for Tool-Use Agents (ReAct format)")
    p.add_argument("--tools-description", default="", help="Description of available tools for Agentic mode")

    p.add_argument("--output", default=str(Path(DEFAULT_ARTIFACTS_DIR) / "my_meta_generator_40examples.json"))
    p.add_argument("--skip-test", action="store_true")
    return p.parse_args()


def main():
    """CLI orchestrator - Main entry point orchestrates all components."""
    args = parse_args()

    # Initialize and configure components
    compiler = MetaPromptCompiler(args)
    executor = MetaPromptExecutor(args)

    # Run compilation
    compiled_path = compiler.compile()

    # Test and register
    executor.test_and_register(compiled_path)

    return compiled_path


if __name__ == "__main__":
    main()
