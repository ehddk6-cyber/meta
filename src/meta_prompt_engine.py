#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Facade to compile and run compiled prompt generators."""

import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

import dspy

try:
    from .signatures import MetaPromptGenerator
    from .metrics import _rule_metric_score, build_metric
    from .registry import ArtifactRecord, PromptRegistry
    from .config_manager import LMConfig, LMManager, make_lm, DEFAULT_ARTIFACTS_DIR
    from .optimizers import CompileConfig, build_optimizer, compile_once
    from .golden_examples import get_train_dev_split
    from .inference_runner import InferenceConfig, InferenceResult, run_inference
except ImportError:
    from signatures import MetaPromptGenerator
    from metrics import _rule_metric_score, build_metric
    from registry import ArtifactRecord, PromptRegistry
    from config_manager import LMConfig, LMManager, make_lm, DEFAULT_ARTIFACTS_DIR
    from optimizers import CompileConfig, build_optimizer, compile_once
    from golden_examples import get_train_dev_split
    from inference_runner import InferenceConfig, InferenceResult, run_inference


@dataclass
class EngineConfig:
    model: str = "gemini-3.1-flash-lite-preview"
    api_base: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    temperature: float = 0.0
    timeout: int = 120
    max_tokens: int = 800
    artifacts_dir: str = DEFAULT_ARTIFACTS_DIR


class MetaPromptEngine:
    """Facade to compile and run compiled prompt generators."""

    def __init__(self, config: Optional[EngineConfig] = None):
        self.config = config or EngineConfig()
        self.registry = PromptRegistry(self.config.artifacts_dir)
        self.lm_manager = LMManager(LMConfig(
            model=self.config.model,
            api_base=self.config.api_base,
            api_key=self.config.api_key,
            temperature=self.config.temperature,
            timeout=self.config.timeout,
            max_tokens=self.config.max_tokens,
        ))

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
        enable_execution_score: bool = False,
        multi_stage: bool = False,
        filter_golden: bool = False,
        agentic: bool = False,
        tools_description: str = "",
    ) -> str:
        lm = self.lm_manager.create_lm()
        dspy.configure(lm=lm)

        judge_lm = None
        if enable_judge:
            judge_lm = self.lm_manager.create_judge_lm()

        metric = build_metric(judge_lm=judge_lm, judge_weight=judge_weight, enable_execution_score=enable_execution_score)
        trainset, devset = get_train_dev_split(limit=train_limit, dev_ratio=dev_ratio, seed=seed)

        if filter_golden:
            from types import SimpleNamespace
            def filter_set(dataset):
                filtered = []
                for ex in dataset:
                    pred = SimpleNamespace(output=SimpleNamespace(
                        optimized_system_prompt=ex.optimized_system_prompt,
                        reasoning=ex.reasoning
                    ))
                    if metric(ex, pred) >= 0.5:
                        filtered.append(ex)
                return filtered
            trainset = filter_set(trainset)
            devset = filter_set(devset)

        compile_cfg = CompileConfig(
            model=self.config.model,
            api_base=self.config.api_base,
            api_key=self.config.api_key,
            temperature=self.config.temperature,
            lm_timeout=self.config.timeout,
            lm_max_tokens=self.config.max_tokens,
            optimizer=optimizer,
            auto=auto,
            max_bootstrapped_demos=max_bootstrapped_demos,
            max_labeled_demos=max_labeled_demos,
            num_candidates=num_candidates,
            num_trials=num_trials,
            num_threads=num_threads,
            max_errors=max_errors,
            seed=seed,
            reflection_model=reflection_model,
            reflection_temperature=reflection_temperature,
            reflection_minibatch_size=reflection_minibatch_size,
            bt_strategy=bt_strategy,
            bt_valset_ratio=bt_valset_ratio,
        )

        optimizer_obj = build_optimizer(compile_cfg, metric, lm)
        
        if multi_stage:
            try:
                from .pipeline import MultiStagePromptPipeline
            except ImportError:
                from pipeline import MultiStagePromptPipeline
            student = MultiStagePromptPipeline(agentic=agentic)
        else:
            if agentic:
                try:
                    from .signatures import AgentPromptGenerator
                except ImportError:
                    from signatures import AgentPromptGenerator
                student = dspy.TypedChainOfThought(AgentPromptGenerator)
            else:
                student = dspy.TypedChainOfThought(MetaPromptGenerator)
            
        compiled = compile_once(optimizer_obj, student, trainset, devset, compile_cfg)

        out_path = Path(self.config.artifacts_dir) / output_name
        out_path.parent.mkdir(parents=True, exist_ok=True)
        compiled.save(str(out_path))

        sample = compiled(
            task_description="유튜브 영상 스크립트 자동 생성 에이전트. 시청자 유지율 극대화",
            domain="content_creation",
        )
        out = getattr(sample, "output", None)
        prompt_text = getattr(out, "optimized_system_prompt", "") if out else ""
        reasoning_text = getattr(out, "reasoning", "") if out else ""
        score = _rule_metric_score(str(prompt_text), str(reasoning_text))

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
        from .config_manager import LMConfig, LMManager

        # Use unified config manager for fallbacks
        fallback_config = LMConfig.from_env("FALLBACK")
        fallback_api_base = fallback_api_base or fallback_config.api_base
        fallback_api_key = fallback_api_key or fallback_config.api_key

        third_config = LMConfig.from_env("THIRD")
        third_api_base = third_api_base or third_config.api_base
        third_api_key = third_api_key or third_config.api_key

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
