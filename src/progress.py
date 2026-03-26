#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Real-time progress monitoring for compilation with dashboard support."""

import json
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from enum import Enum

from .logger import get_logger, LogLevel


class CompileStage(Enum):
    """Compilation stages."""
    INITIALIZING = "initializing"
    LOADING_DATA = "loading_data"
    GENERATING = "generating"
    CRITIQUING = "critiquing"
    REFINING = "refining"
    OPTIMIZING = "optimizing"
    EVALUATING = "evaluating"
    SAVING = "saving"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class ProgressSnapshot:
    """Snapshot of compilation progress."""
    stage: CompileStage
    progress_percent: float
    current_step: str
    total_steps: int
    current_step_index: int
    elapsed_seconds: float
    estimated_remaining_seconds: Optional[float]
    estimated_completion_time: Optional[str]
    errors: List[str]
    warnings: List[str]
    metrics: Dict[str, Any]
    timestamp: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "stage": self.stage.value,
            "progress_percent": round(self.progress_percent, 1),
            "current_step": self.current_step,
            "total_steps": self.total_steps,
            "current_step_index": self.current_step_index,
            "elapsed_seconds": round(self.elapsed_seconds, 1),
            "estimated_remaining_seconds": round(self.estimated_remaining_seconds, 1) if self.estimated_remaining_seconds else None,
            "estimated_completion_time": self.estimated_completion_time,
            "errors": self.errors,
            "warnings": self.warnings,
            "metrics": self.metrics,
            "timestamp": self.timestamp,
        }


@dataclass
class CompileMetrics:
    """Metrics collected during compilation."""
    examples_processed: int = 0
    total_examples: int = 0
    bootstrap_successes: int = 0
    bootstrap_failures: int = 0
    optimizer_trials: int = 0
    best_score_so_far: float = 0.0
    api_calls_made: int = 0
    tokens_used: int = 0
    current_temperature: float = 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "examples_processed": self.examples_processed,
            "total_examples": self.total_examples,
            "bootstrap_successes": self.bootstrap_successes,
            "bootstrap_failures": self.bootstrap_failures,
            "optimizer_trials": self.optimizer_trials,
            "best_score_so_far": round(self.best_score_so_far, 3),
            "api_calls_made": self.api_calls_made,
            "tokens_used": self.tokens_used,
            "current_temperature": self.current_temperature,
        }


class ProgressTracker:
    """Tracks and reports compilation progress."""
    
    def __init__(
        self,
        total_steps: int = 100,
        log_dir: Optional[Path] = None,
        enable_console: bool = True,
    ):
        self.total_steps = total_steps
        self.current_step = 0
        self.log_dir = Path(log_dir) if log_dir else Path("logs/progress")
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.enable_console = enable_console
        self.logger = get_logger("progress_tracker")
        
        self.started_at: Optional[datetime] = None
        self.stage = CompileStage.INITIALIZING
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.metrics = CompileMetrics()
        
        # Progress history for trend analysis
        self.history: List[ProgressSnapshot] = []
        
        # Callbacks
        self.callbacks: List[Callable[[ProgressSnapshot], None]] = []
    
    def start(self):
        """Start progress tracking."""
        self.started_at = datetime.utcnow()
        self.stage = CompileStage.INITIALIZING
        self.current_step = 0
        self.errors = []
        self.warnings = []
        self.metrics = CompileMetrics()
        self.history = []
        
        self.logger.info("progress_start", "Compilation started")
        
        if self.enable_console:
            print("\n" + "=" * 72)
            print("DSPy Meta Prompt Compilation")
            print("=" * 72)
    
    def update(
        self,
        stage: Optional[CompileStage] = None,
        step: Optional[int] = None,
        current_step_name: Optional[str] = None,
        metrics_update: Optional[Dict[str, Any]] = None,
        warning: Optional[str] = None,
    ):
        """Update progress."""
        if stage:
            self.stage = stage
        
        if step is not None:
            self.current_step = step
        elif stage:
            self.current_step += 1
        
        if metrics_update:
            for key, value in metrics_update.items():
                if hasattr(self.metrics, key):
                    setattr(self.metrics, key, value)
        
        if warning:
            self.warnings.append(warning)
            self.logger.warning("progress_warning", warning)
        
        # Create snapshot
        snapshot = self._create_snapshot(current_step_name or self.stage.value)
        self.history.append(snapshot)
        
        # Notify callbacks
        for callback in self.callbacks:
            try:
                callback(snapshot)
            except Exception as e:
                self.logger.error("callback_error", str(e))
        
        # Console output
        if self.enable_console:
            self._print_progress(snapshot)
    
    def _create_snapshot(self, current_step_name: str) -> ProgressSnapshot:
        """Create progress snapshot."""
        elapsed = (datetime.utcnow() - self.started_at).total_seconds() if self.started_at else 0
        
        # Estimate remaining time based on progress rate
        progress_ratio = self.current_step / self.total_steps if self.total_steps > 0 else 0
        estimated_total = elapsed / progress_ratio if progress_ratio > 0 and progress_ratio < 1 else None
        estimated_remaining = (estimated_total - elapsed) if estimated_total else None
        
        estimated_completion = None
        if estimated_remaining:
            eta = datetime.utcnow() + timedelta(seconds=estimated_remaining)
            estimated_completion = eta.strftime("%Y-%m-%d %H:%M:%S")
        
        return ProgressSnapshot(
            stage=self.stage,
            progress_percent=(self.current_step / self.total_steps) * 100 if self.total_steps > 0 else 0,
            current_step=current_step_name,
            total_steps=self.total_steps,
            current_step_index=self.current_step,
            elapsed_seconds=elapsed,
            estimated_remaining_seconds=estimated_remaining,
            estimated_completion_time=estimated_completion,
            errors=self.errors.copy(),
            warnings=self.warnings.copy(),
            metrics=self.metrics.to_dict(),
            timestamp=datetime.utcnow().isoformat(timespec="seconds") + "Z",
        )
    
    def _print_progress(self, snapshot: ProgressSnapshot):
        """Print progress to console."""
        # Stage emoji
        stage_emoji = {
            CompileStage.INITIALIZING: "🔄",
            CompileStage.LOADING_DATA: "📂",
            CompileStage.GENERATING: "✨",
            CompileStage.CRITIQUING: "🔍",
            CompileStage.REFINING: "🔧",
            CompileStage.OPTIMIZING: "🚀",
            CompileStage.EVALUATING: "📊",
            CompileStage.SAVING: "💾",
            CompileStage.COMPLETED: "✅",
            CompileStage.FAILED: "❌",
        }
        
        emoji = stage_emoji.get(self.stage, "📍")
        
        # Progress bar
        bar_width = 40
        filled = int(bar_width * snapshot.progress_percent / 100)
        bar = "█" * filled + "░" * (bar_width - filled)
        
        # Format output
        progress_str = f"{snapshot.progress_percent:5.1f}%"
        elapsed_str = f"{snapshot.elapsed_seconds:6.1f}s"
        eta_str = f"{snapshot.estimated_completion_time or 'N/A':>19}"
        
        line = f"\r{emoji} [{bar}] {progress_str} | {snapshot.current_step:<25} | ⏱️ {elapsed_str} | ETA {eta_str}"
        
        # Truncate to fit terminal
        max_len = 120
        if len(line) > max_len:
            line = line[:max_len] + "..."
        
        print(line, end="", flush=True)
        
        if snapshot.stage == CompileStage.COMPLETED:
            print()  # New line on completion
    
    def add_error(self, error: str):
        """Add error to tracking."""
        self.errors.append(error)
        self.logger.error("progress_error", error)
    
    def add_callback(self, callback: Callable[[ProgressSnapshot], None]):
        """Add progress callback."""
        self.callbacks.append(callback)
    
    def complete(self, success: bool = True):
        """Mark compilation as complete."""
        if success:
            self.stage = CompileStage.COMPLETED
        else:
            self.stage = CompileStage.FAILED
        
        self.current_step = self.total_steps
        snapshot = self._create_snapshot("Completed" if success else "Failed")
        self.history.append(snapshot)
        
        # Notify callbacks
        for callback in self.callbacks:
            try:
                callback(snapshot)
            except Exception as e:
                self.logger.error("callback_error", str(e))
        
        if self.enable_console:
            self._print_progress(snapshot)
            if success:
                print(f"\n✅ Compilation completed successfully in {snapshot.elapsed_seconds:.1f}s")
            else:
                print(f"\n❌ Compilation failed after {snapshot.elapsed_seconds:.1f}s")
                if self.errors:
                    print(f"   Errors: {len(self.errors)}")
                    for err in self.errors[:3]:
                        print(f"     - {err[:80]}...")
        
        self.logger.info(
            "progress_complete" if success else "progress_failed",
            f"Compilation {'succeeded' if success else 'failed'} after {snapshot.elapsed_seconds:.1f}s",
        )
    
    def get_current_snapshot(self) -> Optional[ProgressSnapshot]:
        """Get current progress snapshot."""
        if self.history:
            return self.history[-1]
        return None
    
    def save_report(self, filename: Optional[str] = None) -> Path:
        """Save progress report to file."""
        if filename is None:
            filename = f"progress_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        
        report_path = self.log_dir / filename
        
        report_data = {
            "summary": self.get_current_snapshot().to_dict() if self.history else {},
            "history": [s.to_dict() for s in self.history],
            "final_metrics": self.metrics.to_dict(),
        }
        
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report_data, f, ensure_ascii=False, indent=2)
        
        self.logger.info("progress_report_saved", f"Report saved to {report_path}")
        return report_path


class ProgressDashboard:
    """Real-time progress dashboard for monitoring compilation."""
    
    def __init__(self, tracker: ProgressTracker):
        self.tracker = tracker
        self.logger = get_logger("progress_dashboard")
    
    def get_status_json(self) -> str:
        """Get current status as JSON string."""
        snapshot = self.tracker.get_current_snapshot()
        if not snapshot:
            return json.dumps({"status": "not_started"})
        
        return json.dumps({
            "status": "running" if snapshot.stage not in (CompileStage.COMPLETED, CompileStage.FAILED) else "finished",
            "progress": snapshot.to_dict(),
        }, ensure_ascii=False)
    
    def get_summary(self) -> Dict[str, Any]:
        """Get human-readable summary."""
        snapshot = self.tracker.get_current_snapshot()
        if not snapshot:
            return {"message": "Compilation not started"}
        
        summary = {
            "stage": snapshot.stage.value,
            "progress": f"{snapshot.progress_percent:.1f}%",
            "current_step": snapshot.current_step,
            "elapsed": f"{snapshot.elapsed_seconds:.1f}s",
        }
        
        if snapshot.estimated_remaining_seconds:
            summary["eta"] = f"{snapshot.estimated_remaining_seconds:.0f}s remaining"
        
        if snapshot.errors:
            summary["errors"] = len(snapshot.errors)
        
        if snapshot.warnings:
            summary["warnings"] = len(snapshot.warnings)
        
        # Add metrics highlights
        metrics = snapshot.metrics
        if metrics.get("best_score_so_far", 0) > 0:
            summary["best_score"] = f"{metrics['best_score_so_far']:.3f}"
        
        if metrics.get("api_calls_made", 0) > 0:
            summary["api_calls"] = metrics["api_calls_made"]
        
        return summary


def create_progress_callback(
    tracker: ProgressTracker,
    webhook_url: Optional[str] = None,
    output_file: Optional[Path] = None,
) -> Callable[[ProgressSnapshot], None]:
    """Create a progress callback for webhooks or file output."""
    def callback(snapshot: ProgressSnapshot):
        # Log to file
        if output_file:
            try:
                with open(output_file, "a", encoding="utf-8") as f:
                    f.write(json.dumps(snapshot.to_dict()) + "\n")
            except Exception as e:
                tracker.logger.error("file_callback_failed", str(e))
        
        # Send webhook (if URL provided)
        if webhook_url:
            try:
                import urllib.request
                data = json.dumps(snapshot.to_dict()).encode('utf-8')
                req = urllib.request.Request(
                    webhook_url,
                    data=data,
                    headers={"Content-Type": "application/json"},
                )
                urllib.request.urlopen(req, timeout=5)
            except Exception as e:
                tracker.logger.error("webhook_callback_failed", str(e))
    
    return callback
