#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import json
import os
import re
import time
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import dspy
from dspy.teleprompt import MIPROv2

try:
    from .golden_examples import get_train_dev_split, trainset_stats
except ImportError:
    from golden_examples import get_train_dev_split, trainset_stats


class MetaPromptGenerator(dspy.Signature):
    """주어진 작업 설명을 보고, 최고 성능의 시스템 프롬프트(메타프롬프트)를 생성합니다."""

    task_description: str = dspy.InputField(desc="만들고 싶은 AI의 역할이나 구체적인 태스크 설명")
    domain: str = dspy.InputField(desc="도메인 (coding, marketing, education, law, content_creation 등)")

    optimized_system_prompt: str = dspy.OutputField(
        desc="완전한 System Prompt. 최소 구조: Mission/Input Protocol/Rules/Procedure/Self-Check/Output Format"
    )
    reasoning: str = dspy.OutputField(desc="왜 좋은지 근거. 제약 준수/안전/검증 관점 포함")


@dataclass
class ArtifactRecord:
    artifact_path: str
    optimizer: str
    train_size: int
    dev_size: int
    metric_score: Optional[float]
    used_model: str
    created_at_utc: str


class PromptRegistry:
    """Simple JSON registry for compiled artifacts."""

    def __init__(self, artifacts_dir: str):
        self.artifacts_dir = Path(artifacts_dir)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        self.registry_path = self.artifacts_dir / "registry.json"

    def _read(self) -> List[Dict[str, Any]]:
        if not self.registry_path.exists():
            return []
        try:
            with open(self.registry_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
        except Exception:
            pass
        return []

    def add(self, record: ArtifactRecord) -> None:
        rows = self._read()
        rows.append(asdict(record))
        with open(self.registry_path, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)


def _parse_first_float(text: str) -> Optional[float]:
    m = re.search(r"([01](?:\.\d+)?|0?\.\d+)", text)
    if not m:
        return None
    try:
        val = float(m.group(1))
    except ValueError:
        return None
    return max(0.0, min(1.0, val))


def _rule_metric_score(prompt: str, reasoning: str) -> float:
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


def build_metric(
    judge_lm: Optional[dspy.LM] = None,
    judge_weight: float = 0.0,
) -> Callable:
    """Hybrid metric: deterministic rule metric + optional LLM judge."""

    jw = max(0.0, min(1.0, judge_weight))

    def prompt_quality_metric(example, pred, trace=None):
        prompt = str(getattr(pred, "optimized_system_prompt", "") or "")
        reasoning = str(getattr(pred, "reasoning", "") or "")
        rule_score = _rule_metric_score(prompt, reasoning)
        if not judge_lm or jw <= 0.0:
            return rule_score

        judge_prompt = (
            "Rate this system prompt quality from 0.0 to 1.0. "
            "Focus on: structure completeness, safety/data boundary, constraint fidelity, no placeholders. "
            "Return only a single float.\n\n"
            f"PROMPT:\n{prompt}\n\nREASONING:\n{reasoning}"
        )
        try:
            raw = str(judge_lm(judge_prompt))
            judge_score = _parse_first_float(raw)
            if judge_score is None:
                return rule_score
            return (1.0 - jw) * rule_score + jw * judge_score
        except Exception:
            # Keep compile stable when judge calls fail.
            return rule_score

    return prompt_quality_metric


def parse_args():
    p = argparse.ArgumentParser(description="Compile a DSPy meta-prompt generator")
    p.add_argument("--model", default=os.getenv("PRIMARY_MODEL", "gemini-3.1-flash-lite-preview"))
    p.add_argument(
        "--api-base",
        default=os.getenv("PRIMARY_API_BASE", os.getenv("GEMINI_API_BASE", "https://generativelanguage.googleapis.com/v1beta/openai/")),
    )
    p.add_argument("--api-key", default=os.getenv("PRIMARY_API_KEY", os.getenv("GEMINI_API_KEY", "")))
    p.add_argument("--temperature", type=float, default=0.0)
    p.add_argument("--lm-timeout", type=int, default=120, help="Per-request timeout seconds for LM calls")
    p.add_argument("--lm-max-tokens", type=int, default=800, help="Max tokens per LM response")
    p.add_argument("--compile-retries", type=int, default=2, help="Retries on transient LM/API connection errors")

    p.add_argument("--optimizer", default="mipro", choices=["mipro", "gepa", "bt"])
    p.add_argument("--train-limit", type=int, default=40, help="Number of Golden Examples to use")
    p.add_argument("--dev-ratio", type=float, default=0.25)
    p.add_argument("--seed", type=int, default=42)

    p.add_argument("--auto", default="light", choices=["none", "light", "medium", "heavy"])
    p.add_argument("--num-candidates", type=int, default=10)
    p.add_argument("--num-trials", type=int, default=None, help="Used when --auto none")
    p.add_argument("--max-bootstrapped-demos", type=int, default=5)
    p.add_argument("--max-labeled-demos", type=int, default=20)
    p.add_argument("--num-threads", type=int, default=4)
    p.add_argument("--max-errors", type=int, default=10)

    p.add_argument("--reflection-model", default="", help="GEPA reflection model. Default: same as --model")
    p.add_argument("--reflection-temperature", type=float, default=0.7)
    p.add_argument("--reflection-minibatch-size", type=int, default=3)
    p.add_argument("--gepa-max-full-evals", type=int, default=None)
    p.add_argument("--gepa-max-metric-calls", type=int, default=None)

    p.add_argument("--bt-strategy", default="p -> w -> p")
    p.add_argument("--bt-valset-ratio", type=float, default=0.1)

    p.add_argument("--enable-judge", action="store_true")
    p.add_argument("--judge-model", default="", help="LLM-as-judge model. Default: same as --model")
    p.add_argument("--judge-weight", type=float, default=0.35, help="Hybrid metric weight for LLM judge")

    p.add_argument("--output", default="/root/meta_prompt_factory_hub/artifacts/my_meta_generator_40examples.json")
    p.add_argument("--skip-test", action="store_true")
    return p.parse_args()


def ollama_ready(api_base: str, timeout_sec: int = 5) -> bool:
    url = f"{api_base.rstrip('/')}/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=timeout_sec) as resp:
            return resp.status == 200
    except Exception:
        return False


def _uses_local_ollama(model: str, api_base: str) -> bool:
    m = (model or "").lower()
    base = (api_base or "").lower()
    return m.startswith("ollama_chat/") or "localhost:11434" in base or "127.0.0.1:11434" in base


def _make_lm(model: str, api_base: str, api_key: str, temperature: float, timeout: int, max_tokens: int) -> dspy.LM:
    return dspy.LM(
        model,
        api_base=api_base,
        api_key=api_key,
        temperature=temperature,
        timeout=timeout,
        max_tokens=max_tokens,
    )


def _build_optimizer(args, metric: Callable, base_lm: dspy.LM):
    if args.optimizer == "mipro":
        kwargs = {
            "metric": metric,
            "num_threads": args.num_threads,
            "max_errors": args.max_errors,
            "teacher_settings": {"lm": base_lm, "temperature": 0.0},
        }
        if args.auto != "none":
            kwargs["auto"] = args.auto
        else:
            kwargs["auto"] = None
            kwargs["num_candidates"] = args.num_candidates
            kwargs["max_bootstrapped_demos"] = args.max_bootstrapped_demos
            kwargs["max_labeled_demos"] = args.max_labeled_demos
        return MIPROv2(**kwargs)

    if args.optimizer == "gepa":
        def gepa_metric(*margs, **mkwargs):
            # GEPA internals may call metric in different forms (2-arg or 5-arg).
            # Normalize both to our base metric(example, pred, trace).
            if len(margs) >= 2:
                gold = margs[0]
                pred = margs[1]
                trace = margs[2] if len(margs) >= 3 else None
                return metric(gold, pred, trace)
            return 0.0

        reflection_model = args.reflection_model or args.model
        reflection_lm = _make_lm(
            model=reflection_model,
            api_base=args.api_base,
            api_key=args.api_key,
            temperature=args.reflection_temperature,
            timeout=args.lm_timeout,
            max_tokens=args.lm_max_tokens,
        )
        auto = None if args.auto == "none" else args.auto
        return dspy.GEPA(
            metric=gepa_metric,
            auto=auto,
            max_full_evals=args.gepa_max_full_evals,
            max_metric_calls=args.gepa_max_metric_calls,
            reflection_lm=reflection_lm,
            reflection_minibatch_size=args.reflection_minibatch_size,
            num_threads=args.num_threads,
            seed=args.seed,
        )

    # BetterTogether requires dspy.settings.experimental and currently supports
    # BootstrapFewShotWithRandomSearch + BootstrapFinetune.
    dspy.settings.configure(experimental=True)
    prompt_optimizer = dspy.BootstrapFewShotWithRandomSearch(
        metric=metric,
        max_bootstrapped_demos=args.max_bootstrapped_demos,
        max_labeled_demos=args.max_labeled_demos,
        num_candidate_programs=max(4, args.num_candidates),
        num_threads=args.num_threads,
        max_errors=args.max_errors,
    )
    weight_optimizer = dspy.BootstrapFinetune(metric=metric, num_threads=args.num_threads)
    return dspy.BetterTogether(
        metric=metric,
        prompt_optimizer=prompt_optimizer,
        weight_optimizer=weight_optimizer,
        seed=args.seed,
    )


def _compile_once(optimizer, meta_generator, trainset, devset, args):
    if args.optimizer == "mipro":
        kwargs = {
            "trainset": trainset,
            "valset": devset,
            "max_bootstrapped_demos": args.max_bootstrapped_demos,
            "max_labeled_demos": args.max_labeled_demos,
            "minibatch": False,
            "seed": args.seed,
            "requires_permission_to_run": False,
            "provide_traceback": True,
        }
        if args.auto == "none":
            kwargs["num_trials"] = args.num_trials or max(1, args.num_candidates)
        return optimizer.compile(meta_generator, **kwargs)

    if args.optimizer == "gepa":
        return optimizer.compile(meta_generator, trainset=trainset, valset=devset)

    return optimizer.compile(
        meta_generator,
        trainset=trainset,
        strategy=args.bt_strategy,
        valset_ratio=args.bt_valset_ratio,
    )


def main():
    args = parse_args()

    print("=" * 72)
    print("DSPy Meta Prompt Factory")
    print("=" * 72)

    lm = _make_lm(
        model=args.model,
        api_base=args.api_base,
        api_key=args.api_key,
        temperature=args.temperature,
        timeout=args.lm_timeout,
        max_tokens=args.lm_max_tokens,
    )
    dspy.configure(lm=lm)
    print(f"✅ LM 연결 완료: {args.model}")

    stats = trainset_stats()
    print(f"ℹ️  전체 예시 수: {stats['total']} / 도메인 분포: {stats['by_domain']}")

    trainset, devset = get_train_dev_split(limit=args.train_limit, dev_ratio=args.dev_ratio, seed=args.seed)
    print(
        "✅ 학습/검증 예시 분리 완료: "
        f"train={len(trainset)} / dev={len(devset)} "
        f"(train_limit={args.train_limit}, dev_ratio={args.dev_ratio})"
    )

    judge_lm = None
    if args.enable_judge:
        judge_model = args.judge_model or args.model
        judge_lm = _make_lm(
            model=judge_model,
            api_base=args.api_base,
            api_key=args.api_key,
            temperature=0.0,
            timeout=args.lm_timeout,
            max_tokens=120,
        )
        print(f"✅ LLM Judge 활성화: {judge_model} (weight={args.judge_weight})")

    metric = build_metric(judge_lm=judge_lm, judge_weight=args.judge_weight)
    meta_generator = dspy.ChainOfThought(MetaPromptGenerator)
    optimizer = _build_optimizer(args, metric, lm)

    print(f"🚀 {args.optimizer.upper()} compile 시작...")
    started = time.time()

    compiled = None
    for attempt in range(1, args.compile_retries + 2):
        if _uses_local_ollama(args.model, args.api_base) and not ollama_ready(args.api_base):
            print(f"⚠️ Ollama not ready before attempt {attempt}. Waiting 10s...")
            time.sleep(10)
        try:
            compiled = _compile_once(optimizer, meta_generator, trainset, devset, args)
            break
        except Exception as e:
            msg = str(e)
            transient = (
                "APIConnectionError" in msg
                or "Connection refused" in msg
                or "unexpected EOF" in msg
            )
            if transient and attempt <= args.compile_retries:
                print(f"⚠️ transient compile error (attempt {attempt}): {msg[:180]}")
                print("↻ retrying in 15s...")
                time.sleep(15)
                continue
            raise

    if compiled is None:
        raise RuntimeError("Compilation failed without producing a compiled program.")

    elapsed = (time.time() - started) / 60
    print(f"🎉 compile 완료! 소요: {elapsed:.1f}분")

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    compiled.save(str(out_path))
    print(f"💾 저장 완료: {out_path}")

    eval_score = None
    if not args.skip_test:
        print("\n🧪 샘플 테스트 실행")
        test_result = compiled(
            task_description="유튜브 영상 스크립트 자동 생성 에이전트. 시청자 유지율 극대화",
            domain="content_creation",
        )
        print("\n=== optimized_system_prompt ===\n")
        print(test_result.optimized_system_prompt)
        print("\n=== reasoning ===\n")
        print(test_result.reasoning)
        eval_score = _rule_metric_score(
            str(getattr(test_result, "optimized_system_prompt", "") or ""),
            str(getattr(test_result, "reasoning", "") or ""),
        )
        print(f"\nℹ️ quick_rule_metric={eval_score:.3f}")

    registry = PromptRegistry(str(out_path.parent))
    registry.add(
        ArtifactRecord(
            artifact_path=str(out_path),
            optimizer=args.optimizer,
            train_size=len(trainset),
            dev_size=len(devset),
            metric_score=eval_score,
            used_model=args.model,
            created_at_utc=datetime.utcnow().isoformat(timespec="seconds") + "Z",
        )
    )
    print(f"🗂️ registry 업데이트: {out_path.parent / 'registry.json'}")


if __name__ == "__main__":
    main()
