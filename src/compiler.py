#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Meta prompt compilation logic separated from CLI orchestrator."""

import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import dspy
from .exceptions import retry_on_transient, safe_execute, MetaPromptException, ErrorInfo
from .logger import get_logger, LogLevel
from .metrics import PromptQualityGate, QualityLevel, _rule_metric_score
from .progress import ProgressTracker, CompileStage

from golden_examples import get_train_dev_split, trainset_stats
from lm_utils import make_lm, ollama_ready, uses_local_ollama
from metrics import build_metric
from optimizers import CompileConfig, build_optimizer, compile_once


class MetaPromptCompiler:
    """Handles compilation logic separate from CLI parsing."""

    def __init__(self, args):
        self.args = args
        self.lm = None
        self.judge_lm = None
        self.metric = None
        self.trainset = None
        self.devset = None
        self.quality_gate = PromptQualityGate(
            min_score=getattr(args, 'quality_min_score', 0.50),
            min_prompt_length=getattr(args, 'quality_min_prompt_len', 100),
            min_reasoning_length=getattr(args, 'quality_min_reasoning_len', 120),
            block_on_placeholders=getattr(args, 'quality_block_placeholders', True),
        )
        self.progress = ProgressTracker(
            total_steps=getattr(args, 'total_steps', 100),
            enable_console=not getattr(args, 'quiet', False),
        )

    def _setup_lm(self):
        """Initialize language model."""
        self.lm = make_lm(
            model=self.args.model,
            api_base=self.args.api_base,
            api_key=self.args.api_key,
            temperature=self.args.temperature,
            timeout=self.args.lm_timeout,
            max_tokens=self.args.lm_max_tokens,
        )
        dspy.configure(lm=self.lm)
        print(f"✅ LM 연결 완료: {self.args.model}")

    def _setup_judge(self):
        """Setup LLM judge if enabled."""
        if not self.args.enable_judge:
            return

        judge_model = self.args.judge_model or self.args.model
        self.judge_lm = make_lm(
            model=judge_model,
            api_base=self.args.api_base,
            api_key=self.args.api_key,
            temperature=0.0,
            timeout=self.args.lm_timeout,
            max_tokens=120,
        )
        print(f"✅ LLM Judge 활성화: {judge_model} (weight={self.args.judge_weight})")

    def _setup_metric(self):
        """Build evaluation metric."""
        self.metric = build_metric(
            judge_lm=self.judge_lm,
            judge_weight=self.args.judge_weight,
            enable_execution_score=self.args.enable_execution_score,
        )

    def _prepare_datasets(self):
        """Prepare and filter train/dev datasets."""
        stats = trainset_stats()
        print(f"ℹ️  전체 예시 수: {stats['total']} / 도메인 분포: {stats['by_domain']}")

        self.trainset, self.devset = get_train_dev_split(
            limit=self.args.train_limit,
            dev_ratio=self.args.dev_ratio,
            seed=self.args.seed
        )
        print(
            "✅ 학습/검증 예시 분리 완료: "
            f"train={len(self.trainset)} / dev={len(self.devset)} "
            f"(train_limit={self.args.train_limit}, dev_ratio={self.args.dev_ratio})"
        )

        if self.args.filter_golden:
            self._filter_datasets()

    def _filter_datasets(self):
        """Filter low-quality examples from datasets."""
        print("🔍 학습 데이터 품질 검증 및 필터링 시작...")

        def filter_set(dataset):
            filtered = []
            for ex in dataset:
                pred = SimpleNamespace(output=SimpleNamespace(
                    optimized_system_prompt=ex.optimized_system_prompt,
                    reasoning=ex.reasoning
                ))
                score = self.metric(ex, pred)
                if score >= 0.5:
                    filtered.append(ex)
            return filtered

        orig_train_len, orig_dev_len = len(self.trainset), len(self.devset)
        self.trainset = filter_set(self.trainset)
        self.devset = filter_set(self.devset)
        print(f"✅ 필터링 완료: train={len(self.trainset)}/{orig_train_len}, dev={len(self.devset)}/{orig_dev_len}")

    def _create_generator(self):
        """Create appropriate generator based on args."""
        if self.args.multi_stage:
            try:
                from .pipeline import MultiStagePromptPipeline
            except ImportError:
                from pipeline import MultiStagePromptPipeline
            meta_generator = MultiStagePromptPipeline(agentic=self.args.agentic)
            print(f"🚀 Multi-Stage 파이프라인 활성화 (Agentic: {self.args.agentic})")
        else:
            if self.args.agentic:
                try:
                    from .signatures import AgentPromptGenerator
                except ImportError:
                    from signatures import AgentPromptGenerator
                meta_generator = dspy.TypedChainOfThought(AgentPromptGenerator)
                print("🚀 Single-Pass 파이프라인 활성화 (Agentic: True)")
            else:
                meta_generator = dspy.TypedChainOfThought(MetaPromptGenerator)
                print("🚀 Single-Pass 파이프라인 활성화 (Agentic: False)")
        return meta_generator

    def _create_compile_config(self):
        """Build compile configuration from args."""
        return CompileConfig(
            model=self.args.model,
            api_base=self.args.api_base,
            api_key=self.args.api_key,
            temperature=self.args.temperature,
            lm_timeout=self.args.lm_timeout,
            lm_max_tokens=self.args.lm_max_tokens,
            optimizer=self.args.optimizer,
            auto=self.args.auto,
            max_bootstrapped_demos=self.args.max_bootstrapped_demos,
            max_labeled_demos=self.args.max_labeled_demos,
            num_candidates=self.args.num_candidates,
            num_trials=self.args.num_trials,
            num_threads=self.args.num_threads,
            max_errors=self.args.max_errors,
            seed=self.args.seed,
            reflection_model=self.args.reflection_model,
            reflection_temperature=self.args.reflection_temperature,
            reflection_minibatch_size=self.args.reflection_minibatch_size,
            bt_strategy=self.args.bt_strategy,
            bt_valset_ratio=self.args.bt_valset_ratio,
        )

    def _compile_with_retry(self, optimizer, generator, compile_cfg):
        """Compile with retry logic using unified exception handling."""
        print(f"🚀 {self.args.optimizer.upper()} compile 시작...")
        started = time.time()

        def _attempt_compile():
            """Single compilation attempt."""
            if uses_local_ollama(self.args.model, self.args.api_base) and not ollama_ready(self.args.api_base):
                print(f"⚠️ Ollama not ready. Waiting 10s...")
                time.sleep(10)
            return compile_once(optimizer, generator, self.trainset, self.devset, compile_cfg)

        # Use retry decorator for transient errors
        compiled = retry_on_transient(
            max_retries=self.args.compile_retries,
            initial_delay=15.0,
            on_retry=lambda attempt, info: print(f"↻ Retrying (attempt {attempt})...")
        )(_attempt_compile)()

        if compiled is None:
            raise RuntimeError("Compilation failed without producing a compiled program.")

        elapsed = (time.time() - started) / 60
        print(f"🎉 compile 완료! 소요: {elapsed:.1f}분")
        return compiled

    def compile(self) -> Path:
        """Main compilation workflow with progress tracking."""
        self.progress.start()
        
        try:
            # Setup phase
            self.progress.update(
                stage=CompileStage.INITIALIZING,
                step=5,
                current_step_name="Initializing components",
            )
            self._setup_lm()
            
            self.progress.update(
                stage=CompileStage.LOADING_DATA,
                step=15,
                current_step_name="Loading training data",
                metrics_update={"examples_processed": len(self.trainset) if self.trainset else 0},
            )
            self._setup_judge()
            self._setup_metric()
            self._prepare_datasets()
            
            self.progress.update(
                stage=CompileStage.GENERATING,
                step=25,
                current_step_name="Creating generators",
            )
            
            # Create optimizer and generator
            meta_generator = self._create_generator()
            compile_cfg = self._create_compile_config()
            optimizer = build_optimizer(compile_cfg, self.metric, self.lm)
            
            self.progress.update(
                stage=CompileStage.OPTIMIZING,
                step=35,
                current_step_name="Starting optimization",
                metrics_update={"optimizer": self.args.optimizer},
            )
            
            # Compile phase
            compiled = self._compile_with_retry(optimizer, meta_generator, compile_cfg)
            
            self.progress.update(
                stage=CompileStage.EVALUATING,
                step=85,
                current_step_name="Evaluating quality",
            )
            
            # Save phase
            self.progress.update(
                stage=CompileStage.SAVING,
                step=95,
                current_step_name="Saving artifacts",
            )
            
            out_path = Path(self.args.output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            self._save_artifacts(compiled, out_path)
            
            self.progress.complete(success=True)
            
            return out_path
            
        except Exception as e:
            self.progress.add_error(str(e))
            self.progress.complete(success=False)
            raise

    def _save_artifacts(self, compiled, out_path: Path):
        """Save compiled program and telemetry."""
        # Telemetry dump
        dump_path = out_path.parent / f"traces_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.log"
        try:
            if hasattr(self.lm, "history"):
                import json
                with open(dump_path, "w", encoding="utf-8") as f:
                    for entry in self.lm.history[-100:]:
                        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
                print(f"🕵️ Telemetry 덤프 저장 완료: {dump_path}")
        except Exception as e:
            print(f"⚠️ Telemetry 덤프 실패: {e}")

        # Save compiled program
        compiled.save(str(out_path))
        print(f"💾 저장 완료: {out_path}")

        # Quality gate evaluation
        self._evaluate_quality_gate(compiled, out_path)

    def _evaluate_quality_gate(self, compiled, out_path: Path):
        """Evaluate compiled prompt through quality gate."""
        print("\n" + "=" * 72)
        print("Quality Gate Evaluation")
        print("=" * 72)
        
        # Run test inference
        test_result = compiled(
            task_description="유튜브 영상 스크립트 자동 생성 에이전트. 시청자 유지율 극대화",
            domain="content_creation",
        )
        
        out = getattr(test_result, "output", None)
        prompt = getattr(out, "optimized_system_prompt", "") if out else ""
        reasoning = getattr(out, "reasoning", "") if out else ""
        
        # Evaluate through quality gate
        result = self.quality_gate.evaluate(prompt, reasoning)
        
        # Print results
        score_emoji = "🟢" if result.passed else "🔴"
        print(f"\n{score_emoji} Quality Score: {result.score:.3f} ({result.level.value.upper()})")
        print(f"{'✅' if result.passed else '❌'} Gate: {'PASSED' if result.passed else 'FAILED'}")
        
        if result.issues:
            print(f"\n⚠️  Issues ({len(result.issues)}):")
            for issue in result.issues:
                print(f"  - {issue}")
        
        if result.recommendations:
            print(f"\n💡 Recommendations:")
            for rec in result.recommendations:
                print(f"  - {rec}")
        
        # Log to telemetry
        self.logger.info(
            "quality_gate_result",
            f"Score={result.score:.3f}, Level={result.level.value}, Passed={result.passed}",
            details=result.to_dict(),
        )
        
        # Save quality report
        report_path = out_path.parent / f"quality_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        try:
            import json
            with open(report_path, "w", encoding="utf-8") as f:
                json.dump(result.to_dict(), f, ensure_ascii=False, indent=2)
            print(f"\n📄 Quality report saved: {report_path}")
        except Exception as e:
            print(f"⚠️  Failed to save quality report: {e}")
        
        print("=" * 72 + "\n")
        
        # Fail compilation if quality gate failed and strict mode enabled
        if not result.passed and getattr(self.args, 'quality_strict', False):
            raise MetaPromptException(ErrorInfo(
                category=ErrorCategory.VALIDATION,
                message=f"Quality gate failed: score={result.score:.3f}, issues={len(result.issues)}",
                details=result.to_dict(),
                recoverable=True,
            ))
