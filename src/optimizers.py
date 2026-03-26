#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Optimizer builder and compile logic."""

from dataclasses import dataclass, field
from typing import Callable, Optional

import dspy
from dspy.teleprompt import MIPROv2

from lm_utils import make_lm


@dataclass
class CompileConfig:
    """Shared configuration consumed by both CLI and Engine."""
    model: str = ""
    api_base: str = ""
    api_key: str = ""
    temperature: float = 0.0
    lm_timeout: int = 120
    lm_max_tokens: int = 800
    optimizer: str = "mipro"
    auto: str = "medium"  # 'light' -> 'medium' for better search
    max_bootstrapped_demos: int = 12  # 8 -> 12 for dynamic tuning
    max_labeled_demos: int = 20
    num_candidates: int = 20  # limit exploration
    num_trials: Optional[int] = None
    num_threads: int = 4
    max_errors: int = 10
    seed: int = 42
    reflection_model: str = ""
    reflection_temperature: float = 0.7
    reflection_minibatch_size: int = 3
    gepa_max_full_evals: Optional[int] = None
    gepa_max_metric_calls: Optional[int] = None
    bt_strategy: str = "p -> w -> p"
    bt_valset_ratio: float = 0.1


def build_optimizer(cfg: CompileConfig, metric: Callable, base_lm: dspy.LM):
    if cfg.optimizer == "mipro":
        kwargs = {
            "metric": metric,
            "num_threads": cfg.num_threads,
            "max_errors": cfg.max_errors,
            "teacher_settings": {"lm": base_lm, "temperature": 0.0},
        }
        if cfg.auto != "none":
            kwargs["auto"] = cfg.auto
        else:
            kwargs["auto"] = None
            kwargs["num_candidates"] = cfg.num_candidates
            kwargs["max_bootstrapped_demos"] = cfg.max_bootstrapped_demos
            kwargs["max_labeled_demos"] = cfg.max_labeled_demos
        return MIPROv2(**kwargs)

    if cfg.optimizer == "gepa":
        def gepa_metric(*margs, **mkwargs):
            if len(margs) >= 2:
                gold = margs[0]
                pred = margs[1]
                trace = margs[2] if len(margs) >= 3 else None
                return metric(gold, pred, trace)
            return 0.0

        reflection_model = cfg.reflection_model or cfg.model
        reflection_lm = make_lm(
            model=reflection_model,
            api_base=cfg.api_base,
            api_key=cfg.api_key,
            temperature=cfg.reflection_temperature,
            timeout=cfg.lm_timeout,
            max_tokens=cfg.lm_max_tokens,
        )
        auto = None if cfg.auto == "none" else cfg.auto
        return dspy.GEPA(
            metric=gepa_metric,
            auto=auto,
            max_full_evals=cfg.gepa_max_full_evals,
            max_metric_calls=cfg.gepa_max_metric_calls,
            reflection_lm=reflection_lm,
            reflection_minibatch_size=cfg.reflection_minibatch_size,
            num_threads=cfg.num_threads,
            seed=cfg.seed,
        )

    # BetterTogether
    dspy.settings.configure(experimental=True)
    prompt_optimizer = dspy.BootstrapFewShotWithRandomSearch(
        metric=metric,
        max_bootstrapped_demos=cfg.max_bootstrapped_demos,
        max_labeled_demos=cfg.max_labeled_demos,
        num_candidate_programs=max(4, cfg.num_candidates),
        num_threads=cfg.num_threads,
        max_errors=cfg.max_errors,
    )
    weight_optimizer = dspy.BootstrapFinetune(metric=metric, num_threads=cfg.num_threads)
    return dspy.BetterTogether(
        metric=metric,
        prompt_optimizer=prompt_optimizer,
        weight_optimizer=weight_optimizer,
        seed=cfg.seed,
    )


def compile_once(optimizer, meta_generator, trainset, devset, cfg: CompileConfig):
    if cfg.optimizer == "mipro":
        kwargs = {
            "trainset": trainset,
            "valset": devset,
            "max_bootstrapped_demos": cfg.max_bootstrapped_demos,
            "max_labeled_demos": cfg.max_labeled_demos,
            "minibatch": False,
            "seed": cfg.seed,
            "requires_permission_to_run": False,
            "provide_traceback": True,
        }
        if cfg.auto == "none":
            kwargs["num_trials"] = cfg.num_trials or max(1, cfg.num_candidates)
        return optimizer.compile(meta_generator, **kwargs)

    if cfg.optimizer == "gepa":
        return optimizer.compile(meta_generator, trainset=trainset, valset=devset)

    return optimizer.compile(
        meta_generator,
        trainset=trainset,
        strategy=cfg.bt_strategy,
        valset_ratio=cfg.bt_valset_ratio,
    )
