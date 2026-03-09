#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

import dspy

try:
    from .golden_examples import get_train_dev_split
    from .inference_runner import InferenceConfig, InferenceResult, run_inference
    from .meta_prompt_factory import (
        ArtifactRecord,
        MetaPromptGenerator,
        PromptRegistry,
        _build_optimizer,
        _compile_once,
        _make_lm,
        _rule_metric_score,
        build_metric,
    )
except ImportError:
    from golden_examples import get_train_dev_split
    from inference_runner import InferenceConfig, InferenceResult, run_inference
    from meta_prompt_factory import (
        ArtifactRecord,
        MetaPromptGenerator,
        PromptRegistry,
        _build_optimizer,
        _compile_once,
        _make_lm,
        _rule_metric_score,
        build_metric,
    )


@dataclass
class EngineConfig:
    model: str = "gemini-3.1-flash-lite-preview"
    api_base: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    temperature: float = 0.0
    timeout: int = 120
    max_tokens: int = 800
    artifacts_dir: str = "/root/meta_prompt_factory_hub/artifacts"


class MetaPromptEngine:
    """Facade to compile and run compiled prompt generators."""

    def __init__(self, config: Optional[EngineConfig] = None):
        self.config = config or EngineConfig()
        self.registry = PromptRegistry(self.config.artifacts_dir)

    def compile(
        self,
        *,
        output_name: str,
        optimizer: str = "mipro",
        train_limit: int = 40,
        dev_ratio: float = 0.25,
        seed: int = 42,
        auto: str = "light",
        num_threads: int = 4,
        max_errors: int = 10,
        max_bootstrapped_demos: int = 5,
        max_labeled_demos: int = 20,
        num_candidates: int = 10,
        num_trials: Optional[int] = None,
        reflection_model: str = "",
        reflection_temperature: float = 0.7,
        reflection_minibatch_size: int = 3,
        bt_strategy: str = "p -> w -> p",
        bt_valset_ratio: float = 0.1,
        enable_judge: bool = False,
        judge_model: str = "",
        judge_weight: float = 0.35,
    ) -> str:
        lm = _make_lm(
            model=self.config.model,
            api_base=self.config.api_base,
            api_key=self.config.api_key,
            temperature=self.config.temperature,
            timeout=self.config.timeout,
            max_tokens=self.config.max_tokens,
        )
        dspy.configure(lm=lm)

        judge_lm = None
        if enable_judge:
            judge_lm = _make_lm(
                model=judge_model or self.config.model,
                api_base=self.config.api_base,
                api_key=self.config.api_key,
                temperature=0.0,
                timeout=self.config.timeout,
                max_tokens=120,
            )

        metric = build_metric(judge_lm=judge_lm, judge_weight=judge_weight)
        trainset, devset = get_train_dev_split(limit=train_limit, dev_ratio=dev_ratio, seed=seed)

        class _Args:
            pass

        args = _Args()
        args.model = self.config.model
        args.api_base = self.config.api_base
        args.api_key = self.config.api_key
        args.temperature = self.config.temperature
        args.lm_timeout = self.config.timeout
        args.lm_max_tokens = self.config.max_tokens
        args.optimizer = optimizer
        args.auto = auto
        args.max_bootstrapped_demos = max_bootstrapped_demos
        args.max_labeled_demos = max_labeled_demos
        args.num_candidates = num_candidates
        args.num_trials = num_trials
        args.num_threads = num_threads
        args.max_errors = max_errors
        args.seed = seed
        args.reflection_model = reflection_model
        args.reflection_temperature = reflection_temperature
        args.reflection_minibatch_size = reflection_minibatch_size
        args.bt_strategy = bt_strategy
        args.bt_valset_ratio = bt_valset_ratio

        optimizer_obj = _build_optimizer(args, metric, lm)
        student = dspy.ChainOfThought(MetaPromptGenerator)
        compiled = _compile_once(optimizer_obj, student, trainset, devset, args)

        out_path = Path(self.config.artifacts_dir) / output_name
        out_path.parent.mkdir(parents=True, exist_ok=True)
        compiled.save(str(out_path))

        sample = compiled(
            task_description="유튜브 영상 스크립트 자동 생성 에이전트. 시청자 유지율 극대화",
            domain="content_creation",
        )
        score = _rule_metric_score(
            str(getattr(sample, "optimized_system_prompt", "") or ""),
            str(getattr(sample, "reasoning", "") or ""),
        )

        self.registry.add(
            ArtifactRecord(
                artifact_path=str(out_path),
                optimizer=optimizer,
                train_size=len(trainset),
                dev_size=len(devset),
                metric_score=score,
                used_model=self.config.model,
                created_at_utc=datetime.utcnow().isoformat(timespec="seconds") + "Z",
            )
        )
        return str(out_path)

    def generate(
        self,
        *,
        task_description: str,
        domain: str,
        compiled_path: str,
        primary_model: str = "gemini-3.1-flash-lite-preview",
        fallback_model: str = "ollama_chat/qwen3.5:4b",
        third_model: str = "ollama_chat/llama3.1:8b",
        fallback_api_base: Optional[str] = None,
        fallback_api_key: Optional[str] = None,
        third_api_base: Optional[str] = None,
        third_api_key: Optional[str] = None,
    ) -> InferenceResult:
        fallback_api_base = fallback_api_base or os.getenv("QWEN_API_BASE", os.getenv("OLLAMA_API_BASE", "http://localhost:11434"))
        fallback_api_key = fallback_api_key or os.getenv("QWEN_API_KEY", os.getenv("OLLAMA_API_KEY", ""))
        third_api_base = third_api_base or os.getenv("OLLAMA_API_BASE", "http://localhost:11434")
        third_api_key = third_api_key or os.getenv("OLLAMA_API_KEY", "")

        cfg = InferenceConfig(
            compiled_path=compiled_path,
            primary_model=primary_model,
            fallback_model=fallback_model,
            api_base=self.config.api_base,
            api_key=self.config.api_key,
            temperature=0.0,
            timeout=180,
            max_tokens=260,
            min_prompt_len=80,
            min_reasoning_len=120,
            quality_strict=False,
            enable_portfolio=True,
            max_portfolio_variants=4,
            enable_adversarial_self_test=True,
            dump_ir_path="",
            output_mode="STRUCTURED_4BLOCK",
            fallback_api_base=fallback_api_base,
            fallback_api_key=fallback_api_key,
            third_model=third_model,
            third_api_base=third_api_base,
            third_api_key=third_api_key,
        )
        return run_inference(task_description, domain, cfg)
