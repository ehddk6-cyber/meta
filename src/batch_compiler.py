#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Batch compilation support for processing multiple tasks efficiently."""

import json
import csv
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
import multiprocessing

from .logger import get_logger, LogLevel
from .exceptions import MetaPromptException, ErrorInfo, ErrorCategory


@dataclass
class BatchTask:
    """Single task in batch compilation."""
    task_id: str
    task_description: str
    domain: str
    output_path: str
    priority: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BatchTask":
        """Create from dictionary."""
        return cls(
            task_id=data.get("task_id", f"task_{hash(data.get('task_description', '')) % 10000}"),
            task_description=data["task_description"],
            domain=data.get("domain", "general"),
            output_path=data.get("output_path", ""),
            priority=data.get("priority", 0),
            metadata=data.get("metadata", {}),
        )


@dataclass
class BatchResult:
    """Result of single batch task."""
    task_id: str
    success: bool
    output_path: Optional[str]
    error_message: Optional[str]
    quality_score: float
    elapsed_seconds: float
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "task_id": self.task_id,
            "success": self.success,
            "output_path": self.output_path,
            "error_message": self.error_message,
            "quality_score": self.quality_score,
            "elapsed_seconds": round(self.elapsed_seconds, 2),
            "metadata": self.metadata,
        }


@dataclass
class BatchReport:
    """Summary report of batch compilation."""
    started_at: str
    completed_at: str
    total_tasks: int
    successful: int
    failed: int
    average_quality_score: float
    total_elapsed_seconds: float
    results: List[BatchResult]
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "total_tasks": self.total_tasks,
            "successful": self.successful,
            "failed": self.failed,
            "success_rate": round(self.successful / self.total_tasks * 100, 1) if self.total_tasks > 0 else 0,
            "average_quality_score": round(self.average_quality_score, 3),
            "total_elapsed_seconds": round(self.total_elapsed_seconds, 2),
            "results": [r.to_dict() for r in self.results],
        }


class BatchCompiler:
    """Batch compilation manager for processing multiple tasks."""
    
    def __init__(
        self,
        max_workers: Optional[int] = None,
        rate_limit_per_minute: int = 60,
        output_dir: Optional[Path] = None,
    ):
        self.max_workers = max_workers or min(multiprocessing.cpu_count(), 4)
        self.rate_limit_per_minute = rate_limit_per_minute
        self.output_dir = Path(output_dir) if output_dir else Path("artifacts/batch")
        self.logger = get_logger("batch_compiler")
        
        # Create output directory
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def load_tasks_from_json(self, file_path: Path) -> List[BatchTask]:
        """Load batch tasks from JSON file."""
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        tasks = []
        for item in data.get("tasks", []):
            tasks.append(BatchTask.from_dict(item))
        
        # Sort by priority (descending)
        tasks.sort(key=lambda t: t.priority, reverse=True)
        
        self.logger.info("batch_load", f"Loaded {len(tasks)} tasks from {file_path}")
        return tasks
    
    def load_tasks_from_csv(self, file_path: Path) -> List[BatchTask]:
        """Load batch tasks from CSV file."""
        tasks = []
        
        with open(file_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                task = BatchTask(
                    task_id=row.get("task_id", f"task_{len(tasks)}"),
                    task_description=row["task_description"],
                    domain=row.get("domain", "general"),
                    output_path=row.get("output_path", ""),
                    priority=int(row.get("priority", 0)),
                )
                tasks.append(task)
        
        tasks.sort(key=lambda t: t.priority, reverse=True)
        
        self.logger.info("batch_load", f"Loaded {len(tasks)} tasks from {file_path}")
        return tasks
    
    def compile_batch(
        self,
        tasks: List[BatchTask],
        compile_fn,
        progress_callback=None,
    ) -> BatchReport:
        """
        Compile multiple tasks in batch.
        
        Args:
            tasks: List of batch tasks
            compile_fn: Function to compile single task. Signature: compile_fn(task) -> (success, output_path, quality_score)
            progress_callback: Optional callback for progress updates. Signature: callback(current, total, result)
        
        Returns:
            BatchReport with summary and individual results
        """
        started_at = datetime.utcnow().isoformat(timespec="seconds") + "Z"
        self.logger.info("batch_start", f"Starting batch compilation of {len(tasks)} tasks")
        
        results: List[BatchResult] = []
        successful = 0
        failed = 0
        total_quality = 0.0
        
        for idx, task in enumerate(tasks, 1):
            start_time = time.time()
            
            try:
                # Execute compilation
                success, output_path, quality_score = compile_fn(task)
                
                if success:
                    successful += 1
                    total_quality += quality_score
                    result = BatchResult(
                        task_id=task.task_id,
                        success=True,
                        output_path=output_path,
                        error_message=None,
                        quality_score=quality_score,
                        elapsed_seconds=time.time() - start_time,
                    )
                else:
                    failed += 1
                    result = BatchResult(
                        task_id=task.task_id,
                        success=False,
                        output_path=None,
                        error_message=output_path,  # Reuse field for error
                        quality_score=0.0,
                        elapsed_seconds=time.time() - start_time,
                    )
                
            except Exception as e:
                failed += 1
                result = BatchResult(
                    task_id=task.task_id,
                    success=False,
                    output_path=None,
                    error_message=str(e),
                    quality_score=0.0,
                    elapsed_seconds=time.time() - start_time,
                )
                self.logger.error("batch_task_failed", f"Task {task.task_id} failed: {e}")
            
            results.append(result)
            
            # Progress callback
            if progress_callback:
                progress_callback(idx, len(tasks), result)
            
            # Rate limiting
            self._apply_rate_limit()
        
        completed_at = datetime.utcnow().isoformat(timespec="seconds") + "Z"
        total_elapsed = (datetime.fromisoformat(completed_at.replace('Z', '+00:00')) - 
                        datetime.fromisoformat(started_at.replace('Z', '+00:00'))).total_seconds()
        
        report = BatchReport(
            started_at=started_at,
            completed_at=completed_at,
            total_tasks=len(tasks),
            successful=successful,
            failed=failed,
            average_quality_score=total_quality / successful if successful > 0 else 0.0,
            total_elapsed_seconds=total_elapsed,
            results=results,
        )
        
        # Save report
        self._save_report(report)
        
        self.logger.info(
            "batch_complete",
            f"Batch compilation complete: {successful}/{len(tasks)} successful, "
            f"avg_quality={report.average_quality_score:.3f}",
        )
        
        return report
    
    def _apply_rate_limit(self):
        """Apply rate limiting between API calls."""
        if self.rate_limit_per_minute > 0:
            min_interval = 60.0 / self.rate_limit_per_minute
            time.sleep(min_interval)
    
    def _save_report(self, report: BatchReport):
        """Save batch report to file."""
        report_path = self.output_dir / f"batch_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        
        try:
            with open(report_path, "w", encoding="utf-8") as f:
                json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)
            
            self.logger.info("batch_report_saved", f"Report saved to {report_path}")
        except Exception as e:
            self.logger.error("batch_report_failed", f"Failed to save report: {e}")


def create_batch_template(output_path: Path) -> None:
    """Create a template JSON file for batch compilation."""
    template = {
        "metadata": {
            "created_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
            "description": "Batch compilation tasks",
            "version": 1,
        },
        "tasks": [
            {
                "task_id": "task_001",
                "task_description": "Your task description here",
                "domain": "content_creation",
                "output_path": "artifacts/task_001.json",
                "priority": 1,
                "metadata": {
                    "notes": "Optional notes",
                }
            },
            # Add more tasks...
        ]
    }
    
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(template, f, ensure_ascii=False, indent=2)
