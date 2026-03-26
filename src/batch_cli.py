#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI for batch compilation of multiple meta prompts."""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from .batch_compiler import BatchCompiler, BatchTask, create_batch_template
from .logger import initialize_logging, get_logger, LogLevel
from .compiler import MetaPromptCompiler
from .config_manager import ConfigValidator


def parse_args():
    """Parse command line arguments."""
    p = argparse.ArgumentParser(
        description="Batch compile multiple meta prompts efficiently",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Create template file
  python -m src.batch_cli --create-template batch_tasks.json
  
  # Run batch compilation
  python -m src.batch_cli --input batch_tasks.json --output-dir artifacts/batch
  
  # Run with rate limiting (30 requests per minute)
  python -m src.batch_cli --input batch_tasks.json --rate-limit 30
  
  # Run with parallel workers (use carefully with API rate limits)
  python -m src.batch_cli --input batch_tasks.json --workers 2
        """,
    )
    
    p.add_argument(
        "--input", "-i",
        type=Path,
        required=False,
        help="Input JSON/CSV file with batch tasks",
    )
    p.add_argument(
        "--output-dir", "-o",
        type=Path,
        default="artifacts/batch",
        help="Output directory for batch results (default: artifacts/batch)",
    )
    p.add_argument(
        "--create-template",
        type=Path,
        metavar="FILE",
        help="Create a template JSON file for batch tasks",
    )
    p.add_argument(
        "--workers", "-w",
        type=int,
        default=1,
        help="Number of parallel workers (default: 1, use 1 to avoid rate limit issues)",
    )
    p.add_argument(
        "--rate-limit",
        type=int,
        default=60,
        help="API rate limit per minute (default: 60)",
    )
    p.add_argument(
        "--format",
        choices=["json", "csv"],
        default="json",
        help="Input file format (default: json)",
    )
    
    # Compilation options (passed through to compiler)
    p.add_argument("--model", default="gemini-3.1-flash-lite-preview")
    p.add_argument("--api-base", default="https://generativelanguage.googleapis.com/v1beta/openai/")
    p.add_argument("--api-key", default="")
    p.add_argument("--optimizer", default="MIPRO")
    p.add_argument("--train-limit", type=int, default=50)
    p.add_argument("--quality-min-score", type=float, default=0.50)
    p.add_argument("--quality-strict", action="store_true")
    
    p.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose logging",
    )
    
    return p.parse_args()


def create_compile_fn(args, compiler_instance):
    """Create compilation function for batch processing."""
    def compile_task(task: BatchTask):
        """Compile single task. Returns (success, output_path, quality_score)."""
        try:
            # Set output path
            if task.output_path:
                output_path = Path(task.output_path)
            else:
                output_path = args.output_dir / f"{task.task_id}.json"
            
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Create args namespace for compiler
            compile_args = argparse.Namespace(
                task_description=task.task_description,
                domain=task.domain,
                model=args.model,
                api_base=args.api_base,
                api_key=args.api_key,
                optimizer=args.optimizer,
                train_limit=args.train_limit,
                output=str(output_path),
                quality_min_score=args.quality_min_score,
                quality_strict=args.quality_strict,
                # Default values for other compiler args
                temperature=0.0,
                lm_timeout=120,
                lm_max_tokens=800,
                dev_ratio=0.2,
                seed=42,
                multi_stage=True,
                agentic=False,
                tools_description="",
                enable_judge=False,
                judge_model="",
                judge_weight=0.35,
                enable_execution_score=False,
                filter_golden=False,
                skip_test=False,
                compile_retries=3,
                max_bootstrapped_demos=8,
                max_labeled_demos=8,
                num_candidates=1,
                num_trials=3,
                num_threads=4,
                max_errors=10,
                reflection_model="",
                reflection_temperature=0.0,
                reflection_minibatch_size=8,
                bt_strategy="p -> w -> p",
                bt_valset_ratio=0.1,
                gepa_max_full_evals=None,
                gepa_max_metric_calls=None,
            )
            
            # Validate config
            ConfigValidator.validate_or_raise(
                type('Config', (), {
                    'model': compile_args.model,
                    'api_base': compile_args.api_base,
                    'api_key': compile_args.api_key,
                })(),
                f"task_{task.task_id}",
            )
            
            # Run compilation
            compiler = MetaPromptCompiler(compile_args)
            output = compiler.compile()
            
            # Read quality score from report if exists
            quality_score = 0.5  # Default
            quality_report = output.parent / f"quality_report_{output.stem.split('_')[-1]}.json"
            if quality_report.exists():
                import json
                with open(quality_report, "r", encoding="utf-8") as f:
                    report_data = json.load(f)
                    quality_score = report_data.get("score", 0.5)
            
            return True, str(output), quality_score
            
        except Exception as e:
            return False, str(e), 0.0
    
    return compile_task


def print_progress(current: int, total: int, result):
    """Print progress update."""
    status = "✅" if result.success else "❌"
    print(f"[{current}/{total}] {status} {result.task_id} "
          f"(score={result.quality_score:.3f}, time={result.elapsed_seconds:.1f}s)")
    if not result.success:
        print(f"      Error: {result.error_message[:100]}")


def main():
    """Main entry point for batch compilation CLI."""
    args = parse_args()
    
    # Initialize logging
    log_level = LogLevel.DEBUG if args.verbose else LogLevel.INFO
    initialize_logging(log_dir="logs", log_level=log_level)
    logger = get_logger("batch_cli")
    
    # Handle template creation
    if args.create_template:
        create_batch_template(args.create_template)
        print(f"✅ Template created: {args.create_template}")
        print("   Edit this file and run: python -m src.batch_cli --input", args.create_template)
        return 0
    
    # Validate input
    if not args.input:
        print("❌ Error: --input file is required (or use --create-template)")
        return 1
    
    if not args.input.exists():
        print(f"❌ Error: Input file not found: {args.input}")
        return 1
    
    # Initialize batch compiler
    compiler = BatchCompiler(
        max_workers=args.workers,
        rate_limit_per_minute=args.rate_limit,
        output_dir=args.output_dir,
    )
    
    # Load tasks
    print(f"📋 Loading tasks from {args.input}...")
    if args.format == "csv":
        tasks = compiler.load_tasks_from_csv(args.input)
    else:
        tasks = compiler.load_tasks_from_json(args.input)
    
    if not tasks:
        print("❌ No tasks found in input file")
        return 1
    
    print(f"✅ Loaded {len(tasks)} tasks")
    
    # Create compilation function
    compile_fn = create_compile_fn(args, compiler)
    
    # Run batch compilation
    print("\n" + "=" * 72)
    print("Batch Compilation Started")
    print("=" * 72)
    print(f"Tasks: {len(tasks)} | Workers: {args.workers} | Rate limit: {args.rate_limit}/min")
    print("=" * 72 + "\n")
    
    started = datetime.utcnow()
    report = compiler.compile_batch(tasks, compile_fn, progress_callback=print_progress)
    elapsed = (datetime.utcnow() - started).total_seconds()
    
    # Print summary
    print("\n" + "=" * 72)
    print("Batch Compilation Summary")
    print("=" * 72)
    print(f"✅ Successful: {report.successful}/{report.total_tasks} ({report.successful/report.total_tasks*100:.1f}%)")
    print(f"❌ Failed: {report.failed}")
    print(f"⭐ Average Quality Score: {report.average_quality_score:.3f}")
    print(f"⏱️  Total Time: {elapsed:.1f}s ({elapsed/60:.1f} minutes)")
    print(f"📄 Report: {compiler.output_dir / 'batch_report_*.json'}")
    print("=" * 72)
    
    logger.info("batch_complete", f"Batch compilation complete: {report.successful}/{report.total_tasks} successful")
    
    return 0 if report.failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
